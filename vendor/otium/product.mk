# The product layer. Lineage's vendor/lineage/config/common.mk inherits vendor/extra/product.mk,
# and the build mounts this dir there. Add PRODUCT_PACKAGES, overlays and properties here.

# The boot test reads this to prove the layer made it into the image
# Reason: generic_system forbids system-partition properties; the product partition is ours
PRODUCT_PRODUCT_PROPERTIES += ro.rom.product=otium

# Push apps from F-Droid go on Doze's allowlist as they're installed (root loop, see its header)
PRODUCT_COPY_FILES += \
    vendor/extra/bin/otium-power-allowlist:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/otium-power-allowlist \
    vendor/extra/etc/power-save-packages:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/otium/power-save-packages \
    vendor/extra/init/otium-power-allowlist.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/otium-power-allowlist.rc

# The browser gets everyday settings as it's installed (root loop, see its header)
PRODUCT_COPY_FILES += \
    vendor/extra/bin/otium-kromite:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/otium-kromite \
    vendor/extra/etc/kromite/first-run.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/otium/kromite/first-run.xml \
    vendor/extra/etc/kromite/local-state.json:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/otium/kromite/local-state.json \
    vendor/extra/etc/kromite/preferences.json:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/otium/kromite/preferences.json \
    vendor/extra/init/otium-kromite.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/otium-kromite.rc

# Lineage's apps we leave out; Android.bp says which, and why this is an override
PRODUCT_PACKAGES += otium-left-out-apps

# setup from our store, privileged so it installs apps in F-Droid's name (setup stage, mounted at
# vendor/otium-setup). F-Droid 2 itself comes from vendor/partner_gms; it gets our repo and may install apps.
# Reason: partner_gms has microG's additional_repos.json in product; F-Droid reads every partition's
PRODUCT_PACKAGES += OtiumSetup
PRODUCT_COPY_FILES += \
    vendor/extra/etc/privapp-permissions-run.otium.setup.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/permissions/privapp-permissions-run.otium.setup.xml \
    vendor/extra/etc/additional_repos.json:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/org.fdroid.fdroid/additional_repos.json \
    vendor/extra/etc/sysconfig-run.otium.setup.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/sysconfig/run.otium.setup.xml \
    vendor/extra/bin/otium-fdroid:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/otium-fdroid \
    vendor/extra/init/otium-fdroid.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/otium-fdroid.rc \
    vendor/extra/bin/otium-setup-owner:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/otium-setup-owner \
    vendor/extra/init/otium-setup-owner.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/otium-setup-owner.rc

# Reason: in product, where GmsCore is; microG reads only its own partition's defaults
PRODUCT_COPY_FILES += \
    vendor/extra/etc/microg-settings.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/com.google.android.gms/settings.xml

# Gestures instead of three buttons. Android only applies this while the owner hasn't picked one
PRODUCT_PRODUCT_PROPERTIES += ro.boot.vendor.overlay.theme=com.android.internal.systemui.navbar.gestural
PRODUCT_PACKAGES += OtiumButtonsOverlay

# Mercury, staged beside setup, and the overlay that puts it behind the power button
PRODUCT_PACKAGES += OtiumMercury OtiumAssistantOverlay

# Phone sudo's zero-tap safe settings, built from manifests/otium.xml's pinned source
PRODUCT_PACKAGES += otium-settings

# Phone sudo: the ROM's Node (node stage, mounted at vendor/otium-node), the bundle installer and
# openclaw launcher, init wiring, and android-engineer's wrapper at the same tag
PRODUCT_PACKAGES += otium-node
PRODUCT_COPY_FILES += \
    vendor/extra/bin/otium-openclaw-install:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/otium-openclaw-install \
    vendor/extra/bin/openclaw:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/openclaw \
    vendor/extra/etc/openclaw-bundle.pub:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/otium/openclaw-bundle.pub \
    vendor/extra/init/otium-node-sudo.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/otium-node-sudo.rc \
    vendor/otium-src/openclaw-android/node-sudo/otium-node-sudo:$(TARGET_COPY_OUT_SYSTEM_EXT)/bin/otium-node-sudo

# OTIUM theme fonts: Exo 2 (UI/body), Fraunces (headlines/clock), Fira Code (monospace),
# Twemoji Mozilla (emoji), plus the customization XML and static overlay that wire them in
#
# Reason: packages/overlays/Lineage/fonts/etc also defines a fonts_customization.xml module;
# two modules installing /product/etc/fonts_customization.xml is a Kati duplicate recipe.
# PRODUCT_SOURCE_ROOT_DIRS omits that one dir from Soong's scan, so only ours exists.
PRODUCT_SOURCE_ROOT_DIRS += -packages/overlays/Lineage/fonts/etc
PRODUCT_PACKAGES += \
    otium_Exo2_Regular \
    otium_Exo2_Italic \
    otium_Fraunces_Regular \
    otium_Fraunces_Italic \
    otium_FiraCode_Regular \
    otium_TwemojiMozilla \
    OtiumFontOverlay
