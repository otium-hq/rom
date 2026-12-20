import logging
import os
import shutil
from collections.abc import Callable
from pathlib import Path

from src.config import ROOT, Config

Runner = Callable[[list[str]], None]

KERNEL_BUILDER_NAME = "rom-kernel"


def kernel_out(config: Config) -> Path:
    """The kernel build's output, laid out like prebuilts/qemu-kernel/<arch>/<ver>."""
    return config.rom.dir / "kernel" / "out"


def build_kernel(config: Config, run: Runner) -> Path:
    """Build the emulator kernel with kernel/build.sh; returns its prebuilts-shaped dir.

    Raises FileNotFoundError when the build made no kernel.
    """
    out = kernel_out(config)
    # Reason: a stale kernel must never pass as this build's
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    src = config.rom.dir / "kernel" / "src"
    src.mkdir(parents=True, exist_ok=True)
    run(
        [
            "docker", "run", "--rm", "--name", KERNEL_BUILDER_NAME,
            "-v", f"{src}:/src",
            "-v", f"{out}:/out",
            "-v", f"{ROOT / 'kernel'}:/recipe:ro",
            "-e", f"MANIFEST_BRANCH={config.kernel.manifest_branch}",
            "-e", f"KERNEL_USE={config.kernel.kernel_use}",
            # Reason: the recipe runs as root; it hands /out back so the next run can clear it
            "-e", f"HOST_UID={os.getuid()}",
            config.kernel.image,
            "/recipe/build.sh",
        ]
    )  # fmt: skip
    kernel = out / f"kernel-{config.kernel.kernel_use}"
    if not kernel.exists():
        raise FileNotFoundError(f"no kernel at {kernel}")
    logging.info("built %s", kernel)
    return out
