#!/usr/bin/env bash
# Builder hook: runs after the emulator build. Undoes pre-build.sh, so the next repo sync finds the
# prebuilt kernels exactly as upstream ships them.
set -euo pipefail
kernels="$ANDROID_BUILD_TOP/prebuilts/qemu-kernel"
git -C "$kernels" reset -q --hard
git -C "$kernels" clean -qfdx
