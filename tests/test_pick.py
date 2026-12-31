"""A small model picks from a numbered list, e.g. which emails are worth a phone call. No network or account needed."""

import types

import pytest

import brains


def answer(text, stop_reason="end_turn"):
    """What Claude sends back: he may think first, then comes the text."""
    blocks = [types.SimpleNamespace(type="thinking", thinking="")]
    if text is not None:
        blocks.append(types.SimpleNamespace(type="text", text=text))
    return types.SimpleNamespace(stop_reason=stop_reason, content=blocks)


@pytest.fixture
def claude(monkeypatch):
    """claude.brain answers with claude.reply. What it was asked is in claude.asked."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")  # the client is made, but never called here
    claude = types.SimpleNamespace(asked=[], reply=answer('{"numbers": [2, 3]}'), brain=brains.ClaudeBrain())

    def create(**request):
        claude.asked.append(request)
        return claude.reply
    monkeypatch.setattr(claude.brain.client.messages, "create", create)
    return claude


def test_claude_picks_by_number(claude):
    assert claude.brain.pick("Which are urgent?", "1. a\n2. b\n3. c") == [2, 3]
    asked = claude.asked[0]
    assert asked["system"] == "Which are urgent?" and asked["messages"] == [{"role": "user", "content": "1. a\n2. b\n3. c"}]
    assert asked["output_config"]["format"]["type"] == "json_schema"
    # a small model has no other one to fall back to, and needs room to think before it answers
    assert "fallbacks" not in asked and "temperature" not in asked and asked["max_tokens"] >= 1000
    assert asked["timeout"] <= 60  # the calendar has to wait until it's done


def test_a_small_model_does_it_unless_you_choose_another(claude, monkeypatch):
    claude.brain.pick("", "")
    monkeypatch.setenv("JARVIS_CALL_MODEL", "claude-sonnet-5-6")
    claude.brain.pick("", "")
    small, chosen = (asked["model"] for asked in claude.asked)
    assert "haiku" in small and small != claude.brain.model and chosen == "claude-sonnet-5-6"


def test_claude_may_refuse_to_read_it(claude):
    claude.reply = answer(None, "refusal")
    assert claude.brain.pick("", "") is None


def test_half_an_answer_is_no_answer(claude):
    claude.reply = answer('{"numbers": [2', "max_tokens")
    with pytest.raises(RuntimeError, match="max_tokens"):
        claude.brain.pick("", "")


class Ollama:
    def __init__(self, content, status=200):
        self.content, self.status_code, self.asked = content, status, []

    def __call__(self, url, json=None, timeout=None):
        self.asked.append((url, json))
        return self

    def raise_for_status(self):
        if self.status_code >= 400:
            raise brains.requests.HTTPError(str(self.status_code))

    def json(self):
        return {"message": {"content": self.content}}


@pytest.mark.parametrize("content, numbers", [('{"numbers": [1]}', [1]), ('{"numbers": []}', []),
                                              ('<think>number 2?</think>\n{"numbers": [3]}', [3])])
def test_a_local_model_picks_too(monkeypatch, content, numbers):
    ollama = Ollama(content)
    monkeypatch.setattr(brains.requests, "post", ollama)
    assert brains.OllamaBrain().pick("Which are urgent?", "1. a") == numbers
    url, asked = ollama.asked[0]
    assert url.endswith("/api/chat") and asked["stream"] is False
    assert asked["format"]["required"] == ["numbers"]
    assert [m["content"] for m in asked["messages"]] == ["Which are urgent?", "1. a"]


@pytest.mark.parametrize("content", ["Number 2 is urgent.", "", '{"numbers": "2"}', "[2]"])
def test_a_local_model_that_does_not_stick_to_the_form(monkeypatch, content):
    monkeypatch.setattr(brains.requests, "post", Ollama(content))
    with pytest.raises(RuntimeError, match="no usable answer"):
        brains.OllamaBrain().pick("", "")
