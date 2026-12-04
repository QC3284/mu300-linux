#!/bin/sh
# Runs inside the trimmed base image by tools/make-base-rootfs.sh: record the database proof the release
# plan requires and extend the two package lists by the names this base adds.
#
# The pinned base image is internally inconsistent by construction: its packages.txt and image-packages
# were written when the from-scratch build ended, before the release layout ran "apk upgrade" (61 packages
# moved). Both files therefore do not list the eight packages that upgrade brought in and still name the
# mbedtls-era packages the upgrade replaced. Regenerating them from the installed database would import
# that unrelated drift; instead the derived base keeps both files byte for byte and inserts the twelve
# names the S1 build installs in sorted position, so the S1 difference is exactly those twelve names.
set -e
echo "== database proof =="
apk fix --simulate > /report/fix-simulate.txt 2>&1; echo "fix rc=$?"
apk update > /report/update.txt 2>&1
apk upgrade --simulate -U > /report/upgrade-simulate.txt 2>&1; echo "upgrade rc=$?"
echo "== package lists =="
[ -s /tmp/s1-new-names.txt ] || { echo "no new package names were passed in" >&2; exit 1; }
for f in /etc/mu300/packages.txt /etc/mu300/image-packages; do
    { cat "$f"; cat /tmp/s1-new-names.txt; } | sort -u > /tmp/list.new
    mv /tmp/list.new "$f"
done
rm -rf /var/cache/apk /tmp/*
echo "== final checks =="
if grep -q "^P:\(kmod-bluetooth\|kmod-crypto-cmac\|kmod-crypto-kpp\|kmod-crypto-ecdh\|kmod-input-core\|kmod-input-evdev\|kmod-hid\|kmod-regmap-core\)$" /lib/apk/db/installed; then
    echo "a removed kmod record is still installed" >&2
    exit 1
fi
[ -d /lib/modules/7.2.8 ] || { echo "the 7.2.8 module directory is gone" >&2; exit 1; }
[ -e /lib/modules/6.12.103 ] && { echo "6.12.103 modules came back" >&2; exit 1; }
echo "  installed records: $(grep -c "^P:" /lib/apk/db/installed)"
echo "  packages.txt: $(wc -l < /etc/mu300/packages.txt) lines"
echo "  image-packages: $(wc -l < /etc/mu300/image-packages) lines"
echo "== finalize done =="