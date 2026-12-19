"""Services beside the phone: containers in the emulator container's network namespace.

They serve 10.0.2.2, the address the emulator gives its own container, so the phone reaches them as it
would a home server. TLS ones use the suite's throwaway CA, which the phone trusts as a user CA.
Reason: Element X uses https for any homeserver but localhost, and `adb reverse` to a localhost one
fails its requests (its log: hyper IncompleteMessage), so the phone needs real TLS to a reachable IP.
"""

import time
from collections.abc import Callable
from pathlib import Path
from typing import Final

from testcontainers.core.container import DockerContainer

from src.config import ROOT
from tests.e2e.phone import POLL_S

E2E: Final = ROOT / "tests" / "e2e"
SERVICE_TIMEOUT_S: Final = 120


def beside(
    container: DockerContainer, phone: DockerContainer, certs: Path, **kwargs: str
) -> DockerContainer:
    """`container` in the emulator's network namespace, with the certs mounted."""
    netns = f"container:{phone.get_wrapped_container().id}"
    return container.with_volume_mapping(str(certs), "/certs").with_kwargs(
        network_mode=netns, **kwargs
    )


def wait_until_up(phone: DockerContainer, url: str, service: DockerContainer) -> None:
    """Waits for `url` (on the emulator container's loopback) to answer, failing with the service's logs."""
    wait_until(
        lambda: phone.exec(["curl", "-sf", "-o", "/dev/null", url]).exit_code == 0,
        lambda: str(service.get_logs()),
    )


def wait_until(ready: Callable[[], bool], why_not: Callable[[], str]) -> None:
    """Polls `ready` for SERVICE_TIMEOUT_S, failing with `why_not()`."""
    deadline = time.monotonic() + SERVICE_TIMEOUT_S
    while not ready():
        assert time.monotonic() < deadline, why_not()
        time.sleep(POLL_S)
