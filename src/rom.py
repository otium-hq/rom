import logging
import os
import re
from pathlib import Path

from src.config import ROOT, Config
from src.kernel import Runner, kernel_out
from src.node import node_binary, node_out

BUILDER_NAME = "rom-build"


def image_path(config: Config) -> Path:
    """Where the emulator image zip lands; hooks/emulator/pre-build.sh writes it."""
    return config.rom.dir / "zips" / config.rom.target / f"{config.rom.target}.zip"


def builder_command(config: Config) -> list[str]:
    """The `docker run` for the builder: our manifests, hooks and vendor layer over upstream."""
    rom = config.rom
    # Reason: mirrors the builder's own branch_dir (new_build.sh), so vendor/extra lands in its tree
    branch_dir = re.sub(r"[^0-9A-Za-z]", "_", rom.branch).upper()
    mounts = {
        rom.dir / "src": "/srv/src",
        rom.dir / "ccache": "/srv/ccache",
        rom.dir / "zips": "/srv/zips",
        rom.dir / "logs": "/srv/logs",
        rom.dir / "tmp": "/srv/tmp",
        ROOT / "manifests": "/srv/local_manifests",
        ROOT / "hooks" / "emulator": "/srv/userscripts",
        # Reason: Lineage's common.mk inherits vendor/extra/product.mk, so our layer needs no upstream edit
        ROOT / "vendor" / config.product: f"/srv/src/{branch_dir}/vendor/extra:ro",
        # Reason: beside vendor/extra, not in it: a read-only mount can't hold another mount point
        node_out(config): f"/srv/src/{branch_dir}/vendor/otium-node:ro",
    }
    kernel = kernel_out(config)
    if (kernel / f"kernel-{config.kernel.kernel_use}").exists():
        # Reason: goldfish's KERNEL_ARTIFACTS_PATH is fixed (:=), so our kernel replaces it by mount
        prebuilt = f"prebuilts/qemu-kernel/x86_64/{config.kernel.kernel_use}"
        mounts[kernel] = f"/srv/src/{branch_dir}/{prebuilt}:ro"
    env = {
        "BRANCH_NAME": rom.branch,
        "DEVICE_LIST": rom.target,
        "BUILD_TYPE": rom.variant,
        "WITH_GMS": str(rom.with_gms).lower(),
        # Reason: TheMuppets has no blobs for the emulator
        "INCLUDE_PROPRIETARY": "false",
        "MKA_JOBS": str(rom.jobs),
        # Reason: googlesource throttles (429) bigger syncs
        "SYNC_JOBS": "4",
        "RETRY_FETCHES": "10",
        # Reason: the emulator isn't flashable, so hooks/emulator/pre-build.sh builds its image instead of bacon
        "CALL_MKA": "false",
        "CLEAN_AFTER_BUILD": "false",
        "CRONTAB_TIME": "now",
        # Reason: the builder runs as root; hooks hand outputs back so the next run can clear them
        "HOST_UID": str(os.getuid()),
    }
    cmd = ["docker", "run", "--rm", "--name", BUILDER_NAME]
    cmd += ["--memory", rom.memory, "--memory-swap", rom.memory_swap]
    for host, container in mounts.items():
        cmd += ["-v", f"{host}:{container}"]
    for key, value in env.items():
        cmd += ["-e", f"{key}={value}"]
    return [*cmd, rom.image]


def build_rom(config: Config, run: Runner) -> Path:
    """Build the ROM in the builder container, pausing heavy containers around it.

    Returns the image zip. Raises FileNotFoundError when the build made none:
    the builder exits 0 even when a hook fails, so its exit code proves nothing.
    """
    for arch in config.node.arches:
        node = node_binary(config, arch)
        if not node.exists():
            raise FileNotFoundError(
                f"{node}: run the node stage first; the ROM ships it"
            )
    for name in ["src", "ccache", "zips", "logs", "tmp"]:
        (config.rom.dir / name).mkdir(parents=True, exist_ok=True)
    image = image_path(config)
    image.unlink(missing_ok=True)
    for name in config.rom.pause:
        run(["docker", "stop", name])
    try:
        run(builder_command(config))
    finally:
        for name in config.rom.pause:
            run(["docker", "start", name])
    if not image.exists():
        raise FileNotFoundError(f"no image at {image}; see {config.rom.dir}/logs")
    logging.info("built %s", image)
    return image
