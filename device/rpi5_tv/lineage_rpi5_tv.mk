# Raspberry Vanilla's Pi 5 TV with Lineage's TV layer on top. No microG and no root: nothing on the TV needs them.
# Home is Lineage's launcher (Catapult) until tv-launcher is one: it has no HOME intent and no release yet.

# Reason: as Lineage's own prebuilt-kernel TV target does; its package check doesn't know the Pi's packages
TARGET_DISABLE_EPPE := true

$(call inherit-product, device/brcm/rpi5/aosp_rpi5_tv.mk)
$(call inherit-product, vendor/lineage/config/common_full_tv.mk)

# Wi-Fi and Bluetooth firmware; the device's own makefiles don't install it
FIRMWARE := vendor/brcm/rpi5/proprietary/vendor/firmware
PRODUCT_COPY_FILES += \
    $(FIRMWARE)/brcm/BCM4345C0.hcd:$(TARGET_COPY_OUT_VENDOR)/firmware/brcm/BCM4345C0.hcd \
    $(FIRMWARE)/brcm/brcmfmac43455-sdio.bin:$(TARGET_COPY_OUT_VENDOR)/firmware/brcm/brcmfmac43455-sdio.bin \
    $(FIRMWARE)/brcm/brcmfmac43455-sdio.clm_blob:$(TARGET_COPY_OUT_VENDOR)/firmware/brcm/brcmfmac43455-sdio.clm_blob \
    $(FIRMWARE)/brcm/brcmfmac43455-sdio.txt:$(TARGET_COPY_OUT_VENDOR)/firmware/brcm/brcmfmac43455-sdio.txt \
    $(FIRMWARE)/regulatory.db:$(TARGET_COPY_OUT_VENDOR)/firmware/regulatory.db \
    $(FIRMWARE)/regulatory.db.p7s:$(TARGET_COPY_OUT_VENDOR)/firmware/regulatory.db.p7s

# After the includes, which set these too
PRODUCT_NAME := lineage_rpi5_tv
PRODUCT_DEVICE := rpi5_tv
PRODUCT_BRAND := OTIUM
PRODUCT_MODEL := OTIUM TV
PRODUCT_MANUFACTURER := Raspberry
