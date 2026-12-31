"""The Outlook calendar, against a stand-in for Microsoft Graph. Needs no msal, account or network."""

import datetime as dt
import json
import urllib.parse

import pytest

import briefing
import googleapps
import outlook
import tools
from helpers import call

UTC = dt.timezone.utc


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code = status
        self.content = json.dumps(body).encode() if body is not None else b""
        self.text = self.content.decode()

    def json(self):
        return json.loads(self.content)


class FakeGraph:
    """Answers like Microsoft Graph: UTC times with 7 decimals, paging, ids with / + =."""

    def __init__(self):
        self.requests, self.events, self.expire_next = [], {}, False

    def add(self, event_id, subject, start, minutes=60, all_day=False, cancelled=False, location="", mine=False,
            answer="accepted"):
        def graph_time(t):
            return {"dateTime": t.astimezone(UTC).replace(tzinfo=None).isoformat() + ".0000000", "timeZone": "UTC"}
        self.events[event_id] = {"id": event_id, "subject": subject, "isAllDay": all_day, "isCancelled": cancelled,
                                 "start": graph_time(start), "end": graph_time(start + dt.timedelta(minutes=minutes)),
                                 "location": {"displayName": location}, "bodyPreview": "notes",
                                 "isOrganizer": mine, "responseStatus": {"response": answer}}

    def __call__(self, method, url, headers=None, timeout=None, params=None, json=None):
        self.requests.append({"method": method, "url": url, "headers": headers, "params": params, "json": json})
        assert headers["Prefer"] == 'outlook.timezone="UTC"'
        if self.expire_next:
            self.expire_next = False
            return FakeResponse(401, {"error": {"message": "token expired"}})
        path = urllib.parse.urlparse(url).path
        if path.endswith("/me/calendarView"):
            if "page2" in url:
                return FakeResponse(200, {"value": list(self.events.values())[50:]})
            page = {"value": list(self.events.values())[:50]}
            if len(self.events) > 50:
                page["@odata.nextLink"] = outlook.GRAPH + "/me/calendarView?page2"
            return FakeResponse(200, page)
        if method == "POST":
            event = dict(json, id="NEW/1==", isAllDay=False, bodyPreview="")
            self.events[event["id"]] = event
            return FakeResponse(201, event)
        event_id = urllib.parse.unquote(path.rsplit("/", 1)[1])
        if event_id not in self.events:
            return FakeResponse(404, {"error": {"message": "The specified object was not found in the store."}})
        if method == "DELETE":
            del self.events[event_id]
            return FakeResponse(204)
        wanted = (params or {}).get("$select", "").split(",")
        return FakeResponse(200, {k: v for k, v in self.events[event_id].items() if k in wanted})


@pytest.fixture
def graph(monkeypatch):
    fake = FakeGraph()
    monkeypatch.setattr(outlook.requests, "request", fake)
    monkeypatch.setattr(outlook.OutlookCalendar, "_token", lambda self: "test-token")
    monkeypatch.setattr(googleapps, "google", googleapps.OutlookWithMail(outlook.OutlookCalendar()))
    return fake


def soon(hours):
    return dt.datetime.now(UTC).replace(microsecond=0) + dt.timedelta(hours=hours)


def test_graph_times_are_read_in_utc():
    assert outlook._parse({"dateTime": "2026-12-25T15:00:00.1234567", "timeZone": "UTC"}, False) == \
        dt.datetime(2026, 12, 25, 15, 0, tzinfo=UTC)
    assert outlook._parse({"dateTime": "2026-12-25T00:00:00.0000000", "timeZone": "UTC"}, True) == dt.date(2026, 12, 25)
    with pytest.raises(ValueError):
        outlook._parse({"dateTime": "2026-12-25T15:00:00", "timeZone": "Pacific Standard Time"}, False)


def test_list_events_follows_pages_and_skips_cancelled(graph):
    for k in range(55):
        graph.add(f"e{k}", f"Focus block {k}", soon(1 + k / 60))
    graph.add("gone", "Cancelled sync", soon(2), cancelled=True)
    text = call("list_events", days=2)
    assert text.count("Focus block") == 55
    assert "Cancelled sync" not in text
    assert text.startswith(googleapps.UNTRUSTED)  # titles are written by other people too
    assert sum("calendarView" in r["url"] for r in graph.requests) == 2


def test_search_filters_by_title_and_place(graph):
    graph.add("a", "Dentist", soon(2), location="Smile Dental")
    graph.add("b", "Standup", soon(3), location="Teams")
    text = call("list_events", days=2, search="smile")
    assert "Dentist" in text and "Standup" not in text


def test_create_event_sends_utc_and_retries_an_expired_token(graph):
    graph.expire_next = True
    text = call("create_event", title="Call Mom", start="2026-12-25T15:00", duration_minutes=30)
    assert text.startswith("Added to calendar:") and "Call Mom" in text
    body = graph.requests[-1]["json"]
    start = googleapps.parse_time("2026-12-25T15:00").astimezone(UTC).replace(tzinfo=None)
    assert body["start"] == {"dateTime": start.isoformat(timespec="seconds"), "timeZone": "UTC"}
    assert "attendees" not in body


def test_invitations_need_approval(graph, typed):
    typed("n")
    assert call("create_event", title="Review", start="2026-12-25T15:00", attendees=["sam@example.com"]) == \
        "The user declined, so no event was created."
    assert not any(r["method"] == "POST" for r in graph.requests)
    typed("y")
    call("create_event", title="Review", start="2026-12-25T15:00", attendees=["sam@example.com"])
    assert graph.requests[-1]["json"]["attendees"] == [{"emailAddress": {"address": "sam@example.com"}, "type": "required"}]


def test_delete_quotes_the_id_and_needs_approval(graph, typed):
    graph.add("AAMk/a+b=", "Standup", soon(2))
    typed("y")
    assert call("delete_event", event_id="AAMk/a+b=") == "Deleted: Standup."
    assert graph.requests[-1]["method"] == "DELETE" and graph.requests[-1]["url"].endswith("/me/events/AAMk%2Fa%2Bb%3D")
    assert "AAMk/a+b=" not in graph.events


def test_unknown_event_is_a_clear_error(graph):
    text, is_error = tools.run_tool("delete_event", {"event_id": "nope"})
    assert is_error and "No event with that id" in text


def test_without_gmail_there_is_no_inbox(graph):
    with pytest.raises(RuntimeError, match="Email isn't set up"):
        googleapps.google.search_email("is:unread", 5)
    assert briefing.email_section() is None
    assert briefing.calendar_section().startswith("Calendar:")


def test_with_gmail_too_email_still_works(graph, monkeypatch):
    monkeypatch.setattr(googleapps, "google", googleapps.OutlookWithMail(outlook.OutlookCalendar(), googleapps.DemoBackend()))
    assert "Sam Lee" in call("check_email")
    assert briefing.email_section().startswith("Email:")


def test_it_is_clear_whose_event_it_is_and_whether_it_is_off(graph):
    graph.add("mine", "Dentist", soon(1), mine=True, answer="organizer")
    graph.add("theirs", "Project review", soon(2))
    graph.add("no", "Party", soon(3), answer="declined")
    graph.add("off", "Standup", soon(4), cancelled=True)
    now = dt.datetime.now(UTC)
    listed = {e["title"]: e for e in googleapps.google.list_events(now, now + dt.timedelta(days=1))}
    assert "Standup" not in listed
    for title, event_id, mine, declined, cancelled in [("Dentist", "mine", True, False, False),
                                                       ("Project review", "theirs", False, False, False),
                                                       ("Party", "no", False, True, False),
                                                       ("Standup", "off", False, False, True)]:
        for event in [googleapps.google.get_event(event_id)] + ([listed[title]] if title in listed else []):
            assert (event["mine"], event["declined"], event["cancelled"]) == (mine, declined, cancelled), title
