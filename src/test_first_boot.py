"""The first-boot scripts, run by sh against fake Android commands."""

import os
import subprocess  # nosec B404  # runs our own scripts against fakes
from pathlib import Path

from src.config import ROOT

BIN = ROOT / "vendor" / "otium" / "bin"


class FakePhone:
    """Android's commands as stubs on PATH, which log each call and answer from `answers`."""

    def __init__(self, tmp_path: Path, answers: str = "") -> None:
        """`answers` is shell code that sees the call as $call and may print or exit."""
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.calls = tmp_path / "calls"
        for name in ["cmd", "am", "log", "getprop", "sleep"]:
            stub = self.bin / name
            stub.write_text(
                f'#!/bin/sh\ncall="{name} $*"\necho "$call" >> {self.calls}\n{answers}\n'
            )
            stub.chmod(0o755)

    def run(self, script: str, *args: str) -> list[str]:
        """Run one of our scripts; returns the calls it made this time, sleeps left out."""
        self.calls.write_text("")
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}"}
        # Reason: our own script; a give-up exits non-zero by design
        subprocess.run(  # noqa: S603
            ["/bin/sh", str(BIN / script), *args], env=env, check=False
        )
        calls = self.calls.read_text().splitlines()
        return [c for c in calls if not c.startswith("sleep")]


class TestFdroidFirstStart:
    """otium-fdroid allows F-Droid to install apps and starts it, once per phone."""

    def test_runs_once(self, tmp_path: Path) -> None:
        """A second boot leaves F-Droid alone, so the owner's own choices stay."""
        # arrange
        phone = FakePhone(tmp_path)
        # act
        first = phone.run("otium-fdroid", str(tmp_path))
        second = phone.run("otium-fdroid", str(tmp_path))
        # assert
        assert first == [
            "cmd appops set org.fdroid.fdroid REQUEST_INSTALL_PACKAGES allow",
            "am start -n org.fdroid.fdroid/org.fdroid.ui.repositories.UpdateRepoActivity"
            " -a org.fdroid.action.UPDATE_REPOS",
        ]
        assert second == []

    def test_retries_while_the_phone_is_still_locked(self, tmp_path: Path) -> None:
        """Boot completes just before the phone unlocks; until then Android can't find the activity."""
        # arrange
        phone = FakePhone(
            tmp_path,
            f'case "$call" in am*) [ "$(grep -c ^am {tmp_path}/calls)" = 3 ] ;; esac',
        )
        # act
        first = phone.run("otium-fdroid", str(tmp_path))
        second = phone.run("otium-fdroid", str(tmp_path))
        # assert
        assert [c.split()[0] for c in first] == ["cmd", "am", "am", "am"]
        assert second == []

    def test_gives_up_until_the_next_boot(self, tmp_path: Path) -> None:
        """F-Droid schedules nothing until it has run, so a failure can't count as done."""
        # arrange
        phone = FakePhone(
            tmp_path, 'case "$call" in am*) echo "does not exist"; exit 1 ;; esac'
        )
        # act
        phone.run("otium-fdroid", str(tmp_path))
        second = phone.run("otium-fdroid", str(tmp_path))
        # assert
        assert [c.split()[0] for c in second] == ["cmd", *["am"] * 60, "log"]
        assert "does not exist" in second[-1]


SET_OWNER = "cmd device_policy set-device-owner run.otium.setup/.AdminReceiver"
OPEN_SETUP = "am start -n run.otium.setup/.MainActivity"
ALLOW_COVER = "cmd appops set run.otium.setup SYSTEM_ALERT_WINDOW allow"


class TestSetupOwner:
    """otium-setup-owner makes setup the device owner on a new phone and opens it."""

    def test_retries_until_the_account_check_is_done_then_opens_setup(
        self, tmp_path: Path
    ) -> None:
        """Android refuses for some seconds after boot, while it still counts accounts."""
        # arrange
        phone = FakePhone(
            tmp_path,
            f'case "$call" in *set-device-owner*) [ "$(grep -c set-device {tmp_path}/calls)" = 3 ] ;; esac',
        )
        # act
        calls = phone.run("otium-setup-owner")
        # assert
        assert calls.count(SET_OWNER) == 3
        assert calls[-1] == OPEN_SETUP

    def test_a_power_cut_cannot_leave_setup_without_its_cover(
        self, tmp_path: Path
    ) -> None:
        """Later boots stop at the owner check, so whatever comes after making the owner may never happen."""
        # arrange
        phone = FakePhone(tmp_path)
        # act
        calls = phone.run("otium-setup-owner")
        # assert
        assert calls.index(ALLOW_COVER) < calls.index(SET_OWNER)

    def test_leaves_a_phone_with_an_owner_alone(self, tmp_path: Path) -> None:
        """On every later boot setup neither pops up nor gets set again."""
        # arrange
        phone = FakePhone(
            tmp_path,
            'case "$call" in *list-owners) echo "User 0: admin=run.otium.setup/.AdminReceiver,DeviceOwner" ;; esac',
        )
        # act
        calls = phone.run("otium-setup-owner")
        # assert
        assert SET_OWNER not in calls
        assert OPEN_SETUP not in calls

    def test_gives_up_with_androids_reason(self, tmp_path: Path) -> None:
        """A phone that already has accounts can't get an owner; the log says so and setup stays shut."""
        # arrange
        phone = FakePhone(
            tmp_path,
            'case "$call" in *set-device-owner*) echo "already some accounts"; exit 1 ;; esac',
        )
        # act
        calls = phone.run("otium-setup-owner")
        # assert
        assert calls.count(SET_OWNER) == 60
        assert calls[-1].startswith("log -p e -t otium-setup-owner gave up")
        assert "already some accounts" in calls[-1]
        assert OPEN_SETUP not in calls
