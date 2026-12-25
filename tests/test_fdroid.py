import re
import time
from typing import Final

from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.conftest import adb_shell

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
