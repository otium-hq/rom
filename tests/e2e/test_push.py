from uuid import uuid4

from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.e2e.ntfy import publish
from tests.e2e.phone import doze, wait_for_notification


class TestUnifiedPush:
    """A push to an app's UnifiedPush endpoint reaches it through the ntfy distributor."""

    def test_example_app_shows_the_push(
        self,
        phone: DockerContainer,
        example_endpoint: str,
        config: Config,
        delivery: int,
    ) -> None:
        """Every delivery shows within the bar; the first goes out while the phone is in Doze."""
        # arrange
        message = f"e2e-{uuid4().hex}"
        # Reason: one forced-idle case per transport is the allowlist claim; repeats
        # awake buy nothing, and each idle cycle is a Doze enter/exit on a slow emulator
        with doze(phone, on=delivery == 0):
            # act
            publish(phone, example_endpoint, message)
            # assert
            assert wait_for_notification(phone, message, config.e2e.delivery_timeout_s)
