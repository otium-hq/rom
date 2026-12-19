"""Matrix: the throwaway Synapse, Element X signed in to it, and the calls the suite makes as the other
side of a chat, on Synapse's loopback listener."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from pydantic import BaseModel, TypeAdapter
from testcontainers.core.container import DockerContainer

from src.config import Config
from tests.conftest import adb_shell
from tests.e2e.netns import E2E, beside, wait_until_up
from tests.e2e.phone import instrument

SYNAPSE: Final = "http://localhost:8008/_matrix/client/v3"
SYNAPSE_SERVER: Final = "10.0.2.2:8448"
REPLY: Final = TypeAdapter(dict[str, object])
# Reason: throwaway accounts on a throwaway homeserver
USERS: Final = {"alice": "alice-e2e-pass", "bob": "bob-e2e-pass"}


class Room(BaseModel):
    """A chat the phone's user is in, and the token of the user who writes to them."""

    room_id: str
    sender_token: str


def call(
    emulator: DockerContainer,
    method: str,
    path: str,
    body: dict[str, object],
    token: str = "",
) -> dict[str, object]:
    """One client-server API call, run with curl in the emulator container (Synapse shares its netns)."""
    auth = ["-H", f"Authorization: Bearer {token}"] if token else []
    result = emulator.exec(
        ["curl", "-sf", "-X", method, *auth, "-d", json.dumps(body), f"{SYNAPSE}{path}"]
    )
    assert result.exit_code == 0, f"{method} {path}: {result.output.decode()}"
    return REPLY.validate_json(result.output)


def login(emulator: DockerContainer, user: str, password: str) -> str:
    """An access token for `user`."""
    identifier = {"type": "m.id.user", "user": user}
    body = {"type": "m.login.password", "identifier": identifier, "password": password}
    return str(call(emulator, "POST", "/login", body)["access_token"])


def direct_room(emulator: DockerContainer, sender: str, recipient: str) -> str:
    """A direct chat `sender` (token) opens with `recipient` (user ID); the recipient joins it separately."""
    body = {"preset": "private_chat", "invite": [recipient], "is_direct": True}
    return str(call(emulator, "POST", "/createRoom", body, sender)["room_id"])


def send_message(emulator: DockerContainer, room: Room, text: str) -> None:
    """Post `text` into the room as its sender."""
    path = f"/rooms/{room.room_id}/send/m.room.message/{text}"
    call(emulator, "PUT", path, {"msgtype": "m.text", "body": text}, room.sender_token)


@pytest.fixture(scope="session")
def synapse(
    phone: DockerContainer, certs: Path, config: Config
) -> Iterator[DockerContainer]:
    """Synapse over TLS (services/synapse.sh), with USERS registered."""
    image = DockerContainer(config.e2e.synapse_image).with_volume_mapping(
        str(E2E / "services" / "synapse.sh"), "/synapse.sh"
    )
    with beside(image, phone, certs, entrypoint="/synapse.sh") as container:
        wait_until_up(phone, "http://localhost:8008/health", container)
        for user, password in USERS.items():
            register = ["register_new_matrix_user", "-c", "/data/homeserver.yaml"]
            account = ["-u", user, "-p", password, "--no-admin"]
            result = container.exec([*register, *account, "http://localhost:8008"])
            assert result.exit_code == 0, result.output.decode()
        yield container


@pytest.fixture(scope="session")
def element_x_room(
    phone: DockerContainer,
    ntfy: DockerContainer,  # noqa: ARG001 (Reason: sign-in registers a pusher, so it must run)
    synapse: DockerContainer,  # noqa: ARG001 (Reason: likewise)
) -> Room:
    """alice signed in to Element X, in a direct chat bob writes to."""
    alice = USERS["alice"]
    instrument(
        phone, "loginElementX", server=SYNAPSE_SERVER, user="alice", password=alice
    )
    bob = login(phone, "bob", USERS["bob"])
    room_id = direct_room(phone, bob, "@alice:10.0.2.2")
    call(phone, "POST", f"/join/{room_id}", {}, login(phone, "alice", alice))
    # Reason: a chat open on screen is read, so Element X wouldn't notify
    adb_shell(phone, "input", "keyevent", "KEYCODE_HOME")
    return Room(room_id=room_id, sender_token=bob)
