#!/usr/bin/env python3
"""Gate a kernel bundle.tar.gz for the directory members the device's tar needs.

Class of bug this catches (2026-11-22, the v2026.11.22.1-test S0 bundle): the bundle was packed
from a file-only list - ./Image, ./modules/*.ko and the rest - with no ./ and no ./modules/
directory members. GNU tar on the host expands './modules' over './modules/*.ko', so every host
check passed; the device's busybox tar matches members exactly and stops with
'tar: ./modules: not found in archive' while mu300-update unpacks the bundle. The boot step changed
nothing (zero writes), but the update could not run at all.

ASSEMBLY RULE: build a bundle with the trailing dot

    tar -C DIR -czf OUT.tar.gz .

which writes ./ and every directory below it as members. Never tar a list of files only. A packer
that must name members can add the directory entries explicitly (./ and ./modules/).

Required members:
  ./ and ./modules/ as directory members
  ./Image, ./ramdisk-generic.lz4, ./kernel.release, ./devices, ./features
  at least one ./modules/*.ko

usage: check-kernel-bundle.py BUNDLE.tar.gz [BUNDLE.tar.gz ...]
exit:  0 pass, 1 violation, 2 usage
"""
import sys
import tarfile

DIRS = ['.', './modules']
FILES = ['./Image', './ramdisk-generic.lz4', './kernel.release', './devices', './features']


def problems(path):
    """Every reason BUNDLE is not a bundle the device's tar can unpack (empty when it is)."""
    try:
        with tarfile.open(path, 'r:gz') as tar:
            members = tar.getmembers()
    except (OSError, tarfile.TarError) as error:
        return ['%s: not a readable tar.gz (%s)' % (path, error)]
    out = []
    dirs = set()
    files = set()
    for member in members:
        name = member.name
        if name.startswith('/') or '..' in name.split('/'):
            out.append('%s: member %r lies outside the bundle' % (path, name))
            continue
        if member.isdir():
            dirs.add(name.rstrip('/') or '.')
        elif member.isfile():
            files.add(name)
    for want in DIRS:
        if want in dirs:
            continue
        if want == '.':
            out.append('%s: no directory member ./ (pack with: tar -C DIR -czf OUT.tar.gz .)' % path)
        else:
            out.append('%s: no directory member %s: the device unpacks the bundle with busybox tar by exact'
                       ' member name and stops with "tar: %s: not found in archive"; pack with'
                       ' tar -C DIR -czf OUT.tar.gz . (the trailing dot writes ./ and ./modules/)' % (path, want, want))
    for want in FILES:
        if want not in files:
            out.append('%s: no file member %s' % (path, want))
    modules = [name for name in files if name.startswith('./modules/') and name.endswith('.ko')]
    if not modules:
        out.append('%s: no module under ./modules/ (*.ko)' % path)
    return out


def main(argv):
    if len(argv) < 2:
        print('usage: check-kernel-bundle.py BUNDLE.tar.gz [BUNDLE.tar.gz ...]', file=sys.stderr)
        return 2
    bad = False
    for path in argv[1:]:
        problems_here = problems(path)
        if problems_here:
            bad = True
            for problem in problems_here:
                print(problem, file=sys.stderr)
        else:
            print('%s: ok (./ and ./modules/ directory members present)' % path)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))