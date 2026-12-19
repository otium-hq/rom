"""Home Assistant: a throwaway server, the companion app signed in to it, and notifications sent to it.

The app gets them over its own websocket (local push), not UnifiedPush.
"""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from pydantic import BaseModel, TypeAdapter
from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.netns import E2E, beside, wait_until, wait_until_up
from tests.e2e.phone import instrument

LOCAL: Final = "http://localhost:8123"
URL: Final = "http://10.0.2.2:8123"
CLIENT_ID: Final = f"{URL}/"
# Reason: a throwaway owner on a throwaway server
OWNER: Final = ("alice", "alice-e2e-pass")
DEVICE_NAME: Final = "e2e"
REPLY: Final = TypeAdapter(dict[str, str])
# Reason: the app writes "Home\u00a0Assistant" with a no-break space; \s matches it
CONNECTED: Final = re.compile(r"Connected to Home\sAssistant")


class HomeAssistant(BaseModel):
    """An onboarded server: its owner's refresh token, for fresh access tokens."""

    refresh_token: str


@pytest.fixture(scope="session")
def homeassistant(
    phone: DockerContainer, certs: Path, config: Config
) -> Iterator[HomeAssistant]:
    """Home Assistant (services/homeassistant.yaml), onboarded with OWNER."""
    server = DockerContainer(config.e2e.homeassistant_image).with_volume_mapping(
        str(E2E / "services" / "homeassistant.yaml"), "/config/configuration.yaml"
    )
    with beside(server, phone, certs) as container:
        wait_until_up(phone, f"{LOCAL}/api/onboarding", container)
        yield onboard(phone)


@pytest.fixture(scope="session")
def homeassistant_app(
    phone: DockerContainer, homeassistant: HomeAssistant
) -> HomeAssistant:
    """The companion app signed in as OWNER, its websocket connected for local push."""
    user, password = OWNER
    instrument(
        phone,
        "loginHomeAssistant",
        url=URL,
        user=user,
        password=password,
        device=DEVICE_NAME,
    )
    wait_until(
        lambda: bool(
            CONNECTED.search(adb_shell(phone, "dumpsys", "notification", "--noredact"))
        ),
        lambda: "the app's websocket never connected",
    )
    adb_shell(phone, "input", "keyevent", "KEYCODE_HOME")
    return homeassistant


def onboard(phone: DockerContainer) -> HomeAssistant:
    """Runs first-run onboarding through the API, as the web UI would."""
    user, password = OWNER
    account = {
        "client_id": CLIENT_ID,
        "name": user,
        "username": user,
        "password": password,
        "language": "en",
    }
    code = post(phone, "/api/onboarding/users", account)["auth_code"]
    tokens = token(phone, {"grant_type": "authorization_code", "code": code})
    for step in ("core_config", "analytics"):
        post(phone, f"/api/onboarding/{step}", {}, tokens["access_token"])
    redirect = {"client_id": CLIENT_ID, "redirect_uri": f"{URL}/?auth_callback=1"}
    post(phone, "/api/onboarding/integration", redirect, tokens["access_token"])
    return HomeAssistant(refresh_token=tokens["refresh_token"])


def notify(phone: DockerContainer, homeassistant: HomeAssistant, message: str) -> None:
    """Sends `message` to the app through its notify service."""
    refresh = {
        "grant_type": "refresh_token",
        "refresh_token": homeassistant.refresh_token,
    }
    access = token(phone, refresh)["access_token"]
    post(
        phone,
        f"/api/services/notify/mobile_app_{DEVICE_NAME}",
        {"message": message},
        access,
    )


def token(phone: DockerContainer, grant: dict[str, str]) -> dict[str, str]:
    """POST /auth/token with `grant` (form-encoded) for this suite's client."""
    form = [
        part
        for key, value in {**grant, "client_id": CLIENT_ID}.items()
        for part in ("-d", f"{key}={value}")
    ]
    result = phone.exec(["curl", "-sf", *form, f"{LOCAL}/auth/token"])
    assert result.exit_code == 0, result.output.decode()
    return {key: str(value) for key, value in json.loads(result.output).items()}


def post(
    phone: DockerContainer, path: str, body: dict[str, str], access: str = ""
) -> dict[str, str]:
    """POSTs JSON to the API on the emulator container's loopback."""
    auth = ["-H", f"Authorization: Bearer {access}"] if access else []
    json_body = ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    result = phone.exec(["curl", "-sf", *auth, *json_body, f"{LOCAL}{path}"])
    assert result.exit_code == 0, f"POST {path}: {result.output.decode()}"
    reply = json.loads(result.output)
    return REPLY.validate_python(reply) if isinstance(reply, dict) else {}
