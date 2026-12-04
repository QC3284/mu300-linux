#!/usr/bin/env python3
"""Make an apk scripts database reproducible: sorted entries, fixed owner and mtime, gzip without a name.

  tools/normalize-scripts-tar.py lib/apk/db/scripts.tar.gz EPOCH

apk writes the package scripts into one tar.gz with the install time as the member mtime, so two runs of
the same base build differ in that file alone (S1 plan, section 3.2). The entries are re-packed in name
order with every timestamp set to EPOCH and uid, gid and user, group names cleared; gzip gets mtime 0 and
no stored file name, so the bytes depend on the scripts only.
"""
import gzip
import io
import sys
import tarfile


def normalize(path, epoch):
    with tarfile.open(path, "r:gz") as src:
        members = src.getmembers()
        blobs = {}
        for member in members:
            blobs[member.name] = src.extractfile(member).read() if member.isfile() else None
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as dst:
        for member in sorted(members, key=lambda item: item.name):
            member.mtime = epoch
            member.uid = 0
            member.gid = 0
            member.uname = ""
            member.gname = ""
            data = blobs[member.name]
            dst.addfile(member, io.BytesIO(data) if data is not None else None)
    payload = raw.getvalue()
    with open(path, "wb") as out:
        with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=9, mtime=0) as gz:
            gz.write(payload)


def main(argv):
    if len(argv) != 3:
        print("usage: normalize-scripts-tar.py SCRIPTS.tar.gz EPOCH", file=sys.stderr)
        return 2
    normalize(argv[1], int(argv[2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
