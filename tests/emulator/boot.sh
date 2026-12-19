#!/bin/bash
# Installs /image.zip as an SDK system image, makes an AVD for it and boots it headless.
set -euo pipefail
unzip -q /image.zip -d /tmp/img
abi=$(ls /tmp/img)
# Reason: the SDK's package path naming varies by API level (android-36 but android-37.0), so
# stage the image, let the SDK name it, then move it where that name says
staging=/sdk/system-images/staging
mkdir -p "$staging" && mv "/tmp/img/$abi" "$staging/"
package=$(avdmanager list target 2>&1 | grep -o "Observed package id 'system-images;[^']*'" | head -1 | cut -d"'" -f2)
[ -n "$package" ] || { echo "the SDK did not recognize /image.zip as a system image" >&2; exit 1; }
dir="/sdk/${package//;//}"
mkdir -p "$(dirname "$dir")" && mv "$staging/$abi" "$dir" && rmdir "$staging"
echo no | avdmanager create avd -n boot -k "$package" --force
# Reason: -feature -ModemSimulator makes vendor.radio-ranchu exit 1 in a loop; init's crash health
# check then kills com.android.phone and the system ANRs the apps under test
exec emulator -avd boot -no-window -no-audio -no-snapshot -no-boot-anim -gpu swiftshader_indirect "$@"
