"""The tar a kernel bundle is packed into must carry its directory members.

A device unpacks a kernel bundle with busybox tar and names members exactly ('./Image',
'./modules'). GNU tar on a build host expands './modules' over './modules/*.ko' even when the
archive has no directory member, so a bundle packed from a file-only list passes every host check
and fails on the device with 'tar: ./modules: not found in archive' (2026-11-22, the
v2026.11.22.1-test S0 bundle). tools/check-kernel-bundle.py is the gate, run by the packers and
the release audit.
"""
import importlib.util
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
TOOL = TOP / 'tools/check-kernel-bundle.py'
spec = importlib.util.spec_from_file_location('check_kernel_bundle', TOOL)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class BundleTar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / 'k'
        (self.dir / 'modules').mkdir(parents=True)
        for name, data in {
                'Image': b'kernel',
                'ramdisk-generic.lz4': b'lz4',
                'kernel.release': b'7.2.8\n',
                'devices': b'f50 u30air v50\n',
                'features': b'sdcard\nlinux-slot\ngpt-root\n'}.items():
            (self.dir / name).write_bytes(data)
        (self.dir / 'modules' / 'sipa_eth.ko').write_bytes(b'module')
        (self.dir / 'modules.builtin').write_text('kernel/foo.ko\n')
        self.bundle = Path(self.tmp.name) / 'mu300-kernel-7.2.tar.gz'

    def pack(self):
        subprocess.run(['tar', '-czf', str(self.bundle), '-C', str(self.dir), '.'], check=True)
        return self.bundle

    def test_the_packers_trailing_dot_writes_the_members(self):
        bundle = self.pack()
        self.assertEqual(check.problems(str(bundle)), [])
        with tarfile.open(bundle) as tar:
            dirs = {m.name.rstrip('/') or '.' for m in tar.getmembers() if m.isdir()}
        self.assertIn('.', dirs)
        self.assertIn('./modules', dirs)

    def test_a_file_only_list_is_refused(self):
        with tarfile.open(self.bundle, 'w:gz') as tar:
            for path in sorted(self.dir.rglob('*')):
                if path.is_file():
                    tar.add(path, arcname='./' + str(path.relative_to(self.dir)))
        problems = check.problems(str(self.bundle))
        self.assertTrue(any('no directory member ./modules' in p for p in problems), problems)
        self.assertTrue(any('no directory member ./' in p for p in problems), problems)
        done = subprocess.run([sys.executable, str(TOOL), str(self.bundle)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        self.assertIn('not found in archive', done.stderr)
        self.assertIn('trailing dot', done.stderr)

    def test_a_bundle_without_the_modules_member_is_refused(self):
        with tarfile.open(self.bundle, 'w:gz') as tar:
            tar.add(self.dir, arcname='.', recursive=False)
            for path in sorted(self.dir.rglob('*')):
                if path.is_dir() and path.name == 'modules':
                    continue
                tar.add(path, arcname='./' + str(path.relative_to(self.dir)), recursive=False)
        problems = check.problems(str(self.bundle))
        self.assertTrue(any('no directory member ./modules' in p for p in problems), problems)
        self.assertFalse(any('no directory member ./ (' in p for p in problems), problems)

    def test_a_bundle_without_the_kernel_is_refused(self):
        (self.dir / 'Image').unlink()
        problems = check.problems(str(self.pack()))
        self.assertTrue(any('./Image' in p for p in problems), problems)

    def test_a_bundle_without_modules_is_refused(self):
        (self.dir / 'modules' / 'sipa_eth.ko').unlink()
        problems = check.problems(str(self.pack()))
        self.assertTrue(any('no module under ./modules/' in p for p in problems), problems)

    def test_usage_without_a_bundle(self):
        done = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn('usage:', done.stderr)


if __name__ == '__main__':
    unittest.main()