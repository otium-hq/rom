#!/usr/bin/env bash
# Builder hook: runs after each device's build ($1 codename, $2 whether it built, $3 branch).
# Undoes pre-build.sh, so the next repo sync finds the kernel exactly as Lineage ships it.
set -euo pipefail
top=$ANDROID_BUILD_TOP
dumpvar() { "$top/build/soong/soong_ui.bash" --dumpvar-mode "$1"; }
platform=$(dumpvar TARGET_KERNEL_PLATFORM_SOURCE)
if [ -n "$platform" ]; then
    rm -f "$top/out-kernel/$platform/user.bazelrc"
    # Reason: a GKI from source leaves files there that Lineage doesn't ignore, and repo won't drop a
    # project with those in it: every later build without this Pixel stops at the sync
    git -C "$top/$(dumpvar TARGET_KERNEL_DIR)" clean -fdq
    drivers="$top/out-kernel/$platform/common/gki/drivers"
else
    src=$(dumpvar TARGET_KERNEL_SOURCE)
    drivers="$top/$src/drivers"
    # Reason: GKI source trees keep the kernel under common/
    [ -d "$top/$src/common/drivers" ] && drivers="$top/$src/common/drivers"
fi
rm -rf "$drivers/kernelsu"
git -C "$drivers" checkout -- Makefile Kconfig
