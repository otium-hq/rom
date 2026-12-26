import logging
import subprocess
import sys

from src.config import load_config, setup_logger
from src.devices import build_devices
from src.kernel import build_kernel
from src.keys import make_keys
from src.node import build_node
from src.pi5 import build_pi5
from src.release import GitlabEnv, publish
from src.rom import build_rom


def run(cmd: list[str]) -> None:
    """Run a command, streaming its output; fail on a non-zero exit."""
    logging.info("$ %s", " ".join(cmd))
    # Reason: commands are built from cfg.yml, never from user input
    subprocess.run(cmd, check=True)  # noqa: S603


def main() -> None:
    """Entry point: `python -m src.main kernel|node|rom|keys|devices|pi5|release`."""
    config = load_config()
    setup_logger(config)
    match sys.argv[1:]:
        case ["kernel"]:
            build_kernel(config, run)
        case ["node"]:
            build_node(config, run)
        case ["rom"]:
            build_rom(config, run)
        case ["keys"]:
            make_keys(config, run)
        case ["devices"]:
            build_devices(config, run)
        case ["pi5"]:
            build_pi5(config, run)
        case ["release"]:
            logging.info("released %s", publish(config, GitlabEnv.from_environ()))
        case _:
            raise SystemExit(
                "usage: python -m src.main kernel|node|rom|keys|devices|pi5|release"
            )


if __name__ == "__main__":
    main()
