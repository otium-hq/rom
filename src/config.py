import enum
import logging
import os
from pathlib import Path

import yaml
from pydantic import BaseModel

ROOT = Path(__file__).parent.parent
CFG_PATH = ROOT / "cfg.yml"


class LogLevel(enum.StrEnum):
    """Logging levels for the application."""

    ERROR = "ERROR"
    WARN = "WARN"
    INFO = "INFO"
    DEBUG = "DEBUG"


class RomConfig(BaseModel):
    """The Lineage build: where it lives, which builder and what it builds."""

    dir: Path
    image: str
    branch: str
    target: str
    devices: list[str]
    keys_subject: str
    device_variant: str
    ota_url: str
    variant: str
    with_gms: bool
    memory: str
    memory_swap: str
    jobs: int


class KernelConfig(BaseModel):
    """The emulator kernel build."""

    image: str
    manifest_branch: str
    kernel_use: str


class NodeConfig(BaseModel):
    """Node.js cross-built for Android."""

    image: str
    version: str
    ndk: str
    ndk_sha1: str
    android_api: int
    arches: list[str]


class EmulatorConfig(BaseModel):
    """The boot test's emulator."""

    boot_timeout_s: int


class ApkConfig(BaseModel):
    """An APK we fetch, pinned by hash."""

    url: str
    sha256: str


class E2eConfig(BaseModel):
    """The push e2e suite: its services, the apps under test and the pass bar."""

    ntfy_image: str
    synapse_image: str
    greenmail_image: str
    homeassistant_image: str
    net_admin_image: str
    apks: list[ApkConfig]
    browser: ApkConfig
    apk_cache: Path
    deliveries: int
    delivery_timeout_s: int


class Config(BaseModel):
    """Everything cfg.yml holds for one environment."""

    log_level: LogLevel
    product: str
    rom: RomConfig
    kernel: KernelConfig
    node: NodeConfig
    setup: ApkConfig
    mercury: ApkConfig
    emulator: EmulatorConfig
    e2e: E2eConfig


class _ConfigMap(BaseModel):
    local: Config
    beta: Config


def load_config() -> Config:
    """Load cfg.yml for the ENV environment (default local)."""
    with open(CFG_PATH) as file:
        config_map = _ConfigMap(**yaml.safe_load(file))
    match os.environ.get("ENV", "local"):
        case "beta":
            return config_map.beta
        case _:
            return config_map.local


def setup_logger(config: Config) -> None:
    """Log at the configured level with timestamps."""
    logging.basicConfig(
        level=config.log_level.value,
        format="%(asctime)s  %(levelname)s: %(message)s",
    )
