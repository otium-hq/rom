from pathlib import Path

import pytest

from src.config import ROOT, Config, load_config
from src.kernel import Runner
from src.node import build_node, node_binary, node_out

ARCHES = ["x86_64", "arm64"]


def _fake_build(calls: list[list[str]]) -> Runner:
    """A runner that writes bin/node into the run's /out mount and records each command."""

    def run(cmd: list[str]) -> None:
        calls.append(cmd)
        out = next(Path(v.removesuffix(":/out")) for v in cmd if v.endswith(":/out"))
        (out / "bin").mkdir(parents=True, exist_ok=True)
        (out / "bin" / "node").touch()

    return run


def _arch(cmd: list[str]) -> str:
    """The ARCH a recorded build command passes to the recipe."""
    return next(v.removeprefix("ARCH=") for v in cmd if v.startswith("ARCH="))


def _config(tmp_path: Path) -> Config:
    config = load_config()
    config.rom.dir = tmp_path
    config.node.arches = list(ARCHES)
    return config


class TestBuildNode:
    """build_node cross-builds Node.js for Android, once per arch, and checks each binary."""

    def test_builds_a_binary_per_arch(self, tmp_path: Path) -> None:
        """Each arch gets its own build and its own bin/node."""
        # arrange
        config = _config(tmp_path)
        calls: list[list[str]] = []
        # act
        actual = build_node(config, _fake_build(calls))
        # assert
        assert actual == [node_binary(config, arch) for arch in ARCHES]

    def test_each_build_targets_its_arch(self, tmp_path: Path) -> None:
        """The recipe is told which arch to build."""
        # arrange
        config = _config(tmp_path)
        calls: list[list[str]] = []
        # act
        build_node(config, _fake_build(calls))
        # assert
        assert [_arch(c) for c in calls] == ARCHES

    def test_the_rom_sees_one_module(self, tmp_path: Path) -> None:
        """Android.bp sits at the mount root, so one otium-node module covers every arch."""
        # arrange
        config = _config(tmp_path)
        # act
        build_node(config, _fake_build([]))
        # assert
        assert (node_out(config) / "Android.bp").read_text() == (
            ROOT / "node" / "Android.bp"
        ).read_text()

    def test_a_stale_binary_does_not_pass(self, tmp_path: Path) -> None:
        """A node binary left by an earlier build doesn't count as this build's."""
        # arrange
        config = _config(tmp_path)
        stale = node_binary(config, "arm64")
        stale.parent.mkdir(parents=True)
        stale.touch()
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_node(config, lambda _cmd: None)


class TestNodeCache:
    """build_node skips the 27 min build per arch when nothing that shapes the binary changed."""

    def test_skips_when_config_and_recipe_are_unchanged(self, tmp_path: Path) -> None:
        """A second build with the same config reuses the first one's binaries."""
        # arrange
        config = _config(tmp_path)
        calls: list[list[str]] = []
        run = _fake_build(calls)
        build_node(config, run)
        # act
        build_node(config, run)
        # assert
        assert len(calls) == len(ARCHES)

    def test_rebuilds_when_the_version_changes(self, tmp_path: Path) -> None:
        """A new Node version means a new build of every arch."""
        # arrange
        config = _config(tmp_path)
        calls: list[list[str]] = []
        run = _fake_build(calls)
        build_node(config, run)
        config.node.version = "v0.0.1"
        # act
        build_node(config, run)
        # assert
        assert len(calls) == 2 * len(ARCHES)

    def test_a_new_arch_leaves_the_others_cached(self, tmp_path: Path) -> None:
        """Adding an arch builds only that arch."""
        # arrange
        config = _config(tmp_path)
        config.node.arches = ["x86_64"]
        calls: list[list[str]] = []
        run = _fake_build(calls)
        build_node(config, run)
        config.node.arches = list(ARCHES)
        # act
        build_node(config, run)
        # assert
        assert [_arch(c) for c in calls] == ARCHES

    def test_a_failed_build_is_not_cached(self, tmp_path: Path) -> None:
        """A build that made no binary leaves nothing for the next run to reuse."""
        # arrange
        config = _config(tmp_path)
        with pytest.raises(FileNotFoundError):
            build_node(config, lambda _cmd: None)
        calls: list[list[str]] = []
        # act
        build_node(config, _fake_build(calls))
        # assert
        assert len(calls) == len(ARCHES)
