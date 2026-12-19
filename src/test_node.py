from pathlib import Path

import pytest

from src.config import load_config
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
