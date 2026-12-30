"""The files that let F-Droid update apps silently: malformed or off, they only show on a built phone."""

import hashlib
import xml.etree.ElementTree as ET  # nosec B405  # parses our own files only

from pydantic import BaseModel, TypeAdapter

from src.config import ROOT

ETC = ROOT / "vendor" / "otium" / "etc"
# Reason: the contract with setup, which pins the same repo: otiumRepoFingerprint in its cfg.yml
OTIUM_REPO_FINGERPRINT = (
    "46EA4FDB84D9E6B2E2F107E0BFE55C4776E258599789B20341D4911E9FBB320B"
)


class PresetRepo(BaseModel, extra="forbid"):
    """An additional_repos.json entry; F-Droid drops the whole file on an unknown or missing field."""

    name: str
    address: str
    mirrors: list[str] = []
    description: str
    certificate: str
    enabled: bool


def test_our_repo_is_preset_with_its_certificate() -> None:
    """F-Droid gets our repo, enabled, with the full certificate behind the fingerprint setup pins."""
    # arrange
    repos = TypeAdapter(list[PresetRepo])
    # act
    [repo] = repos.validate_json((ETC / "additional_repos.json").read_text())
    # assert
    fingerprint = hashlib.sha256(bytes.fromhex(repo.certificate)).hexdigest()
    actual = (repo.address, repo.enabled, fingerprint.upper())
    assert actual == ("https://fdroid.otium.run/repo", True, OTIUM_REPO_FINGERPRINT)


def test_setup_gets_exactly_three_privileged_permissions() -> None:
    """Installing apps, secure settings and another app's language, nothing else, for setup alone."""
    # arrange
    path = ETC / "privapp-permissions-run.otium.setup.xml"
    # act
    root = ET.parse(path).getroot()  # noqa: S314  # nosec B314  # our own file
    # assert
    actual = {
        app.get("package"): [p.get("name") for p in app]
        for app in root.findall("privapp-permissions")
    }
    assert actual == {
        "run.otium.setup": [
            "android.permission.INSTALL_PACKAGES",
            "android.permission.WRITE_SECURE_SETTINGS",
            "android.permission.CHANGE_CONFIGURATION",
        ]
    }


def test_our_apps_update_quietly_and_setup_may_change_the_language() -> None:
    """Without the first lines F-Droid asks before each update; without the last, picking a language crashes setup."""
    # arrange
    path = ETC / "sysconfig-run.otium.setup.xml"
    # act
    root = ET.parse(path).getroot()  # noqa: S314  # nosec B314  # our own file
    # assert
    actual = (root.tag, [(e.tag, e.attrib) for e in root])
    owned = [
        ("update-ownership", {"package": app, "installer": "org.fdroid.fdroid"})
        for app in ("run.otium.setup", "run.otium.mercury")
    ]
    language = ("hidden-api-whitelisted-app", {"package": "run.otium.setup"})
    assert actual == ("config", [*owned, language])
