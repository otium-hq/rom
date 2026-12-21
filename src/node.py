import hashlib
import logging
import os
import shutil
from pathlib import Path

from src.config import ROOT, Config
from src.kernel import Runner

NODE_BUILDER_NAME = "rom-node"


def node_out(config: Config) -> Path:
    """The node stage's output, mounted into the ROM tree: Android.bp and one <arch>/ per arch."""
    return config.rom.dir / "node" / "out"


def node_binary(config: Config, arch: str) -> Path:
    """Where one arch's bin/node lands, inside that arch's `make install` prefix."""
    return node_out(config) / arch / "bin" / "node"


def build_key(config: Config, arch: str) -> str:
    """Hash of everything that shapes one arch's binary: the node config, the arch and the recipe."""
    # Reason: the arch list is left out, so adding an arch doesn't rebuild the others
    digest = hashlib.sha256(
        config.node.model_dump_json(exclude={"arches"}).encode() + arch.encode()
    )
    for path in sorted((ROOT / "node").rglob("*")):
        # Reason: Android.bp only names the binaries, so editing it doesn't cost a 27 min rebuild
        if path.is_file() and path.name != "Android.bp":
            digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def build_node(config: Config, run: Runner) -> list[Path]:
    """Cross-build Node.js for Android with node/build.sh, once per arch; returns each bin/node.

    Skips an arch when its last good build had the same build_key.
    Raises FileNotFoundError when a build made no binary.
    """
    out = node_out(config)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "node" / "Android.bp", out / "Android.bp")
    return [_build_arch(config, arch, run) for arch in config.node.arches]


def _build_arch(config: Config, arch: str, run: Runner) -> Path:
    node = config.node
    binary = node_binary(config, arch)
    prefix = binary.parent.parent
    # Reason: beside out/, not in it, so wiping out/ also invalidates the cache
    stamp = config.rom.dir / "node" / f"{arch}.key"
    key = build_key(config, arch)
    if binary.exists() and stamp.exists() and stamp.read_text() == key:
        logging.info("node unchanged, reusing %s", binary)
        return binary
    stamp.unlink(missing_ok=True)
    # Reason: a stale binary must never pass as this build's
    shutil.rmtree(prefix, ignore_errors=True)
    prefix.mkdir(parents=True)
    src = config.rom.dir / "node" / "src"
    src.mkdir(parents=True, exist_ok=True)
    run(
        [
            "docker", "run", "--rm", "--name", NODE_BUILDER_NAME,
            "-v", f"{src}:/src",
            "-v", f"{prefix}:/out",
            "-v", f"{ROOT / 'node'}:/recipe:ro",
            "-e", f"NODE_VERSION={node.version}",
            "-e", f"NDK={node.ndk}",
            "-e", f"NDK_SHA1={node.ndk_sha1}",
            "-e", f"ANDROID_API={node.android_api}",
            "-e", f"ARCH={arch}",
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
