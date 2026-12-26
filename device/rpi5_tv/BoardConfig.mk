# The Pi 5 as Raspberry Vanilla sets it up, plus what Lineage's build wants to know
include device/brcm/rpi5/BoardConfig.mk

# Reason: the kernel comes prebuilt from device/brcm/rpi5-kernel; Lineage would look for its source and stop
TARGET_NO_KERNEL_OVERRIDE := true
