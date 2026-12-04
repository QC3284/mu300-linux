#!/usr/bin/env python3
"""Gate: the S1 Bluetooth base differs from the pinned base in exactly the declared places.

  tools/check-base-equivalence.py BASE.tar.gz S1.tar.gz

The S1 base is derived from the published .25.4 image, not rebuilt from the upstream tarball (the release
feed moved 61 packages since that image was built, so a from-scratch build cannot reproduce its bytes;
see rebuild/PLAN-s1-bt-20261204.txt, section 3). Deriving it means every byte that is not deliberately
changed must be byte-identical, and this script proves that: it compares the two tars entry by entry
through the same field list tools/image-manifest.py writes, and accepts only

  * files and directories the twelve S1 packages own (read from the installed database itself),
  * the three config additions a package post-install script makes (rc.d links, keep.d file),
  * the package metadata that records the install: world, the two package lists, the installed
    database, the normalised scripts database, and the accounts dbus's post-install adds.

It also checks what those metadata files must say: each list is the base list plus exactly the twelve
names, world is the base world plus the same twelve pinned entries, the database is the base database
plus twelve records and without the eight kmod records, and the scripts database has exactly the twelve
packages' scripts. Everything else is a failure: in particular no module file for a kernel this image
does not run, no change under /opt, /etc/config, /www or /lib/firmware, and no change to image-version.
"""
import importlib.util
import io
import os
import re
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE_MANIFEST = os.path.join(HERE, "image-manifest.py")
APKS_LIST = os.path.join(HERE, "s1-base-apks.txt")
MANIFEST = "etc/mu300/image-manifest.gz"
DB = "lib/apk/db/installed"
SCRIPTS = "lib/apk/db/scripts.tar.gz"
KMODS = (
    "kmod-bluetooth",
    "kmod-crypto-cmac",
    "kmod-crypto-kpp",
    "kmod-crypto-ecdh",
    "kmod-input-core",
    "kmod-input-evdev",
    "kmod-hid",
    "kmod-regmap-core",
)
# what a post-install script makes and the database cannot name
CONFIG_ADDED = {
    "etc/rc.d/S60dbus",
    "etc/rc.d/S62bluetoothd",
    "lib/upgrade/keep.d/bluez-daemon",
}
# package metadata the install rewrites
METADATA_CHANGED = {
    "etc/apk/world",
    "etc/mu300/packages.txt",
    "etc/mu300/image-packages",
    DB,
    SCRIPTS,
    "etc/passwd",
    "etc/group",
    "etc/shadow",
}
LIST_FILES = ("etc/mu300/packages.txt", "etc/mu300/image-packages")
# a derived base must not move any of this: it is content of the image, not of the packages added
FORBIDDEN_PREFIXES = ("lib/modules/", "opt/", "etc/config/", "www/", "usr/lib/firmware/", "boot/",
                      "dev/", "tmp/", "etc/mu300/image-version", "features", "root/")


def load_manifest_module():
    spec = importlib.util.spec_from_file_location("image_manifest", IMAGE_MANIFEST)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def member_bytes(tarball, name):
    with tarfile.open(tarball, "r:gz") as t:
        for item in t:
            if item.name.lstrip("./") == name:
                return t.extractfile(item).read()
    raise SystemExit(f"{tarball}: no {name}")


def fields(line):
    kind, mode, uid, gid, size, digest, path = line.split(" ", 6)
    return kind, mode, uid, gid, size, digest, path


def db_blocks(text):
    block = []
    for line in text.splitlines():
        if line.strip() == "":
            if block:
                yield block
                block = []
            continue
        block.append(line)
    if block:
        yield block


def db_info(text):
    """{package: (files, directories)} from an installed database"""
    out = {}
    for block in db_blocks(text):
        name = next((line[2:] for line in block if line.startswith("P:")), "")
        if not name:
            continue
        files, dirs, cur = set(), set(), ""
        for line in block:
            if line.startswith("F:"):
                cur = line[2:]
                dirs.add(cur)
            elif line.startswith("R:"):
                files.add(f"{cur}/{line[2:]}" if cur else line[2:])
        out[name] = (files, dirs)
    return out


def world_names(text):
    return [re.split(r"[<>=]", line, maxsplit=1)[0] for line in text.splitlines() if line.strip()]


def script_package(member):
    match = re.match(r"^(.+)-[^-]+-r[0-9]+\.X[0-9a-f]+\.(?:pre|post)-[a-z]+$", member)
    return match.group(1) if match else None


def fail(problems, message):
    problems.append(message)


def main(argv):
    if len(argv) != 3:
        print("usage: check-base-equivalence.py BASE.tar.gz S1.tar.gz", file=sys.stderr)
        return 2
    base_tar, s1_tar = argv[1], argv[2]
    manifest = load_manifest_module()
    base = manifest.entries(base_tar)
    s1 = manifest.entries(s1_tar)
    problems = []

    base_db = member_bytes(base_tar, DB).decode("utf-8", "surrogateescape")
    s1_db = member_bytes(s1_tar, DB).decode("utf-8", "surrogateescape")
    base_pkgs, s1_pkgs = db_info(base_db), db_info(s1_db)
    new = sorted(set(s1_pkgs) - set(base_pkgs))
    gone = sorted(set(base_pkgs) - set(s1_pkgs))
    if gone:
        fail(problems, f"packages disappeared: {gone}")
    if len(new) != 12:
        fail(problems, f"expected twelve new packages, found {len(new)}: {new}")
    if set(new) & set(KMODS):
        fail(problems, f"a removed kmod is installed: {sorted(set(new) & set(KMODS))}")
    expected = set()
    if len(new) == 12:
        for line in open(APKS_LIST, encoding="utf-8"):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            name = line.split()[1]
            name = re.sub(r"\.apk$", "", name)
            expected.add(re.sub(r"-[0-9][^-]*-r[0-9]+$", "", name))
        if set(new) != expected:
            fail(problems, f"installed packages are not the pinned list: {sorted(set(new) ^ expected)}")

    # the package's own files and directories are the only content additions it may make
    pkg_files, pkg_dirs = set(), set()
    for name in new:
        files, dirs = s1_pkgs[name]
        pkg_files |= files
        pkg_dirs |= dirs
    added = set(s1) - set(base)
    removed = set(base) - set(s1)
    changed = {path for path in set(base) & set(s1) if base[path] != s1[path]}
    allowed_added = pkg_files | pkg_dirs | CONFIG_ADDED
    for path in sorted(added - allowed_added):
        fail(problems, f"unexpected file added: {path}")
    for path in sorted(changed - pkg_files - METADATA_CHANGED):
        fail(problems, f"unexpected file changed: {path}")
    for path in sorted(removed):
        fail(problems, f"file removed: {path}")

    # declared metadata must say exactly what the derivation claims
    for name in LIST_FILES:
        base_lines = member_bytes(base_tar, name).decode("utf-8", "surrogateescape").splitlines()
        s1_bytes = member_bytes(s1_tar, name).decode("utf-8", "surrogateescape")
        want = sorted(set(base_lines) | set(new))
        got = s1_bytes.splitlines()
        if got != want:
            fail(problems, f"{name}: expected the base list plus {new}, differs by "
                           f"{sorted(set(got) ^ set(want))[:8]}")
        if len(got) != len(base_lines) + 12:
            fail(problems, f"{name}: {len(got)} lines, expected {len(base_lines) + 12}")

    base_world = world_names(member_bytes(base_tar, "etc/apk/world").decode())
    s1_world = member_bytes(s1_tar, "etc/apk/world").decode().splitlines()
    s1_world_names = world_names("\n".join(s1_world))
    if s1_world_names != sorted(set(base_world) | set(new)):
        fail(problems, "etc/apk/world is not the base world plus the twelve names")
    for line in s1_world:
        if re.split(r"[<>=]", line, maxsplit=1)[0] in new and not re.search(r"[<>=]", line):
            fail(problems, f"world entry is not pinned: {line}")

    base_records, s1_records = len(base_pkgs), len(s1_pkgs)
    if s1_records != base_records + 12:
        fail(problems, f"installed database holds {s1_records} records, expected {base_records + 12}")
    if set(s1_pkgs) & set(KMODS):
        fail(problems, f"a kmod record survived: {sorted(set(s1_pkgs) & set(KMODS))}")
    for line in s1_db.splitlines():
        if line.startswith("D:") and (set(line[2:].split()) & set(KMODS)):
            fail(problems, f"a dependency line still names a kmod: {line}")

    base_scripts = set(manifest_scripts(base_tar))
    s1_scripts = set(manifest_scripts(s1_tar))
    removed_scripts = {m for m in base_scripts - s1_scripts}
    added_scripts = s1_scripts - base_scripts
    if removed_scripts:
        fail(problems, f"scripts disappeared: {sorted(removed_scripts)[:4]}")
    bad = {m for m in added_scripts if script_package(m) not in set(new)}
    if bad:
        fail(problems, f"scripts of packages that are not new: {sorted(bad)[:4]}")
    if len(added_scripts) != 36:
        fail(problems, f"{len(added_scripts)} scripts added, expected 36 (twelve packages x three)")
    if any(script_package(m) in KMODS for m in added_scripts):
        fail(problems, "a kmod script reached the scripts database")

    for path in sorted(added | changed | removed):
        for prefix in FORBIDDEN_PREFIXES:
            if path.startswith(prefix):
                fail(problems, f"the derivation touched {path} (the image content, not a package file)")
    if member_bytes(base_tar, MANIFEST) != member_bytes(s1_tar, MANIFEST):
        fail(problems, "image-manifest.gz changed (the release layout regenerates it; it must not be edited here)")

    print(f"  base entries {len(base)}, S1 entries {len(s1)}")
    print(f"  new packages: {' '.join(new)}")
    print(f"  added {len(added)} entries, changed {len(changed)}, removed {len(removed)}")
    if problems:
        for problem in problems:
            print(f"FAIL {problem}", file=sys.stderr)
        print(f"base equivalence FAILED ({len(problems)} problems)", file=sys.stderr)
        return 1
    print("base equivalence OK: the S1 base is the pinned base plus the twelve packages and their metadata")
    return 0


def manifest_scripts(tarball):
    data = member_bytes(tarball, SCRIPTS)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        return t.getnames()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
