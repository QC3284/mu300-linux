#!/bin/sh
# Runs inside the pinned base image by tools/make-base-rootfs.sh (an arm64 chroot): install the pinned
# BlueZ and dbus archives. apk-tools 3.0.5 has no way to install without resolving dependencies, so this
# pulls the eight feed kmod-* 6.12.103 packages those declare; the host removes their records and files
# (the Bluetooth stack is built into the 7.2.8 kernel, see PLAN-s1-bt-20261204.txt fact F1), and the
# second script checks that the database is consistent afterwards.
set -e
mkdir -p /var/lock /var/run /tmp/lock /tmp/run
echo "== apk update =="
apk update
echo "== apk add =="
apk add --allow-untrusted /tmp/s1-apks/*.apk
echo "== account =="
grep "^dbus:" /etc/passwd /etc/group || true
ls /etc/rc.d/ | grep -i "dbus\|bluetooth" || true
rm -f /tmp/resolv.conf
echo "== inside done =="