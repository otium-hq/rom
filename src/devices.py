import logging
from collections import deque
from pathlib import Path

from src.config import Config
from src.kernel import Runner
from src.keys import keys_dir
from src.rom import branch_dir, builder_env, builder_mounts, docker_run, run_builder

LOG_LINES = 100


def device_command(config: Config) -> list[str]:
    """The builder's `docker run` for rom.devices: flashable zips, rooted and signed."""
    rom = config.rom
    mounts = builder_mounts(config, "devices")
    # Reason: Lineage's common.mk includes vendor/lineage-priv/keys/keys.mk, which signs every APK and
    # APEX with these keys and vbmeta with avb.pk8; read-only, since the build never writes keys
    mounts[keys_dir(config)] = (
        f"/srv/src/{branch_dir(config)}/vendor/lineage-priv/keys:ro"
    )
    env = {
        **builder_env(config),
        "DEVICE_LIST": ",".join(rom.devices),
        "BUILD_TYPE": rom.device_variant,
        "INCLUDE_PROPRIETARY": "true",
        "CALL_MKA": "true",
        "OTA_URL": rom.ota_url,
        # Reason: keys.mk's WITH_AVB ?= false would leave vbmeta unverified; a relocked phone needs it
        "WITH_AVB": "true",
        # Reason: each night adds a multi-GB zip per device; keep a few so the build host doesn't fill
        "DELETE_OLD_ZIPS": "3",
    }
    return docker_run(config, mounts, env)


def build_devices(config: Config, run: Runner) -> list[Path]:
    """Build rom.devices in the builder container; returns each device's zip, in rom.devices order.

    Raises FileNotFoundError before building when keys.mk is missing (Lineage would quietly sign
    with test-keys), and after when a device made no zip this run: the builder exits 0 anyway.
    """
    keys_mk = keys_dir(config) / "keys.mk"
    if not keys_mk.exists():
        raise FileNotFoundError(
            f"{keys_mk}: make the keys first (poe keys); builds are always signed"
        )
    # Reason: compared by (path, mtime), not against a start time: file times come from a coarse
    # clock, and a same-day rebuild overwrites the same zip name
    before = {codename: _zips(config, codename) for codename in config.rom.devices}
    run_builder(config, run, device_command(config))
    zips = []
    failed = []
    for codename in config.rom.devices:
        built = [
            z
            for z, mtime in _zips(config, codename).items()
            if before[codename].get(z) != mtime
        ]
        if built:
            zips.append(max(built, key=lambda z: z.stat().st_mtime))
        else:
            failed.append(codename)
            _print_log_end(config, codename)
    if failed:
        raise FileNotFoundError(
            f"{', '.join(failed)} made no zip; see {config.rom.dir}/logs"
        )
    logging.info("built %s", ", ".join(map(str, zips)))
    return zips


def _zips(config: Config, codename: str) -> dict[Path, float]:
    """A device's zips in the output dir, with their mtimes."""
    return {
        z: z.stat().st_mtime
        for z in (config.rom.dir / "zips" / codename).glob(f"lineage-*-{codename}.zip")
    }


def _print_log_end(config: Config, codename: str) -> None:
    """Logs the last LOG_LINES lines of the device's newest build log, if it has one."""
    logs = (config.rom.dir / "logs" / codename).glob("*.log")
    # Reason: a build that died in the sync may have no log of its own; that mustn't hide the real error
    for log in sorted(logs, key=lambda f: f.stat().st_mtime)[-1:]:
        with log.open(errors="replace") as file:
            end = "".join(deque(file, LOG_LINES))
        logging.error("%s failed, the end of %s:\n%s", codename, log, end)
