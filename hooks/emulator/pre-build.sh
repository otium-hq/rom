#!/usr/bin/env bash
# Builder hook: runs after breakfast with the build env set. $1 is the device codename.
# Builds the emulator image (the builder's mka only makes flashable zips).
set -euo pipefail
target=$1
# Reason: mka is a shell function the builder doesn't export, so call soong with breakfast's env
"$ANDROID_BUILD_TOP/build/soong/soong_ui.bash" --make-mode -j"$MKA_JOBS" emu_img_zip
mkdir -p "/srv/zips/$target"
cp "$ANDROID_PRODUCT_OUT/sdk-repo-linux-system-images.zip" "/srv/zips/$target/$target.zip"
chown -R "$HOST_UID" "/srv/zips/$target"
