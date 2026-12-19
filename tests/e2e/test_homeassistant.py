from uuid import uuid4

from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.e2e.homeassistant import HomeAssistant, notify
from tests.e2e.phone import doze, wait_for_notification


class TestHomeAssistantPush:
    """A Home Assistant notification reaches the companion app over its websocket."""

    def test_app_shows_the_notification(
        self,
        phone: DockerContainer,
        homeassistant_app: HomeAssistant,
        config: Config,
        delivery: int,
    ) -> None:
        """Every notification shows within the bar; the first goes out while the phone is in Doze."""
        # arrange
        message = f"e2e-{uuid4().hex}"
        # Reason: one forced-idle case per transport is the allowlist claim; repeats
        # awake buy nothing, and each idle cycle is a Doze enter/exit on a slow emulator
        with doze(phone, on=delivery == 0):
            # act
            notify(phone, homeassistant_app, message)
            # assert
            assert wait_for_notification(phone, message, config.e2e.delivery_timeout_s)
