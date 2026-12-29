import subprocess  # nosec B404  # only for the hooks' failure type
from pathlib import Path

import pytest

from src.test_hooks import KCONFIG, MAKEFILE, _commit, _git, _hook

PLATFORM = "out-kernel/google/gs-6.1"


def _pixel_tree(top: Path, symbol: str = "kernelsu_init") -> Path:
    """A fake tree after a Pixel's breakfast; its build_kernel notes what it saw. Returns the GKI repo."""
    soong = top / "build" / "soong" / "soong_ui.bash"
    soong.parent.mkdir(parents=True)
    soong.write_text(
        "#!/usr/bin/env bash\ncase $2 in\n"
        "TARGET_KERNEL_PLATFORM_SOURCE) echo google/gs-6.1 ;;\n"
        "TARGET_KERNEL_DIR) echo kernels/6.1 ;;\nesac\n"
    )
    soong.chmod(0o755)
    (top / "build" / "envsetup.sh").write_text(f"""build_kernel() {{
    cd {PLATFORM}
    {{
        echo "sync skipped: $SKIP_KERNEL_SYNC"
        cat user.bazelrc
        cat common/gki/drivers/kernelsu/Kbuild
        grep kernelsu common/gki/drivers/Makefile
    }} > ../../../seen
    echo "ffff T {symbol}" > ../../../kernels/6.1/System.map
}}
""")
    (top / "kernels" / "6.1").mkdir(parents=True)
    (top / "kernels" / "6.1" / "boot.img").touch()
    _commit(top / "kernels")
    ksu = top / "vendor" / "otium-src" / "KernelSU-Next"
    (ksu / "kernel").mkdir(parents=True)
    (ksu / "kernel" / "Kbuild").write_text(
        "KSU_VERSION_FALLBACK := 1\nKSU_VERSION_TAG_FALLBACK := v0.0.1\n"
    )
    _commit(ksu)
    _git(ksu, "tag", "v3.4.2")
    gki = top / PLATFORM / "common" / "gki"
    (gki / "drivers").mkdir(parents=True)
    (gki / "drivers" / "Makefile").write_text(MAKEFILE)
    (gki / "drivers" / "Kconfig").write_text(KCONFIG)
    _commit(gki)
    return gki


class TestPixelKernelHook:
    """Pixels boot Google's prebuilt GKI: pre-build.sh builds it from source instead, KernelSU-Next in."""

    def test_rebuilds_the_gki_from_source_with_kernelsu(self, tmp_path: Path) -> None:
        """Lineage's build_kernel sees a real copy of KernelSU-Next that knows its version."""
        # arrange
        _pixel_tree(tmp_path)
        # act
        _hook(tmp_path, "devices/pre-build.sh", "shiba", "lineage-24.0")
        # assert
        # Reason: the manager refuses a kernel older than its own; 30000 + commits is upstream's count
        assert (tmp_path / "seen").read_text().splitlines() == [
            "sync skipped: true",
            "build --nouse_prebuilt_kernel",
            "KSU_VERSION_FALLBACK := 30001",
            "KSU_VERSION_TAG_FALLBACK := v3.4.2",
            "obj-$(CONFIG_KSU) += kernelsu/",
        ]

    def test_stops_when_the_kernel_has_no_root(self, tmp_path: Path) -> None:
        """Kleaf falling back to Google's kernel must not ship a phone without root, or dirty the tree."""
        # arrange
        gki = _pixel_tree(tmp_path, symbol="start_kernel")
        # act
        with pytest.raises(subprocess.CalledProcessError):
            _hook(tmp_path, "devices/pre-build.sh", "shiba", "lineage-24.0")
        # assert
        assert _git(gki, "status", "--porcelain", "--ignored") == ""

    def test_post_build_leaves_a_clean_kernel(self, tmp_path: Path) -> None:
        """The next sync finds both kernel trees untouched, and breakfast builds it as Lineage does."""
        # arrange
        gki = _pixel_tree(tmp_path)
        _hook(tmp_path, "devices/pre-build.sh", "shiba", "lineage-24.0")
        # act
        _hook(tmp_path, "devices/post-build.sh", "shiba", "true", "lineage-24.0")
        # assert
        actual = (
            _git(gki, "status", "--porcelain", "--ignored"),
            _git(tmp_path / "kernels", "status", "--porcelain"),
            (tmp_path / PLATFORM / "user.bazelrc").exists(),
        )
        assert actual == ("", "", False)
