"""Play the scenarios of specs/. A step checks all that its sentence says."""

import json
import socket
from typing import Any

from conftest import NUMBER, Dialog, HomeAssistant, ask_camera, wait_for
from pytest_bdd import given, parsers, scenarios, then, when

ARROWS = {
    "Pan left": "mdi:chevron-left",
    "Pan right": "mdi:chevron-right",
    "Tilt up": "mdi:chevron-up",
    "Tilt down": "mdi:chevron-down",
}
DEFAULT_STEP = 300
# What Home Assistant and the network may add to a step, in milliseconds.
LATE = 400
NEW_PASSWORD = "fixture-new-pass"

scenarios("/specs")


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
        "frontend/get_icons", category="entity", integration=["v380"]
    )["resources"]["v380"]["button"]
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
    texts = home_assistant.ask(
        "frontend/get_translations",
        language="en",
        category="config",
        integration=["v380"],
    )["resources"]
    said = texts["component.v380.config.step.number.description"]
    assert "The V380 application shows it" in said


@when("I type it")
def type_the_number(dialog: Dialog) -> None:
    dialog.answer(number=NUMBER)


@when("I type the address of something else", target_fixture="dialog")
def type_the_address_of_something_else(home_assistant: HomeAssistant) -> Dialog:
    return home_assistant.add_camera(host=socket.gethostbyname(socket.gethostname()))


@then(
    parsers.re(
        "I am told that (?P<what>the camera refused the password"
        "|no V380 camera answers there)"
    )
)
def told_in_the_dialog(dialog: Dialog, what: str) -> None:
    error = {
        "the camera refused the password": "invalid_auth",
        "no V380 camera answers there": "no_v380",
    }
    assert dialog.screen["errors"] == {"base": error[what]}


# Turn


@when(parsers.parse('I press "{arrow}"'), target_fixture="error")
def press(home_assistant: HomeAssistant, arrow: str) -> dict[str, Any] | None:
    return home_assistant.press(arrow)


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
    # The last press: an earlier one may have been refused.
    turn, stop = json.loads(ask_camera("journal"))[-2:]
    assert (turn["asked"], stop["asked"]) == (direction, "stop")
    wanted = int(step or DEFAULT_STEP)
    assert wanted <= (stop["at"] - turn["at"]) * 1000 < wanted + LATE


@when(parsers.parse("I set the step to {step:d} milliseconds"))
def set_the_step(home_assistant: HomeAssistant, step: int) -> None:
    [number] = [
        entity["entity_id"]
        for entity in home_assistant.ask("config/entity_registry/list")
        if entity["platform"] == "v380" and entity["entity_id"].startswith("number.")
    ]
    home_assistant.post(
        "services/number/set_value", {"entity_id": number, "value": step}
    )
    state = home_assistant.get(f"states/{number}")
    assert (float(state["state"]), state["attributes"]["unit_of_measurement"]) == (
        step,
        "ms",
    )


@when("I switch the camera off")
def switch_off() -> None:
    ask_camera("off")


@then("I am told that the camera does not answer")
def told_it_does_not_answer(error: dict[str, Any] | None) -> None:
    assert error
    assert (error["translation_domain"], error["translation_key"]) == (
        "v380",
        "does_not_answer",
    )
    assert error["message"].startswith("The camera does not answer.")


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
            if (dialog["handler"], dialog["context"]["source"]) == ("v380", "reauth")
        ],
        "The question",
    )
    screen = home_assistant.get(f"{Dialog.PATH}/{asked['flow_id']}")
    dialog = Dialog(home_assistant, screen)
    assert [field["name"] for field in dialog.screen["data_schema"]] == ["password"]
    return dialog


@when("I type the new password")
def type_the_new_password(dialog: Dialog) -> None:
    dialog.answer(password=NEW_PASSWORD)
    assert dialog.screen["reason"] == "reauth_successful"
