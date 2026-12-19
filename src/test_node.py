from pathlib import Path

import pytest

from src.config import Config, load_config
from src.kernel import Runner
from src.node import build_node, node_out


class TestBuildNode:
    """build_node cross-builds Node.js for Android in a container and checks the binary."""

    def test_returns_the_node_binary(self, tmp_path: Path) -> None:
        """A build that writes bin/node returns its path."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path

        def run(_cmd: list[str]) -> None:
            (node_out(config) / "bin").mkdir(parents=True)
            (node_out(config) / "bin" / "node").touch()

        # act
        actual = build_node(config, run)
        # assert
        assert actual == node_out(config) / "bin" / "node"

    def test_a_stale_binary_does_not_pass(self, tmp_path: Path) -> None:
        """A node binary left by an earlier build doesn't count as this build's."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        stale = node_out(config) / "bin" / "node"
        stale.parent.mkdir(parents=True)
        stale.touch()
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_node(config, lambda _cmd: None)


def _fake_build(config: Config, calls: list[list[str]]) -> Runner:
    """A runner that writes bin/node and records each command in calls."""

    def run(cmd: list[str]) -> None:
        calls.append(cmd)
        (node_out(config) / "bin").mkdir(parents=True, exist_ok=True)
        (node_out(config) / "bin" / "node").touch()

    return run


class TestNodeCache:
    """build_node skips the 27 min build when nothing that shapes the binary changed."""

    def test_skips_when_config_and_recipe_are_unchanged(self, tmp_path: Path) -> None:
        """A second build with the same config reuses the first one's binary."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        calls: list[list[str]] = []
        run = _fake_build(config, calls)
        build_node(config, run)
        # act
        actual = build_node(config, run)
        # assert
        assert (len(calls), actual) == (1, node_out(config) / "bin" / "node")

    def test_rebuilds_when_the_version_changes(self, tmp_path: Path) -> None:
        """A new Node version means a new build."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        calls: list[list[str]] = []
        run = _fake_build(config, calls)
        build_node(config, run)
        config.node.version = "v0.0.1"
        # act
        build_node(config, run)
        # assert
        assert len(calls) == 2

    def test_a_failed_build_is_not_cached(self, tmp_path: Path) -> None:
        """A build that made no binary leaves nothing for the next run to reuse."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        with pytest.raises(FileNotFoundError):
            build_node(config, lambda _cmd: None)
        calls: list[list[str]] = []
        run = _fake_build(config, calls)
        # act
        build_node(config, run)
        # assert
        assert len(calls) == 1
