import logging
import os
import re
import shutil
from pathlib import Path
from typing import Final

from src.config import ROOT, Config
from src.kernel import Runner
from src.rom import branch_dir

KEYS_BUILDER_NAME: Final = "rom-keys"


def keys_dir(config: Config) -> Path:
    """Our signing keys on the build host, made once by make_keys."""
    return config.rom.dir / "keys"


def make_keys(config: Config, run: Runner) -> Path:
    """Make the signing keys once, with Lineage's lineage-priv-template, into keys_dir.

    Raises FileExistsError, before running anything, when keys_dir exists: phones trust the first
    keys forever. Raises FileNotFoundError when the run left a key out; nothing is installed then.
    """
    keys = keys_dir(config)
    if keys.exists():
        raise FileExistsError(
            f"{keys} exists; signing keys are made once, never replaced"
        )
    # Reason: made beside keys_dir and renamed in only when complete, so the devices stage never
    # signs with a partial set; a failed run's leftovers never signed anything, so they go
    new = config.rom.dir / "keys.new"
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    run(_command(config, new))
    missing = [name for name in _expected(config, new) if _empty(new / name)]
    if missing:
        raise FileNotFoundError(
            f"keys.sh left out {', '.join(missing)}; see the job log"
        )
    new.rename(keys)
    logging.info("made signing keys in %s", keys)
    return keys


def _command(config: Config, new: Path) -> list[str]:
    """The keys recipe's `docker run`: the builder image, with `new` at vendor/lineage-priv/keys."""
    tree = f"/srv/src/{branch_dir(config)}"
    return [
        "docker", "run", "--rm", "--name", KEYS_BUILDER_NAME,
        "-v", f"{config.rom.dir / 'src'}:/srv/src",
        "-v", f"{new}:{tree}/vendor/lineage-priv/keys",
        "-v", f"{ROOT / 'keys'}:/recipe:ro",
        "-e", f"TREE={tree}",
        "-e", f"SUBJECT={config.rom.keys_subject}",
        # Reason: the recipe runs as root; it hands the keys to the runner, who owns /srv/rom
        "-e", f"HOST_UID={os.getuid()}",
        "--entrypoint", "/recipe/make.sh",
        config.rom.image,
    ]  # fmt: skip


def _expected(config: Config, keys: Path) -> list[str]:
    """Every file keys.sh makes: AVB's key and its public half, AOSP's keys, the APEX overrides."""
    security = (
        config.rom.dir
        / "src"
        / branch_dir(config)
        / "build/make/target/product/security"
    )
    # Reason: the same grep keys.sh runs over keys.mk to find the APEX keys it makes
    overrides = re.findall(r":(.*override)", (keys / "keys.mk").read_text())
    names = sorted({"avb", *(p.stem for p in security.glob("*.pk8")), *overrides})
    pairs = [f"{name}{ext}" for name in names for ext in (".pk8", ".x509.pem")]
    return ["avb_custom_key.bin", *pairs]


def _empty(path: Path) -> bool:
    return not path.is_file() or path.stat().st_size == 0
