#!/usr/bin/env bash
# Builder hook: runs after breakfast with the build env set. $1 is the device codename.
# Builds the emulator image (the builder's mka only makes flashable zips).
set -euo pipefail
target=$1
# Our kernel in place of goldfish's prebuilt one, whose path its KERNEL_ARTIFACTS_PATH fixes (:=).
# Reason: copied after the sync, since repo can't check out over a mount; post-build.sh takes it out
if [ -d "$ANDROID_BUILD_TOP/vendor/otium-kernel" ]; then
  prebuilt="$ANDROID_BUILD_TOP/prebuilts/qemu-kernel/x86_64/$KERNEL_USE"
  rm -rf "$prebuilt"
  cp -R "$ANDROID_BUILD_TOP/vendor/otium-kernel" "$prebuilt"
fi
# Reason: mka is a shell function the builder doesn't export, so call soong with breakfast's env
"$ANDROID_BUILD_TOP/build/soong/soong_ui.bash" --make-mode -j"$MKA_JOBS" emu_img_zip
mkdir -p "/srv/zips/$target"
cp "$ANDROID_PRODUCT_OUT/sdk-repo-linux-system-images.zip" "/srv/zips/$target/$target.zip"
chown -R "$HOST_UID" "/srv/zips/$target"
