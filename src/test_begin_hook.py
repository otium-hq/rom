import os
from pathlib import Path

import pytest

from src.test_hooks import _git, _hook
from src.test_pixel_hooks import PLATFORM, _pixel_tree

# Reason: the real one runs the command in each project of the client it's called from
FAKE_REPO = """#!/usr/bin/env bash
[ "$1 $2 $3" = "forall --ignore-missing -c" ] || exit 1
while read -r project; do (cd "$project" && bash -c "$4"); done < .repo/project.list
"""


class TestBeginHook:
    """begin.sh runs before the builder's sync, which refuses a project with our edits still in it."""

    @pytest.fixture(autouse=True)
    def builder(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """What the builder has before a sync: `repo`, and where the sources are."""
        repo = tmp_path / "bin" / "repo"
        repo.parent.mkdir()
        repo.write_text(FAKE_REPO)
        repo.chmod(0o755)
        monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
        monkeypatch.setenv("SRC_DIR", str(tmp_path / "src"))

    def test_cleans_up_after_a_killed_build(self, tmp_path: Path) -> None:
        """A killed container ran no other hook, and what it left would stop every later build."""
        # arrange
        top = tmp_path / "src" / "LINEAGE_24_0"
        gki = _pixel_tree(top)
        for tree, project in ((top, "kernels"), (top / PLATFORM, "common/gki")):
            (tree / ".repo").mkdir()
            (tree / ".repo" / "project.list").write_text(f"{project}\n")
        _hook(top, "devices/pre-build.sh", "shiba", "lineage-24.0")
        # act
        _hook(top, "begin.sh")
        # assert
        actual = [
            _git(tree, "status", "--porcelain", "--ignored")
            for tree in (gki, top / "kernels")
        ]
        assert actual == ["", ""]

    def test_the_first_build_has_nothing_to_clean(self, tmp_path: Path) -> None:
        """The builder stops when this hook fails, so an empty disk must be fine."""
        # arrange
        (tmp_path / "src").mkdir()
        # act, assert
        _hook(tmp_path, "begin.sh")
