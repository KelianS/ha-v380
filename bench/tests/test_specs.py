"""Play the scenarios of specs/. A step checks all that its sentence says."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import json
import socket
from typing import Any

from conftest import NUMBER, Dialog, HomeAssistant, ask_camera, wait_for
from pytest_bdd import given, parsers, scenarios, then, when
import requests

ARROWS = {
    "Pan left": "mdi:chevron-left",
    "Pan right": "mdi:chevron-right",
    "Tilt up": "mdi:chevron-up",
    "Tilt down": "mdi:chevron-down",
}
# In milliseconds: what the clocks of the bench may add to a step or take from it,
# and what a head may add that waits for more than a stop.
OFF = 40
LATE = 400
NEW_PASSWORD = "fixture-new-pass"

# What a dialog tells: where its sentence is kept, and how it starts.
TOLD_IN_A_DIALOG = {
    "the camera refused the password": (
        "error.invalid_auth",
        "The camera refused this user name or password.",
    ),
    "no V380 camera answers there": (
        "error.no_v380",
        "No V380 camera answers at this address.",
    ),
    "nothing answers there": (
        "error.cannot_connect",
        "Nothing answers at this address.",
    ),
    "the camera does not know this number": (
        "error.wrong_number",
        "The camera does not know this number.",
    ),
    "it is already in Home Assistant": (
        "abort.already_configured",
        "This camera is already in Home Assistant.",
    ),
}
# What a press tells, the same way.
TOLD_AFTER_A_PRESS = {
    "the camera does not answer": (
        "does_not_answer",
        "The camera does not answer.",
    ),
    "another camera answers at its address": (
        "another_camera",
        "Another V380 camera answers at this address.",
    ),
}

scenarios("/specs")


def sentence(home_assistant: HomeAssistant, place: str) -> str:
    """Return what a dialog says in English."""
    return home_assistant.ask(
        "frontend/get_translations",
        language="en",
        category="config",
        integration=["v380_local"],
    )["resources"][f"component.v380_local.config.{place}"]


def turned(step: str | None) -> set[tuple[str, ...]]:
    """Return where the head turned, whichever head the camera has.

    Every move has stopped and, when a step is said, lasted it.
    """
    heads = json.loads(ask_camera("head"))
    assert None not in [move["seconds"] for moves in heads.values() for move in moves]
    if step:
        late = {
            head: [move["seconds"] * 1000 - int(step) for move in moves]
            for head, moves in heads.items()
        }
        assert all(-OFF < ms < LATE for moves in late.values() for ms in moves), late
        # The head that obeys a stop is on time.
        assert min(max(moves, default=0) for moves in late.values()) < OFF, late
    return {tuple(move["turned"] for move in moves) for moves in heads.values()}


# Add


@when("I add my camera with its address and its account", target_fixture="dialog")
def add_my_camera(home_assistant: HomeAssistant) -> Dialog:
    return home_assistant.add_camera()


@given("my camera is in Home Assistant")
def in_home_assistant(home_assistant: HomeAssistant) -> None:
    assert home_assistant.add_camera().screen["type"] == "create_entry"


@then("it is in Home Assistant with its four arrows")
def in_home_assistant_with_its_arrows(
    home_assistant: HomeAssistant, dialog: Dialog
) -> None:
    assert dialog.screen["type"] == "create_entry"
    camera = dialog.screen["result"]["entry_id"]
    [device] = [
        device
        for device in home_assistant.ask("config/device_registry/list")
        if camera in device["config_entries"]
    ]
    icons = home_assistant.ask(
        "frontend/get_icons", category="entity", integration=["v380_local"]
    )["resources"]["v380_local"]["button"]
    arrows = {
        entity["original_name"]: icons[entity["translation_key"]]["default"]
        for entity in home_assistant.ask("config/entity_registry/list")
        if entity["device_id"] == device["id"]
        and entity["entity_id"].startswith("button.")
        # Among the controls, not the settings.
        and entity["entity_category"] is None
    }
    assert arrows == ARROWS


@when("I add my camera with a wrong password", target_fixture="dialog")
def add_with_a_wrong_password(home_assistant: HomeAssistant) -> Dialog:
    return home_assistant.add_camera(password="wrong")


@then("the camera refused it only once")
def refused_only_once() -> None:
    assert ask_camera("refusals") == "1"


@given("my camera does not give its number")
def does_not_give_its_number() -> None:
    ask_camera("hide")


@then("I am asked for the number shown in the V380 application")
def asked_for_the_number(home_assistant: HomeAssistant, dialog: Dialog) -> None:
    assert dialog.screen["step_id"] == "number"
    said = sentence(home_assistant, "step.number.description")
    assert "The V380 application shows it" in said


@when("I type it")
def type_the_number(dialog: Dialog) -> None:
    dialog.answer(number=NUMBER)


@when("I type another number")
def type_another_number(dialog: Dialog) -> None:
    dialog.answer(number=NUMBER + 1)


@when("I type the address of something else", target_fixture="dialog")
def type_the_address_of_something_else(home_assistant: HomeAssistant) -> Dialog:
    return home_assistant.add_camera(host=socket.gethostbyname(socket.gethostname()))


@when("I type an address where nothing is", target_fixture="dialog")
def type_an_address_where_nothing_is(home_assistant: HomeAssistant) -> Dialog:
    return home_assistant.add_camera(host="192.0.2.1")


@then(parsers.re(f"I am told that (?P<what>{'|'.join(TOLD_IN_A_DIALOG)})"))
def told_in_the_dialog(
    home_assistant: HomeAssistant, dialog: Dialog, what: str
) -> None:
    place, words = TOLD_IN_A_DIALOG[what]
    kind, key = place.split(".")
    shown = {
        "error": {"type": "form", "errors": {"base": key}},
        "abort": {"type": "abort", "reason": key},
    }[kind]
    assert shown.items() <= dialog.screen.items()
    assert sentence(home_assistant, place).startswith(words)


# Turn


@when(parsers.parse('I press "{arrow}"'), target_fixture="error")
def press(home_assistant: HomeAssistant, arrow: str) -> dict[str, Any] | None:
    return home_assistant.press(arrow)


@when(
    parsers.parse('I press "{first}" and "{second}" together'),
    target_fixture="errors",
)
def press_together(
    home_assistant: HomeAssistant, first: str, second: str
) -> list[dict[str, Any] | None]:
    with ThreadPoolExecutor() as fingers:
        return list(fingers.map(home_assistant.press, [first, second]))


@then(
    parsers.re(
        r"the camera turns (?P<direction>left|right|up|down)"
        r"(?: for (?P<step>\d+) milliseconds)?, then stops"
    )
)
def turns_then_stops(
    error: dict[str, Any] | None, direction: str, step: str | None
) -> None:
    assert error is None
    assert turned(step) == {(direction,)}


@then(
    parsers.re(
        r"the camera turns (?P<one>\w+) and (?P<other>\w+), "
        r"(?P<step>\d+) milliseconds each, one after the other"
    )
)
def turns_one_way_after_the_other(
    errors: list[dict[str, Any] | None], one: str, other: str, step: str
) -> None:
    assert errors == [None, None]
    # A head sent two ways at once would have cut a move short.
    assert turned(step) <= {(one, other), (other, one)}


@when(parsers.parse("I set the step to {step:d} milliseconds"))
def set_the_step(home_assistant: HomeAssistant, step: int) -> None:
    number = home_assistant.named("Step duration")
    assert home_assistant.act("number.set_value", number, value=step) is None
    state = home_assistant.get(f"states/{number}")
    assert (float(state["state"]), state["attributes"]["unit_of_measurement"]) == (
        step,
        "ms",
    )


@then(parsers.parse("the step can only be set from {least:d} to {most:d} milliseconds"))
def step_only_from_to(home_assistant: HomeAssistant, least: int, most: int) -> None:
    number = home_assistant.named("Step duration")
    shown = home_assistant.get(f"states/{number}")["attributes"]
    assert (shown["min"], shown["max"]) == (least, most)
    taken = {
        step: home_assistant.act("number.set_value", number, value=step) is None
        for step in (least - 1, least, most, most + 1)
    }
    assert taken == {least - 1: False, least: True, most: True, most + 1: False}


@when("Home Assistant restarts")
def restarts(home_assistant: HomeAssistant) -> None:
    # It may stop before it answers.
    with suppress(requests.RequestException):
        home_assistant.post("services/homeassistant/restart", {})
    wait_for(lambda: not home_assistant.is_running(), "Home Assistant stopping")
    wait_for(home_assistant.is_running, "Home Assistant running again", seconds=180)


@when("I switch the camera off")
def switch_off() -> None:
    ask_camera("off")


@when("another V380 camera takes its address")
def another_camera_takes_its_address() -> None:
    ask_camera(f"number/{NUMBER + 1}")


@then(parsers.re(f"I am told that (?P<what>{'|'.join(TOLD_AFTER_A_PRESS)})"))
def told_after_the_press(error: dict[str, Any] | None, what: str) -> None:
    key, words = TOLD_AFTER_A_PRESS[what]
    assert error
    assert (error["translation_domain"], error["translation_key"]) == (
        "v380_local",
        key,
    )
    assert error["message"].startswith(words)


# The password


@when("the password of the camera changes")
def password_changes() -> None:
    ask_camera(f"password/{NEW_PASSWORD}")


@then("Home Assistant asks for the new password", target_fixture="dialog")
def asks_for_the_new_password(
    home_assistant: HomeAssistant, error: dict[str, Any] | None
) -> Dialog:
    assert error
    assert error["translation_key"] == "password_refused"
    [asked] = wait_for(
        lambda: [
            dialog
            for dialog in home_assistant.ask("config_entries/flow/progress")
            if (dialog["handler"], dialog["context"]["source"])
            == ("v380_local", "reauth")
        ],
        "The question",
    )
    screen = home_assistant.get(f"{Dialog.PATH}/{asked['flow_id']}")
    dialog = Dialog(home_assistant, screen)
    assert [field["name"] for field in dialog.screen["data_schema"]] == ["password"]
    return dialog


@given("Home Assistant asks for the new password of my camera", target_fixture="dialog")
def asked_for_the_new_password(home_assistant: HomeAssistant) -> Dialog:
    in_home_assistant(home_assistant)
    password_changes()
    return asks_for_the_new_password(home_assistant, home_assistant.press("Pan left"))


@when("I type the new password")
def type_the_new_password(dialog: Dialog) -> None:
    dialog.answer(password=NEW_PASSWORD)


@when("I type a wrong password")
def type_a_wrong_password(dialog: Dialog) -> None:
    dialog.answer(password="wrong")
