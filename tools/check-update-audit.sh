#!/bin/sh
# Audit an update image: what makes an update carry the user's files over must be in it, and sound.
#   tools/check-update-audit.sh IMAGE.tar.gz BUSYBOX_PATH UNION[,UNION...] [KERNEL_BUNDLE.tar.gz]
#
# An update to an image without these keeps only the places keep_list names and replaces everything else: the
# config-migration gap of v2026.11.08.1 and every image of this line before it. opt/mu300/bin/mu300-carry is the
# helper the carry block runs, BUSYBOX_PATH the static shell that runs the helper (the updater also unpacks through
# it), the union manifests tell a release file of an older system from the user's, and etc/mu300/image-manifest.gz
# is the image's own list. The manifest is checked against the files of the tarball, two implementations held
# against each other (tools/image-manifest.py), as tools/make-release.sh always did. And the updater must write down
# the files of packages the user changed (the package database's checksum is not the file's), set the user's versions
# aside and have mu300-user-packages put them back after the package is installed again: an image whose updater only
# carries its test files replaces them with packages' versions (the OpenClash rules of the v2026.11.08.2 test).
#
# env:
#   MU300_AUDIT_TOOLS=DIR       where image-manifest.py is (default: this script's directory)
#   MU300_AUDIT_EXACT_UNIONS=1  the image must have no union manifest of a system other than UNIONs (the older
#                               per-system images); a layout release serves every OpenWrt system, so it has more
#
# The kernel bundle beside the image (mu300-kernel-7.2.tar.gz) is checked for the directory members the device's
# busybox tar needs; name another bundle as the 4th argument.
set -eu
IMG=${1:?usage: tools/check-update-audit.sh IMAGE.tar.gz BUSYBOX_PATH UNION[,UNION...]}
BB=${2:?usage: tools/check-update-audit.sh IMAGE.tar.gz BUSYBOX_PATH UNION[,UNION...]}
UNIONS=${3:?usage: tools/check-update-audit.sh IMAGE.tar.gz BUSYBOX_PATH UNION[,UNION...]}
KB=${4:-}
[ -n "$KB" ] || { _sib=$(dirname "$IMG")/mu300-kernel-7.2.tar.gz; [ ! -f "$_sib" ] || KB=$_sib; }
TOOLS=${MU300_AUDIT_TOOLS:-$(cd "$(dirname "$0")" && pwd)}
T=$(mktemp -d) || exit 1
trap 'rm -rf "$T"' EXIT INT TERM
L=$T/members
tar -tzf "$IMG" | sed 's|^\./||' > "$L" || { echo "$IMG: not a readable tarball" >&2; exit 1; }
fail=0
needs() {
    grep -qx -- "$1" "$L" || { echo "$IMG lacks $1: an update to it would not carry everything over" >&2; fail=1; }
}
needs opt/mu300/bin/mu300-carry
needs "$BB"
needs opt/mu300/bin/mu300-update
needs opt/mu300/bin/mu300-user-packages
needs etc/mu300/image-manifest.gz
for u in $(printf '%s\n' "$UNIONS" | tr ',' ' '); do
    needs "opt/mu300/lib/image-manifests/$u.gz"
done
# the regulatory database has to be the signed pair of the release: the package ships only the database, an
# upgrade leaves the signature of the base image behind, and the kernel here is built with
# CONFIG_CFG80211_REQUIRE_SIGNED_REGDB=y - a database whose signature does not verify makes cfg80211 fall back to
# the world regdomain (5 GHz ch36 NO-IR, hostapd AP-DISABLED: the v2026.11.08.5 device test).
sh "$TOOLS/check-regdb.sh" "$IMG" || fail=1

# the helper is a static AArch64 binary: one built by the amd64 kbuild container (or with the host's cc) cannot run
# in the image at all, and the update would fall back to the list of places it was supposed to replace
tar -xzf "$IMG" -C "$T" ./opt/mu300/bin/mu300-carry 2>/dev/null || true
C=$T/opt/mu300/bin/mu300-carry
if [ -e "$C" ]; then
    [ -x "$C" ] || { echo "$IMG: opt/mu300/bin/mu300-carry is not executable" >&2; fail=1; }
    if command -v readelf >/dev/null 2>&1; then
        LC_ALL=C readelf -h "$C" > "$T/elf" 2>/dev/null || : > "$T/elf"
        if ! grep -q 'Machine:.*AArch64' "$T/elf"; then
            echo "$IMG: opt/mu300/bin/mu300-carry is not an AArch64 ELF (built on the amd64 host instead of the target?)" >&2
            fail=1
        fi
        if LC_ALL=C readelf -l "$C" 2>/dev/null | grep -q 'INTERP'; then
            echo "$IMG: opt/mu300/bin/mu300-carry is dynamically linked: the image runs it without a loader" >&2
            fail=1
        fi
    elif command -v file >/dev/null 2>&1; then
        LC_ALL=C file "$C" | grep -q 'ARM aarch64' || { echo "$IMG: opt/mu300/bin/mu300-carry is not an AArch64 binary" >&2; fail=1; }
    fi
fi
# the changed files of packages: the updater keeps them (upk_wanted is the list of packages installed again, the J
# lines the files, nkept the count) and mu300-user-packages puts them back after the install
tar -xzf "$IMG" -C "$T" ./opt/mu300/bin/mu300-update ./opt/mu300/bin/mu300-user-packages 2>/dev/null || true
U=$T/opt/mu300/bin/mu300-update
UP=$T/opt/mu300/bin/mu300-user-packages
if [ -f "$U" ]; then
    for _m in upk_wanted 'kept\[owned\[p\], p\] = 1' nkept package-files; do
        grep -q -- "$_m" "$U" ||
            { echo "$IMG: its updater does not keep the changed files of packages (no $_m)" >&2; fail=1; }
    done
fi
if [ -f "$UP" ]; then
    for _m in kept_pkg_files kept_restore_early package-files; do
        grep -q -- "$_m" "$UP" ||
            { echo "$IMG: mu300-user-packages does not put the changed files of packages back (no $_m)" >&2; fail=1; }
    done
fi
if [ "${MU300_AUDIT_EXACT_UNIONS:-0}" = 1 ]; then
    want=$(printf '%s\n' "$UNIONS" | tr ',' '\n' | grep -c . || true)
    have=$(grep -c '^opt/mu300/lib/image-manifests/.*\.gz$' "$L" || true)
    [ "$have" = "$want" ] || { echo "$IMG has manifests of another system in opt/mu300/lib/image-manifests" >&2; fail=1; }
fi
# S1 Bluetooth: the packages are in the derived base, the device-side glue is this tree's, and an image without it
# boots with dbus and no bridge between the vendor driver and BlueZ. The deep check is tools/check-s1-bt.py; this is
# the cheap one, on member names, so a layout that forgets the '== S1 Bluetooth ==' block fails at the audit too.
for _f in etc/init.d/unisoc-bt opt/mu300/bin/bluetooth-start opt/mu300/bin/extra-modules \
          lib/firmware/bt_configure_pskey.ini lib/firmware/bt_configure_rf.ini \
          lib/upgrade/keep.d/unisoc-bt etc/mu300/bluetooth.conf.example \
          etc/rc.d/S60dbus etc/rc.d/K40dbus etc/rc.d/S61unisoc-bt etc/rc.d/K39unisoc-bt \
          etc/rc.d/S62bluetoothd etc/rc.d/K38bluetoothd; do
    needs "$_f"
done
# the release's kernel bundle: the device unpacks it with busybox tar by exact member name, so ./ and ./modules/
# must be directory members (2026-11-22, the v2026.11.22.1-test S0 bundle: packed from a file-only list, every host
# check passed because GNU tar expands './modules', and the device stopped with './modules: not found in archive')
if [ -n "$KB" ]; then
    if [ -f "$KB" ]; then
        python3 "$TOOLS/check-kernel-bundle.py" "$KB" || fail=1
    else
        echo "$KB: named as the kernel bundle, but is not a file" >&2
        fail=1
    fi
fi
[ "$fail" = 0 ] || exit 1
python3 "$TOOLS/image-manifest.py" check "$IMG" || exit 1
echo "audit: $IMG carries mu300-carry (static AArch64), $BB, its manifest and the unions of $UNIONS"
