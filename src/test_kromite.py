"""otium-kromite, run by sh against a fake phone: it writes the browser's settings once, before the first start."""

import json
import os
import subprocess  # nosec B404  # runs our own script against fakes
from pathlib import Path

import pytest

from src.config import ROOT

SCRIPT = ROOT / "vendor" / "otium" / "bin" / "otium-kromite"
SETTINGS = ROOT / "vendor" / "otium" / "etc" / "kromite"
PACKAGE = "org.askanen.kromite"
LABEL_OF_ALL = "u:object_r:system_data_file:s0"
LABEL = "u:object_r:app_data_file:s0:c200,c256,c512,c768"


@pytest.fixture
def apps(tmp_path: Path) -> Path:
    """A phone's /data/data."""
    path = tmp_path / "data"
    path.mkdir()
    return path


def run(tmp_path: Path, apps: Path, installs: str = "", chcon: str = "") -> None:
    """Runs the service; `installs` is an app that gets installed while it watches, `chcon` what that command does."""
    stubs = {
        "inotifyd": f'[ -z "{installs}" ] || {{ mkdir -p {apps}/{installs}; printf "n\\t%s\\t%s\\n" {apps} {installs}; }}',
        "chown": "",
        # Reason: Android labels a new app's folder last, so the first look still finds the label of /data/data
        "stat": f"""case "$2" in
%C) if [ -e {tmp_path}/looked ]; then echo {LABEL}; else touch {tmp_path}/looked; echo {LABEL_OF_ALL}; fi ;;
*) echo 10200:10200 ;;
esac""",
        # Reason: it only knows apps on PackageManager's list, which is written after the folder is made
        "restorecon": "exit 1",
        "chcon": chcon or f'echo "$@" >> {tmp_path}/labelled',
    }
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    for name, body in stubs.items():
        (fake / name).write_text(f"#!/bin/sh\n{body}\n")
        (fake / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    # Reason: our own script
    subprocess.run(  # noqa: S603
        ["/bin/sh", str(SCRIPT), str(apps), str(SETTINGS)],
        env=env,
        check=not chcon,
    )


def test_a_newly_installed_browser_gets_our_settings(
    tmp_path: Path, apps: Path
) -> None:
    """Without them it forgets history and tabs, and tells websites a made-up time zone."""
    # arrange, act
    run(tmp_path, apps, installs=PACKAGE)
    # assert
    profile = apps / PACKAGE / "app_chrome"
    preferences = json.loads((profile / "Default" / "Preferences").read_text())
    assert preferences["history"]["saving_disabled"] is False
    assert (
        preferences["profile"]["default_content_setting_values"]["timezone_override"]
        == 1
    )
    # Reason: on by default, it overrules the time zone above and tells every site the owner reads English
    assert preferences["profile"]["discretion_mode"]["enabled"] is False
    state = json.loads((profile / "Local State").read_text())
    assert state["dns_over_https"]["mode"] == "off"
    # Reason: off by default, and then a tapped email, text or map link does nothing at all, and neither does a new passkey
    assert state["browser"]["enabled_labs_experiments"] == [
        "AllowExternalIntentRequests@1",
        "WebAuthenticationAndroidPasskey@1",
    ]
    first_run = apps / PACKAGE / "shared_prefs" / f"{PACKAGE}_preferences.xml"
    assert 'name="first_run_flow" value="true"' in first_run.read_text()
    # Reason: with any other label the browser can't save a thing
    home = apps / PACKAGE
    assert (tmp_path / "labelled").read_text() == (
        f"-R {LABEL} {home}/shared_prefs {home}/app_chrome.new\n"
    )


def test_a_browser_in_use_is_left_alone(tmp_path: Path, apps: Path) -> None:
    """The owner's own settings and history survive every restart of the phone."""
    # arrange
    own = apps / PACKAGE / "app_chrome" / "Default" / "Preferences"
    own.parent.mkdir(parents=True)
    own.write_text("the owner's")
    # act
    run(tmp_path, apps, installs=PACKAGE)
    # assert
    assert own.read_text() == "the owner's"
    assert not (apps / PACKAGE / "shared_prefs").exists()


def test_other_apps_are_left_alone(tmp_path: Path, apps: Path) -> None:
    """Only the browser is written to."""
    # arrange, act
    run(tmp_path, apps, installs="org.example.app")
    # assert
    assert list((apps / "org.example.app").iterdir()) == []


def test_a_power_cut_halfway_is_made_up_for(tmp_path: Path, apps: Path) -> None:
    """Half-written settings look like a browser in use, and belong to root: it couldn't start, ever."""
    # arrange
    run(tmp_path, apps, installs=PACKAGE, chcon="kill $PPID")
    assert not (apps / PACKAGE / "app_chrome").exists()
    # act
    run(tmp_path, apps)
    # assert
    profile = apps / PACKAGE / "app_chrome"
    assert (profile / "Default" / "Preferences").exists()
    assert (profile / "Local State").exists()
    assert sorted(p.name for p in (apps / PACKAGE).iterdir()) == [
        "app_chrome",
        "shared_prefs",
    ]
