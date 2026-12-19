from pathlib import Path

import pytest

from src.config import load_config
from src.kernel import build_kernel, kernel_out


class TestBuildKernel:
    """build_kernel runs the kernel recipe in a container and checks its kernel."""

    def test_returns_the_prebuilts_dir(self, tmp_path: Path) -> None:
        """A build that writes kernel-<ver> returns the dir the ROM mounts."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        out = kernel_out(config)

        def run(_cmd: list[str]) -> None:
            (out / f"kernel-{config.kernel.kernel_use}").touch()

        # act
        actual = build_kernel(config, run)
        # assert
        assert actual == out

    def test_a_stale_kernel_does_not_pass(self, tmp_path: Path) -> None:
        """A kernel left by an earlier build doesn't count as this build's."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        out = kernel_out(config)
        out.mkdir(parents=True)
        (out / f"kernel-{config.kernel.kernel_use}").touch()
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_kernel(config, lambda _cmd: None)
