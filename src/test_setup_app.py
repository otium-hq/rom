import hashlib
from pathlib import Path

import pytest

from src.config import ROOT, Config, load_config
from src.setup_app import setup_apk, setup_out, stage_setup


def _config(tmp_path: Path, apk: bytes) -> Config:
    """Config pinning `apk` as setup and b"mercury" as Mercury, both already in the cache so nothing is downloaded."""
    config = load_config()
    config.rom.dir = tmp_path
    config.setup.sha256 = hashlib.sha256(apk).hexdigest()
    cache = tmp_path / "setup"
    cache.mkdir()
    (cache / f"{config.setup.sha256}.apk").write_bytes(apk)
    config.mercury.sha256 = hashlib.sha256(b"mercury").hexdigest()
    (cache / f"{config.mercury.sha256}.apk").write_bytes(b"mercury")
    return config


class TestStageSetup:
    """stage_setup puts the store's setup APK and its module where the ROM build mounts them."""

    def test_stages_the_pinned_apk_and_its_module(self, tmp_path: Path) -> None:
        """The pinned bytes land untouched beside Android.bp, over an older pin's APK."""
        # arrange
        config = _config(tmp_path, b"new")
        setup_out(config).mkdir()
        setup_apk(config).write_bytes(b"old")
        # act
        stage_setup(config)
        # assert
        actual = {p.name: p.read_bytes() for p in setup_out(config).iterdir()}
        assert actual == {
            "setup.apk": b"new",
            "mercury.apk": b"mercury",
            "Android.bp": (ROOT / "setup" / "Android.bp").read_bytes(),
        }

    def test_refuses_an_apk_that_is_not_the_pinned_one(self, tmp_path: Path) -> None:
        """The store serves the newest setup under one name, so the bytes can change under the pin."""
        # arrange
        config = _config(tmp_path, b"pinned")
        (tmp_path / "setup" / f"{config.setup.sha256}.apk").write_bytes(b"other")
        # act / assert
        with pytest.raises(ValueError, match="sha256"):
            stage_setup(config)
        assert not setup_apk(config).exists()
