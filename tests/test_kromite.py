import time
from typing import Final

from testcontainers.core.container import DockerContainer

from src.apks import cached
from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.phone import install_apk

ZONE: Final = "America/Chicago"
# Reason: its first start unpacks 400 MB on a software-rendered emulator
FIRST_START_TIMEOUT_S: Final = 120
DIR: Final = "/data/local/tmp"
PAGE: Final = (
    "<script>fetch('/zone/'+Intl.DateTimeFormat().resolvedOptions().timeZone)</script>"
)
# A web server on the phone: writes down what's asked for, always answers with PAGE
SERVE: Final = f"""read -r line; echo "$line" >> {DIR}/seen
printf 'HTTP/1.0 200 OK\\r\\nContent-Type: text/html\\r\\n\\r\\n'; cat {DIR}/page"""


def put(emulator: DockerContainer, name: str, text: str) -> None:
    """Writes a text file on the phone."""
    result = emulator.exec(
        ["sh", "-c", f'printf "%s" "$1" | adb shell "cat > {DIR}/{name}"', "-", text]
    )
    assert result.exit_code == 0, result.output


class TestKromite:
    """The browser starts with our settings, on the real app: they may rename one in any release."""

    def test_a_new_browser_opens_the_page_and_tells_the_real_time_zone(
        self, emulator: DockerContainer, config: Config
    ) -> None:
        """No welcome pages, plain http opens, and the time zone isn't a made-up one."""
        # arrange
        put(emulator, "page", PAGE)
        put(emulator, "serve", SERVE)
        put(emulator, "seen", "")
        emulator.get_wrapped_container().exec_run(
            ["adb", "shell", f"toybox nc -s 127.0.0.1 -p 8099 -L sh {DIR}/serve"],
            detach=True,
        )
        adb_shell(emulator, "cmd", "alarm", "set-timezone", ZONE)
        install_apk(emulator, cached(config.e2e.browser, config.e2e.apk_cache))
        # act
        adb_shell(
            emulator,
            "am start -a android.intent.action.VIEW -d http://127.0.0.1:8099/ org.askanen.kromite",
        )
        deadline = time.monotonic() + FIRST_START_TIMEOUT_S
        while "/zone/" not in (seen := adb_shell(emulator, "cat", f"{DIR}/seen")):
            assert time.monotonic() < deadline, f"the page never opened: {seen!r}"
            time.sleep(2)
        # assert
        assert f"GET /zone/{ZONE} " in seen
