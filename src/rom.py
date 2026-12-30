import logging
import os
import re
from pathlib import Path

from src.config import ROOT, Config
from src.kernel import Runner, kernel_out
from src.node import node_binary, node_out
from src.setup_app import setup_apk, setup_out

BUILDER_NAME = "rom-build"


def image_path(config: Config) -> Path:
    """Where the emulator image zip lands; hooks/emulator/pre-build.sh writes it."""
    return config.rom.dir / "zips" / config.rom.target / f"{config.rom.target}.zip"


def branch_dir(config: Config) -> str:
    """The builder's tree dir for rom.branch, e.g. LINEAGE_24_0."""
    # Reason: mirrors the builder's own branch_dir (new_build.sh), so our mounts land in its tree
    return re.sub(r"[^0-9A-Za-z]", "_", config.rom.branch).upper()


def builder_mounts(config: Config, hooks: str) -> dict[Path, str]:
    """What every builder run mounts: its dirs, our manifests, hooks/<hooks> with begin.sh and the product layer."""
    rom = config.rom
    tree = f"/srv/src/{branch_dir(config)}"
    return {
        rom.dir / "src": "/srv/src",
        rom.dir / "ccache": "/srv/ccache",
        rom.dir / "zips": "/srv/zips",
        rom.dir / "logs": "/srv/logs",
        rom.dir / "tmp": "/srv/tmp",
        ROOT / "manifests": "/srv/local_manifests",
        ROOT / "hooks" / hooks: "/srv/userscripts",
        ROOT / "hooks" / "begin.sh": "/srv/userscripts/begin.sh:ro",
        # Reason: Lineage's common.mk inherits vendor/extra/product.mk, so our layer needs no upstream edit
        ROOT / "vendor" / config.product: f"{tree}/vendor/extra:ro",
        # Reason: beside vendor/extra, not in it: a read-only mount can't hold another mount point
        node_out(config): f"{tree}/vendor/otium-node:ro",
        setup_out(config): f"{tree}/vendor/otium-setup:ro",
    }


def builder_env(config: Config) -> dict[str, str]:
    """What every builder run sets; each stage adds what it builds and how."""
    rom = config.rom
    return {
        "BRANCH_NAME": rom.branch,
        "WITH_GMS": str(rom.with_gms).lower(),
        "MKA_JOBS": str(rom.jobs),
        # Reason: googlesource throttles (429) bigger syncs
        "SYNC_JOBS": "4",
        "RETRY_FETCHES": "10",
        "CLEAN_AFTER_BUILD": "false",
        "CRONTAB_TIME": "now",
        # Reason: the builder runs as root; hooks hand outputs back so the next run can clear them
        "HOST_UID": str(os.getuid()),
    }


def docker_run(
    config: Config, mounts: dict[Path, str], env: dict[str, str]
) -> list[str]:
    """The builder's `docker run` with these mounts and env, RAM capped by rom.memory."""
    rom = config.rom
    cmd = ["docker", "run", "--rm", "--name", BUILDER_NAME]
    cmd += ["--memory", rom.memory, "--memory-swap", rom.memory_swap]
    for host, container in mounts.items():
        cmd += ["-v", f"{host}:{container}"]
    for key, value in env.items():
        cmd += ["-e", f"{key}={value}"]
    return [*cmd, rom.image]


def run_builder(config: Config, run: Runner, cmd: list[str]) -> None:
    """Run a builder command.

    Raises FileNotFoundError, before running anything, when an arch's Node or setup is missing.
    """
    for arch in config.node.arches:
        node = node_binary(config, arch)
        if not node.exists():
            raise FileNotFoundError(
                f"{node}: run the node stage first; the ROM ships it"
            )
    if not setup_apk(config).exists():
        raise FileNotFoundError(f"{setup_apk(config)}: stage setup first")
    for name in ["src", "ccache", "zips", "logs", "tmp"]:
        (config.rom.dir / name).mkdir(parents=True, exist_ok=True)
    run(cmd)


def builder_command(config: Config) -> list[str]:
    """The builder run for the emulator image: test-keys, our kernel over goldfish's prebuilt."""
    rom = config.rom
    mounts = builder_mounts(config, "emulator")
    kernel = kernel_out(config)
    if (kernel / f"kernel-{config.kernel.kernel_use}").exists():
        # Reason: not mounted over goldfish's prebuilt: that's inside an upstream repo, whose first
        # checkout would fail on it. hooks/emulator/pre-build.sh copies it there after the sync
        mounts[kernel] = f"/srv/src/{branch_dir(config)}/vendor/otium-kernel:ro"
    env = {
        **builder_env(config),
        "DEVICE_LIST": rom.target,
        "BUILD_TYPE": rom.variant,
        "KERNEL_USE": config.kernel.kernel_use,
        # Reason: TheMuppets has no blobs for the emulator
        "INCLUDE_PROPRIETARY": "false",
        # Reason: the emulator isn't flashable, so hooks/emulator/pre-build.sh builds its image instead of bacon
        "CALL_MKA": "false",
        # Reason: an eng build leaves out the locks on Android's hidden calls, so an app could pass here and crash on a phone
        "ENABLE_HIDDENAPI_FLAGS": "true",
    }
    return docker_run(config, mounts, env)


def build_rom(config: Config, run: Runner) -> Path:
    """Build the emulator image in the builder container.

    Returns the image zip. Raises FileNotFoundError when the build made none:
    the builder exits 0 even when a hook fails, so its exit code proves nothing.
    """
    image = image_path(config)
    image.unlink(missing_ok=True)
    run_builder(config, run, builder_command(config))
    if not image.exists():
        raise FileNotFoundError(f"no image at {image}; see {config.rom.dir}/logs")
    logging.info("built %s", image)
    return image
