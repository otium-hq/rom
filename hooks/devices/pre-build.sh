#!/usr/bin/env bash
# Builder hook: runs after breakfast with the build env set. $1 is the device codename.
# Puts KernelSU-Next (pinned in manifests/otium.xml) into the device's kernel source, the way its
# own setup.sh does, so the kernel Lineage builds has root built in. post-build.sh takes it out.
set -euo pipefail
top=$ANDROID_BUILD_TOP
dumpvar() { "$top/build/soong/soong_ui.bash" --dumpvar-mode "$1"; }
ksu=$top/vendor/otium-src/KernelSU-Next
# Pixels: breakfast has synced this tree and built it around Google's prebuilt GKI
platform=$(dumpvar TARGET_KERNEL_PLATFORM_SOURCE)
if [ -n "$platform" ]; then
    # Reason: a failed build here skips post-build.sh, and the next repo sync trips over our edits
    trap '"$(dirname "$0")/post-build.sh" "$1"' ERR
    drivers="$top/out-kernel/$platform/common/gki/drivers"
    version=$((30000 + $(git -C "$ksu" rev-list --count HEAD)))
    tag=$(git -C "$ksu" describe --tags --abbrev=0)
    rm -rf "$drivers/kernelsu"
    # Reason: a copy, since Bazel's sandbox has no .git for Kbuild to count commits in; it would
    # say version 1, which the manager refuses
    cp -RL "$ksu/kernel" "$drivers/kernelsu"
    sed -i -e "s/^\(KSU_VERSION_FALLBACK := \).*/\1$version/" \
        -e "s/^\(KSU_VERSION_TAG_FALLBACK := \).*/\1$tag/" "$drivers/kernelsu/Kbuild"
else
    src=$(dumpvar TARGET_KERNEL_SOURCE)
    [ -n "$src" ] || { echo "$1 builds no kernel from source, so nothing to put KernelSU-Next in" >&2; exit 1; }
    drivers="$top/$src/drivers"
    # Reason: GKI source trees keep the kernel under common/
    [ -d "$top/$src/common/drivers" ] && drivers="$top/$src/common/drivers"
    ln -sfn "$(realpath --relative-to="$drivers" "$ksu/kernel")" "$drivers/kernelsu"
fi
# shellcheck disable=SC2016  # Reason: $(CONFIG_KSU) is make syntax, written as-is
line='obj-$(CONFIG_KSU) += kernelsu/'
grep -qxF "$line" "$drivers/Makefile" || printf '\n%s\n' "$line" >> "$drivers/Makefile"
source_line='source "drivers/kernelsu/Kconfig"'
grep -qxF "$source_line" "$drivers/Kconfig" || sed -i "/^endmenu/i $source_line" "$drivers/Kconfig"
if [ -n "$platform" ]; then
    echo 'build --nouse_prebuilt_kernel' > "$top/out-kernel/$platform/user.bazelrc"
    cd "$top"
    # Lineage's own build_kernel, which also copies the result to where the image build reads it
    # Reason: its own shell, since envsetup.sh doesn't survive set -eu
    SKIP_KERNEL_SYNC=true bash -c 'source build/envsetup.sh > /dev/null; build_kernel'
    # Reason: if Kleaf ever ignores user.bazelrc, we'd ship Google's kernel, without root
    grep -q ' kernelsu_init$' "$top/$(dumpvar TARGET_KERNEL_DIR)/System.map"
fi
