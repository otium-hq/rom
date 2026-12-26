"""Push e2e: the phone with the apps under test and the device helper, plus the services beside it.

Each service's fixtures live in its own module (ntfy, matrix, mail, homeassistant), loaded below.
"""

from pathlib import Path
from typing import Final

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.docker_client import DockerClient
from testcontainers.core.image import DockerImage

from src.config import Config, load_config
from tests.conftest import adb_shell
from src.apks import cached
from tests.e2e.netns import E2E, wait_until
from tests.e2e.phone import DEVICE, install_apk, install_device_apks, instrument

# Reason: setup grants the apps' permissions on a real phone; here the device helper does it in its place
APPS_UNDER_TEST: Final = [
    "run.otium.ntfy",
    "org.unifiedpush.example",
    "io.element.android.x",
    "com.fsck.k9",
    "io.homeassistant.companion.android.minimal",
]

# Reason: until system_server logs this, set-device-owner fails with "already some accounts" even on a
# phone with none (AOSP b311fcf computes that check asynchronously, ~6 s after boot_completed)
ACCOUNTS_CHECKED: Final = "Finished calculating hasIncompatibleAccountsTask"

pytest_plugins = [
    "tests.e2e.diagnostics",
    "tests.e2e.ntfy",
    "tests.e2e.matrix",
    "tests.e2e.mail",
    "tests.e2e.homeassistant",
]


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """Every push case runs `deliveries` times: the owner's 10/10 bar."""
    if "delivery" in metafunc.fixturenames:
        metafunc.parametrize("delivery", range(load_config().e2e.deliveries))


@pytest.fixture(scope="session", autouse=True)
def device_apks() -> bytes:
    """The device helper's APKs as a tar of /out, built in their container.

    Reason: autouse runs this before the emulator boots; a Gradle build beside a fresh boot starves
    System UI into an ANR dialog that covers the screen.
    """
    client = DockerClient().client
    # Reason: kept, or every run downloads the SDK and Gradle again
    with DockerImage(
        path=E2E / "device", tag="rom-e2e-device", clean_up=False
    ) as image:
        builder = client.containers.create(str(image))
        try:
            archive, _ = builder.get_archive("/out")
            return b"".join(archive)
        finally:
            builder.remove()


@pytest.fixture(scope="session")
def emulator_args() -> list[str]:
    """Keeps the image from making setup the device owner, since the device helper needs to be."""
    return ["-append-userspace-opt", "androidboot.otium.owner=none"]


@pytest.fixture(scope="session")
def certs(config: Config, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The throwaway CA and the 10.0.2.2 server cert (services/certs.sh)."""
    out = tmp_path_factory.mktemp("certs")
    script = str(E2E / "services" / "certs.sh")
    DockerClient().client.containers.run(
        config.e2e.synapse_image,
        entrypoint="/certs.sh",
        volumes={str(out): {"bind": "/certs"}, script: {"bind": "/certs.sh"}},
        remove=True,
    )
    return out


@pytest.fixture(scope="session")
def phone(
    emulator: DockerContainer, device_apks: bytes, certs: Path, config: Config
) -> DockerContainer:
    """The emulator with the apps under test, the device helper as owner and the throwaway CA trusted."""
    # Reason: services reach each other at 10.0.2.2 as the phone does, so it must be local here too
    DockerClient().client.containers.run(
        config.e2e.net_admin_image,
        ["ip", "addr", "add", "10.0.2.2/32", "dev", "lo"],
        network_mode=f"container:{emulator.get_wrapped_container().id}",
        cap_add=["NET_ADMIN"],
        remove=True,
    )
    wait_until(
        lambda: ACCOUNTS_CHECKED in device_policy_log(emulator),
        lambda: f"system_server never logged '{ACCOUNTS_CHECKED}'",
    )
    for apk in config.e2e.apks:
        install_apk(emulator, cached(apk, config.e2e.apk_cache))
    install_device_apks(emulator, device_apks)
    adb_shell(emulator, "dpm", "set-device-owner", f"{DEVICE}/.Admin")
    instrument(emulator, "installCa", caCert=(certs / "ca.der.b64").read_text())
    instrument(emulator, "grantPermissions", packages=",".join(APPS_UNDER_TEST))
    return emulator


def device_policy_log(emulator: DockerContainer) -> str:
    """DevicePolicyManager's lines from the phone's main and system logs."""
    return adb_shell(
        emulator, "logcat", "-d", "-b", "main,system", "-s", "DevicePolicyManager"
    )
