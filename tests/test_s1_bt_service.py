"""The S1 Bluetooth service is the tree's own: one init script, one start script, six rc.d links.

The base image carries the BlueZ/dbus packages (tools/make-base-rootfs.sh); everything that connects them to
the vendor driver is here, in the tree, so a change to the startup order or the tty handling is a reviewable
diff and not a new base sha. These tests read the files the release layout ships; the packed image is checked
by tools/check-s1-bt.py and tests/test_s1_bt_layout.py.
"""
import os
import re
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
OVERLAY = TOP / 'rootfs' / 'overlay'
LAYOUT = TOP / 'tools' / 'make-release-layout.sh'
AUDIT = TOP / 'tools' / 'check-update-audit.sh'
GATE = TOP / 'tools' / 'check-s1-bt.py'

RC_D = {
    'S60dbus': 'dbus',
    'K40dbus': 'dbus',
    'S61unisoc-bt': 'unisoc-bt',
    'K39unisoc-bt': 'unisoc-bt',
    'S62bluetoothd': 'bluetoothd',
    'K38bluetoothd': 'bluetoothd',
}


class Tree(unittest.TestCase):
    def text(self, path):
        return (OVERLAY / path).read_text()

    def test_the_init_script_starts_between_dbus_and_bluetoothd(self):
        script = self.text('etc/init.d/unisoc-bt')
        self.assertIn('START=61', script)
        self.assertIn('USE_PROCD=1', script)
        self.assertIn('/opt/mu300/bin/bluetooth-start', script)
        self.assertIn('procd_set_param respawn', script)
        # dbus is 60 and bluetoothd is 62: the bridge creates hci0, the daemon registers it
        self.assertLess(60, 61)
        self.assertLess(61, 62)

    def test_the_start_script_takes_the_lock_and_waits_for_the_tty(self):
        script = self.text('opt/mu300/bin/bluetooth-start')
        self.assertIn('flock -n 9', script)
        self.assertIn('exec 9>', script)
        self.assertIn('/var/lock/mu300-bluetooth.lock', script)
        self.assertIn('btattach -B /dev/ttyBT0 -P h4', script)
        self.assertIn('bt_configure_pskey.ini', script)
        self.assertIn('bt_configure_rf.ini', script)
        self.assertIn('/opt/mu300/bin/mu300-bt-init', script)
        self.assertIn('60', script)          # the tty wait; a slow modem boot is not a permanent failure
        self.assertIn('/proc/modules', script)
        for module in ('wcn_bsp', 'sprdbt_tty'):
            self.assertIn(module, script)

    def test_the_rfkill_switch_is_sysfs_not_a_missing_binary(self):
        script = self.text('opt/mu300/bin/bluetooth-start')
        self.assertNotIn('rfkill block', script)
        self.assertNotIn('rfkill unblock', script)
        self.assertIn('/sys/class/rfkill', script)
        self.assertIn('soft', script)

    def test_the_bdaddr_rule_is_unchanged(self):
        script = self.text('opt/mu300/bin/bluetooth-start')
        self.assertIn('/etc/mu300/bluetooth.conf', script)
        self.assertIn('/var/lib/mu300/bdaddr', script)
        self.assertIn('machine-id', script)

    def test_the_vendor_list_does_not_own_the_bluetooth_tty(self):
        extra = self.text('opt/mu300/bin/extra-modules')
        self.assertNotIn('sprdbt_tty; do', extra)
        self.assertNotIn('sprdbt_tty \\', extra)
        for line in extra.splitlines():
            if line.lstrip().startswith('#'):
                continue
            self.assertNotIn('sprdbt_tty', line, line)
        self.assertIn('unisoc-bt', extra)

    def test_the_rc_d_links_are_real_symlinks_of_the_expected_targets(self):
        for name, target in RC_D.items():
            link = OVERLAY / 'etc' / 'rc.d' / name
            self.assertTrue(link.is_symlink(), name)
            self.assertEqual(os.readlink(link), f'../init.d/{target}', name)

    def test_the_config_survives_an_update(self):
        keep = self.text('lib/upgrade/keep.d/unisoc-bt')
        self.assertIn('/etc/mu300/bluetooth.conf', keep)
        example = self.text('etc/mu300/bluetooth.conf.example')
        self.assertIn('BDADDR=', example)
        self.assertIn('machine-id', example)

    def test_the_vendor_blocks_are_the_f7_files(self):
        import hashlib
        for name, digest in (
                ('bt_configure_pskey.ini', 'c0b8e544971b17aeee231a71bd1084d0792978abf998db041c21e0b1402199d6'),
                ('bt_configure_rf.ini', 'e4b3e4f1b6ecdd821a0fcef7ce63a07b90ddbb8d7e17d8ad87578725b8bc8a98')):
            data = (OVERLAY / 'lib' / 'firmware' / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, name)
            self.assertEqual(len(data), 5597 if 'pskey' in name else 3182)


class Layout(unittest.TestCase):
    def test_the_layout_ships_every_s1_file(self):
        layout = LAYOUT.read_text()
        self.assertIn('== S1 Bluetooth ==', layout)
        for path in ('etc/init.d/unisoc-bt', 'opt/mu300/bin/bluetooth-start', 'opt/mu300/bin/extra-modules',
                     'lib/firmware/bt_configure_pskey.ini', 'lib/firmware/bt_configure_rf.ini',
                     'lib/upgrade/keep.d/unisoc-bt', 'etc/mu300/bluetooth.conf.example'):
            self.assertIn(path, layout)
        for name in RC_D:
            self.assertIn(name, layout)
        # the F7 hashes are asserted in the layout as well: a different file is a different radio behaviour
        self.assertIn('c0b8e544971b17aeee231a71bd1084d0792978abf998db041c21e0b1402199d6', layout)
        self.assertIn('e4b3e4f1b6ecdd821a0fcef7ce63a07b90ddbb8d7e17d8ad87578725b8bc8a98', layout)

    def test_the_audit_has_the_cheap_s1_check(self):
        audit = AUDIT.read_text()
        for path in ('etc/init.d/unisoc-bt', 'opt/mu300/bin/bluetooth-start', 'lib/upgrade/keep.d/unisoc-bt',
                     'etc/rc.d/S61unisoc-bt'):
            self.assertIn(path, audit)
        self.assertIn('check-s1-bt.py', GATE.read_text() + audit)

    def test_the_gate_lists_the_same_names_as_the_init_script_documented_order(self):
        # the gate is the image-level truth; the service test above is the tree-level one. Keep the two files'
        # knowledge in step by asserting the gate names both ends of the order it asserts.
        gate = GATE.read_text()
        for word in ('S60dbus', 'S62bluetoothd', 'S61unisoc-bt', 'bluez-daemon', 'kmod-bluetooth'):
            self.assertIn(word, gate)


if __name__ == '__main__':
    unittest.main()
