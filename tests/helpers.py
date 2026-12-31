"""Small helpers shared by the tests."""

import requests
from urllib3.exceptions import MaxRetryError, NewConnectionError

import tools


def no_internet(url="https://example.com"):
    """The error that requests raises when it can't even connect."""
    return requests.ConnectionError(MaxRetryError(None, url, NewConnectionError(None, "no internet")))


def call(name, **args):
    """Run a tool the way the brains do (through validation). Returns the text, failing on errors."""
    text, is_error = tools.run_tool(name, args)
    assert not is_error, text
    return text


class FakeTwilio:
    """Stands in for Twilio: remembers the calls it's asked to make, and says how each one went."""

    def __init__(self, monkeypatch):
        import phone
        self.calls = []             # what each call was asked for
        self.answers = []           # how the next calls go, e.g. ["no-answer", "completed"]. The last one stays
        self.account = (200, {"status": "active"})
        self.refuse = None          # (HTTP status, body): say no to every call
        self.down = False           # no internet
        self.lost = None            # an exception: the calls are made, but this happens to Twilio's answers
        self.before_look = lambda: None  # an exception it returns is raised when he asks how the call went
        self._went = {}
        for name, value in {"JARVIS_CALL_ME": "+12025550123", "TWILIO_PHONE_NUMBER": "+12025550199",
                            "TWILIO_ACCOUNT_SID": "AC123", "TWILIO_AUTH_TOKEN": "secret"}.items():
            monkeypatch.setenv(name, value)
        monkeypatch.setattr(phone, "POLL", 0)
        monkeypatch.setattr(phone.requests, "request", self)

    def __call__(self, method, url, auth=None, data=None, timeout=None):
        assert url.startswith("https://api.twilio.com/2010-04-01/Accounts/AC123")
        assert auth == ("AC123", "secret") and timeout
        if self.down:
            raise no_internet(url)
        path = url.split("/Accounts/AC123")[1]
        if path == ".json":
            return FakeAnswer(*self.account)
        if method == "POST":
            assert path == "/Calls.json"
            if self.refuse:
                return FakeAnswer(*self.refuse)
            self.calls.append(data)
            sid = f"CA{len(self.calls)}"
            self._went[sid] = ["queued", self.answers.pop(0) if len(self.answers) > 1 else
                               self.answers[0] if self.answers else "completed"]
            if self.lost:
                raise self.lost
            return FakeAnswer(201, {"sid": sid, "status": "queued"})
        trouble = self.before_look()
        if trouble:
            raise trouble
        steps = self._went[path[len("/Calls/"):-len(".json")]]
        return FakeAnswer(200, {"status": steps.pop(0) if len(steps) > 1 else steps[0]})


class FakeAnswer:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        if self.body is None:
            raise ValueError("not JSON")
        return self.body
