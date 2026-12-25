from pathlib import Path

import pytest

from src.config import Config, load_config
from src.kernel import kernel_out
from src.node import node_binary, node_out
from src.rom import build_rom, builder_command
from src.setup_app import setup_apk, setup_out


def staged(config: Config) -> None:
    """Fake what the ROM build requires: a Node binary per arch and setup's APK."""
    for arch in config.node.arches:
        node = node_binary(config, arch)
        node.parent.mkdir(parents=True)
        node.touch()
    setup_apk(config).parent.mkdir(parents=True)
    setup_apk(config).touch()


class TestBuildRom:
    """build_rom runs the builder and checks its image."""

    def test_returns_the_image(self, tmp_path: Path) -> None:
        """A build that made the image returns it."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        staged(config)
        image = tmp_path / "zips" / config.rom.target / f"{config.rom.target}.zip"

        def run(_cmd: list[str]) -> None:
            image.parent.mkdir(parents=True)
            image.touch()

        # act
        actual = build_rom(config, run)
        # assert
        assert actual == image

    def test_fails_without_an_image(self, tmp_path: Path) -> None:
        """A build that exits 0 but leaves no image fails."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        staged(config)
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_rom(config, lambda _cmd: None)

    def test_a_stale_image_does_not_pass(self, tmp_path: Path) -> None:
        """An image left by an earlier build doesn't count as this build's."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        staged(config)
        stale = tmp_path / "zips" / config.rom.target / f"{config.rom.target}.zip"
        stale.parent.mkdir(parents=True)
        stale.touch()
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_rom(config, lambda _cmd: None)

    def test_mounts_the_built_kernel_beside_upstream(self, tmp_path: Path) -> None:
        """A mount inside an upstream repo would fail its first checkout, so the hook copies it from here."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        out = kernel_out(config)
        out.mkdir(parents=True)
        (out / f"kernel-{config.kernel.kernel_use}").touch()
        # act
        cmd = builder_command(config)
        # assert
        assert f"{out}:/srv/src/LINEAGE_24_0/vendor/otium-kernel:ro" in cmd

    def test_refuses_to_build_without_node(self, tmp_path: Path) -> None:
        """The ROM ships Node in system_ext, so a build missing any arch's binary stops first."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        staged(config)
        node_binary(config, config.node.arches[-1]).unlink()
        calls: list[list[str]] = []
        # act
        with pytest.raises(FileNotFoundError):
            build_rom(config, calls.append)
        # assert
        assert calls == []

    def test_refuses_to_build_without_setup(self, tmp_path: Path) -> None:
        """Soong would only miss setup's APK an hour in, so the build stops first."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        staged(config)
        setup_apk(config).unlink()
        calls: list[list[str]] = []
        # act
        with pytest.raises(FileNotFoundError):
            build_rom(config, calls.append)
        # assert
        assert calls == []

    def test_mounts_setup(self, tmp_path: Path) -> None:
        """setup's APK reaches the tree read-only, beside vendor/extra."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        expected = f"{setup_out(config)}:/srv/src/LINEAGE_24_0/vendor/otium-setup:ro"
        # act
        cmd = builder_command(config)
        # assert
        assert expected in cmd

    def test_mounts_the_node_runtime(self, tmp_path: Path) -> None:
        """The node stage's output reaches the tree read-only, beside vendor/extra."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        expected = f"{node_out(config)}:/srv/src/LINEAGE_24_0/vendor/otium-node:ro"
        # act
        cmd = builder_command(config)
        # assert
        assert expected in cmd

    def test_the_builder_may_spill_to_swap(self, tmp_path: Path) -> None:
        """RAM is capped at memory; RAM plus swap at memory_swap."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        config.rom.memory_swap = "72g"
        # act
        cmd = builder_command(config)
        # assert
        assert cmd[cmd.index("--memory-swap") + 1] == "72g"
