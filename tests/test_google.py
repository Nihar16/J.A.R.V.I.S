"""Google Calendar and Gmail, as far as it goes without an account: stand-ins for Google's own library."""

import datetime as dt
import sys
import types

import pytest

import googleapps
import outlook


def google_event(**more):
    return {"id": "e1", "summary": "Project review", "start": {"dateTime": "2026-12-30T15:00:00Z"},
            "end": {"dateTime": "2026-12-30T16:00:00Z"}, "organizer": {"email": "priya@example.com"}, **more}


class Request:
    def __init__(self, answer):
        self.answer = answer

    def execute(self):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class HttpError(Exception):
    """Like googleapiclient.errors.HttpError."""

    def __init__(self, status):
        super().__init__(f"<HttpError {status}>")
        self.resp = types.SimpleNamespace(status=status)


@pytest.fixture
def backend():
    return googleapps.GoogleBackend()


# ---------------------------------------------------------------- whose event it is, and whether it's off

@pytest.mark.parametrize("more, mine, declined", [
    ({}, False, False),
    ({"organizer": {"email": "me@example.com", "self": True}}, True, False),
    ({"attendees": [{"email": "me@example.com", "self": True, "responseStatus": "declined"}]}, False, True),
    ({"attendees": [{"email": "me@example.com", "self": True, "responseStatus": "accepted"},
                    {"email": "sam@example.com", "responseStatus": "declined"}]}, False, False),  # that's Sam's answer
])
def test_it_is_clear_whose_event_it_is(backend, more, mine, declined):
    event = backend._event(google_event(**more))
    assert (event["mine"], event["declined"], event["cancelled"]) == (mine, declined, False)


def test_a_cancelled_event_may_have_nothing_but_its_id(backend, monkeypatch):
    """Google: "Deleted events are only guaranteed to have the id field populated." """
    monkeypatch.setattr(backend, "_calendar", types.SimpleNamespace(events=lambda: types.SimpleNamespace(
        get=lambda calendarId, eventId: Request({"id": eventId, "status": "cancelled"}))))
    event = backend.get_event("e1")
    assert event["cancelled"] and event["start"] is None and event["title"] == "(no title)"


@pytest.mark.parametrize("status", [404, 410])
def test_an_event_that_is_gone(backend, monkeypatch, status):
    monkeypatch.setattr(backend, "_calendar", types.SimpleNamespace(events=lambda: types.SimpleNamespace(
        get=lambda **asked: Request(HttpError(status)))))
    with pytest.raises(ValueError, match="No event with id e1"):
        backend.get_event("e1")


def test_google_having_trouble_does_not_mean_the_event_is_gone(backend, monkeypatch):
    monkeypatch.setattr(backend, "_calendar", types.SimpleNamespace(events=lambda: types.SimpleNamespace(
        get=lambda **asked: Request(HttpError(503)))))
    with pytest.raises(HttpError):
        backend.get_event("e1")


def test_a_full_week_is_listed_to_the_end(backend, monkeypatch):
    asked = []

    def list_them(**params):
        asked.append(params)
        return Request({"items": [google_event(id=f"e{k}") for k in range(80)][:params["maxResults"]]})
    monkeypatch.setattr(backend, "_calendar", types.SimpleNamespace(
        events=lambda: types.SimpleNamespace(list=list_them)))
    now = dt.datetime.now(dt.timezone.utc)
    assert len(backend.list_events(now, now + dt.timedelta(days=8))) == 80


# ---------------------------------------------------------------- only the new mail

def test_mail_he_has_seen_is_not_fetched_again(backend, monkeypatch):
    asked, fetched = [], []

    class Messages:
        def list(self, **params):
            asked.append(params)
            return Request({"messages": [{"id": f"m{k}"} for k in range(1, 6)][:params["maxResults"]]})

        def get(self, userId, id, format, metadataHeaders):
            fetched.append(id)
            return Request({"id": id, "snippet": "Hi", "payload": {"headers": [{"name": "Subject", "value": id}]}})
    monkeypatch.setattr(backend, "_gmail", types.SimpleNamespace(
        users=lambda: types.SimpleNamespace(messages=lambda: Messages())))

    found = backend.search_email("is:unread", 2, skip=["m1", "m2", "m3"])
    assert [m["id"] for m in found] == ["m4", "m5"] == fetched
    assert asked[0]["maxResults"] == 5  # the seen ones come first in the list, so it has to be longer
    backend.search_email("is:unread", 2, skip=[f"x{k}" for k in range(900)])
    assert asked[1]["maxResults"] == 500  # Gmail's limit


# ---------------------------------------------------------------- a connection for work in the background

def test_work_in_the_background_has_its_own_connection(monkeypatch):
    """Google's library isn't made for two threads at once, and the chat uses it too."""
    mine = googleapps.GoogleBackend()
    monkeypatch.setattr(googleapps, "google", mine)
    other = googleapps.for_background()
    assert isinstance(other, googleapps.GoogleBackend) and other is not mine and other.sign_in is False

    calendar = outlook.OutlookCalendar()
    monkeypatch.setattr(googleapps, "google", googleapps.OutlookWithMail(calendar, mine))
    both = googleapps.for_background()
    assert both.calendar is calendar and both.has_email
    assert both.mail is not mine and both.mail.sign_in is False

    monkeypatch.setattr(googleapps, "google", googleapps.OutlookWithMail(calendar))
    assert googleapps.for_background().has_email is False


def test_the_pretend_inbox_is_the_same_one_everywhere():
    assert googleapps.for_background() is googleapps.google


class RefreshError(Exception):
    """Like google.auth.exceptions.RefreshError: you took the permission back, or it's too old."""


class TransportError(Exception):
    """Like google.auth.exceptions.TransportError: no connection."""


@pytest.fixture
def sign_in(monkeypatch, tmp_path):
    """Stand-ins for Google's sign-in. sign_in.refresh is what happens when the saved permission is renewed, and
    sign_in.pages counts the sign-in pages that opened."""
    state = types.SimpleNamespace(refresh=None, pages=0)

    class Credentials:
        valid, expired, refresh_token = False, True, "r"

        @classmethod
        def from_authorized_user_file(cls, *args):
            return cls()

        def refresh(self, request):
            raise state.refresh

        def to_json(self):
            return "{}"

    class Flow:
        @classmethod
        def from_client_secrets_file(cls, *args):
            return cls()

        def run_local_server(self, port):
            state.pages += 1
            return Credentials()
    for name, content in {"google": {}, "google.auth": {}, "google.auth.transport": {}, "google.oauth2": {},
                          "google.auth.transport.requests": {"Request": object}, "google_auth_oauthlib": {},
                          "google.auth.exceptions": {"RefreshError": RefreshError, "TransportError": TransportError},
                          "google.oauth2.credentials": {"Credentials": Credentials},
                          "google_auth_oauthlib.flow": {"InstalledAppFlow": Flow}}.items():
        module = types.ModuleType(name)
        module.__dict__.update(content)
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(googleapps, "TOKEN_FILE", tmp_path / "token.json")
    return state


def test_the_background_never_opens_the_sign_in_page(sign_in, tmp_path):
    background = googleapps.GoogleBackend(sign_in=False)
    with pytest.raises(RuntimeError, match="python googleapps.py"):  # you never signed in
        background._creds()
    (tmp_path / "token.json").write_text("{}")
    sign_in.refresh = RefreshError("invalid_grant")
    with pytest.raises(RuntimeError, match="python googleapps.py"):  # or have to do it again
        background._creds()
    assert sign_in.pages == 0
    googleapps.GoogleBackend()._creds()
    assert sign_in.pages == 1


@pytest.mark.parametrize("in_the_background", [True, False])
def test_no_internet_is_no_reason_to_sign_in_again(sign_in, tmp_path, in_the_background):
    (tmp_path / "token.json").write_text("{}")
    sign_in.refresh = TransportError("no internet")
    with pytest.raises(TransportError):
        googleapps.GoogleBackend(sign_in=not in_the_background)._creds()
    assert sign_in.pages == 0


def test_times_stay_as_they_were(backend):
    event = backend._event(google_event())
    assert event["start"] == dt.datetime(2026, 12, 30, 15, tzinfo=dt.timezone.utc)
    assert backend._event(google_event(start={"date": "2026-12-30"}))["start"] == dt.date(2026, 12, 30)
