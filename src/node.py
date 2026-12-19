import logging
import os
import shutil
from pathlib import Path

from src.config import ROOT, Config
from src.kernel import Runner

NODE_BUILDER_NAME = "os-node"


def node_out(config: Config) -> Path:
    """The Node.js build's install prefix: bin/node and the rest of `make install`."""
    return config.rom.dir / "node" / "out"


def build_node(config: Config, run: Runner) -> Path:
    """Cross-build Node.js for Android with node/build.sh; returns bin/node.

    Raises FileNotFoundError when the build made no binary.
    """
    node = config.node
    out = node_out(config)
    # Reason: a stale binary must never pass as this build's
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    src = config.rom.dir / "node" / "src"
    src.mkdir(parents=True, exist_ok=True)
    run(
        [
            "docker", "run", "--rm", "--name", NODE_BUILDER_NAME,
            "-v", f"{src}:/src",
            "-v", f"{out}:/out",
            "-v", f"{ROOT / 'node'}:/recipe:ro",
            "-e", f"NODE_VERSION={node.version}",
            "-e", f"NDK={node.ndk}",
            "-e", f"NDK_SHA1={node.ndk_sha1}",
            "-e", f"ANDROID_API={node.android_api}",
            "-e", f"ARCH={node.arch}",
            # Reason: the recipe runs as root; it hands /out back so the next run can clear it
            "-e", f"HOST_UID={os.getuid()}",
            node.image,
            "/recipe/build.sh",
        ]
    )  # fmt: skip
    binary = out / "bin" / "node"
    if not binary.exists():
        raise FileNotFoundError(f"no node at {binary}")
    logging.info("built %s", binary)
    return binary
