import time
from typing import Final

from testcontainers.core.container import DockerContainer

from src.apks import cached
from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.phone import install_apk

APP: Final = "org.askanen.kromite"
ZONE: Final = "America/Chicago"
# Reason: its first start unpacks 400 MB on a software-rendered emulator
FIRST_START_TIMEOUT_S: Final = 120
DIR: Final = "/data/local/tmp"
PAGE: Final = (
    "<script>fetch('/zone/'+Intl.DateTimeFormat().resolvedOptions().timeZone"
    "+'?'+navigator.language)</script>"
)
# A web server on the phone: writes down what's asked for, always answers with PAGE
# Reason: it reads the headers to the empty line, or closing would reset the connection and the answer gets lost
SERVE: Final = f"""read -r line; echo "$line" >> {DIR}/seen
while read -r header && [ ${{#header}} -gt 1 ]; do :; done
printf 'HTTP/1.0 200 OK\\r\\nContent-Type: text/html\\r\\n\\r\\n'; cat {DIR}/page"""


def put(emulator: DockerContainer, name: str, text: str) -> None:
    """Writes a text file on the phone."""
    result = emulator.exec(
        ["sh", "-c", f'printf "%s" "$1" | adb shell "cat > {DIR}/{name}"', "-", text]
    )
    assert result.exit_code == 0, result.output


class TestKromite:
    """The browser starts with our settings, on the real app: they may rename one in any release."""

    def test_a_new_browser_opens_the_page_and_tells_the_real_time_zone_and_language(
        self, emulator: DockerContainer, config: Config
    ) -> None:
        """No welcome pages, plain http opens, and a Spanish phone isn't passed off as an English one somewhere else."""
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
        adb_shell(
            emulator, "cmd", "locale", "set-app-locales", APP, "--locales", "es-ES"
        )
        # act
        adb_shell(
            emulator,
            f"am start -a android.intent.action.VIEW -d http://127.0.0.1:8099/ {APP}",
        )
        deadline = time.monotonic() + FIRST_START_TIMEOUT_S
        while "/zone/" not in (seen := adb_shell(emulator, "cat", f"{DIR}/seen")):
            assert time.monotonic() < deadline, f"the page never opened: {seen!r}"
            time.sleep(2)
        # assert
        assert f"GET /zone/{ZONE}?es" in seen
