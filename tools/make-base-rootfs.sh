#!/bin/bash
# Build the S1 Bluetooth base image: the pinned published base with the BlueZ and dbus userspace added,
# and the feed kmod records those packages drag in removed. The kernel needs no module for Bluetooth
# (the stack is built in), so the base carries no files for a kernel it does not run.
#
# Deterministic: the same base and the same pinned archives produce the same bytes (the apk scripts
# database is normalised and the tar is sorted with fixed owner, group and mtime). The output is a build
# product, not a release: it is reproducible from the published base and tools/s1-base-apks.txt, so the
# pinned sha256 is what CI and the release layout consume.
#
# Usage: tools/make-base-rootfs.sh BASE.tar.gz OUT_DIR TREE_DIR
#   MU300_BASE_ROOTFS_SHA256  the only base accepted (default: the .25.4 image)
#   MU300_BT_APK_DIR          use already downloaded archives instead of the mirror
#   MU300_BT_APK_MIRROR       feed root (default: the USTC 25.12.2 aarch64_generic mirror)
#   MU300_DOCKER_IMAGE        chroot host image (default ubuntu:24.04, run as linux/arm64)
#   MU300_SOURCE_DATE_EPOCH   fixed timestamp for the tar (default 1765000000)
set -eu
BASE=${1:?base rootfs tar}
OUT=${2:?out dir}
TREE=${3:?tree dir}
PIN=${MU300_BASE_ROOTFS_SHA256:-6c767152e80afcd5b2aec1b7eaba9dc64e11b52d411a7c20c98c22cbc951db77}
IMAGE=${MU300_DOCKER_IMAGE:-ubuntu:24.04}
MIRROR=${MU300_BT_APK_MIRROR:-https://mirrors.ustc.edu.cn/immortalwrt/releases/25.12.2/packages/aarch64_generic}
EPOCH=${MU300_SOURCE_DATE_EPOCH:-1765000000}
LIST=$TREE/tools/s1-base-apks.txt
[ -f "$BASE" ] || { echo "base rootfs not found: $BASE" >&2; exit 1; }
[ -f "$LIST" ] || { echo "apk pin list not found: $LIST" >&2; exit 1; }
got=$(sha256sum "$BASE" | cut -d" " -f1)
[ "$got" = "$PIN" ] || { echo "base rootfs is $got, pinned $PIN" >&2; exit 1; }
echo "base pinned: $PIN"
rm -rf "$OUT"
mkdir -p "$OUT/r" "$OUT/apks" "$OUT/report"
tar -xzf "$BASE" -C "$OUT/r"
echo "== apks =="
while read -r sha name repo; do
    [ -n "${sha:-}" ] || continue
    case "$sha" in "#"*) continue ;; esac
    if [ -n "${MU300_BT_APK_DIR:-}" ] && [ -f "$MU300_BT_APK_DIR/$name" ]; then
        cp "$MU300_BT_APK_DIR/$name" "$OUT/apks/$name"
    else
        curl -fsSL --retry 3 -o "$OUT/apks/$name" "$MIRROR/$repo/$name" || { echo "cannot download $name from $MIRROR/$repo" >&2; exit 1; }
    fi
    got=$(sha256sum "$OUT/apks/$name" | cut -d" " -f1)
    [ "$got" = "$sha" ] || { echo "$name is $got, pinned $sha" >&2; exit 1; }
    echo "  $name"
done < "$LIST"
mkdir -p "$OUT/r/tmp/s1-apks"
cp "$OUT/apks"/*.apk "$OUT/r/tmp/s1-apks/"
cp "$TREE/tools/s1-base-inside.sh" "$OUT/r/tmp/s1-inside.sh"
cp "$TREE/tools/s1-base-finalize.sh" "$OUT/r/tmp/s1-finalize.sh"
chmod 755 "$OUT/r/tmp/s1-inside.sh" "$OUT/r/tmp/s1-finalize.sh"
# the names the two package lists gain: exactly the archives this build installs
awk "NF && \$1 !~ /^#/ {print \$2}" "$TREE/tools/s1-base-apks.txt" |
    sed -E "s/\.apk$//; s/-[0-9][^-]*-r[0-9]+$//" | sort -u > "$OUT/r/tmp/s1-new-names.txt"
[ "$(wc -l < "$OUT/r/tmp/s1-new-names.txt")" = 12 ] || { echo "the apk list does not name twelve packages" >&2; exit 1; }
echo "== chroot =="
command -v docker >/dev/null 2>&1 || { echo "the base build needs docker" >&2; exit 1; }
echo "== chroot: install =="
docker run --rm --platform linux/arm64 --privileged -v "$OUT/r:/rfs" "$IMAGE" /bin/sh -c "cp /etc/resolv.conf /rfs/tmp/resolv.conf && chroot /rfs /bin/sh /tmp/s1-inside.sh && chown -R $(id -u):$(id -g) /rfs"
echo "== trim the kmod dependency metadata =="
python3 "$TREE/tools/trim-apk-kmod-deps.py" "$OUT/r"
rm -rf "$OUT/r/lib/modules/6.12.103" "$OUT/r/var/cache/apk"
echo "== chroot: finalize =="
docker run --rm --platform linux/arm64 --privileged -v "$OUT/r:/rfs" -v "$OUT/report:/rfs/report" "$IMAGE" /bin/sh -c "cp /etc/resolv.conf /rfs/tmp/resolv.conf && chroot /rfs /bin/sh /tmp/s1-finalize.sh && chown -R $(id -u):$(id -g) /rfs /rfs/report"
rm -rf "$OUT/r/tmp" "$OUT/r/report"
# the base image carries a /tmp tree of its build; keep it byte for byte (it is a tmpfs at runtime, but the
# derived base claims to be the pinned base plus declared changes, and /tmp is not one of the changes)
tar -xzf "$BASE" -C "$OUT/r" ./tmp
# apk leaves an empty execution directory and a /dev/null it wrote a message into; neither belongs in an image
rm -f "$OUT/r/dev/null"
rmdir "$OUT/r/lib/apk/exec" 2>/dev/null || true
echo "== normalise the scripts database =="
python3 "$TREE/tools/normalize-scripts-tar.py" "$OUT/r/lib/apk/db/scripts.tar.gz" "$EPOCH"
echo "== pack =="
tar --sort=name --mtime="@$EPOCH" --owner=0 --group=0 --numeric-owner --format=gnu -czf "$OUT/mu300-base-rootfs-s1.tar.gz" -C "$OUT/r" .
sha256sum "$OUT/mu300-base-rootfs-s1.tar.gz" | tee "$OUT/base-sha256.txt"
stat -c "  %s bytes" "$OUT/mu300-base-rootfs-s1.tar.gz"
echo "  packages: $(grep -c "^P:" "$OUT/r/lib/apk/db/installed")"
echo "== package diff vs the pinned base =="
base_names=$(tar -xOzf "$BASE" ./etc/mu300/packages.txt | sed -E "s/-r[0-9]+$//" | sort -u)
new_names=$(sed -E "s/-r[0-9]+$//" "$OUT/r/etc/mu300/packages.txt" | sort -u)
diff <(printf "%s\n" "$base_names") <(printf "%s\n" "$new_names") | sed "s/^/  /" || true
if [ -f "$TREE/tools/check-base-equivalence.py" ]; then
    echo "== equivalence gate =="
    python3 "$TREE/tools/check-base-equivalence.py" "$BASE" "$OUT/mu300-base-rootfs-s1.tar.gz"
fi
echo "== done: $OUT/mu300-base-rootfs-s1.tar.gz =="