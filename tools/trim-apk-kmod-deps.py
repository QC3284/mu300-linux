#!/usr/bin/env python3
"""Take the feed kmod packages out of an apk installed database, as if the packages never depended on them.

  tools/trim-apk-kmod-deps.py ROOT

The S1 base installs the pinned BlueZ and dbus archives locally, and apk pulls in the eight kmod-* 6.12.103
packages those declare, though they are for a kernel this image does not run: the Bluetooth stack is built
into the 7.2.8 kernel (PLAN-s1-bt-20261204.txt, fact F1). What remains is metadata that names packages
which are not installed, so this removes those names: the eight package records, every dependency token
that names one, and the install scripts apk wrote for them. The database is then consistent (apk fix and
apk upgrade --simulate are clean) and no kmod file or record reaches the image.
"""
import io
import os
import re
import sys
import tarfile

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
DB = "lib/apk/db/installed"
SCRIPTS = "lib/apk/db/scripts.tar.gz"
SCRIPT_NAME = re.compile(r"^(.+)-[^-]+-r[0-9]+\.X[0-9a-f]+\.(?:pre|post)-[a-z]+$")


def blocks_of(text):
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


def trim(root):
    path = root.rstrip("/") + "/" + DB
    with open(path, "r", encoding="utf-8", errors="surrogateescape") as handle:
        text = handle.read()
    kept = []
    dropped = 0
    edited = 0
    for block in blocks_of(text):
        name = next((line[2:] for line in block if line.startswith("P:")), "")
        if name in KMODS:
            dropped += 1
            drop_files(root, block)
            continue
        new_block = []
        for line in block:
            if line.startswith("D:"):
                deps = line[2:].split()
                kept_deps = [dep for dep in deps if dep not in KMODS]
                if kept_deps != deps:
                    edited += 1
                    line = "D:" + " ".join(kept_deps) if kept_deps else None
            if line is not None:
                new_block.append(line)
        kept.append(new_block)
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as handle:
        handle.write("\n\n".join("\n".join(block) for block in kept) + "\n")
    return dropped, edited, trim_scripts(root)


def drop_files(root, block):
    """Remove the files a dropped record owns, then any directory it created that is now empty."""
    root = root.rstrip("/")
    files, dirs, cur = [], set(), ""
    for line in block:
        if line.startswith("F:"):
            cur = line[2:]
            dirs.add(cur)
        elif line.startswith("R:"):
            files.append(f"{cur}/{line[2:]}" if cur else line[2:])
    for path in files:
        try:
            os.unlink(f"{root}/{path}")
        except FileNotFoundError:
            pass
    for path in sorted(dirs, key=len, reverse=True):
        try:
            os.rmdir(f"{root}/{path}")
        except OSError:
            pass


def trim_scripts(root):
    """Drop the script members of the removed packages; tools/normalize-scripts-tar.py then makes the rest
    byte-reproducible."""
    path = root.rstrip("/") + "/" + SCRIPTS
    with tarfile.open(path, "r:gz") as src:
        kept = []
        dropped = 0
        for member in src.getmembers():
            match = SCRIPT_NAME.match(member.name)
            if match and match.group(1) in KMODS:
                dropped += 1
                continue
            kept.append((member, src.extractfile(member).read()))
    with tarfile.open(path, "w:gz", format=tarfile.GNU_FORMAT) as dst:
        for member, data in kept:
            dst.addfile(member, io.BytesIO(data))
    return dropped


def main(argv):
    if len(argv) != 2:
        print("usage: trim-apk-kmod-deps.py ROOT", file=sys.stderr)
        return 2
    dropped, edited, scripts = trim(argv[1])
    print(f"  dropped {dropped} kmod records, {scripts} kmod scripts, edited {edited} dependency lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
