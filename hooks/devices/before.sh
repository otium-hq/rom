#!/usr/bin/env bash
# Builder hook: runs before each breakfast. $1 is the branch.
set -euo pipefail
# Mobile data on; hooks/emulator/before.sh says why it's done here
sed -i 's/ro\.com\.android\.mobiledata=false/ro.com.android.mobiledata=true/' \
    "$ANDROID_BUILD_TOP/vendor/lineage/config/telephony.mk"
# No notice for each installed app; hooks/emulator/before.sh says why
installer=$ANDROID_BUILD_TOP/frameworks/base/services/core/java/com/android/server/pm/PackageInstallerSession.java
sed -i '/ sendOnPackageInstalled(mContext, statusReceiver, sessionId,$/{n;s/isInstallerDeviceOwnerOrAffiliatedProfileOwner()/false/}' "$installer"
grep -q '^ *false, userId,$' "$installer" ||
    { echo "Android moved the line that shows a notice per installed app: $installer" >&2; exit 1; }
# Number links are for our phone app; hooks/emulator/before.sh says why
sed -i '/action\.VIEW" \/>$/{N;/action\.DIAL"/s/.*\n//}' "$ANDROID_BUILD_TOP/packages/apps/Dialer/AndroidManifest.xml"
# Breakfast syncs the Pixels' kernel tree with its whole history, an 8 GB download for
# kernel/common alone. repo remembers the depth it's given here, so that sync turns shallow.
kernel=$ANDROID_BUILD_TOP/out-kernel/google/gs-6.1
if [ ! -d "$kernel/.repo" ]; then
    # Reason: Lineage's build_kernel skips this part once .repo exists. Without its own copy of
    # repo, the init below would find the parent's .repo and turn the Android tree into the kernel's
    mkdir -p "$kernel/.repo"
    cp -R "$ANDROID_BUILD_TOP/.repo/repo" "$kernel/.repo/repo"
    touch "$kernel/.out-dir"
fi
cd "$kernel"
repo init --depth=1 -b "$1" -u https://github.com/LineageOS/android_kernel_google_gs-6.1_manifest.git < /dev/null
# Reason: repo leaves a clone without a shallow file at full history, as if someone had unshallowed
# it. A download that broke off looks the same, so it starts over
gki=.repo/projects/common/gki.git
[ -f "$gki/shallow" ] || rm -rf "$gki" .repo/project-objects/kernel/common.git
# Reason: breakfast also builds this kernel, and would download 500 MB of Google's prebuilt one that
# pre-build.sh then replaces with ours
echo 'build --nouse_prebuilt_kernel' > user.bazelrc
