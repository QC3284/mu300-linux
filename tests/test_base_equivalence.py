"""The gate that proves the S1 Bluetooth base is the pinned base plus the twelve declared packages.

tools/check-base-equivalence.py is the difference between a documented derivation and a new image: it
compares the two tars through the manifest fields and accepts only package files, the three config
additions, the package metadata, and the twelve package names in both lists. That is what keeps the
61-package feed drift of the .7 rebuild out of the S1 line; these tests build small tars that stand in
for the two images and prove the gate fails when it should.
"""
import contextlib
import importlib.util
import io
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
TOOL = TOP / 'tools/check-base-equivalence.py'
APKS = TOP / 'tools/s1-base-apks.txt'
spec = importlib.util.spec_from_file_location('check_base_equivalence', TOOL)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

MANIFEST = 'mu300-image-manifest 1 openwrt v2026.10.25.4\n'
BASE_PACKAGES = ('busybox', 'dropbear', 'kernel')


def pinned_names():
    names = []
    for line in APKS.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        name = line.split()[1]
        name = re.sub(r'\.apk$', '', name)
        name = re.sub(r'-[0-9][^-]*-r[0-9]+$', '', name)
        names.append(name)
    return sorted(set(names))


PINNED = pinned_names()


def db_block(name, files, dirs=()):
    lines = [f'P:{name}', 'V:5.83-r1', 'o:' + name]
    for directory in dirs:
        lines.append('F:' + directory)
    for path in files:
        directory, _, leaf = path.rpartition('/')
        if directory not in dirs:
            lines.append('F:' + directory)
        lines.append('R:' + leaf)
    return '\n'.join(lines) + '\n'


def package_files():
    return {name: [f'usr/lib/{name}.so', f'usr/bin/{name}'] for name in PINNED}


class Harness:
    def __init__(self, root):
        self.root = Path(root)
        files = {
            'etc/mu300/image-manifest.gz': MANIFEST.encode(),
            'etc/mu300/packages.txt': ''.join(f'{name}\n' for name in BASE_PACKAGES).encode(),
            'etc/mu300/image-packages': ''.join(f'{name}\n' for name in BASE_PACKAGES).encode(),
            'etc/apk/world': ''.join(f'{name}\n' for name in BASE_PACKAGES).encode(),
            'etc/passwd': b'root:x:0:0:root:/root:/bin/ash\n',
            'etc/group': b'root:x:0:\n',
            'etc/shadow': b'root:::0:99999:7:::\n',
            'lib/modules/7.2.8/sipa_eth.ko': b'module of the kernel the image runs',
            'opt/mu300/bin/mu300-update': b'# updater\n',
            'usr/lib/libopenssl3.so.3': b'openssl of the pinned base',
            # the base shipped one file the S1 bluez packages own as well; the install updates it
            'usr/lib/bluez-daemon.so': b'bluez of the pinned base',
        }
        base_db = '\n'.join(db_block(name, [f'usr/lib/{name}']) for name in BASE_PACKAGES)
        files['lib/apk/db/installed'] = base_db.encode()
        files['lib/apk/db/scripts.tar.gz'] = self.scripts_tar({
            f'{name}-1.0-r1.X1234abcd.post-install': b'#!/bin/sh\n'
            for name in BASE_PACKAGES})
        self.base_files = files
        added = {}
        files = dict(files)
        for name, paths in package_files().items():
            for path in paths:
                files[path] = f'file of {name}'.encode()
        for name, paths in package_files().items():
            added[name] = paths
        new_blocks = [db_block(name, paths) for name, paths in added.items()]
        s1_db = '\n\n'.join([base_db.rstrip('\n')] + [block.rstrip('\n') for block in new_blocks]) + '\n'
        files['lib/apk/db/installed'] = s1_db.encode()
        scripts = {f'{name}-1.0-r1.X1234abcd.post-install': b'#!/bin/sh\n'
                   for name in BASE_PACKAGES}
        for name in PINNED:
            for action in ('pre-install', 'post-install', 'post-upgrade'):
                scripts[f'{name}-1.0-r1.X1234abcd.{action}'] = b'#!/bin/sh\n'
        files['lib/apk/db/scripts.tar.gz'] = self.scripts_tar(scripts)
        files['etc/mu300/packages.txt'] = b''.join(
            f'{name}\n'.encode() for name in sorted(set(BASE_PACKAGES) | set(PINNED)))
        files['etc/mu300/image-packages'] = files['etc/mu300/packages.txt']
        files['etc/apk/world'] = b''.join(
            (f'{name}\n' if name in BASE_PACKAGES else f'{name}><Q1hash=\n').encode()
            for name in sorted(set(BASE_PACKAGES) | set(PINNED)))
        self.s1_files = files
        self.base = self.root / 'base.tar.gz'
        self.s1 = self.root / 's1.tar.gz'
        self.write(self.base, self.base_files)
        self.write(self.s1, self.s1_files)

    def scripts_tar(self, members):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w:gz') as tar:
            for name, body in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(body)
                tar.addfile(info, io.BytesIO(body))
        return data.getvalue()

    def write(self, tarball, files):
        with tarfile.open(tarball, 'w:gz') as tar:
            for path, body in sorted(files.items()):
                info = tarfile.TarInfo('./' + path)
                info.size = len(body)
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(body))
            for directory in ('etc', 'usr', 'lib'):
                info = tarfile.TarInfo('./' + directory)
                info.type = tarfile.DIRTYPE
                info.mode = 0o755
                tar.addfile(info)

    def rewrite_s1(self, path, body=None, delete=False, extra=None):
        files = dict(self.s1_files)
        if delete:
            files.pop(path, None)
        elif body is not None:
            files[path] = body
        if extra:
            files.update(extra)
        self.write(self.s1, files)

    def run(self):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = check.main(['check-base-equivalence.py', str(self.base), str(self.s1)])
        return rc, out.getvalue(), err.getvalue()


class Pass(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fx = Harness(self.tmp.name)

    def test_the_declared_derivation_passes(self):
        rc, out, err = self.fx.run()
        self.assertEqual(rc, 0, err)
        self.assertIn('base equivalence OK', out)
        self.assertIn(f"new packages: {' '.join(PINNED)}", out)

    def test_a_file_a_package_owns_may_change(self):
        # the twelve packages' files are the declared content change: the base also shipped one of them
        self.fx.rewrite_s1('usr/lib/bluez-daemon.so', b'file of bluez-daemon, as the package installs it')
        rc, out, err = self.fx.run()
        self.assertEqual(rc, 0, err)


class Fails(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fx = Harness(self.tmp.name)

    def assert_fails(self, needle):
        rc, out, err = self.fx.run()
        self.assertEqual(rc, 1, out)
        self.assertIn(needle, err)

    def test_an_unrelated_modified_file_fails(self):
        self.fx.rewrite_s1('usr/lib/libopenssl3.so.3', b'openssl of the feed drift (.7 rebuild)')
        self.assert_fails('unexpected file changed: usr/lib/libopenssl3.so.3')

    def test_a_module_of_the_other_kernel_fails(self):
        self.fx.rewrite_s1('lib/modules/6.12.103/x.ko', b'module for a kernel the image does not run')
        self.assert_fails('unexpected file added: lib/modules/6.12.103/x.ko')

    def test_changing_the_running_kernels_modules_fails(self):
        self.fx.rewrite_s1('lib/modules/7.2.8/sipa_eth.ko', b'not the module the base ships')
        self.assert_fails('touched lib/modules/7.2.8/sipa_eth.ko')

    def test_a_missing_package_record_fails(self):
        text = self.fx.s1_files['lib/apk/db/installed'].decode()
        blocks = [block for block in text.split('\n\n') if block.strip()]
        blocks = [block for block in blocks if block.splitlines() and block.splitlines()[0] != 'P:bluez-daemon']
        self.fx.rewrite_s1('lib/apk/db/installed', '\n\n'.join(blocks).encode() + b'\n')
        self.assert_fails('expected twelve new packages, found 11')

    def test_a_changed_image_manifest_fails(self):
        self.fx.rewrite_s1('etc/mu300/image-manifest.gz', b'other manifest')
        self.assert_fails('image-manifest.gz changed')

    def test_a_removed_file_fails(self):
        self.fx.rewrite_s1('etc/passwd', delete=True)
        self.assert_fails('file removed: etc/passwd')

    def test_the_gate_is_a_command(self):
        self.fx.rewrite_s1('usr/lib/libopenssl3.so.3', b'openssl of the feed drift (.7 rebuild)')
        done = subprocess.run([sys.executable, str(TOOL), str(self.fx.base), str(self.fx.s1)],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn('base equivalence FAILED', done.stderr)


if __name__ == '__main__':
    unittest.main()
