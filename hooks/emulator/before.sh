#!/usr/bin/env bash
# Builder hook: runs after the sync, before breakfast.
set -euo pipefail
# Mobile data is on from the first boot, or an owner who leaves the house gets no messages.
# Reason: Lineage turns it off in this line, and the build refuses the same property twice. The
# builder resets vendor/lineage on every run. hooks/devices/before.sh does the same
sed -i 's/ro\.com\.android\.mobiledata=false/ro.com.android.mobiledata=true/' \
    "$ANDROID_BUILD_TOP/vendor/lineage/config/telephony.mk"
# No "Installed by your admin" for each app setup brings: they'd be the first thing a new owner sees.
# Reason: Android has no switch for it. Who may install without asking is decided elsewhere and stays
installer=$ANDROID_BUILD_TOP/frameworks/base/services/core/java/com/android/server/pm/PackageInstallerSession.java
sed -i '/ sendOnPackageInstalled(mContext, statusReceiver, sessionId,$/{n;s/isInstallerDeviceOwnerOrAffiliatedProfileOwner()/false/}' "$installer"
grep -q '^ *false, userId,$' "$installer" ||
    { echo "Android moved the line that shows a notice per installed app: $installer" >&2; exit 1; }
# A tapped phone number opens our phone app without asking which one.
# Reason: Lineage's stays for emergency calls until setup has ours, so it only stops offering itself for links. A boot test
# notices when this line no longer finds them
sed -i '/action\.VIEW" \/>$/{N;/action\.DIAL"/s/.*\n//}' "$ANDROID_BUILD_TOP/packages/apps/Dialer/AndroidManifest.xml"
