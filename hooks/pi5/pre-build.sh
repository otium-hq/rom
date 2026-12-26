#!/usr/bin/env bash
# Builder hook: runs after breakfast with the build env set. $1 is the device codename.
# Builds the Pi's partitions and the microSD image (the builder's mka only makes flashable zips).
set -euo pipefail
target=$1
top=$ANDROID_BUILD_TOP
out=$ANDROID_PRODUCT_OUT
kernel="$top/device/brcm/rpi5-kernel"
# Reason: the builder image has no FAT tools
apt-get -qq update && apt-get -qq install -y dosfstools e2fsprogs fdisk mtools

"$top/build/soong/soong_ui.bash" --make-mode -j"$MKA_JOBS" \
  "out/target/product/$target/ramdisk.img" systemimage vendorimage

# The boot partition the Pi's firmware reads
"$top/build/soong/soong_ui.bash" --dumpvar-mode BOARD_KERNEL_CMDLINE > "$out/cmdline.txt"
rm -f "$out/boot.img"
truncate -s 128M "$out/boot.img"
mkfs.fat -F 32 -n boot "$out/boot.img"
mcopy -i "$out/boot.img" "$out/cmdline.txt" "$out/ramdisk.img" "$top"/device/brcm/rpi5/boot/* \
  "$kernel/Image" "$kernel"/bcm2712*.dtb ::
mcopy -s -i "$out/boot.img" "$kernel/overlays" ::

mkdir -p "/srv/zips/$target"
"$top/device/otium/$target/mkimage.sh" "$out" "/srv/zips/$target/$target.img"
chown -R "$HOST_UID" "/srv/zips/$target"
