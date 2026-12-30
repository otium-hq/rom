import os
import subprocess  # nosec B404  # runs our own hooks on a throwaway tree
from pathlib import Path

from src.config import ROOT

HOOKS = ROOT / "hooks"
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
        f'#!/usr/bin/env bash\n[ "$*" != "--dumpvar-mode TARGET_KERNEL_SOURCE" ] || echo {KERNEL}\n'
    )
    soong.chmod(0o755)
    (top / "vendor" / "otium-src" / "KernelSU-Next" / "kernel").mkdir(parents=True)
    drivers = top / KERNEL / "drivers"
    drivers.mkdir(parents=True)
    (drivers / "Makefile").write_text(MAKEFILE)
    (drivers / "Kconfig").write_text(KCONFIG)
    _commit(top / KERNEL)
    return drivers


def _commit(repo: Path) -> None:
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")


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
        _hook(tmp_path, "devices/pre-build.sh", "dev", "lineage-24.0")
        # act
        _hook(tmp_path, "devices/pre-build.sh", "dev", "lineage-24.0")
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
        _hook(tmp_path, "devices/pre-build.sh", "dev", "lineage-24.0")
        # assert
        assert (drivers / "Kconfig").read_text().splitlines()[-2:] == [
            'source "drivers/kernelsu/Kconfig"',
            "endmenu",
        ]

    def test_post_build_leaves_a_clean_kernel(self, tmp_path: Path) -> None:
        """The next night's repo sync finds the kernel exactly as Lineage ships it."""
        # arrange
        _tree(tmp_path)
        _hook(tmp_path, "devices/pre-build.sh", "dev", "lineage-24.0")
        # act
        _hook(tmp_path, "devices/post-build.sh", "dev", "true", "lineage-24.0")
        # assert
        assert _git(tmp_path / KERNEL, "status", "--porcelain", "--ignored") == ""


class TestEmulatorKernelHook:
    """pre-build.sh swaps goldfish's prebuilt kernel for ours; post-build.sh puts it back."""

    def test_our_kernel_is_built_in_then_taken_out(self, tmp_path: Path) -> None:
        """The image build sees only our kernel dir, and the next repo sync finds upstream's."""
        # arrange
        prebuilts = tmp_path / "prebuilts" / "qemu-kernel"
        upstream = prebuilts / "x86_64" / "6.12"
        upstream.mkdir(parents=True)
        (upstream / "kernel-6.12").write_text("upstream")
        (upstream / "old.ko").touch()
        _git(prebuilts, "init", "-q")
        _git(prebuilts, "add", ".")
        _git(
            prebuilts, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "b"
        )
        ours = tmp_path / "vendor" / "otium-kernel"
        ours.mkdir(parents=True)
        (ours / "kernel-6.12").write_text("ours")
        soong = tmp_path / "build" / "soong" / "soong_ui.bash"
        soong.parent.mkdir(parents=True)
        # Reason: failing here ends the hook before it writes to /srv/zips
        soong.write_text(f"#!/usr/bin/env bash\ncd {upstream} && cat * && ls\nexit 9\n")
        soong.chmod(0o755)
        env = {
            **os.environ,
            "ANDROID_BUILD_TOP": str(tmp_path),
            "MKA_JOBS": "1",
            "KERNEL_USE": "6.12",
        }
        # act
        build = subprocess.run(  # noqa: S603, PLW1510
            [str(HOOKS / "emulator/pre-build.sh"), "sdk"],
            env=env,
            capture_output=True,
            text=True,
        )
        subprocess.run(  # noqa: S603
            [str(HOOKS / "emulator/post-build.sh"), "sdk"], env=env, check=True
        )
        # assert
        assert (build.returncode, build.stdout) == (9, "ourskernel-6.12\n")
        assert _git(prebuilts, "status", "--porcelain", "--ignored") == ""


class TestMobileDataHook:
    """before.sh flips Lineage's own line: the build refuses the same property twice."""

    def test_mobile_data_is_on_in_the_emulator_and_on_phones(
        self, tmp_path: Path
    ) -> None:
        """Both builds edit Lineage's line in place, and only that line."""
        # arrange
        telephony = tmp_path / "vendor" / "lineage" / "config" / "telephony.mk"
        telephony.parent.mkdir(parents=True)
        lineage = "PRODUCT_PRODUCT_PROPERTIES += \\\n    ro.com.android.mobiledata={}\n"
        # Reason: the phones' hook also fetches a kernel tree; this repo stands in for that download
        repo = tmp_path / "bin" / "repo"
        repo.parent.mkdir()
        repo.write_text("#!/usr/bin/env bash\n")
        repo.chmod(0o755)
        (tmp_path / "out-kernel" / "google" / "gs-6.1" / ".repo").mkdir(parents=True)
        env = {
            **os.environ,
            "ANDROID_BUILD_TOP": str(tmp_path),
            "PATH": f"{repo.parent}:{os.environ['PATH']}",
        }
        actual = []
        # act
        for hook in ["emulator/before.sh", "devices/before.sh"]:
            telephony.write_text(lineage.format("false"))
            subprocess.run(  # noqa: S603
                [str(HOOKS / hook), "lineage-24.0"], env=env, check=True
            )
            actual.append(telephony.read_text())
        # assert
        assert actual == [lineage.format("true")] * 2
