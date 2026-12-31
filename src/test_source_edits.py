import os
import subprocess  # nosec B404  # only for the hooks' failure type
from pathlib import Path

import pytest

from src.test_hooks import _hook

INSTALLER = "frameworks/base/services/core/java/com/android/server/pm/PackageInstallerSession.java"
TELEPHONY = "vendor/lineage/config/telephony.mk"
DIALER = "packages/apps/Dialer/AndroidManifest.xml"
VIEW = '                <action android:name="android.intent.action.VIEW" />\n'
# Reason: upstream's own lines. The method also decides who may install without asking, and that has to stay
UPSTREAM = {
    TELEPHONY: "PRODUCT_PRODUCT_PROPERTIES += \\\n    ro.com.android.mobiledata=false\n",
    INSTALLER: """\
                    sendOnPackageInstalled(mContext, statusReceiver, sessionId,
                            isInstallerDeviceOwnerOrAffiliatedProfileOwner(), userId,
                            packageName, returnCode, isPreapproval, message, extras);
        if (isInstallerDeviceOwnerOrAffiliatedProfileOwner()) {
""",
    DIALER: f"""\
            <intent-filter>
{VIEW}                <action android:name="android.intent.action.DIAL" />

                <data android:scheme="tel" />
            </intent-filter>
            <intent-filter>
{VIEW}
                <data android:mimeType="vnd.android.cursor.dir/calls" />
            </intent-filter>
""",
}


def _sources(top: Path) -> None:
    """The files before.sh edits, as upstream ships them."""
    for name, text in UPSTREAM.items():
        (top / name).parent.mkdir(parents=True, exist_ok=True)
        (top / name).write_text(text)


@pytest.mark.parametrize("hook", ["emulator/before.sh", "devices/before.sh"])
class TestSourceEdits:
    """before.sh changes upstream's own lines, for the emulator and for phones."""

    def test_mobile_data_is_on_installs_are_quiet_and_number_links_are_ours(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hook: str
    ) -> None:
        """Only those three lines change, also when it runs again for the next phone."""
        # arrange
        _sources(tmp_path)
        _no_download(tmp_path, monkeypatch)
        # act
        _hook(tmp_path, hook, "lineage-24.0")
        _hook(tmp_path, hook, "lineage-24.0")
        # assert
        data = UPSTREAM[TELEPHONY].replace("false", "true")
        quiet = UPSTREAM[INSTALLER].replace(
            "isInstallerDeviceOwnerOrAffiliatedProfileOwner(), userId", "false, userId"
        )
        ours = UPSTREAM[DIALER].replace(VIEW, "", 1)
        actual = [(tmp_path / name).read_text() for name in UPSTREAM]
        assert actual == [data, quiet, ours]

    def test_the_build_stops_when_android_moved_the_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hook: str
    ) -> None:
        """Otherwise every app setup installs brings its notice back, and only an owner would see it."""
        # arrange
        _sources(tmp_path)
        _no_download(tmp_path, monkeypatch)
        (tmp_path / INSTALLER).write_text(
            "sendInstalled(mContext, isAdmin(), userId);\n"
        )
        # act, assert
        with pytest.raises(subprocess.CalledProcessError):
            _hook(tmp_path, hook, "lineage-24.0")


def _no_download(top: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The phones' hook also fetches a kernel tree; this repo stands in for that."""
    repo = top / "bin" / "repo"
    repo.parent.mkdir()
    repo.write_text("#!/usr/bin/env bash\n")
    repo.chmod(0o755)
    (top / "out-kernel" / "google" / "gs-6.1" / ".repo").mkdir(parents=True)
    monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
