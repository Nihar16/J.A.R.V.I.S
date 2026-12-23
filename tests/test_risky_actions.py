"""Risky actions: they must ask first, and nothing may happen when the answer is no or nobody can answer."""

import subprocess

import pytest

import approval
import tools
from helpers import call


@pytest.fixture
def no_shell(monkeypatch):
    """Fail the test if anything tries to run a shell command."""
    def refuse(*args, **kwargs):
        raise AssertionError(f"a command was run: {args}")
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)


# ---------------------------------------------------------------- typed y/N

@pytest.mark.parametrize("answer, expected", [("y", True), ("yes", True), (" YES ", True),
                                              ("n", False), ("", False), ("sure", False)])
def test_confirm_only_accepts_yes(typed, answer, expected):
    typed(answer)
    assert tools.confirm("Do it?") is expected


def test_declined_command_does_not_run(typed, no_shell):
    keyboard = typed("n")
    assert call("run_command", command="echo hi") == "The user declined to run this command."
    assert "echo hi" in keyboard.questions[0]


def test_approved_command_runs(typed, monkeypatch):
    typed("y")
    ran = []

    class Done:
        returncode, stdout, stderr = 0, "hi\n", ""

    monkeypatch.setattr(subprocess, "run", lambda command, **kw: ran.append(command) or Done())
    assert call("run_command", command="echo hi") == "Exit code 0\nhi"
    assert ran == ["echo hi"]


# ---------------------------------------------------------------- nobody to approve

def test_always_on_without_keyboard_refuses(monkeypatch, no_shell):
    monkeypatch.setattr(tools, "keyboard", False)
    text, is_error = tools.run_tool("run_command", {"command": "echo hi"})
    assert text.startswith("Not done: this action has to be approved")
    assert not is_error


def test_chat_without_approver_refuses_even_with_a_keyboard(monkeypatch, typed, no_shell):
    """A Telegram chat that can't approve must not fall back to the computer's keyboard."""
    keyboard = typed("y")
    monkeypatch.setattr(tools.local, "approve", None, raising=False)
    text, _ = tools.run_tool("run_command", {"command": "echo hi"})
    assert text.startswith("Not done")
    assert keyboard.questions == []


def test_chat_approver_is_used_instead_of_keyboard(monkeypatch, typed, no_shell):
    keyboard = typed("y")
    asked = []
    monkeypatch.setattr(tools.local, "approve", lambda q: asked.append(q) or False, raising=False)
    assert call("run_command", command="echo hi") == "The user declined to run this command."
    assert len(asked) == 1 and keyboard.questions == []


def test_voice_pin_approver_is_used_instead_of_keyboard(monkeypatch, typed, no_shell):
    keyboard = typed("y")
    monkeypatch.setattr(tools, "approve", lambda q: False)
    assert call("run_command", command="echo hi") == "The user declined to run this command."
    assert keyboard.questions == []


# ---------------------------------------------------------------- spoken PIN

class FakeVoice:
    def __init__(self, *heard):
        self.heard, self.said = list(heard), []

    def speak(self, text):
        self.said.append(text)

    def chime(self):
        pass

    def listen(self, wait_seconds=0, quiet=False):
        return self.heard.pop(0) if self.heard else ""


@pytest.mark.parametrize("heard, digits", [
    ("1234", "1234"), ("1, 2, 3, 4.", "1234"), ("one two three four", "1234"),
    ("twelve thirty-four", "1234"), ("oh no", ""), ("no", ""), ("", ""),
    ("four oh one two", "4012"),
])
def test_spoken_digits(heard, digits):
    assert approval.spoken_digits(heard) == digits


def test_voice_pin_approves_only_the_right_pin():
    pin = approval.VoicePin("1234", FakeVoice("one two three four", "no", "9999"))
    assert pin("Unlock?") is True
    assert pin("Unlock?") is False
    assert pin("Unlock?") is False


def test_voice_pin_locks_after_three_wrong_tries():
    now = [0.0]
    voice = FakeVoice("1111", "2222", "3333", "1234")
    pin = approval.VoicePin("1234", voice, clock=lambda: now[0])
    assert [pin("Unlock?") for _ in range(3)] == [False, False, False]
    now[0] = 60
    assert pin("Unlock?") is False  # the right PIN, but locked
    assert "locked" in voice.said[-1]
    now[0] = approval.LOCKOUT + 1
    voice.heard = ["1234"]
    assert pin("Unlock?") is True


@pytest.mark.parametrize("value, expected", [("1234", "1234"), (" 87654321 ", "87654321"),
                                             ("", None), ("123", None), ("12ab", None), ("123456789", None)])
def test_pin_from_env(monkeypatch, value, expected):
    monkeypatch.setenv("JARVIS_VOICE_PIN", value)
    assert approval.pin_from_env() == expected
