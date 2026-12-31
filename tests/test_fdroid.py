import re
import time
from typing import Final

import pytest
from testcontainers.core.container import DockerContainer

from src.config import ROOT, Config
from tests.conftest import adb_shell

# Reason: the script waits for Android's account check, ~6 s after boot_completed, and may retry for 2 min
OWNER_TIMEOUT_S: Final = 130
APPOP_TIMEOUT_S: Final = 10


class TestFdroid:
    """The image has what F-Droid needs to update apps silently: setup privileged, F-Droid 2 allowed to install."""

    def test_setup_is_the_stores_apk_in_priv_app(
        self, emulator: DockerContainer, config: Config
    ) -> None:
        """Byte for byte the store's APK, so its signature holds and the store can update it."""
        # arrange
        path = adb_shell(emulator, "pm", "path", "run.otium.setup").split(":", 1)[1]
        # act
        digest = adb_shell(emulator, "sha256sum", path).split()[0]
        # assert
        actual = (path, digest)
        assert actual == (
            "/system_ext/priv-app/OtiumSetup/OtiumSetup.apk",
            config.setup.sha256,
        )

    @pytest.mark.parametrize(
        ("module", "app"),
        [("OtiumSetup", "run.otium.setup"), ("OtiumMercury", "run.otium.mercury")],
    )
    def test_the_build_file_names_the_apps_optional_libraries(
        self, emulator: DockerContainer, module: str, app: str
    ) -> None:
        """Only a real phone's build compares them with the APK, an hour later, and stops when they differ."""
        # arrange
        build = (ROOT / "setup" / "Android.bp").read_text()
        entry = build.split(f'name: "{module}"')[1].split("\n}")[0]
        # act
        dump = adb_shell(emulator, "dumpsys", "package", app)
        # assert
        wanted = re.findall(r"usesOptionalLibraries:((?:\n {6}\S+)+)", dump)
        assert (
            re.findall(r'^ {8}"(.+)",$', entry, re.MULTILINE)
            == " ".join(wanted).split()
        )

    def test_setup_holds_its_privileged_permissions(
        self, emulator: DockerContainer
    ) -> None:
        """Without INSTALL_PACKAGES setup can't name F-Droid as an app's installer."""
        # arrange
        expected = {"INSTALL_PACKAGES", "WRITE_SECURE_SETTINGS"}
        # act
        dump = adb_shell(emulator, "dumpsys", "package", "run.otium.setup")
        # assert
        granted = set(re.findall(r"android\.permission\.(\w+): granted=true", dump))
        assert expected <= granted, sorted(expected - granted)

    def test_fdroid_2_may_install_apps(self, emulator: DockerContainer) -> None:
        """F-Droid 2 updates apps through its own installer, on the app-op alone, not INSTALL_PACKAGES."""
        # arrange
        dump = adb_shell(emulator, "dumpsys", "package", "org.fdroid.fdroid")
        deadline = time.monotonic() + APPOP_TIMEOUT_S
        # act
        while "allow" not in adb_shell(
            emulator, "appops", "get", "org.fdroid.fdroid", "REQUEST_INSTALL_PACKAGES"
        ):
            assert time.monotonic() < deadline, "F-Droid never got the app-op"
            time.sleep(1)
        # assert
        assert "versionName=2." in dump, dump
        assert "android.permission.INSTALL_PACKAGES" not in dump, dump

    def test_fdroid_has_run_once(self, emulator: DockerContainer) -> None:
        """A preinstalled app is stopped until it's opened, and a stopped F-Droid updates nothing."""
        # arrange
        deadline = time.monotonic() + APPOP_TIMEOUT_S
        # act / assert
        while "stopped=true" in adb_shell(
            emulator, "dumpsys", "package", "org.fdroid.fdroid"
        ):
            assert time.monotonic() < deadline, "F-Droid was never started"
            time.sleep(1)

    def test_fdroid_owns_setups_updates(self, emulator: DockerContainer) -> None:
        """So setup's own updates need no tap either."""
        # arrange
        expected = "updateOwnerPackageName=org.fdroid.fdroid"
        # act
        dump = adb_shell(emulator, "dumpsys", "package", "run.otium.setup")
        # assert
        assert expected in dump, dump

    def test_setup_is_the_device_owner(self, emulator: DockerContainer) -> None:
        """setup does nothing on a phone it doesn't own."""
        # arrange
        deadline = time.monotonic() + OWNER_TIMEOUT_S
        # act / assert
        while "run.otium.setup/.AdminReceiver,DeviceOwner" not in adb_shell(
            emulator, "dpm", "list-owners"
        ):
            assert time.monotonic() < deadline, "setup never became the device owner"
            time.sleep(1)
