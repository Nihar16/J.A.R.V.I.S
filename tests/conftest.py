"""
Shared test setup. Runs before any Jarvis module is imported, so the modules see these settings.

The tests need no API keys, network, microphone or speakers:
- the smart home and the inbox are the built-in demos (HA_URL=demo, JARVIS_GOOGLE=demo),
- settings that would change behaviour on your own computer are cleared,
- memory and notes go to a temporary folder instead of data/.
"""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["HA_URL"] = "demo"
os.environ["JARVIS_GOOGLE"] = "demo"
os.environ["JARVIS_CALL_ME"] = "+12025550123"  # a made-up number, so the phone tools are there. Without Twilio's settings nobody is called
for name in ("HA_TOKEN", "JARVIS_VOICE_PIN", "JARVIS_ANNOUNCE_SPEAKERS", "JARVIS_TTS_ENGINE",
             "JARVIS_FOLLOW_ME", "JARVIS_ROOM", "JARVIS_SHARE", "JARVIS_MAIN", "ANTHROPIC_API_KEY",
             "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER", "JARVIS_CALL_ABOUT",
             "JARVIS_CALL_NIGHT", "JARVIS_CALL_MAX", "JARVIS_CALL_MODEL"):
    os.environ.pop(name, None)

import googleapps  # noqa: E402  (registers the calendar and email tools)
import reminders  # noqa: E402  (registers the reminder tools)
import smarthome  # noqa: E402  (registers the smart home tools)
import tools  # noqa: E402


@pytest.fixture(autouse=True)
def clean_state(tmp_path, monkeypatch):
    """Every test gets a fresh demo house, a fresh demo inbox and an empty memory folder,
    and nobody is at the keyboard: a test that reaches confirm() without saying how to answer fails."""
    monkeypatch.setattr(smarthome, "home", smarthome.DemoHome())
    monkeypatch.setattr(googleapps, "google", googleapps.DemoBackend())
    monkeypatch.setattr(tools, "MEMORY_FILE", tmp_path / "memory.json")
    monkeypatch.setattr(tools, "NOTES_FILE", tmp_path / "notes.md")
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    monkeypatch.setattr(reminders, "REMINDERS_FILE", tmp_path / "reminders.json")
    monkeypatch.setattr(reminders, "PLACE_STATE_FILE", tmp_path / "place_state.json")
    monkeypatch.setattr(tools, "keyboard", True)
    monkeypatch.setattr(tools, "approve", None)
    monkeypatch.setattr(tools, "announce", lambda question: None)
    if hasattr(tools.local, "approve"):
        monkeypatch.delattr(tools.local, "approve")

    def no_typing(prompt=""):
        raise AssertionError(f"confirm() asked for typed input in a test: {prompt!r}")
    monkeypatch.setattr("builtins.input", no_typing)


class Answers:
    """Stand-in for the person at the keyboard: records every question and answers from a list."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.questions = []

    def __call__(self, prompt=""):
        self.questions.append(prompt)
        return self.replies.pop(0) if self.replies else ""


@pytest.fixture
def typed(monkeypatch):
    """typed("y") makes the next confirm() read "y" from the keyboard. Returns the recorder."""
    def answer(*replies):
        recorder = Answers(*replies)
        monkeypatch.setattr("builtins.input", recorder)
        return recorder
    return answer
