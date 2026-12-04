#!/usr/bin/env python3
"""Gate: the packed image carries the Bluetooth stack S1 asks for, and nothing of the kernel it does not run.

  tools/check-s1-bt.py IMAGE.tar.gz

S1 puts the BlueZ/dbus userspace into the image through the derived base (tools/make-base-rootfs.sh) and the
device-side glue through the release layout (rootfs/overlay). This gate is the one place that says the two
halves met: the packages are installed, no kmod-* for the 6.12.103 feed kernel is left, every S1 file is in
the image with its mode and the vendor blocks, the init order is dbus 60 -> unisoc-bt 61 -> bluetoothd 62,
and the image's own manifest lists every file (it is what an update uses to tell user files from image files).
"""
import gzip
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKGS = ("bluez-daemon", "bluez-utils", "bluez-utils-extra", "bluez-libs", "dbus",
        "libdbus", "libexpat", "glib2", "libattr", "libffi", "libpcre2", "libical")
KMODS = ("kmod-bluetooth", "kmod-crypto-cmac", "kmod-crypto-kpp", "kmod-crypto-ecdh",
         "kmod-input-core", "kmod-input-evdev", "kmod-hid", "kmod-regmap-core")
F7 = {
    "lib/firmware/bt_configure_pskey.ini": "c0b8e544971b17aeee231a71bd1084d0792978abf998db041c21e0b1402199d6",
    "lib/firmware/bt_configure_rf.ini": "e4b3e4f1b6ecdd821a0fcef7ce63a07b90ddbb8d7e17d8ad87578725b8bc8a98",
}
MODES = {
    "etc/init.d/unisoc-bt": 0o755,
    "opt/mu300/bin/bluetooth-start": 0o755,
    "opt/mu300/bin/extra-modules": 0o755,
    "lib/upgrade/keep.d/unisoc-bt": 0o644,
    "etc/mu300/bluetooth.conf.example": 0o644,
}
LINKS = {
    "etc/rc.d/S60dbus": "../init.d/dbus",
    "etc/rc.d/K40dbus": "../init.d/dbus",
    "etc/rc.d/S61unisoc-bt": "../init.d/unisoc-bt",
    "etc/rc.d/K39unisoc-bt": "../init.d/unisoc-bt",
    "etc/rc.d/S62bluetoothd": "../init.d/bluetoothd",
    "etc/rc.d/K38bluetoothd": "../init.d/bluetoothd",
}


def norm(name):
    name = name.strip("/")
    while name.startswith("./"):
        name = name[2:]
    return name


class Image:
    def __init__(self, path):
        self.path = path
        self.members = {}
        self.names = {}
        with tarfile.open(path, "r:gz") as t:
            for item in t:
                self.members[norm(item.name)] = item
                self.names[norm(item.name)] = item.name
        self._blobs = {}

    def has(self, path):
        return path in self.members

    def data(self, path):
        item = self.members.get(path)
        if item is None or not item.isfile():
            return None
        if path not in self._blobs:
            with tarfile.open(self.path, "r:gz") as t:
                handle = t.extractfile(self.names[path])
                self._blobs[path] = handle.read()
        return self._blobs[path]

    def text(self, path):
        data = self.data(path)
        return None if data is None else data.decode("utf-8", "surrogateescape")

    def sha(self, path):
        item = self.members.get(path)
        if item is None or not item.isfile():
            return None
        h = hashlib.sha256()
        with tarfile.open(self.path, "r:gz") as t:
            data = t.extractfile(self.names[path])
            for block in iter(lambda: data.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()

    def mode(self, path):
        item = self.members.get(path)
        return None if item is None else item.mode & 0o7777

    def link(self, path):
        item = self.members.get(path)
        return None if item is None else (item.linkname if item.issym() else False)


def main(argv):
    if len(argv) != 2:
        print("usage: check-s1-bt.py IMAGE.tar.gz", file=sys.stderr)
        return 2
    image = Image(argv[1])
    problems = []

    def want(condition, message):
        if not condition:
            problems.append(message)

    for path, mode in MODES.items():
        want(image.has(path), f"missing: {path}")
        if image.has(path):
            want(image.mode(path) == mode, f"{path}: mode {image.mode(path):o}, expected {mode:o}")
    for path, target in LINKS.items():
        got = image.link(path)
        want(got == target, f"{path}: link {got!r}, expected {target!r}")
    for path, sha in F7.items():
        got = image.sha(path)
        want(got == sha, f"{path}: sha256 {got}, expected {sha}")

    keep = image.text("lib/upgrade/keep.d/unisoc-bt") or ""
    want("/etc/mu300/bluetooth.conf" in keep, "keep.d/unisoc-bt does not protect /etc/mu300/bluetooth.conf")
    example = image.text("etc/mu300/bluetooth.conf.example") or ""
    want("BDADDR=" in example, "bluetooth.conf.example does not document BDADDR=")

    extra = image.text("opt/mu300/bin/extra-modules") or ""
    body = "\n".join(line for line in extra.splitlines() if not line.lstrip().startswith("#"))
    want("sprdbt_tty" not in body, "extra-modules still lists sprdbt_tty")
    want("sprdbt_tty; do" not in body and "sprdbt_tty \\" not in body, "extra-modules loads sprdbt_tty")
    start = image.text("opt/mu300/bin/bluetooth-start") or ""
    want("flock -n 9" in start, "bluetooth-start does not take the single-instance lock")
    want("btattach -B /dev/ttyBT0 -P h4" in start, "bluetooth-start does not attach H4 on /dev/ttyBT0")
    want("bt_configure_pskey.ini" in start and "bt_configure_rf.ini" in start,
         "bluetooth-start does not pass both vendor ini files")
    want("rfkill block" not in start and "rfkill unblock" not in start,
         "bluetooth-start still calls the rfkill command")
    want("/sys/class/rfkill" in start, "bluetooth-start does not use the rfkill sysfs interface")

    starts = {}
    for name, path in (("dbus", "etc/init.d/dbus"), ("unisoc-bt", "etc/init.d/unisoc-bt"),
                       ("bluetoothd", "etc/init.d/bluetoothd")):
        text = image.text(path) or ""
        match = re.search(r"^START=(\d+)\s*$", text, re.M)
        want(match is not None, f"{path}: no START= line")
        if match:
            starts[name] = int(match.group(1))
    if len(starts) == 3:
        want(starts["dbus"] < starts["unisoc-bt"] < starts["bluetoothd"],
             f"init order is dbus {starts['dbus']} -> unisoc-bt {starts['unisoc-bt']} -> "
             f"bluetoothd {starts['bluetoothd']}")

    db = image.text("lib/apk/db/installed") or ""
    names = set(re.findall(r"^P:(.+)$", db, re.M))
    for name in PKGS:
        want(name in names, f"package is not installed: {name}")
    for name in KMODS:
        want(name not in names, f"kmod of the 6.12.103 feed is installed: {name}")
    want(not [p for p in names if re.search(r"6\.12\.103", p)], "a 6.12.103 package is installed")
    lists = (image.text("etc/mu300/packages.txt") or "") + (image.text("etc/mu300/image-packages") or "")
    for name in KMODS:
        want(name not in lists.split(), f"a package list still names {name}")
    want(not [path for path in image.members if re.match(r"lib/modules/6\.", norm(path))],
         "the image carries modules of the 6.* kernel")
    want(not [path for path in image.members if re.match(r"lib/modules/6\.12\.103/", norm(path))],
         "the image carries 6.12.103 modules")

    passwd = image.text("etc/passwd") or ""
    want(re.search(r"^dbus:x:91:91:", passwd, re.M) is not None, "no dbus account with uid 91")
    group = image.text("etc/group") or ""
    want(re.search(r"^dbus:x:91:", group, re.M) is not None, "no dbus group with gid 91")

    # the image's own manifest must know every file S1 adds: an update carries by it
    raw = image.data("etc/mu300/image-manifest.gz")
    if raw is None:
        problems.append("the image carries no etc/mu300/image-manifest.gz")
    else:
        manifest = gzip.decompress(raw).decode("utf-8", "surrogateescape")
        listed = {line.split(" ", 6)[-1] for line in manifest.splitlines()[1:] if line}
        for path in list(MODES) + list(LINKS) + list(F7):
            want(path in listed, f"image-manifest.gz does not list {path}")
        rc = subprocess.call([sys.executable, os.path.join(HERE, "image-manifest.py"), "check", argv[1]],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        want(rc == 0, "image-manifest.py check fails: the manifest is not the one of this image")

    if problems:
        for problem in problems:
            print(f"FAIL {problem}", file=sys.stderr)
        print(f"S1 Bluetooth gate FAILED ({len(problems)} problems)", file=sys.stderr)
        return 1
    print(f"S1 Bluetooth gate OK: {len(PKGS)} packages, {len(MODES)} files, {len(LINKS)} links, "
          f"{len(F7)} vendor blocks, init order {starts['dbus']} < {starts['unisoc-bt']} < {starts['bluetoothd']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
