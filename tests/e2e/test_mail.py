from uuid import uuid4

from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.e2e.mail import send_mail
from tests.e2e.phone import doze, wait_for_notification


class TestMailPush:
    """New mail reaches K-9 over its IMAP IDLE connection."""

    def test_k9_shows_the_mail(
        self, phone: DockerContainer, k9_inbox: str, config: Config, delivery: int
    ) -> None:
        """Every mail shows within the bar; the first arrives while the phone is in Doze."""
        # arrange
        subject = f"e2e-{uuid4().hex}"
        # Reason: one forced-idle case per transport is the allowlist claim; repeats
        # awake buy nothing, and each idle cycle is a Doze enter/exit on a slow emulator
        with doze(phone, on=delivery == 0):
            # act
            send_mail(phone, k9_inbox, subject)
            # assert
            assert wait_for_notification(phone, subject, config.e2e.delivery_timeout_s)
