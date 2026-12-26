import logging
from pathlib import Path

from src.config import ROOT, Config
from src.kernel import Runner
from src.keys import keys_dir
from src.rom import branch_dir, builder_env, docker_run

TARGET = "rpi5_tv"  # device/rpi5_tv, which breakfast turns into lineage_rpi5_tv
WORK_DIRS = ["src", "ccache", "zips", "logs", "tmp"]


def pi5_image(config: Config) -> Path:
    """The microSD image; hooks/pi5/pre-build.sh writes it."""
    return config.rom.dir / "zips" / TARGET / f"{TARGET}.img"


def pi5_command(config: Config) -> list[str]:
    """The builder's `docker run` for the Raspberry Pi 5 TV: signed, no microG, no root, no phone layer.

    It shares the phones' source tree, ccache and out dir. Its manifest replaces theirs, so the sync before
    each build swaps the few repos that differ.
    """
    tree = f"/srv/src/{branch_dir(config)}"
    mounts = {
        **{config.rom.dir / name: f"/srv/{name}" for name in WORK_DIRS},
        ROOT / "manifests" / "pi5": "/srv/local_manifests",
        ROOT / "hooks" / "pi5": "/srv/userscripts",
        ROOT / "device" / TARGET: f"{tree}/device/otium/{TARGET}:ro",
        keys_dir(config): f"{tree}/vendor/lineage-priv/keys:ro",
    }
    env = {
        **builder_env(config),
        "DEVICE_LIST": TARGET,
        "BUILD_TYPE": config.rom.device_variant,
        "WITH_GMS": "false",
        # Reason: TheMuppets has no blobs for the Pi
        "INCLUDE_PROPRIETARY": "false",
        # Reason: the Pi has no recovery to flash a zip with; hooks/pi5/pre-build.sh builds its image
        "CALL_MKA": "false",
    }
    return docker_run(config, mounts, env)


def build_pi5(config: Config, run: Runner) -> Path:
    """Build the Raspberry Pi 5 TV's microSD image in the builder container; returns it.

    Raises FileNotFoundError before building when keys.mk is missing (Lineage would quietly sign with
    test-keys), and after when there's no image: the builder's exit code proves nothing.
    """
    keys_mk = keys_dir(config) / "keys.mk"
    if not keys_mk.exists():
        raise FileNotFoundError(
            f"{keys_mk}: make the keys first (poe keys); builds are always signed"
        )
    for name in WORK_DIRS:
        (config.rom.dir / name).mkdir(parents=True, exist_ok=True)
    image = pi5_image(config)
    image.unlink(missing_ok=True)
    run(pi5_command(config))
    if not image.exists():
        raise FileNotFoundError(f"no image at {image}; see {config.rom.dir}/logs")
    logging.info("built %s", image)
    return image
