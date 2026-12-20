import hashlib
import logging
import os
import shutil
from pathlib import Path

from src.config import ROOT, Config
from src.kernel import Runner

NODE_BUILDER_NAME = "rom-node"


def node_out(config: Config) -> Path:
    """The Node.js build's install prefix: bin/node and the rest of `make install`."""
    return config.rom.dir / "node" / "out"


def build_key(config: Config) -> str:
    """Hash of everything that shapes the binary: the node config and the recipe files."""
    digest = hashlib.sha256(config.node.model_dump_json().encode())
    for path in sorted((ROOT / "node").rglob("*")):
        if path.is_file():
            digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def build_node(config: Config, run: Runner) -> Path:
    """Cross-build Node.js for Android with node/build.sh; returns bin/node.

    Skips the build when the last good one had the same build_key.
    Raises FileNotFoundError when the build made no binary.
    """
    node = config.node
    out = node_out(config)
    binary = out / "bin" / "node"
    # Reason: beside out/, not in it, so wiping out/ also invalidates the cache
    stamp = out.parent / "out.key"
    key = build_key(config)
    if binary.exists() and stamp.exists() and stamp.read_text() == key:
        logging.info("node unchanged, reusing %s", binary)
        return binary
    stamp.unlink(missing_ok=True)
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
    if not binary.exists():
        raise FileNotFoundError(f"no node at {binary}")
    stamp.write_text(key)
    logging.info("built %s", binary)
    return binary
