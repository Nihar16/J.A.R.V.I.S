"""The demo smart home (HA_URL=demo): device control, and the safety checks on doors and the garage."""

import pytest

import smarthome
import tools
from helpers import call


def state(entity_id):
    return smarthome.home.entities[entity_id]["state"]


def test_list_devices_shows_the_house():
    text = call("list_devices")
    assert "Living Room Light (light.living_room): on [brightness 78%, warm white]" in text
    assert "Front Door Lock (lock.front_door): locked" in text


def test_list_devices_filter():
    text = call("list_devices", filter="bedroom")
    assert "light.bedroom" in text and "light.kitchen" not in text


def test_device_status_by_spoken_name():
    assert call("device_status", device="outdoor temperature") == \
        "Outdoor Temperature (sensor.outdoor_temperature): 12.4°C"


@pytest.mark.parametrize("device, action, entity_id, after", [
    ("kitchen light", "on", "light.kitchen", "on"),
    ("living room light", "off", "light.living_room", "off"),
    ("coffee maker", "toggle", "switch.coffee_maker", "on"),
    ("living room blinds", "close", "cover.living_room_blinds", "closed"),
    ("front door", "lock", "lock.front_door", "locked"),
    ("garage door", "close", "cover.garage_door", "closed"),
])
def test_safe_actions_need_no_approval(device, action, entity_id, after):
    assert call("control_device", device=device, action=action).startswith("Done:")
    assert state(entity_id) == after


def test_scene_sets_up_movie_night():
    call("control_device", device="movie night", action="activate")
    assert state("media_player.tv") == "on"
    assert state("cover.living_room_blinds") == "closed"


@pytest.mark.parametrize("device, action, entity_id, before", [
    ("front door", "unlock", "lock.front_door", "locked"),
    ("garage door", "open", "cover.garage_door", "closed"),
    ("garage door", "toggle", "cover.garage_door", "closed"),
    ("lock.front_door", "unlock", "lock.front_door", "locked"),
    ("front door", "off", "lock.front_door", "locked"),     # "off" on a lock unlocks it
    ("garage door", "on", "cover.garage_door", "closed"),   # "on" on a garage door opens it
])
def test_door_and_garage_declined(typed, device, action, entity_id, before):
    keyboard = typed("n")
    assert call("control_device", device=device, action=action) == "The user declined, so nothing was changed."
    assert state(entity_id) == before
    assert len(keyboard.questions) == 1


def test_unlock_approved(typed):
    typed("y")
    assert call("control_device", device="front door", action="unlock") == "Done: unlocked Front Door Lock."
    assert state("lock.front_door") == "unlocked"


def test_unlock_refused_when_nobody_can_approve(monkeypatch):
    monkeypatch.setattr(tools, "keyboard", False)
    text, _ = tools.run_tool("control_device", {"device": "front door", "action": "unlock"})
    assert text.startswith("Not done")
    assert state("lock.front_door") == "locked"


@pytest.mark.parametrize("device, action, entity_id, question, done, after", [
    ("front door", "off", "lock.front_door", "unlock Front Door Lock", "Done: unlocked Front Door Lock.", "unlocked"),
    ("garage door", "on", "cover.garage_door", "open Garage Door", "Done: opened Garage Door.", "open"),
])
def test_on_and_off_ask_in_plain_words(typed, device, action, entity_id, question, done, after):
    """Saying "off" or "on" asks first, and the question and the answer say what really happens."""
    keyboard = typed("y")
    assert call("control_device", device=device, action=action) == done
    assert question in keyboard.questions[0]
    assert state(entity_id) == after


@pytest.mark.parametrize("device, action", [("front door", "off"), ("garage door", "on")])
def test_on_and_off_refused_when_nobody_can_approve(monkeypatch, device, action):
    monkeypatch.setattr(tools, "keyboard", False)
    text, _ = tools.run_tool("control_device", {"device": device, "action": action})
    assert text.startswith("Not done")
    assert state("lock.front_door") == "locked" and state("cover.garage_door") == "closed"


@pytest.mark.parametrize("device, action, entity_id, after", [
    ("front door", "on", "lock.front_door", "locked"),       # "on" on a lock locks it: safe
    ("front door", "lock", "lock.front_door", "locked"),
    ("garage door", "off", "cover.garage_door", "closed"),   # closing is safe
    ("garage door", "close", "cover.garage_door", "closed"),
])
def test_locking_and_closing_need_no_approval(device, action, entity_id, after):
    call("control_device", device=device, action=action)  # conftest fails the test if it asks
    assert state(entity_id) == after


def test_is_risky_goes_by_the_service_that_runs():
    lock = {"entity_id": "lock.back_door", "attributes": {}}
    gate = {"entity_id": "cover.driveway", "attributes": {"device_class": "gate"}}
    blinds = {"entity_id": "cover.blinds", "attributes": {"device_class": "blind"}}
    assert smarthome._is_risky(lock, "unlock") and smarthome._is_risky(lock, "open")
    assert not smarthome._is_risky(lock, "lock")
    assert smarthome._is_risky(gate, "open_cover") and smarthome._is_risky(gate, "toggle")
    assert smarthome._is_risky(gate, "set_cover_position")
    assert not smarthome._is_risky(gate, "close_cover")
    assert not smarthome._is_risky(blinds, "open_cover")


def test_sensors_cannot_be_controlled():
    assert call("control_device", device="kitchen motion", action="on") == \
        "Kitchen Motion is a sensor; it can only be read, not controlled."


def test_unknown_and_ambiguous_devices_are_errors():
    text, is_error = tools.run_tool("control_device", {"device": "jacuzzi", "action": "on"})
    assert is_error and "No device matches 'jacuzzi'" in text
    text, is_error = tools.run_tool("device_status", {"device": "light"})
    assert is_error and "could mean" in text


def test_bad_action_is_caught_by_validation():
    text, is_error = tools.run_tool("control_device", {"device": "kitchen light", "action": "explode"})
    assert is_error and text.startswith("INVALID_INPUT")


def test_set_light_brightness_and_colour():
    assert call("set_light", device="bedroom light", brightness_percent=50, color="red") == \
        "Set Bedroom Light to 50% brightness and red."
    light = smarthome.home.entities["light.bedroom"]
    assert light["state"] == "on"
    assert "brightness 50%" in call("device_status", device="light.bedroom")
    assert light["attributes"]["color_name"] == "red"


def test_set_light_clamps_brightness():
    call("set_light", device="kitchen light", brightness_percent=250)
    assert smarthome.home.entities["light.kitchen"]["attributes"]["brightness"] == 255


def test_set_temperature():
    assert call("set_temperature", device="thermostat", temperature=22.5) == "Thermostat set to 22.5°."
    assert smarthome.home.entities["climate.thermostat"]["attributes"]["temperature"] == 22.5


def test_announce_everywhere_skips_the_tv_and_offline_speakers(capsys):
    assert call("announce", message="Dinner is ready!") == "Announced on Kitchen Speaker, Bedroom Speaker."
    assert "Dinner is ready!" in capsys.readouterr().out


def test_announce_to_one_room():
    assert call("announce", message="Wake up", speakers="the bedroom") == "Announced on Bedroom Speaker."


def test_announce_to_an_offline_speaker():
    assert call("announce", message="Hi", speakers="office") == "Couldn't announce: Office Speaker is offline."
