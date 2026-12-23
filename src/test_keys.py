from pathlib import Path

import pytest

from src.config import Config, load_config
from src.kernel import Runner
from src.keys import keys_dir, make_keys

# Reason: two of the template's ~77 APEX overrides and two of AOSP's security keys stand for all
KEYS_MK = """\
PRODUCT_CERTIFICATE_OVERRIDES := \\
    com.android.adbd:com.android.adbd.certificate.override \\
    com.android.art:com.android.art.certificate.override
"""
OVERRIDES = [
    "com.android.adbd.certificate.override",
    "com.android.art.certificate.override",
]
AOSP_KEYS = ["testkey", "platform"]


def _config(tmp_path: Path) -> Config:
    """Config whose Lineage tree has AOSP's security keys, as a synced tree does."""
    config = load_config()
    config.rom.dir = tmp_path
    security = tmp_path / "src/LINEAGE_24_0/build/make/target/product/security"
    security.mkdir(parents=True)
    for name in AOSP_KEYS:
        (security / f"{name}.pk8").touch()
    return config


def _recipe(calls: list[list[str]], skip: str = "") -> Runner:
    """A runner standing in for the keys recipe: writes keys.mk and every key, except `skip`."""

    def run(cmd: list[str]) -> None:
        calls.append(cmd)
        mount = next(v for v in cmd if v.endswith("/vendor/lineage-priv/keys"))
        out = Path(mount.split(":")[0])
        (out / "keys.mk").write_text(KEYS_MK)
        (out / "avb_custom_key.bin").write_text("key")
        for name in ["avb", *AOSP_KEYS, *OVERRIDES]:
            if name != skip:
                (out / f"{name}.pk8").write_text("key")
                (out / f"{name}.x509.pem").write_text("cert")

    return run


class TestMakeKeys:
    """make_keys makes the signing keys once, with Lineage's template, into rom.dir/keys."""

    def test_installs_a_complete_key_set(self, tmp_path: Path) -> None:
        """A finished run leaves every key in rom.dir/keys, where the devices stage reads them."""
        # Arrange
        config = _config(tmp_path)

        # Act
        actual = make_keys(config, _recipe([]))

        # Assert
        assert actual == keys_dir(config)
        assert (actual / "keys.mk").exists()
        assert (actual / "com.android.art.certificate.override.pk8").exists()

    def test_never_replaces_existing_keys(self, tmp_path: Path) -> None:
        """Phones trust the first keys forever, so a second run stops before running anything."""
        # Arrange
        config = _config(tmp_path)
        keys_dir(config).mkdir()
        calls: list[list[str]] = []

        # Act, Assert
        with pytest.raises(FileExistsError):
            make_keys(config, _recipe(calls))
        assert calls == []

    def test_an_incomplete_set_is_not_installed(self, tmp_path: Path) -> None:
        """keys.sh can exit 0 with a key missing; that set must never reach rom.dir/keys."""
        # Arrange
        config = _config(tmp_path)

        # Act, Assert
        with pytest.raises(FileNotFoundError, match=r"platform\.pk8"):
            make_keys(config, _recipe([], skip="platform"))
        assert not keys_dir(config).exists()
