"""Pinned APKs, fetched once into a host cache and checked against their sha256."""

import hashlib
import shutil
import urllib.request
from pathlib import Path

from src.config import ApkConfig


def sha256(path: Path) -> str:
    """Hex sha256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cached(apk: ApkConfig, cache: Path) -> Path:
    """The APK from `cache`, downloading it first if it isn't there.

    Reason: a big APK from a public mirror on every run makes the no-retry gate fail on the mirror's bad
    days (f-droid.org answered 502 for Element X); the sha256 pin makes a cached copy as good as a fresh one.
    """
    path = cache.expanduser() / f"{apk.sha256}.apk"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        assert apk.url.startswith("https://"), apk.url
        # Reason: S310 guards against file: and custom schemes; the assert above allows https only
        response = urllib.request.urlopen(apk.url)  # noqa: S310  # nosec B310
        with response, partial.open("wb") as file:
            shutil.copyfileobj(response, file)
        _check(apk, partial)
        partial.rename(path)
    _check(apk, path)
    return path


def _check(apk: ApkConfig, path: Path) -> None:
    if sha256(path) != apk.sha256:
        raise ValueError(f"{apk.url} doesn't match its pinned sha256")
