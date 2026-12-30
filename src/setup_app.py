import logging
import shutil
from pathlib import Path

from src.apks import cached
from src.config import ROOT, Config


def setup_out(config: Config) -> Path:
    """Our staged apps, mounted into the ROM tree: Android.bp, setup.apk and mercury.apk."""
    return config.rom.dir / "setup" / "out"


def setup_apk(config: Config) -> Path:
    """Where the pinned setup APK lands."""
    return setup_out(config) / "setup.apk"


def stage_setup(config: Config) -> Path:
    """Put the pinned setup and Mercury APKs and their Android.bp in setup_out; returns setup's.

    Raises ValueError when the store serves other bytes than a pin.
    """
    # Reason: beside out/, not in it, so Soong only sees these APKs
    apk = cached(config.setup, config.rom.dir / "setup")
    mercury = cached(config.mercury, config.rom.dir / "setup")
    setup_out(config).mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "setup" / "Android.bp", setup_out(config) / "Android.bp")
    shutil.copy(apk, setup_apk(config))
    shutil.copy(mercury, setup_out(config) / "mercury.apk")
    logging.info("staged %s and %s", config.setup.url, config.mercury.url)
    return setup_apk(config)
