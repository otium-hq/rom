from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.conftest import adb_shell, wait_for_boot


class TestRestart:
    """What still works after the owner restarts the phone. Runs last: the other tests want the first boot."""

    def test_mercury_opens_from_the_power_button(
        self, emulator: DockerContainer, config: Config
    ) -> None:
        """Mercury is the assistant from the first boot, and Android still starts it after a restart."""
        # arrange
        # Reason: not the role: Android empties this at a restart for an app outside the system, and the role stays
        setting = ("settings", "get", "secure", "voice_interaction_service")
        first_boot = adb_shell(emulator, *setting)
        # act
        restart = emulator.exec(
            ["sh", "-c", "adb reboot && timeout 60 adb wait-for-disconnect"]
        )
        assert restart.exit_code == 0, restart.output
        wait_for_boot(emulator, config.emulator.boot_timeout_s)
        restarted = adb_shell(emulator, *setting)
        # assert
        assert [first_boot, restarted] == ["run.otium.mercury/.AssistantService"] * 2
