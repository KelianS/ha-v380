"""What the scenarios do not say: the bench itself, and what the user cannot see."""

import os
import socket
import struct

from conftest import NUMBER, HomeAssistant, ask_camera
import pytest

# The logins Vyzio recorded with a real camera, private values replaced by neutral
# ones: one without an account, then the camera's account with two passwords.
NO_ACCOUNT = bytes.fromhex("8f040000")
ACCOUNT = bytes.fromhex("8f040000fe03000002010000004e61bc00").ljust(49, b"\0")
ACCOUNT += b"fixture-user".ljust(32, b"\0")
RIGHT_PASSWORD = bytes.fromhex(
    "43745e635e39754a6a553675612d73451937af6c5ee92de57d2057ba7de94665"
)
WRONG_PASSWORD = bytes.fromhex(
    "2d265e59654d7a50366c67687a67453d853770101ddcdf7cf86dfd22864b1e00"
)


def test_home_assistant_should_be_the_pinned_version_when_the_bench_runs(
    home_assistant: HomeAssistant,
) -> None:
    version = home_assistant.get("config")["version"]

    assert version == os.environ["HOME_ASSISTANT_VERSION"]


def test_names_should_hold_no_device_number_when_the_camera_is_added(
    home_assistant: HomeAssistant,
) -> None:
    home_assistant.add_camera()

    # Home Assistant logs these names, and their owner shows them around.
    names = [
        *(
            entry["title"]
            for entry in home_assistant.get("config/config_entries/entry")
        ),
        *(
            device["name"] or ""
            for device in home_assistant.ask("config/device_registry/list")
        ),
        *(
            entity["entity_id"]
            for entity in home_assistant.ask("config/entity_registry/list")
        ),
    ]
    assert [name for name in names if str(NUMBER) in name] == []
    assert any(name.startswith("button.v380_") for name in names)


def test_camera_should_be_asked_once_when_it_refused_the_password_before(
    home_assistant: HomeAssistant,
) -> None:
    home_assistant.add_camera()
    ask_camera("password/fixture-new-pass")

    errors = [home_assistant.press("Pan left") for _ in range(2)]

    assert [error["translation_key"] for error in errors] == ["password_refused"] * 2
    assert ask_camera("refusals") == "1"


@pytest.mark.parametrize(
    ("login", "verdict", "gives_a_ticket"),
    [
        pytest.param(NO_ACCOUNT, 1018, False, id="no account"),
        pytest.param(ACCOUNT + RIGHT_PASSWORD, 1001, True, id="right password"),
        pytest.param(ACCOUNT + WRONG_PASSWORD, 1012, False, id="wrong password"),
    ],
)
def test_simulated_camera_should_answer_as_the_real_one_when_it_gets_a_recorded_login(
    login: bytes, verdict: int, gives_a_ticket: bool
) -> None:
    with socket.create_connection(("camera", 8800), timeout=30) as line:
        line.sendall(login.ljust(256, b"\0"))
        answer = line.makefile("rb").read(256)

    command, answered, version, ticket = struct.unpack_from("<ii4xBI", answer)
    assert (len(answer), command, answered, version) == (256, 1168, verdict, 3)
    assert bool(ticket) == gives_a_ticket
