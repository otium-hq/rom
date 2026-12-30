import time
from typing import Final

from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.conftest import adb_shell
from src.apks import cached
from tests.e2e.phone import install_apk

# Reason: the allowlister reacts to PackageManager's commit (~0.3 s on the emulator); 10 s is ample
ALLOWLIST_TIMEOUT_S: Final = 10


class TestBoot:
    """The built image boots in the emulator and carries our product layer."""

    def test_boot_completes(self, emulator: DockerContainer) -> None:
        """Android reports boot completed."""
        # arrange / act: the fixture boots the image
        # assert
        assert adb_shell(emulator, "getprop", "sys.boot_completed") == "1"

    def test_the_phone_is_online(self, emulator: DockerContainer) -> None:
        """Wi-Fi comes up and reaches the host; without it every push test fails, minutes later."""
        # arrange / act: the fixture boots the image; Wi-Fi joins some seconds after boot
        # assert
        adb_shell(
            emulator,
            "timeout 60 sh -c 'until ping -c 1 -W 1 10.0.2.2; do sleep 1; done'",
        )

    def test_product_layer_is_in_the_image(
        self, emulator: DockerContainer, config: Config
    ) -> None:
        """vendor/<product> made it into the build."""
        # arrange / act: the fixture boots the image
        # assert
        assert adb_shell(emulator, "getprop", "ro.rom.product") == config.product

    def test_kernelsu_is_built_into_the_kernel(self, emulator: DockerContainer) -> None:
        """Root ships in the kernel, so every OTA carries it."""
        # arrange / act: the fixture boots the image
        # assert
        assert "CONFIG_KSU=y" in adb_shell(emulator, "zcat /proc/config.gz")

    def test_microg_is_installed(self, emulator: DockerContainer) -> None:
        """microG's GmsCore stands in for Google Play services."""
        # arrange / act: the fixture boots the image
        # assert
        assert adb_shell(emulator, "pm", "path", "com.google.android.gms").startswith(
            "package:"
        )

    def test_push_apps_may_run_in_doze(
        self, emulator: DockerContainer, config: Config
    ) -> None:
        """A push app installed after setup lands on Doze's allowlist, so its background network stays up.

        Reason: sysconfig allow-in-power-save only covers system apps (DeviceIdleController resolves it
        with MATCH_SYSTEM_ONLY), and ours come from F-Droid; ntfy stands in for the list.
        """
        # arrange
        ntfy = next(a for a in config.e2e.apks if "run.otium.ntfy" in a.url)
        install_apk(emulator, cached(ntfy, config.e2e.apk_cache))
        uid = adb_shell(
            emulator, "pm", "list", "packages", "-U", "run.otium.ntfy"
        ).split("uid:")[1]
        deadline = time.monotonic() + ALLOWLIST_TIMEOUT_S
        # act
        while "run.otium.ntfy" not in adb_shell(
            emulator, "dumpsys", "deviceidle", "whitelist"
        ):
            assert time.monotonic() < deadline, "ntfy never reached the Doze allowlist"
            time.sleep(1)
        policy = adb_shell(emulator, "dumpsys", "netpolicy")
        # assert
        blocked = next(line for line in policy.splitlines() if f"UID={uid} " in line)
        assert "effective=NONE" in blocked, blocked

    def test_lineage_setup_wizard_is_gone_and_the_phone_is_provisioned(
        self, emulator: DockerContainer
    ) -> None:
        """otium-setup is OTIUM's first-boot wizard, so Lineage's isn't shipped; AOSP Provision marks setup done.

        Reason: Lineage's wizard overrides Provision, so dropping it brings Provision back.
        """
        # arrange
        expected = ("", "1", "1")
        # act
        actual = (
            adb_shell(emulator, "pm", "list", "packages", "org.lineageos.setupwizard"),
            adb_shell(emulator, "settings", "get", "global", "device_provisioned"),
            adb_shell(emulator, "settings", "get", "secure", "user_setup_complete"),
        )
        # assert
        assert actual == expected

    def test_nobody_gets_two_of_the_same_app(self, emulator: DockerContainer) -> None:
        """Lineage's calendar, gallery, browser and music stay out; setup installs ours."""
        # arrange
        doubles = {
            "org.lineageos.etar",
            "org.lineageos.glimpse",
            "org.lineageos.jelly",
            "org.lineageos.twelve",
        }
        # act
        installed = set(
            adb_shell(emulator, "pm", "list", "packages")
            .replace("package:", "")
            .split()
        )
        # assert
        assert "com.android.settings" in installed
        assert installed & doubles == set()

    def test_otium_settings_is_root_owned_and_read_only(
        self, emulator: DockerContainer
    ) -> None:
        """otium-settings ships in system_ext, root-owned and read-only; phone sudo calls it as root."""
        # arrange
        # Reason: fs_config gives system_ext/bin/* root:shell 0755
        expected = "root shell 755"
        # act
        actual = adb_shell(
            emulator, "stat", "-c", "'%U %G %a'", "/system_ext/bin/otium-settings"
        )
        # assert
        assert actual.strip() == expected

    def test_pid_namespaces_are_on(self, emulator: DockerContainer) -> None:
        """openclaw's node host needs /proc/self/ns/pid, which stock GKI leaves out."""
        # arrange
        expected = "CONFIG_PID_NS=y"
        # act
        config = adb_shell(emulator, "zcat /proc/config.gz")
        # assert
        assert expected in config.splitlines()

    def test_node_runs_on_the_device(self, emulator: DockerContainer) -> None:
        """The ROM's bionic Node runs, with getuid (openclaw's fs-safe needs it)."""
        # arrange
        # Reason: adb shell is uid 2000 even on eng; any number proves getuid exists
        expected = "android number"
        # act
        actual = adb_shell(
            emulator,
            "/system_ext/bin/node",
            "-p",
            "'process.platform + \" \" + typeof process.getuid()'",
        )
        # assert
        assert actual == expected

    def test_the_bundle_installer_is_running(self, emulator: DockerContainer) -> None:
        """otium_openclaw_install polls setup's staging dir from boot on."""
        # arrange
        expected = "running"
        # act
        actual = adb_shell(emulator, "getprop", "init.svc.otium_openclaw_install")
        # assert
        assert actual == expected

    def test_phone_sudo_state_is_out_of_apps_reach(
        self, emulator: DockerContainer
    ) -> None:
        """setup and every other app uid can't read or swap what root runs; the shell uid stands in.

        Reason: Lineage's init forces ro.debuggable=0 (SafetyNet props), so there's no adb root to
        look inside; the denial is what an app sees, and it's the property that matters.
        """
        # arrange
        expected = "Permission denied"
        # act
        result = emulator.exec(["adb", "shell", "ls", "/data/adb/otium/openclaw"])
        # assert
        assert expected in result.output.decode()

    def test_otium_theme_fonts_are_installed(self, emulator: DockerContainer) -> None:
        """The product image carries Exo 2, Fraunces, Fira Code and Twemoji in /product/fonts."""
        # arrange
        expected = {
            "Exo2-Regular.ttf",
            "Exo2-Italic.ttf",
            "OtiumFraunces-Regular.ttf",
            "Fraunces-Italic.ttf",
            "FiraCode-Regular.ttf",
            "TwemojiMozilla.ttf",
        }
        # act
        installed = set(adb_shell(emulator, "ls", "/product/fonts").splitlines())
        # assert
        assert expected <= installed, sorted(expected - installed)

    def test_otium_theme_fonts_are_the_active_fonts(
        self, emulator: DockerContainer
    ) -> None:
        """fonts_customization.xml defines our families and Twemoji before platform emoji."""
        # arrange
        # act
        exo = adb_shell(emulator, "cmd", "font", "dump", "exo-2")
        dump = adb_shell(emulator, "cmd", "font", "dump")
        # assert
        assert "Named Family (exo-2)" in dump, dump
        assert "Named Family (fraunces)" in dump, dump
        assert "Exo2-Regular.ttf" in exo, exo
        # Twemoji is prepended to the emoji fallback, ahead of platform NotoColorEmoji
        assert "TwemojiMozilla.ttf" in exo, exo
        assert exo.index("TwemojiMozilla.ttf") < exo.index("NotoColorEmoji.ttf"), exo

    def test_otium_font_overlay_sets_the_framework_families(
        self, emulator: DockerContainer
    ) -> None:
        """Our static overlay replaces Lineage's and resolves the framework font resources."""
        # arrange
        expected = {
            "config_bodyFontFamily": "exo-2",
            "config_bodyFontFamilyMedium": "exo-2-medium",
            "config_headlineFontFamily": "fraunces",
            "config_headlineFontFamilyMedium": "fraunces-medium",
            "config_clockFontFamily": "fraunces-clock",
        }
        # act
        actual = {
            name: adb_shell(
                emulator,
                "cmd",
                "overlay",
                "lookup",
                "android",
                f"android:string/{name}",
            )
            for name in expected
        }
        # pm path exits 1 when the package is absent, so call adb directly
        lineage_overlay = emulator.exec(
            ["adb", "shell", "pm", "path", "org.lineageos.overlay.font.googlesansflex"]
        )
        # assert
        assert actual == expected
        assert lineage_overlay.output.strip() == b""
