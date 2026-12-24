"""The Discord bot's conversation logic: who can approve risky actions, and how. Needs no discord.py."""

import queue
import time

import pytest

import approval
import discord_bot
import smarthome
import tools
import voicenotes


class FakeChannel:
    """Records what the bot posts. A post with buttons hands over the queue the buttons answer into."""

    def __init__(self):
        self.posts = []
        self.audio = []  # (text posted with it, audio bytes)
        self.buttons = queue.Queue()

    def post(self, text, view_for=None, audio=None):
        self.posts.append(text)
        if audio is not None:
            self.audio.append((text, audio))
        if view_for:
            self.buttons.put(view_for)

    def typing(self):
        pass

    def wait_for(self, count, timeout=5):
        end = time.time() + timeout
        while len(self.posts) < count and time.time() < end:
            time.sleep(0.01)
        assert len(self.posts) >= count, self.posts
        return self.posts


class UnlockBrain:
    """Stand-in brain that always tries to unlock the front door."""

    def chat(self, text, on_text=None, on_tool=None):
        return tools.run_tool("control_device", {"device": "front door", "action": "unlock"})[0]


def lock_state():
    return smarthome.home.state("lock.front_door")["state"]


def chat_with(approver):
    channel = FakeChannel()
    return discord_bot.Chat(channel, UnlockBrain, approver), channel


def press(channel, answer, user=111):
    """Wait for the Enter PIN / No buttons, check who may press them, and answer."""
    asker, answers = channel.buttons.get(timeout=5)
    assert asker == user
    answers.put(answer)


def test_risky_actions_are_refused_without_a_pin():
    chat, channel = chat_with(approver=None)
    chat.receive("unlock the front door", 111)
    assert "Not done" in channel.wait_for(1)[0]
    assert lock_state() == "locked"
    assert channel.buttons.empty()


def test_pin_in_the_popup_approves():
    chat, channel = chat_with(approval.VoicePin("4227", None))
    chat.receive("unlock the front door", 111)
    press(channel, "4227")
    posts = channel.wait_for(3)
    assert "press **Enter PIN**" in posts[0] and "say your PIN" not in posts[0]
    assert posts[1] == "Approved."
    assert lock_state() == "unlocked"


@pytest.mark.parametrize("answer", ["", "1111"])  # "No" button, wrong PIN
def test_no_or_wrong_pin_changes_nothing(answer):
    chat, channel = chat_with(approval.VoicePin("4227", None))
    chat.receive("unlock the front door", 111)
    press(channel, answer)
    channel.wait_for(3)
    assert lock_state() == "locked"


def test_typing_the_pin_in_the_chat_cancels_and_warns():
    chat, channel = chat_with(approval.VoicePin("4227", None))
    chat.receive("unlock the front door", 111)
    channel.buttons.get(timeout=5)  # the question is open
    notice = chat.receive("4227", 111)
    assert "Please don't type your PIN" in notice
    channel.wait_for(3)
    assert lock_state() == "locked"


def test_lockout_counts_across_chats():
    approver = approval.VoicePin("4227", None)
    first, first_channel = chat_with(approver)
    for _ in range(approval.MAX_FAILURES):
        before = len(first_channel.posts)
        first.receive("unlock the front door", 111)
        press(first_channel, "1111")
        first_channel.wait_for(before + 3)
    second, second_channel = chat_with(approver)
    second.receive("unlock the front door", 222)
    assert "locked" in second_channel.wait_for(1)[0]
    assert second_channel.buttons.empty()
    assert lock_state() == "locked"


def test_long_replies_are_split_under_discords_limit():
    text = ("word " * 300 + "\n") * 4
    parts = discord_bot.split(text)
    assert len(parts) > 1
    assert all(len(p) <= discord_bot.MAX_LENGTH for p in parts)
    assert " ".join(" ".join(parts).split()) == " ".join(text.split())


def test_allowed_users(monkeypatch):
    monkeypatch.setenv("JARVIS_DISCORD_USERS", "123, 456,not-a-number,")
    assert discord_bot.allowed_users() == {123, 456}


# ---------------------------------------------------------------- voice messages

class EchoBrain:
    def chat(self, text, on_text=None, on_tool=None):
        return f"You said: {text}"


@pytest.fixture
def voice(monkeypatch):
    """Stand-ins for Whisper and Piper: the 'audio' is just the words, as bytes."""
    monkeypatch.setattr(voicenotes, "available", lambda: None)
    monkeypatch.setattr(voicenotes, "transcribe", lambda data: data.decode())
    monkeypatch.setattr(voicenotes, "voice_note", lambda text: b"OGG:" + text.encode())
    monkeypatch.delenv("JARVIS_DISCORD_VOICE_REPLIES", raising=False)


def test_voice_message_gets_a_spoken_reply_with_the_text(voice):
    channel = FakeChannel()
    discord_bot.Chat(channel, EchoBrain, None).receive("", 111, audio=b"turn on the kitchen light")
    channel.wait_for(1)
    text, audio = channel.audio[0]
    assert text == '🎤 "turn on the kitchen light"\n\nYou said: turn on the kitchen light'
    assert audio == b"OGG:You said: turn on the kitchen light"


def test_typed_messages_get_text_unless_always(voice, monkeypatch):
    channel = FakeChannel()
    chat = discord_bot.Chat(channel, EchoBrain, None)
    chat.receive("hi", 111)
    channel.wait_for(1)
    assert channel.audio == []
    monkeypatch.setenv("JARVIS_DISCORD_VOICE_REPLIES", "always")
    chat.receive("hello", 111)
    channel.wait_for(2)
    assert channel.audio == [("You said: hello", b"OGG:You said: hello")]


def test_voice_replies_off(voice, monkeypatch):
    monkeypatch.setenv("JARVIS_DISCORD_VOICE_REPLIES", "0")
    channel = FakeChannel()
    discord_bot.Chat(channel, EchoBrain, None).receive("", 111, audio=b"hi")
    assert channel.wait_for(1) == ['🎤 "hi"\n\nYou said: hi'] and channel.audio == []


def test_without_piper_the_reply_comes_as_text(voice, monkeypatch):
    def broken(text):
        raise ImportError("No module named 'piper_tts'")
    monkeypatch.setattr(voicenotes, "voice_note", broken)
    channel = FakeChannel()
    discord_bot.Chat(channel, EchoBrain, None).receive("", 111, audio=b"hi")
    assert channel.wait_for(1) == ['🎤 "hi"\n\nYou said: hi']


def test_silence_asks_again(voice):
    channel = FakeChannel()
    discord_bot.Chat(channel, EchoBrain, None).receive("", 111, audio=b"")
    assert "couldn't make out any words" in channel.wait_for(1)[0]


def test_voice_message_cancels_an_open_pin_question(voice):
    chat, channel = chat_with(approval.VoicePin("4227", None))
    chat.receive("unlock the front door", 111)
    channel.buttons.get(timeout=5)
    assert chat.receive("", 111, audio=b"four two two seven") is None  # cancels; the PIN goes in the pop-up
    channel.wait_for(3)
    assert lock_state() == "locked"


def test_which_voice_messages_are_listened_to(voice, monkeypatch):
    assert discord_bot.voice_trouble(30, 50_000) is None
    assert "5 minutes" in discord_bot.voice_trouble(900, 50_000)
    assert "too big" in discord_bot.voice_trouble(30, 50_000_000)
    monkeypatch.setattr(voicenotes, "available", lambda: "missing faster_whisper")
    assert "type it instead" in discord_bot.voice_trouble(30, 50_000)
