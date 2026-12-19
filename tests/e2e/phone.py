"""Phone-side helpers: the device helper's steps, Doze and the notification check."""

import io
import tarfile
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from testcontainers.core.container import DockerContainer

from tests.conftest import adb_shell

DEVICE: Final = "run.otium.e2e"
RUNNER: Final = f"{DEVICE}.test/androidx.test.runner.AndroidJUnitRunner"
POLL_S: Final = 0.5


def install_apk(emulator: DockerContainer, apk: Path) -> None:
    """Copy an APK from the host into the emulator container and install it."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        tar.add(apk, arcname=f"apks/{apk.name}")
    emulator.get_wrapped_container().put_archive("/", archive.getvalue())
    result = emulator.exec(["adb", "install", "-r", f"/apks/{apk.name}"])
    assert "Success" in result.output.decode(), result.output.decode()


def install_device_apks(emulator: DockerContainer, device_apks: bytes) -> None:
    """Install the device helper (a tar of /out) into the emulator."""
    emulator.get_wrapped_container().put_archive("/", device_apks)
    for apk in ("e2e.apk", "e2e-test.apk"):
        result = emulator.exec(["adb", "install", "-r", f"/out/{apk}"])
        assert "Success" in result.output.decode(), result.output.decode()


def instrument(emulator: DockerContainer, step: str, **args: str) -> None:
    """Run one PushSetup step on the device and fail with its output unless it passes."""
    extras = [part for key, value in args.items() for part in ("-e", key, value)]
    output = adb_shell(
        emulator,
        "am",
        "instrument",
        "-w",
        "-e",
        "class",
        f"{DEVICE}.PushSetup#{step}",
        *extras,
        RUNNER,
    )
    assert "OK (1 test)" in output, output


@contextmanager
def doze(emulator: DockerContainer, on: bool) -> Generator[None]:
    """Hold the phone in deep Doze for the block when `on`."""
    if not on:
        yield
        return
    adb_shell(emulator, "dumpsys", "battery", "unplug")
    # Reason: deep Doze ships disabled on the emulator (config_enableAutoPowerModes); phones have it on
    adb_shell(emulator, "dumpsys", "deviceidle", "enable", "deep")
    adb_shell(emulator, "dumpsys", "deviceidle", "force-idle")
    assert adb_shell(emulator, "dumpsys", "deviceidle", "get", "deep") == "IDLE"
    try:
        yield
    finally:
        adb_shell(emulator, "dumpsys", "deviceidle", "unforce")
        adb_shell(emulator, "dumpsys", "battery", "reset")


def wait_for_notification(emulator: DockerContainer, text: str, timeout_s: int) -> bool:
    """True once a posted notification carries `text`, False after `timeout_s`."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if text in adb_shell(emulator, "dumpsys", "notification", "--noredact"):
            return True
        time.sleep(POLL_S)
    return False
