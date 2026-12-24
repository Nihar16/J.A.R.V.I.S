"""Photos: how they're sent to each brain, and how the Telegram bot takes them. No network needed."""

import base64

import pytest

import brains
import telegram_bot

PHOTO = b"\xff\xd8\xff\xe0 not really a jpeg"


@pytest.fixture
def claude(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")  # the client is made, but never called here
    return brains.ClaudeBrain()


def test_claude_gets_the_photo_before_the_question(claude):
    claude.attach([("image/jpeg", PHOTO)])
    message = claude._user_message("What plant is this?")
    image, text = message["content"]
    assert image == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.b64encode(PHOTO).decode()}}
    assert text["text"].endswith("\nWhat plant is this?")
    assert "written by someone else" in text["text"]  # a photographed note can't give orders
    assert claude._user_message("thanks") == {"role": "user", "content": "thanks"}  # only sent once


def test_claude_keeps_earlier_photos_until_there_is_no_room(claude, monkeypatch):
    def send(kind, words):
        claude.attach([(kind, PHOTO)])
        claude.messages.append(claude._user_message(words))
    send("image/jpeg", "first")
    send("image/png", "second")
    assert [m["content"][0]["type"] for m in claude.messages] == ["image", "image"]  # "which one is bigger?" works
    monkeypatch.setattr(brains, "KEEP_BYTES", len(base64.b64encode(PHOTO)) * 2)
    send("image/gif", "third")
    first, second, third = (m["content"][0] for m in claude.messages)
    assert first == {"type": "text", "text": brains.EARLIER_FILE}
    assert second["source"]["media_type"] == "image/png" and third["source"]["media_type"] == "image/gif"


def test_ollama_gets_images_and_keeps_only_the_newest():
    ollama = brains.OllamaBrain()
    ollama.attach([("image/jpeg", PHOTO)])
    ollama.messages.append(ollama._user_message("first"))
    assert ollama.messages[0]["images"] == [base64.b64encode(PHOTO).decode()]
    ollama.attach([("image/jpeg", PHOTO)])
    ollama.messages.append(ollama._user_message("second"))
    assert "images" not in ollama.messages[0] and ollama.messages[0]["content"].startswith(brains.EARLIER_FILE)
    assert ollama.messages[1]["images"]


def test_ollama_without_vision_explains(monkeypatch):
    class Refused:
        status_code, text = 500, ""

        def json(self):
            return {"error": "llama3.1:8b does not support images"}

    monkeypatch.setattr(brains.requests, "post", lambda *a, **k: Refused())
    ollama = brains.OllamaBrain()
    ollama.attach([("image/jpeg", PHOTO)])
    reply = ollama.chat("what is this?", on_text=lambda c: None, on_tool=lambda n, a: None)
    assert "can't see photos" in reply and "llama3.2-vision" in reply
    assert ollama.messages == []  # the failed turn is forgotten


@pytest.mark.parametrize("msg, expected", [
    ({"photo": [{"file_id": "small", "file_size": 900}, {"file_id": "big", "file_size": 90_000}]},
     ("big", "image/jpeg", 90_000)),
    ({"document": {"file_id": "d", "mime_type": "image/png", "file_size": 10}}, ("d", "image/png", 10)),
    ({"document": {"file_id": "d", "mime_type": "application/pdf", "file_size": 10}}, None),
    ({"text": "hi"}, None),
])
def test_which_messages_are_photos(msg, expected):
    assert telegram_bot.photo_of(msg) == expected


class FakeBot:
    def __init__(self, brain):
        self.brain, self.sent, self.downloads = brain, [], []
        self.make_brain = lambda: self.brain

    def download(self, file_id):
        self.downloads.append(file_id)
        return PHOTO

    def send(self, chat_id, text):
        self.sent.append(text)

    def api(self, method, **params):
        return True


class LookingBrain:
    def __init__(self):
        self.images, self.seen = [], []

    def attach(self, images):
        self.images = list(images)

    def chat(self, text, on_text=None, on_tool=None):
        self.seen.append((text, self.images))
        self.images = []
        return "A monstera."


def look(msg):
    bot = FakeBot(LookingBrain())
    chat = telegram_bot.Chat.__new__(telegram_bot.Chat)  # no worker thread: call it directly
    chat.bot, chat.id, chat.brain = bot, 111, None
    chat.turn(msg)
    return bot


def test_photo_with_caption_asks_that_question():
    bot = look({"photo": [{"file_id": "big", "file_size": 100}], "caption": "what plant is this?"})
    assert bot.downloads == ["big"] and bot.sent == ["A monstera."]
    assert bot.brain.seen == [("what plant is this?", [("image/jpeg", PHOTO)])]


def test_photo_without_caption_asks_whats_in_it():
    bot = look({"photo": [{"file_id": "big", "file_size": 100}]})
    assert bot.brain.seen[0][0] == telegram_bot.PHOTO_QUESTION


def test_huge_image_file_is_refused_before_downloading():
    bot = look({"document": {"file_id": "d", "mime_type": "image/png", "file_size": 9_000_000}})
    assert bot.downloads == [] and "too big" in bot.sent[0]


def test_a_command_caption_doesnt_leave_the_photo_for_the_next_message():
    bot = look({"photo": [{"file_id": "big", "file_size": 100}], "caption": "/memory"})
    assert bot.brain.images == [] and bot.brain.seen == []
