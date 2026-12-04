"""The release layout puts the S1 Bluetooth glue into the image, and the gate sees it there.

This is the end-to-end test of the S1 half that the tree owns: tools/make-release-layout.sh on the real derived
base (tools/make-base-rootfs.sh output), then tools/check-s1-bt.py on the packed image. It needs docker (the
layout's package-upgrade chroot) and an AArch64 cross compiler (the carry helper), and the base image itself:
set MU300_S1_BASE_ROOTFS to its path. Without either it is skipped, like the migration suite.
"""
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
LAYOUT = TOP / 'tools' / 'make-release-layout.sh'
GATE = TOP / 'tools' / 'check-s1-bt.py'
BASE = os.environ.get('MU300_S1_BASE_ROOTFS', '')
DOCKER = shutil.which('docker')
CC = shutil.which('aarch64-linux-gnu-gcc') or shutil.which('aarch64-linux-musl-gcc')
HAVE = bool(BASE) and Path(BASE).is_file() and bool(DOCKER) and bool(CC)


@unittest.skipUnless(HAVE, 'needs MU300_S1_BASE_ROOTFS, docker and an AArch64 cross compiler')
class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.out = Path(cls.tmp.name) / 'out'
        env = dict(os.environ)
        env.update({
            'MU300_TAG': 'v2026.12.04.1-test',
            'MU300_APK_UPGRADE': '1',
            'MU300_CARRY_CC': CC,
        })
        cls.build = subprocess.run(
            ['bash', str(LAYOUT), BASE, str(cls.out), str(TOP)], env=env,
            capture_output=True, text=True)
        cls.image = cls.out / 'mu300-immortalwrt-rootfs.tar.gz'

    def test_the_layout_builds_and_its_audit_accepts_the_image(self):
        self.assertEqual(self.build.returncode, 0, self.build.stderr[-4000:])
        self.assertTrue(self.image.is_file())
        # check-update-audit.sh ran inside the layout; make its S1 lines part of the assertion
        self.assertIn('== S1 Bluetooth ==', self.build.stdout)
        self.assertIn('audit:', self.build.stdout)

    def test_the_packed_image_passes_the_s1_gate(self):
        done = subprocess.run([sys.executable, str(GATE), str(self.image)],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-4000:])
        self.assertIn('S1 Bluetooth gate OK: 12 packages, 5 files, 6 links', done.stdout)

    def test_an_image_without_the_init_script_fails_the_gate(self):
        broken = Path(self.tmp.name) / 'broken.tar.gz'
        work = Path(self.tmp.name) / 'broken'
        work.mkdir()
        with tarfile.open(self.image) as tar:
            tar.extractall(work, filter='tar')
        (work / 'etc' / 'init.d' / 'unisoc-bt').unlink()
        with tarfile.open(broken, 'w:gz') as tar:
            tar.add(work / '.', arcname='.', recursive=True)
        done = subprocess.run([sys.executable, str(GATE), str(broken)],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn('missing: etc/init.d/unisoc-bt', done.stderr)


if __name__ == '__main__':
    unittest.main()
