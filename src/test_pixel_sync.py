import os
from pathlib import Path

import pytest

from src.test_hooks import _hook

KERNEL = "out-kernel/google/gs-6.1"
FAKE_REPO = """#!/usr/bin/env bash
[ -f .repo/repo/main.py ] || { echo "would init the Android tree" >&2; exit 1; }
echo "$PWD $*" >> "$REPO_CALLS"
"""


def _fake_repo(top: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A synced Android tree with Lineage's phone settings, and a `repo` on PATH that notes its calls in top/calls."""
    (top / ".repo" / "repo").mkdir(parents=True)
    (top / ".repo" / "repo" / "main.py").touch()
    telephony = top / "vendor" / "lineage" / "config" / "telephony.mk"
    telephony.parent.mkdir(parents=True)
    telephony.touch()
    repo = top / "bin" / "repo"
    repo.parent.mkdir()
    repo.write_text(FAKE_REPO)
    repo.chmod(0o755)
    monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
    monkeypatch.setenv("REPO_CALLS", str(top / "calls"))


class TestPixelKernelSync:
    """before.sh makes breakfast's sync of the Pixels' kernel tree shallow."""

    def test_inits_the_kernel_tree_shallow(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """In its own repo client, and the same again when the tree is already there."""
        # arrange
        _fake_repo(tmp_path, monkeypatch)
        # act
        _hook(tmp_path, "devices/before.sh", "lineage-24.0")
        _hook(tmp_path, "devices/before.sh", "lineage-24.0")
        # assert
        actual = (
            (tmp_path / "calls").read_text().splitlines(),
            (tmp_path / KERNEL / ".out-dir").exists(),
            (tmp_path / KERNEL / ".repo" / "repo" / "repo").exists(),
        )
        init = (
            f"{tmp_path / KERNEL} init --depth=1 -b lineage-24.0 "
            "-u https://github.com/LineageOS/android_kernel_google_gs-6.1_manifest.git"
        )
        assert actual == ([init, init], True, False)

    @pytest.mark.parametrize("finished", [True, False])
    def test_keeps_only_a_finished_kernel_download(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, finished: bool
    ) -> None:
        """A download that broke off looks unshallowed by hand to repo, which then fetches all history."""
        # arrange
        _fake_repo(tmp_path, monkeypatch)
        client = tmp_path / KERNEL / ".repo"
        gki = client / "projects" / "common" / "gki.git"
        objects = client / "project-objects" / "kernel" / "common.git"
        for folder in (client / "repo", gki, objects):
            folder.mkdir(parents=True)
        (client / "repo" / "main.py").touch()
        if finished:
            (gki / "shallow").touch()
        # act
        _hook(tmp_path, "devices/before.sh", "lineage-24.0")
        # assert
        assert (gki.exists(), objects.exists()) == (finished, finished)

    def test_breakfast_skips_googles_prebuilt_kernel(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Half a GB we'd download only for pre-build.sh to replace it."""
        # arrange
        _fake_repo(tmp_path, monkeypatch)
        # act
        _hook(tmp_path, "devices/before.sh", "lineage-24.0")
        # assert
        actual = (tmp_path / KERNEL / "user.bazelrc").read_text()
        assert actual == "build --nouse_prebuilt_kernel\n"
