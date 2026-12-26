import time
from collections.abc import Iterator

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage

from src.config import ROOT, Config, load_config
from src.rom import image_path


def adb_shell(emulator: DockerContainer, *args: str) -> str:
    """Run `adb shell` in the emulator container and return its stdout."""
    result = emulator.exec(["adb", "shell", *args])
    assert result.exit_code == 0, result.output
    return result.output.decode().strip()


@pytest.fixture(scope="session")
def config() -> Config:
    """cfg.yml for this environment."""
    return load_config()


@pytest.fixture(scope="session")
def emulator_args() -> list[str]:
    """Extra emulator flags; a suite's own conftest overrides them."""
    return []


@pytest.fixture(scope="session")
def emulator(config: Config, emulator_args: list[str]) -> Iterator[DockerContainer]:
    """The built image, booted in the emulator container; yields once boot completes."""
    image = image_path(config)
    with (
        # Reason: kept, or every run downloads the SDK again
        DockerImage(
            path=ROOT / "tests" / "emulator", tag="rom-emulator", clean_up=False
        ) as built,
        DockerContainer(str(built))
        .with_volume_mapping(image, "/image.zip")
        .with_command(emulator_args)
        .with_kwargs(devices=["/dev/kvm"]) as container,
    ):
        deadline = time.monotonic() + config.emulator.boot_timeout_s
        while time.monotonic() < deadline:
            wrapped = container.get_wrapped_container()
            wrapped.reload()
            # Reason: an emulator that died is a setup failure; say why instead of a docker 409
            if wrapped.status != "running":
                stdout, stderr = container.get_logs()
                raise RuntimeError(
                    f"emulator container {wrapped.status}:\n{(stdout + stderr).decode()[-4000:]}"
                )
            result = container.exec(["adb", "shell", "getprop", "sys.boot_completed"])
            if result.exit_code == 0 and result.output.decode().strip() == "1":
                break
            time.sleep(5)
        yield container
