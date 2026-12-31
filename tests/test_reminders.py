"""Which Jarvis gives the reminders, when the voice, the website and a bot can all run on the same computer."""

import datetime as dt

import pytest

import reminders
import smarthome
import tools


@pytest.fixture
def said(monkeypatch):
    """One reminder is due. Returns what Jarvis has said so far."""
    monkeypatch.setattr(reminders, "_mine", None)
    monkeypatch.delenv("JARVIS_PHONE_NOTIFY", raising=False)
    due = (dt.datetime.now() - dt.timedelta(minutes=1)).isoformat(timespec="minutes")
    reminders._save([{"id": 1, "text": "take the pizza out", "due": due, "repeat": "none"}])
    messages = []
    monkeypatch.setattr(tools, "notify", messages.append)
    return messages


def test_the_website_gives_reminders_while_a_page_is_open(said):
    reminders.give(ready=lambda: True)
    assert said == ["Reminder: take the pizza out"] and reminders._load() == []


def test_with_no_page_open_a_reminder_waits(said):
    reminders.give(ready=lambda: False)
    assert said == [] and len(reminders._load()) == 1
    reminders.give(ready=lambda: True)
    assert said == ["Reminder: take the pizza out"]


def test_a_jarvis_that_can_always_reach_you_goes_first(said):
    """The page may be open in a room you aren't in, so the voice or a bot gives the reminders if one runs here too."""
    other = tools.claim("reminders")
    reminders.give(ready=lambda: True)
    assert said == [] and len(reminders._load()) == 1
    other.close()  # it was stopped
    reminders.give(ready=lambda: True)
    assert said == ["Reminder: take the pizza out"]


def test_the_voice_keeps_the_reminders_for_as_long_as_it_runs(said):
    reminders.give()
    assert said == ["Reminder: take the pizza out"]
    assert tools.claim("reminders") is None
    reminders.give()  # and doesn't get in its own way


def test_the_website_makes_room_as_soon_as_it_has_looked(said):
    reminders.give(ready=lambda: True)
    assert tools.claim("reminders")


def test_your_phone_gets_reminders_by_place_with_no_page_open(said, monkeypatch):
    monkeypatch.setenv("JARVIS_PHONE_NOTIFY", "mobile_app_pixel")
    pushed = []
    monkeypatch.setattr(smarthome.home, "call", lambda domain, service, data: pushed.append((service, data["message"])))
    assert "Reminder set" in tools.run_tool("set_place_reminder", {"text": "buy milk", "place": "work", "event": "leave"})[0]
    reminders.give(ready=lambda: False)
    smarthome.home.move("away")
    reminders.give(ready=lambda: False)
    assert pushed == [("mobile_app_pixel", "Reminder, now that you left Work: buy milk")]
    assert "take the pizza out" in tools.run_tool("list_reminders", {})[0]  # that one still waits for a page


def test_one_broken_check_doesnt_stop_the_other(said, monkeypatch, capsys):
    monkeypatch.setattr(reminders, "check_places", lambda: 1 / 0)
    reminders.give(ready=lambda: True)
    assert said == ["Reminder: take the pizza out"] and "reminder check failed" in capsys.readouterr().out
    assert tools.claim("reminders")


def test_only_one_jarvis_has_a_claim():
    first = tools.claim("calls")
    assert first and tools.claim("calls") is None
    assert tools.claim("something else")
    first.close()
    assert tools.claim("calls")


def test_reminders_go_on_when_the_claim_cant_be_written(said, monkeypatch, tmp_path):
    """The folder is read-only, or a program like OneDrive is busy with the file."""
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path / "gone")
    reminders.give()
    assert said == ["Reminder: take the pizza out"]
    tools.claim("reminders").close()
