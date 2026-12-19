"""Mail: a throwaway GreenMail (plain IMAP/SMTP), K-9 signed in to it, and mail sent to the phone."""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.netns import beside, wait_until_up
from tests.e2e.phone import instrument

# Reason: a throwaway mailbox on a throwaway server
MAILBOX: Final = ("alice@e2e.test", "alice-e2e-pass")
GREENMAIL_OPTS: Final = " ".join(
    [
        "-Dgreenmail.setup.test.all",
        "-Dgreenmail.hostname=0.0.0.0",
        f"-Dgreenmail.users={MAILBOX[0].split('@')[0]}:{MAILBOX[1]}@e2e.test",
        "-Dgreenmail.users.login=email",
    ]
)


@pytest.fixture(scope="session")
def greenmail(
    phone: DockerContainer, certs: Path, config: Config
) -> Iterator[DockerContainer]:
    """GreenMail with MAILBOX: IMAP on 3143, SMTP on 3025, both plain."""
    server = DockerContainer(config.e2e.greenmail_image).with_env(
        "GREENMAIL_OPTS", GREENMAIL_OPTS
    )
    with beside(server, phone, certs) as container:
        wait_until_up(phone, "http://localhost:8080/api/service/readiness", container)
        yield container


@pytest.fixture(scope="session")
def k9_inbox(
    phone: DockerContainer,
    greenmail: DockerContainer,  # noqa: ARG001 (Reason: sign-in checks the server, so it must run)
) -> str:
    """K-9 signed in to MAILBOX, which is returned; its push for the Inbox is on by default."""
    email, password = MAILBOX
    instrument(phone, "loginK9", server="10.0.2.2", email=email, password=password)
    # Reason: an inbox open on screen shows new mail in the list instead of notifying
    adb_shell(phone, "input", "keyevent", "KEYCODE_HOME")
    return email


def send_mail(phone: DockerContainer, to: str, subject: str) -> None:
    """Sends a mail with `subject` to `to` through GreenMail's SMTP on the emulator container's loopback."""
    message = f"From: bob@e2e.test\r\nTo: {to}\r\nSubject: {subject}\r\n\r\ne2e\r\n"
    smtp = 'printf "%s" "$1" | curl -sf smtp://localhost:3025 --mail-from bob@e2e.test --mail-rcpt "$2" -T -'
    result = phone.exec(["sh", "-c", smtp, "sh", message, to])
    assert result.exit_code == 0, result.output.decode()
