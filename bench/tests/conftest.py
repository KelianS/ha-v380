"""The running bench, as the tests see it."""

from collections.abc import Callable, Iterator
import json
import socket
import time
from typing import Any

import pytest
import requests
import websocket

HOME_ASSISTANT = "http://homeassistant:8123"
CLIENT_ID = f"{HOME_ASSISTANT}/"
ACCOUNT = {"username": "fixture-user", "password": "fixture-pass"}
NUMBER = 12345678


def ask_camera(what: str) -> str:
    """Read the simulated camera's "journal" or "refusals", or change it."""
    answer = requests.get(f"http://camera:9999/{what}", timeout=30)
    answer.raise_for_status()
    return answer.text


class HomeAssistant:
    """Home Assistant, signed in as the test account."""

    def __init__(self, access_token: str) -> None:
        """Keep the token for every request."""
        self._access_token = access_token
        self._session = requests.Session()
        self._session.headers["Authorization"] = f"Bearer {access_token}"

    def get(self, path: str) -> Any:
        """Read from the API."""
        response = self._session.get(f"{HOME_ASSISTANT}/api/{path}", timeout=30)
        response.raise_for_status()
        return response.json()

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """Send to the API."""
        response = self._session.post(
            f"{HOME_ASSISTANT}/api/{path}", json=body, timeout=120
        )
        assert response.ok, response.text
        return response.json()

    def delete(self, path: str) -> None:
        """Delete through the API."""
        response = self._session.delete(f"{HOME_ASSISTANT}/api/{path}", timeout=60)
        response.raise_for_status()

    def ask(self, question: str, **details: Any) -> Any:
        """Ask what the pages ask."""
        answer = self._ask(question, **details)
        assert answer["success"], answer
        return answer["result"]

    def add_camera(self, **answers: Any) -> Dialog:
        """Fill in the dialog that adds a camera, with its own account by default."""
        dialog = Dialog(self, self.post(Dialog.PATH, {"handler": "v380"}))
        dialog.answer(**({"host": socket.gethostbyname("camera")} | ACCOUNT | answers))
        return dialog

    def press(self, arrow: str) -> dict[str, Any] | None:
        """Press a button of the camera, and return the error shown, if any."""
        [button] = [
            entity["entity_id"]
            for entity in self.ask("config/entity_registry/list")
            if entity["platform"] == "v380" and entity["original_name"] == arrow
        ]
        answer = self._ask(
            "call_service",
            domain="button",
            service="press",
            target={"entity_id": button},
        )
        return answer.get("error")

    def _ask(self, question: str, **details: Any) -> dict[str, Any]:
        link = websocket.create_connection(
            f"{HOME_ASSISTANT.replace('http', 'ws')}/api/websocket", timeout=60
        )
        try:
            link.recv()
            link.send(json.dumps({"type": "auth", "access_token": self._access_token}))
            link.recv()
            link.send(json.dumps({"id": 1, "type": question, **details}))
            return json.loads(link.recv())
        finally:
            link.close()


class Dialog:
    """One of Home Assistant's dialogs, and the screen it shows."""

    PATH = "config/config_entries/flow"

    def __init__(self, home_assistant: HomeAssistant, screen: dict[str, Any]) -> None:
        """Start from the screen it shows."""
        self._home_assistant = home_assistant
        self.screen = screen

    def answer(self, **answers: Any) -> None:
        """Fill in the screen, and get the next one."""
        self.screen = self._home_assistant.post(
            f"{self.PATH}/{self.screen['flow_id']}", answers
        )


def wait_for[T](find: Callable[[], T | None], what: str, seconds: int = 60) -> T:
    """Return what is found as soon as it is there."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if found := find():
            return found
        time.sleep(1)
    pytest.fail(f"{what}: still nothing after {seconds} seconds")


@pytest.fixture(scope="session")
def home_assistant() -> HomeAssistant:
    """Create the test account on a brand new Home Assistant, and sign in."""
    created = requests.post(
        f"{HOME_ASSISTANT}/api/onboarding/users",
        json={
            "client_id": CLIENT_ID,
            "name": "Bench",
            "username": "bench",
            "password": "bench",
            "language": "en",
        },
        timeout=30,
    )
    created.raise_for_status()
    token = requests.post(
        f"{HOME_ASSISTANT}/auth/token",
        data={
            "grant_type": "authorization_code",
            "code": created.json()["auth_code"],
            "client_id": CLIENT_ID,
        },
        timeout=30,
    )
    token.raise_for_status()
    signed_in = HomeAssistant(token.json()["access_token"])
    wait_for(
        lambda: signed_in.get("config")["state"] == "RUNNING",
        "Home Assistant running",
        seconds=180,
    )
    return signed_in


@pytest.fixture(autouse=True)
def _nothing_left_behind(home_assistant: HomeAssistant) -> Iterator[None]:
    """Start from a camera out of its box, and remove it from Home Assistant after."""
    ask_camera("new")
    yield
    for entry in home_assistant.get("config/config_entries/entry?domain=v380"):
        home_assistant.delete(f"config/config_entries/entry/{entry['entry_id']}")
    # Home Assistant must never log a password.
    assert "fixture-" not in json.dumps(home_assistant.ask("system_log/list"))
