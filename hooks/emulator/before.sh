#!/usr/bin/env bash
# Builder hook: runs after the sync, before breakfast.
set -euo pipefail
# Mobile data is on from the first boot, or an owner who leaves the house gets no messages.
# Reason: Lineage turns it off in this line, and the build refuses the same property twice. The
# builder resets vendor/lineage on every run. hooks/devices/before.sh does the same
sed -i 's/ro\.com\.android\.mobiledata=false/ro.com.android.mobiledata=true/' \
    "$ANDROID_BUILD_TOP/vendor/lineage/config/telephony.mk"
