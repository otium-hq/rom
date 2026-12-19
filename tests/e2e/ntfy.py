"""ntfy, the UnifiedPush distributor: the throwaway server, the example app's endpoint, publishing to it."""

import re
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.netns import beside
from tests.e2e.phone import POLL_S, instrument

NTFY_URL: Final = "https://10.0.2.2:8443"
ENDPOINT_LOG: Final = re.compile(r"New Endpoint \(temp=false\): (\S+)")


@pytest.fixture(scope="session")
def ntfy(
    phone: DockerContainer, certs: Path, config: Config
) -> Iterator[DockerContainer]:
    """ntfy over TLS, with the phone's ntfy app pointed at it through managed config."""
    # Reason: ntfy's Matrix gateway (/_matrix/push/v1/notify) needs base-url; plain 8081 is for publish()
    tls = "--listen-https :8443 --cert-file /certs/tls.crt --key-file /certs/tls.key"
    command = f"serve --base-url {NTFY_URL} --listen-http :8081 {tls}"
    server = beside(DockerContainer(config.e2e.ntfy_image), phone, certs)
    with server.with_command(command).waiting_for(
        LogMessageWaitStrategy("Listening on")
    ) as container:
        instrument(phone, "configureNtfy", serverUrl=NTFY_URL)
        # Reason: a never-launched app is in the stopped state and ignores UnifiedPush registration
        adb_shell(phone, "monkey", "-p", "io.heckel.ntfy", "1")
        yield container


@pytest.fixture(scope="session")
def example_endpoint(
    phone: DockerContainer,
    ntfy: DockerContainer,  # noqa: ARG001 (Reason: registration goes through it, so it must run)
    config: Config,
) -> str:
    """The UnifiedPush example app's endpoint, registered through ntfy with zero taps on ntfy."""
    adb_shell(phone, "logcat", "-c")
    instrument(phone, "registerExample")
    deadline = time.monotonic() + config.e2e.delivery_timeout_s
    while time.monotonic() < deadline:
        if match := ENDPOINT_LOG.search(adb_shell(phone, "logcat", "-d")):
            return str(match.group(1))
        time.sleep(POLL_S)
    raise AssertionError("the example app logged no endpoint")


def publish(phone: DockerContainer, endpoint: str, message: str) -> None:
    """POST a cleartext push to the endpoint, as an app server would.

    Reason: ntfy shares the emulator's netns, so curl there reaches its plain loopback listener (:8081);
    the example app decodes undecryptable pushes as title=&message= form fields.
    """
    parts = urlsplit(endpoint)
    url = f"http://localhost:8081{parts.path}" + (
        f"?{parts.query}" if parts.query else ""
    )
    body = f"title=e2e&message={message}"
    result = phone.exec(["curl", "-sf", "-d", body, url])
    assert result.exit_code == 0, result.output.decode()
