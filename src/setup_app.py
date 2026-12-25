import logging
import shutil
from pathlib import Path

from src.apks import cached
from src.config import ROOT, Config


def setup_out(config: Config) -> Path:
    """The staged setup app, mounted into the ROM tree: Android.bp and setup.apk."""
    return config.rom.dir / "setup" / "out"


def setup_apk(config: Config) -> Path:
    """Where the pinned setup APK lands."""
    return setup_out(config) / "setup.apk"


def stage_setup(config: Config) -> Path:
    """Put the pinned setup APK and its Android.bp in setup_out; returns the APK.

    Raises ValueError when the store serves other bytes than the pin.
    """
    # Reason: beside out/, not in it, so Soong only sees the one APK
    apk = cached(config.setup, config.rom.dir / "setup")
    setup_out(config).mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "setup" / "Android.bp", setup_out(config) / "Android.bp")
    shutil.copy(apk, setup_apk(config))
    logging.info("staged %s", config.setup.url)
    return setup_apk(config)
