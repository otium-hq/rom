import time

from testcontainers.core.container import DockerContainer

from tests.conftest import adb_shell


class TestFirstStart:
    """What an owner notices on a new phone before touching a setting."""

    def test_nobody_gets_two_of_the_same_app(self, emulator: DockerContainer) -> None:
        """Lineage's calendar, gallery, browser and music stay out; setup installs ours."""
        # arrange
        doubles = {
            "org.lineageos.etar",
            "org.lineageos.glimpse",
            "org.lineageos.jelly",
            "org.lineageos.twelve",
        }
        # act
        installed = set(
            adb_shell(emulator, "pm", "list", "packages")
            .replace("package:", "")
            .split()
        )
        # assert
        assert "com.android.settings" in installed
        assert installed & doubles == set()

    def test_a_tapped_number_never_asks_for_lineages_phone_app(
        self, emulator: DockerContainer
    ) -> None:
        """It leaves number links to ours, but still dials: until setup has ours, emergency calls need it."""
        # arrange
        query = ("cmd", "package", "query-activities", "--brief", "-d", "tel:5550100")
        # act
        offered = {
            action: "com.android.dialer/"
            in adb_shell(emulator, *query, "-a", f"android.intent.action.{action}")
            for action in ("VIEW", "DIAL")
        }
        # assert
        assert offered == {"VIEW": False, "DIAL": True}

    def test_the_phone_works_like_one_from_the_first_boot(
        self, emulator: DockerContainer
    ) -> None:
        """Mobile data on, gestures, and the power button held for the assistant with the menu still in reach."""
        # arrange
        lookup = ("cmd", "overlay", "lookup", "android")
        # act
        actual = (
            adb_shell(emulator, "getprop", "ro.com.android.mobiledata"),
            adb_shell(emulator, "settings", "get", "secure", "navigation_mode"),
            adb_shell(
                emulator, *lookup, "android:integer/config_longPressOnPowerBehavior"
            ),
            adb_shell(
                emulator, *lookup, "android:integer/config_keyChordPowerVolumeUp"
            ),
        )
        # assert
        assert tuple(value.strip() for value in actual) == ("true", "2", "5", "2")

    def test_microg_knows_where_to_look_up_a_location(
        self, emulator: DockerContainer
    ) -> None:
        """Without a source, microG puts "Configuration required" on the lock screen."""
        # arrange
        source = "Ichnaea settings: source="
        deadline = time.monotonic() + 60
        # act
        # Reason: microG starts looking for the phone some seconds after the boot, and until then says nothing about it
        while source not in (
            said := adb_shell(
                emulator, "dumpsys", "activity", "service", "com.google.android.gms"
            )
        ):
            assert time.monotonic() < deadline, "microG never looked for the phone"
            time.sleep(1)
        # assert
        assert f"{source}beacondb " in said
