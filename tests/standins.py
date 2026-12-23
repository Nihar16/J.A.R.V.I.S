"""
Stand-ins for the two brains' models, so tests run without an API key or Ollama.

Each stand-in plays a script: a list of model turns. A turn is a list of steps, made with
say("text") and call("tool_name", arg=value). Use them to act out a model that has been
fooled by an email: the tests then check what Jarvis lets that model do.
"""

import json
import os
from types import SimpleNamespace

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used")  # ClaudeBrain builds a real client first


def say(text):
    return SimpleNamespace(type="text", text=text)


def call(name, **args):
    return SimpleNamespace(type="tool_use", name=name, input=args, id=f"toolu_{name}_{id(args)}")


class FakeClaude:
    """Takes the place of anthropic.Anthropic() on a ClaudeBrain: brain.client = FakeClaude(turns)."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **request):
        self.requests.append(request)
        return _Stream(self.turns.pop(0) if self.turns else [say("Done.")])


class _Stream:
    def __init__(self, blocks):
        self.blocks = blocks

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for b in self.blocks:
            if b.type == "text":
                yield SimpleNamespace(type="text", text=b.text)

    def get_final_message(self):
        uses_tools = any(b.type == "tool_use" for b in self.blocks)
        return SimpleNamespace(content=self.blocks, stop_reason="tool_use" if uses_tools else "end_turn")


class FakeOllama:
    """Takes the place of requests.post in brains.py: brains.requests.post = FakeOllama(turns)."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.requests = []

    def __call__(self, url, json=None, **kwargs):
        self.requests.append(json)
        return _OllamaResponse(self.turns.pop(0) if self.turns else [say("Done.")])


class _OllamaResponse:
    status_code = 200

    def __init__(self, steps):
        self.steps = steps

    def raise_for_status(self):
        pass

    def iter_lines(self):
        text = "".join(s.text for s in self.steps if s.type == "text")
        calls = [{"function": {"name": s.name, "arguments": s.input}} for s in self.steps if s.type == "tool_use"]
        message = {"role": "assistant", "content": text}
        if calls:
            message["tool_calls"] = calls
        yield json.dumps({"message": message, "done": True}).encode()
