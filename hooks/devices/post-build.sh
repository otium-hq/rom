#!/usr/bin/env bash
# Builder hook: runs after each device's build ($1 codename, $2 whether it built, $3 branch).
# Undoes pre-build.sh, so the next repo sync finds the kernel exactly as Lineage ships it.
set -euo pipefail
top=$ANDROID_BUILD_TOP
src=$("$top/build/soong/soong_ui.bash" --dumpvar-mode TARGET_KERNEL_SOURCE)
drivers="$top/$src/drivers"
# Reason: GKI source trees keep the kernel under common/
[ -d "$top/$src/common/drivers" ] && drivers="$top/$src/common/drivers"
rm -f "$drivers/kernelsu"
git -C "$drivers" checkout -- Makefile Kconfig
