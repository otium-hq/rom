import re
import time
from typing import Final

import pytest
from testcontainers.core.container import DockerContainer

from src.apks import cached
from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.phone import install_apk

APP: Final = "org.askanen.kromite"
HOME: Final = "com.android.launcher3"
ZONE: Final = "America/Chicago"
# Reason: its first start unpacks 400 MB on a software-rendered emulator
FIRST_START_TIMEOUT_S: Final = 120
LINK_TIMEOUT_S: Final = 30
DIR: Final = "/data/local/tmp"
NUMBER: Final = "5550123"
# The link fills the whole page, so a tap anywhere hits it
PAGE: Final = (
    f"<a href=sms:{NUMBER} style=position:fixed;inset:0>text us</a>"
    # Reason: a tap before the page is drawn gets lost, so it reports in after its first frame
    "<script>onload=()=>requestAnimationFrame(()=>requestAnimationFrame(()=>"
    "fetch('/zone/'+Intl.DateTimeFormat().resolvedOptions().timeZone"
    "+'?'+navigator.language)))</script>"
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


def texts_shown(emulator: DockerContainer, app: str) -> list[str]:
    """Every text `app` has on the screen."""
    window = f"{DIR}/window.xml"
    # Reason: a dump fails while the screen still moves; the caller asks again
    xml = adb_shell(
        emulator, f"uiautomator dump {window} >/dev/null 2>&1; cat {window} || true"
    )
    shown = re.finditer(rf'text="([^"]*)"[^>]*package="{re.escape(app)}"', xml)
    return [str(match[1]) for match in shown]


@pytest.fixture(scope="class")
def seen(emulator: DockerContainer, config: Config) -> str:
    """Opens PAGE in a browser that was just installed on a Spanish phone; what the web server was asked for."""
    put(emulator, "page", PAGE)
    put(emulator, "serve", SERVE)
    put(emulator, "seen", "")
    emulator.get_wrapped_container().exec_run(
        ["adb", "shell", f"toybox nc -s 127.0.0.1 -p 8099 -L sh {DIR}/serve"],
        detach=True,
    )
    adb_shell(emulator, "cmd", "alarm", "set-timezone", ZONE)
    install_apk(emulator, cached(config.e2e.browser, config.e2e.apk_cache))
    adb_shell(emulator, "cmd", "locale", "set-app-locales", APP, "--locales", "es-ES")
    adb_shell(
        emulator,
        f"am start -a android.intent.action.VIEW -d http://127.0.0.1:8099/ {APP}",
    )
    deadline = time.monotonic() + FIRST_START_TIMEOUT_S
    while "/zone/" not in (asked := adb_shell(emulator, "cat", f"{DIR}/seen")):
        assert time.monotonic() < deadline, f"the page never opened: {asked!r}"
        time.sleep(2)
    return asked


class TestKromite:
    """The browser starts with our settings, on the real app: they may rename one in any release."""

    def test_a_new_browser_opens_the_page_and_tells_the_real_time_zone_and_language(
        self, seen: str
    ) -> None:
        """No welcome pages, plain http opens, and a Spanish phone isn't passed off as an English one somewhere else."""
        assert f"GET /zone/{ZONE}?es" in seen

    @pytest.mark.usefixtures("seen")
    def test_a_tapped_text_link_opens_the_messages_app_with_the_number(
        self, emulator: DockerContainer
    ) -> None:
        """By default the browser ignores links to other apps, and the tap does nothing at all."""
        # arrange
        messages = adb_shell(
            emulator, "cmd", "role", "get-role-holders", "android.app.role.SMS"
        )
        assert messages, "the phone has no messages app"
        # act
        size = re.findall(r"(\d+)x(\d+)", adb_shell(emulator, "wm", "size"))[-1]
        adb_shell(emulator, "input", "tap", *(str(int(side) // 2) for side in size))
        # assert
        deadline = time.monotonic() + LINK_TIMEOUT_S
        # Reason: digits only, however the app spaces a number
        while NUMBER not in re.sub(
            r"\D", "", "".join(shown := texts_shown(emulator, messages))
        ):
            assert time.monotonic() < deadline, f"{messages} shows {shown!r}"
            time.sleep(1)

    @pytest.mark.usefixtures("seen")
    @pytest.mark.parametrize(
        ("language", "name"), [("en-US", "Browser"), ("es-ES", "Navegador")]
    )
    def test_its_icon_has_the_name_people_know(
        self, emulator: DockerContainer, language: str, name: str
    ) -> None:
        """Nobody looks for "Kromite"; setup's list calls it the same."""
        # arrange
        # Reason: the whole phone's, as people do it. The home screen keeps an app's name until that changes
        adb_shell(emulator, "cmd", "locale", "set-device-locale", language)
        # act
        adb_shell(emulator, "input", "keyevent", "KEYCODE_HOME")
        # assert
        deadline = time.monotonic() + LINK_TIMEOUT_S
        while name not in (shown := texts_shown(emulator, HOME)):
            assert time.monotonic() < deadline, f"the home screen shows {shown}"
            time.sleep(1)
        assert "Kromite" not in shown
