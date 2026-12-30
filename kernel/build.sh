#!/bin/bash
# Kernel recipe, run as root in a plain Ubuntu container with /src (kernel source),
# /out (result) and /recipe (this dir). Builds the emulator kernel from source with KernelSU-Next
# compiled in, and lays out /out like prebuilts/qemu-kernel/x86_64/$KERNEL_USE, which hooks/emulator
# copies into the ROM tree.
set -euxo pipefail
# Reason: the same tag manifests/otium.xml pins for the device kernels
KSU_REF=v3.4.2
apt-get update -qq && apt-get install -y -qq git curl python3 repo rsync cpio >/dev/null
git config --global user.email build@localhost && git config --global user.name build
cd /src
[ -d .repo ] || repo init -q -u https://android.googlesource.com/kernel/manifest -b "$MANIFEST_BRANCH" --depth=1
# Reason: upstream stays read-only; last run's KernelSU patch is dropped before syncing
[ -d common ] && git -C common reset -q --hard && git -C common clean -qfd
# Reason: googlesource throttles (429) bigger syncs
# manifest.xml pins every project's commit
repo sync -q -c -j2 --no-tags --force-sync --retry-fetches=10 -m /recipe/manifest.xml

# KernelSU-Next, built in: its Kconfig defaults KSU to y once the driver is in the tree (GKI has kprobes)
# Reason: full history, since its Kbuild stamps the version the manager checks from rev-list --count
# A clone without this tag is from an older pin, or broke off halfway
git -C KernelSU-Next checkout -q "$KSU_REF" || {
  rm -rf KernelSU-Next
  git clone -q -b "$KSU_REF" https://github.com/KernelSU-Next/KernelSU-Next KernelSU-Next
}
cd common
ln -sfn ../../KernelSU-Next/kernel drivers/kernelsu
# shellcheck disable=SC2016  # make's $(...), not the shell's
echo 'obj-$(CONFIG_KSU) += kernelsu/' >> drivers/Makefile
sed -i '/endmenu/i source "drivers/kernelsu/Kconfig"' drivers/Kconfig
# Reason: kleaf demands savedefconfig order, so the x86 flag goes right after CONFIG_INTERCONNECT;
# it hooks the syscall dispatcher (x86 only), which weakens a Spectre-class syscall mitigation
sed -i '/^CONFIG_INTERCONNECT=y/a CONFIG_KSU_X86_PATCH_SYSCALL_DISPATCHER=y' arch/x86/configs/gki_defconfig
# Reason: openclaw's node host identifies lock holders by /proc/self/ns/pid, which GKI leaves out;
# PID_NS defaults to y, so savedefconfig turns it on by dropping the "not set" line (grep fails the build if it moves)
grep -qx '# CONFIG_PID_NS is not set' arch/x86/configs/gki_defconfig
sed -i '/^# CONFIG_PID_NS is not set$/d' arch/x86/configs/gki_defconfig
# Reason: 6.12.122 takes only TX_INFO of exactly 8 bytes, and the emulator's Wi-Fi (37.3.10) sends less, so
# every beacon is refused (genlmsg_parse -34) and the phone has no network. Back to "at most 8 bytes";
# the emulator alone uses this driver (grep fails the build if the line moves)
hwsim=drivers/net/wireless/virtual/mac80211_hwsim.c
sed -i '/\[HWSIM_ATTR_TX_INFO\] =$/{n;s/NLA_POLICY_EXACT_LEN(/NLA_POLICY_MAX(NLA_BINARY, /}' "$hwsim"
grep -qF 'NLA_POLICY_MAX(NLA_BINARY, IEEE80211_TX_MAX_RATES' "$hwsim"
cd /src

tools/bazel run --config=fast //common:kernel_x86_64_dist -- --destdir=/tmp/gki
tools/bazel run --config=fast //common-modules/virtual-device:virtual_device_x86_64_dist -- --destdir=/tmp/virt
# Reason: same split as prebuilts/qemu-kernel/update_emu_kernels.sh: the GKI build's modules,
# then the virtual device's own
mkdir -p /out/gki_modules /out/goldfish_modules
cp /tmp/gki/*.ko /out/gki_modules/
for ko in /tmp/virt/*.ko; do
  [ -e "/out/gki_modules/$(basename "$ko")" ] || cp "$ko" /out/goldfish_modules/
done
cp /tmp/gki/bzImage "/out/kernel-$KERNEL_USE"
chown -R "$HOST_UID" /out
