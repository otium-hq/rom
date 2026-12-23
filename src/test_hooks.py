import os
import subprocess  # nosec B404  # runs our own hooks on a throwaway tree
from pathlib import Path

from src.config import ROOT

HOOKS = ROOT / "hooks" / "devices"
KERNEL = "kernel/vendor/dev"
MAKEFILE = "obj-y += base/\n"
KCONFIG = 'menu "Device Drivers"\nsource "drivers/base/Kconfig"\nendmenu\n'


def _git(cwd: Path, *args: str) -> str:
    # Reason: fixed args on a tmp repo, never user input
    return subprocess.run(  # noqa: S603
        ["git", "-C", str(cwd), *args],  # noqa: S607  # nosec B607
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _tree(top: Path) -> Path:
    """A fake Lineage tree: a device kernel in git, KernelSU-Next, and a soong_ui that names the kernel."""
    soong = top / "build" / "soong" / "soong_ui.bash"
    soong.parent.mkdir(parents=True)
    soong.write_text(
        f'#!/usr/bin/env bash\n[ "$*" = "--dumpvar-mode TARGET_KERNEL_SOURCE" ] && echo {KERNEL}\n'
    )
    soong.chmod(0o755)
    (top / "vendor" / "otium-src" / "KernelSU-Next" / "kernel").mkdir(parents=True)
    drivers = top / KERNEL / "drivers"
    drivers.mkdir(parents=True)
    (drivers / "Makefile").write_text(MAKEFILE)
    (drivers / "Kconfig").write_text(KCONFIG)
    kernel = top / KERNEL
    _git(kernel, "init", "-q")
    _git(kernel, "add", ".")
    _git(kernel, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    return drivers


def _hook(top: Path, name: str, *args: str) -> None:
    env = {**os.environ, "ANDROID_BUILD_TOP": str(top)}
    # Reason: our own hook script on a tmp tree
    subprocess.run([str(HOOKS / name), *args], check=True, env=env)  # noqa: S603


class TestKernelSuHook:
    """pre-build.sh puts KernelSU-Next into the device kernel; post-build.sh takes it out."""

    def test_links_kernelsu_into_drivers_once(self, tmp_path: Path) -> None:
        """Run twice (a crashed build, then a rerun), the kernel still sees KernelSU-Next exactly once."""
        # arrange
        drivers = _tree(tmp_path)
        _hook(tmp_path, "pre-build.sh", "dev", "lineage-24.0")
        # act
        _hook(tmp_path, "pre-build.sh", "dev", "lineage-24.0")
        # assert
        actual = (
            (drivers / "kernelsu").resolve(),
            (drivers / "Makefile").read_text().count("obj-$(CONFIG_KSU) += kernelsu/"),
            (drivers / "Kconfig")
            .read_text()
            .count('source "drivers/kernelsu/Kconfig"'),
        )
        expected = (
            (tmp_path / "vendor" / "otium-src" / "KernelSU-Next" / "kernel").resolve(),
            1,
            1,
        )
        assert actual == expected

    def test_kconfig_source_sits_inside_the_menu(self, tmp_path: Path) -> None:
        """KernelSU-Next's Kconfig is sourced before endmenu, so it lands under Device Drivers."""
        # arrange
        drivers = _tree(tmp_path)
        # act
        _hook(tmp_path, "pre-build.sh", "dev", "lineage-24.0")
        # assert
        assert (drivers / "Kconfig").read_text().splitlines()[-2:] == [
            'source "drivers/kernelsu/Kconfig"',
            "endmenu",
        ]

    def test_post_build_leaves_a_clean_kernel(self, tmp_path: Path) -> None:
        """The next night's repo sync finds the kernel exactly as Lineage ships it."""
        # arrange
        _tree(tmp_path)
        _hook(tmp_path, "pre-build.sh", "dev", "lineage-24.0")
        # act
        _hook(tmp_path, "post-build.sh", "dev", "true", "lineage-24.0")
        # assert
        assert _git(tmp_path / KERNEL, "status", "--porcelain", "--ignored") == ""
