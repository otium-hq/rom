#!/usr/bin/env bash
# Builder hook: runs after breakfast with the build env set. $1 is the device codename.
# Puts KernelSU-Next (pinned in manifests/otium.xml) into the device's kernel source, the way its
# own setup.sh does, so the kernel Lineage builds has root built in. post-build.sh takes it out.
set -euo pipefail
top=$ANDROID_BUILD_TOP
src=$("$top/build/soong/soong_ui.bash" --dumpvar-mode TARGET_KERNEL_SOURCE)
[ -n "$src" ] || { echo "$1 builds no kernel from source, so nothing to put KernelSU-Next in" >&2; exit 1; }
drivers="$top/$src/drivers"
# Reason: GKI source trees keep the kernel under common/
[ -d "$top/$src/common/drivers" ] && drivers="$top/$src/common/drivers"
ln -sfn "$(realpath --relative-to="$drivers" "$top/vendor/otium-src/KernelSU-Next/kernel")" "$drivers/kernelsu"
# shellcheck disable=SC2016  # Reason: $(CONFIG_KSU) is make syntax, written as-is
line='obj-$(CONFIG_KSU) += kernelsu/'
grep -qxF "$line" "$drivers/Makefile" || printf '\n%s\n' "$line" >> "$drivers/Makefile"
source_line='source "drivers/kernelsu/Kconfig"'
grep -qxF "$source_line" "$drivers/Kconfig" || sed -i "/^endmenu/i $source_line" "$drivers/Kconfig"
