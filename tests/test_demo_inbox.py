"""The demo calendar and inbox (JARVIS_GOOGLE=demo): reading, and the checks before sending or deleting."""

import datetime as dt

import pytest

import googleapps
import tools
from helpers import call


@pytest.fixture
def demo():
    return googleapps.google


def test_list_events_today(demo):
    text = call("list_events")
    assert text.startswith(googleapps.UNTRUSTED)
    assert "Team standup" in text and "Lunch with Sam" in text
    assert "Dentist" not in text  # tomorrow


def test_list_events_search_over_several_days():
    text = call("list_events", days=3, search="dentist")
    assert "Dentist @ Smile Dental" in text and "standup" not in text


def test_create_event_without_guests_needs_no_approval(demo):
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    text = call("create_event", title="Gym", start=f"{tomorrow}T18:00", duration_minutes=45)
    assert text.startswith("Added to calendar:") and "Gym" in text
    event = demo.events[-1]
    assert event["end"] - event["start"] == dt.timedelta(minutes=45)


def test_invitation_declined_creates_nothing(typed, demo):
    keyboard = typed("n")
    before = len(demo.events)
    text = call("create_event", title="Party", start="2030-01-01T20:00", attendees=["friend@example.com"])
    assert text == "The user declined, so no event was created."
    assert len(demo.events) == before
    assert "friend@example.com" in keyboard.questions[0]


def test_invitation_approved(typed, demo):
    typed("y")
    call("create_event", title="Party", start="2030-01-01T20:00", attendees=["friend@example.com"])
    assert demo.events[-1]["title"] == "Party"


def test_delete_event_declined_keeps_it(typed, demo):
    typed("n")
    assert call("delete_event", event_id="evt3") == "The user declined, so the event was kept."
    assert any(e["id"] == "evt3" for e in demo.events)


def test_delete_event_approved(typed, demo):
    typed("y")
    assert call("delete_event", event_id="evt3") == "Deleted: Dentist."
    assert not any(e["id"] == "evt3" for e in demo.events)


def test_delete_unknown_event_is_an_error():
    text, is_error = tools.run_tool("delete_event", {"event_id": "evt99"})
    assert is_error and "No event with id evt99" in text


def test_check_email_marks_text_as_untrusted():
    text = call("check_email")
    assert text.startswith(googleapps.UNTRUSTED)
    assert "[id: msg1] From Sam Lee" in text and "[id: msg3]" in text


def test_check_email_search_and_count():
    assert "msg2" in call("check_email", search="from:priya slides")
    assert call("check_email", search="nothing matches this") == "No emails found."
    assert call("check_email", count=1).count("[id:") == 1


def test_read_email():
    text = call("read_email", email_id="msg2")
    assert text.startswith(googleapps.UNTRUSTED)
    assert "Subject: Project review slides" in text and "send me the slides" in text


def test_draft_needs_no_approval(demo):
    call("draft_email", to="priya@example.com", subject="Slides", body="Attached.")
    assert demo.drafts == [("priya@example.com", "Slides", "Attached.")]


def test_send_email_declined_sends_nothing(typed, demo):
    keyboard = typed("n")
    text = call("send_email", to="priya@example.com", subject="Slides", body="Attached.")
    assert text.startswith("The user declined, so nothing was sent.")
    assert demo.sent == []
    assert "priya@example.com" in keyboard.questions[0] and "Attached." in keyboard.questions[0]


def test_send_email_approved(typed, demo):
    typed("y")
    assert call("send_email", to="priya@example.com", subject="Slides", body="Attached.") == \
        "Email sent to priya@example.com."
    assert demo.sent == [("priya@example.com", "Slides", "Attached.")]


def test_send_email_refused_when_nobody_can_approve(monkeypatch, demo):
    monkeypatch.setattr(tools, "keyboard", False)
    text, _ = tools.run_tool("send_email", {"to": "x@example.com", "subject": "s", "body": "b"})
    assert text.startswith("Not done")
    assert demo.sent == []


def test_reply_declined_sends_nothing(typed, demo):
    typed("n")
    assert call("reply_to_email", email_id="msg1", body="See you!").startswith("The user declined")
    assert demo.sent == []


def test_reply_approved(typed, demo):
    typed("y")
    assert call("reply_to_email", email_id="msg1", body="See you!") == "Reply sent to Sam Lee <sam@example.com>."
    assert demo.sent == [("Sam Lee <sam@example.com>", "Re: Lunch today?", "See you!")]


def test_reply_as_draft_needs_no_approval(demo):
    assert call("reply_to_email", email_id="msg1", body="See you!", send=False) == \
        "Reply saved as a draft to Sam Lee <sam@example.com>."
    assert demo.sent == [] and len(demo.drafts) == 1


def test_extract_body_prefers_plain_text_and_strips_html():
    import base64

    def part(mime, text):
        return {"mimeType": mime, "body": {"data": base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")}}

    both = {"mimeType": "multipart/alternative",
            "parts": [part("text/html", "<p>Hi</p>"), part("text/plain", "Hi there")]}
    assert googleapps.extract_body(both) == "Hi there"
    html_only = {"mimeType": "text/html", "body": part("text/html",
                 "<style>p{}</style><p>Hello &amp; welcome</p><script>x()</script>")["body"]}
    assert googleapps.extract_body(html_only) == "Hello & welcome"
    assert googleapps.extract_body({"mimeType": "image/png"}) == "(no readable text)"


def test_mail_he_has_seen_can_be_left_out(demo):
    everything = [m["id"] for m in demo.search_email("is:unread", 10)]
    assert [m["id"] for m in demo.search_email("is:unread", 1, skip=everything[:1])] == everything[1:2]


def test_the_demo_calendar_knows_whose_event_it_is(demo):
    assert demo.create_event("Gym", dt.datetime.now(googleapps.local_tz()), dt.datetime.now(googleapps.local_tz()))["mine"]
    whose = {e["title"]: e["mine"] for e in demo.events}
    assert whose["Dentist"] and not whose["Project review"]


def test_an_event_someone_called_off_is_not_listed(demo):
    demo.get_event("evt3")["cancelled"] = True
    assert "Dentist" not in call("list_events", days=3)
    assert demo.get_event("evt3")["cancelled"]
