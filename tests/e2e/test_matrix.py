from uuid import uuid4

from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.e2e.matrix import Room, send_message
from tests.e2e.phone import doze, wait_for_notification


class TestMatrixPush:
    """A Matrix message reaches its app through Synapse, ntfy's Matrix gateway and the distributor."""

    def test_element_x_shows_the_message(
        self,
        phone: DockerContainer,
        element_x_room: Room,
        config: Config,
        delivery: int,
    ) -> None:
        """Every message shows within the bar; the first arrives while the phone is in Doze."""
        # arrange
        message = f"e2e-{uuid4().hex}"
        # Reason: one forced-idle case per transport is the allowlist claim; repeats
        # awake buy nothing, and each idle cycle is a Doze enter/exit on a slow emulator
        with doze(phone, on=delivery == 0):
            # act
            send_message(phone, element_x_room, message)
            # assert
            assert wait_for_notification(phone, message, config.e2e.delivery_timeout_s)
