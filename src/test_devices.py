import os
import time
from pathlib import Path

import pytest

from src.config import ROOT, Config, load_config
from src.devices import build_devices, device_command
from src.kernel import Runner
from src.node import node_binary
from src.setup_app import setup_apk

DEVICES = ["FP5", "FP6"]


def _config(tmp_path: Path) -> Config:
    """Config with a finished node stage, setup's APK and generated keys, ready to build the devices."""
    config = load_config()
    config.rom.dir = tmp_path
    config.rom.devices = list(DEVICES)
    for arch in config.node.arches:
        node = node_binary(config, arch)
        node.parent.mkdir(parents=True)
        node.touch()
    setup_apk(config).parent.mkdir(parents=True)
    setup_apk(config).touch()
    keys = tmp_path / "keys"
    keys.mkdir()
    (keys / "keys.mk").touch()
    return config


def _zip(config: Config, codename: str) -> Path:
    return (
        config.rom.dir
        / "zips"
        / codename
        / f"lineage-24.0-20261220-UNOFFICIAL-{codename}.zip"
    )


def _builds(config: Config, codenames: list[str]) -> Runner:
    """A runner whose builder run writes a zip for each of codenames."""

    def run(cmd: list[str]) -> None:
        if cmd[:2] == ["docker", "run"]:
            for codename in codenames:
                _zip(config, codename).parent.mkdir(parents=True, exist_ok=True)
                _zip(config, codename).touch()

    return run


class TestDeviceCommand:
    """device_command runs the builder for the listed devices, rooted and signed."""

    def test_builds_every_listed_device(self, tmp_path: Path) -> None:
        """One builder run covers rom.devices."""
        # arrange
        config = _config(tmp_path)
        # act
        cmd = device_command(config)
        # assert
        assert "DEVICE_LIST=FP5,FP6" in cmd

    def test_roots_and_signs(self, tmp_path: Path) -> None:
        """The devices hooks put KernelSU-Next in; our keys sign it, AVB included."""
        # arrange
        config = _config(tmp_path)
        keys = f"{tmp_path / 'keys'}:/srv/src/LINEAGE_24_0/vendor/lineage-priv/keys:ro"
        # act
        cmd = device_command(config)
        # assert
        actual = {
            f"{ROOT / 'hooks' / 'devices'}:/srv/userscripts" in cmd,
            keys in cmd,
            "WITH_AVB=true" in cmd,
        }
        assert actual == {True}


class TestBuildDevices:
    """build_devices builds the devices and returns each one's flashable zip."""

    def test_returns_each_devices_zip(self, tmp_path: Path) -> None:
        """A build that made both zips returns them, in rom.devices order."""
        # arrange
        config = _config(tmp_path)
        # act
        actual = build_devices(config, _builds(config, DEVICES))
        # assert
        assert actual == [_zip(config, c) for c in DEVICES]

    def test_refuses_to_build_unsigned(self, tmp_path: Path) -> None:
        """Without keys.mk Lineage quietly falls back to test-keys, so the build stops first."""
        # arrange
        config = _config(tmp_path)
        (tmp_path / "keys" / "keys.mk").unlink()
        calls: list[list[str]] = []
        # act
        with pytest.raises(FileNotFoundError):
            build_devices(config, calls.append)
        # assert
        assert calls == []

    def test_fails_when_a_device_made_no_zip(self, tmp_path: Path) -> None:
        """The builder exits 0 even when a device fails, so each zip is checked."""
        # arrange
        config = _config(tmp_path)
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_devices(config, _builds(config, ["FP5"]))

    def test_prints_the_end_of_each_failed_devices_log(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The logs live only on the build host, so the job has to show why a device failed."""
        # arrange
        config = _config(tmp_path)
        for codename in DEVICES:
            log = tmp_path / "logs" / codename / f"{codename}.log"
            log.parent.mkdir(parents=True)
            log.write_text("".join(f"{codename} line {n}\n" for n in range(1, 151)))
        # act
        with pytest.raises(FileNotFoundError):
            build_devices(config, lambda _cmd: None)
        # assert
        lines = caplog.text.splitlines()
        actual = [line for line in lines if " line " in line]
        assert actual == [f"{c} line {n}" for c in DEVICES for n in range(51, 151)]

    def test_a_stale_zip_does_not_pass(self, tmp_path: Path) -> None:
        """A zip left by an earlier night doesn't count as this build's."""
        # arrange
        config = _config(tmp_path)
        for codename in DEVICES:
            stale = _zip(config, codename)
            stale.parent.mkdir(parents=True)
            stale.touch()
            day_ago = time.time() - 86400
            os.utime(stale, (day_ago, day_ago))
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_devices(config, lambda _cmd: None)
