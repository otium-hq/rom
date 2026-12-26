"""The Raspberry Pi 5 TV build: its builder command, its manifest and the image it writes."""

import json
import re
import shutil
import subprocess  # nosec B404  # runs our own script on made-up partition images
import xml.etree.ElementTree as ET  # nosec B405  # our own manifest
from pathlib import Path

import pytest

from src.config import ROOT, Config, load_config
from src.pi5 import build_pi5, pi5_command, pi5_image

TREE = "/srv/src/LINEAGE_24_0"
MIB = 1 << 20


def _config(tmp_path: Path) -> Config:
    """Config with generated keys, ready to build."""
    config = load_config()
    config.rom.dir = tmp_path
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "keys.mk").touch()
    return config


class TestPi5Command:
    """pi5_command runs the builder for our Pi 5 TV product."""

    def test_builds_the_tv_with_its_own_manifest_and_device(
        self, tmp_path: Path
    ) -> None:
        """The Pi's repos replace some of Lineage's, so they come from a manifest only this build uses."""
        # arrange
        expected = {
            "DEVICE_LIST=rpi5_tv",
            f"{ROOT / 'manifests' / 'pi5'}:/srv/local_manifests",
            f"{ROOT / 'hooks' / 'pi5'}:/srv/userscripts",
            f"{ROOT / 'device' / 'rpi5_tv'}:{TREE}/device/otium/rpi5_tv:ro",
            f"{tmp_path / 'keys'}:{TREE}/vendor/lineage-priv/keys:ro",
        }
        # act
        cmd = pi5_command(_config(tmp_path))
        # assert
        assert expected <= set(cmd)

    def test_ships_no_microg_and_no_phone_layer(self, tmp_path: Path) -> None:
        """The TV needs neither Google's services nor the phone's apps and root."""
        # arrange / act
        cmd = pi5_command(_config(tmp_path))
        # assert
        assert "WITH_GMS=false" in cmd
        assert not [arg for arg in cmd if "vendor/extra" in arg]


class TestBuildPi5:
    """build_pi5 returns the microSD image this run made."""

    def test_returns_the_image(self, tmp_path: Path) -> None:
        """A build that made the image returns it."""
        # arrange
        config = _config(tmp_path)

        def run(_cmd: list[str]) -> None:
            pi5_image(config).parent.mkdir(parents=True)
            pi5_image(config).touch()

        # act / assert
        assert build_pi5(config, run) == pi5_image(config)

    def test_a_stale_image_does_not_pass(self, tmp_path: Path) -> None:
        """The builder exits 0 even when the build failed, so last time's image can't stand in."""
        # arrange
        config = _config(tmp_path)
        pi5_image(config).parent.mkdir(parents=True)
        pi5_image(config).touch()
        # act / assert
        with pytest.raises(FileNotFoundError):
            build_pi5(config, lambda _cmd: None)

    def test_refuses_to_build_unsigned(self, tmp_path: Path) -> None:
        """Without keys.mk Lineage quietly signs with the public test-keys."""
        # arrange
        config = _config(tmp_path)
        (tmp_path / "keys" / "keys.mk").unlink()
        calls: list[list[str]] = []
        # act
        with pytest.raises(FileNotFoundError):
            build_pi5(config, calls.append)
        # assert
        assert calls == []


def test_the_manifest_pins_every_repo_by_commit() -> None:
    """Their branch follows a newer Android than Lineage's, so a moving branch breaks the build."""
    # arrange
    path = ROOT / "manifests" / "pi5" / "pi5.xml"
    manifest = ET.parse(path)  # noqa: S314  # nosec B314  # our own file
    # act
    revisions = [p.get("revision", "") for p in manifest.iter("project")]
    # assert
    assert revisions
    assert all(re.fullmatch(r"[0-9a-f]{40}", r) for r in revisions)


@pytest.mark.skipif(
    None in (shutil.which("sfdisk"), shutil.which("mkfs.ext4")),
    reason="needs sfdisk and mkfs.ext4, which the CI runner lacks (the builder container has them)",
)
def test_the_image_has_the_partitions_fstab_mounts(tmp_path: Path) -> None:
    """The Pi's fstab names partitions by number: 1 boot, 3 data, 5 system, 6 vendor, 7 metadata."""
    # arrange
    contents = {1: "boot", 5: "system", 6: "vendor"}
    for name in contents.values():
        (tmp_path / f"{name}.img").write_bytes(name.encode() * 1000)
    image = tmp_path / "tv.img"
    script = ROOT / "device" / "rpi5_tv" / "mkimage.sh"
    # act
    # Reason: our own script on made-up files
    subprocess.run([str(script), str(tmp_path), str(image)], check=True)  # noqa: S603
    # assert
    dump = subprocess.run(  # noqa: S603
        ["sfdisk", "--json", str(image)],  # noqa: S607  # nosec B607
        check=True,
        capture_output=True,
    ).stdout
    parts = {
        int(p["node"].removeprefix(str(image))): p
        for p in json.loads(dump)["partitiontable"]["partitions"]
    }
    assert sorted(parts) == [1, 2, 3, 5, 6, 7]
    assert parts[5]["size"] * 512 == 3072 * MIB
    with image.open("rb") as file:
        for number, name in contents.items():
            file.seek(parts[number]["start"] * 512)
            assert file.read(len(name)) == name.encode()
        file.seek(parts[7]["start"] * 512 + 1024 + 56)
        assert file.read(2) == b"\x53\xef"  # ext4's magic number: metadata is formatted
