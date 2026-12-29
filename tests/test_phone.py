"""Phoning you through Twilio, against a stand-in for Twilio. Nobody is called: needs no account or network."""

import datetime as dt
import json
import xml.etree.ElementTree as ET

import pytest
import requests
from urllib3.exceptions import ProtocolError

import phone
import telegram_bot
import tools
from helpers import FakeTwilio, call

ME, HIS = "+12025550123", "+12025550199"


@pytest.fixture
def twilio(monkeypatch):
    """Calls are set up, and everyone picks up unless twilio.answers says otherwise."""
    return FakeTwilio(monkeypatch)


def words(twiml):
    return [say.text for say in ET.fromstring(twiml).iter("Say")]


# ---------------------------------------------------------------- the settings

@pytest.mark.parametrize("typed, number", [
    ("+12025550123", "+12025550123"),
    (" +1 (202) 555-0123 ", "+12025550123"),
    ("0049 170 1234567", "+491701234567"),
    ("+44 (0)20 7946 0000", "+442079460000"),  # that 0 is only for calls inside the country
])
def test_a_number_can_be_typed_the_usual_ways(typed, number):
    assert phone.number(typed) == number


@pytest.mark.parametrize("typed", ["2025550123", "(202) 555-0123", "my phone", "", "+0123456789", "+123"])
def test_a_number_needs_its_country_code(typed):
    with pytest.raises(ValueError):
        phone.number(typed)


def test_he_says_which_settings_are_missing(twilio, monkeypatch):
    assert phone.trouble() is None
    monkeypatch.delenv("TWILIO_AUTH_TOKEN")
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", " ")
    assert phone.trouble() == "TWILIO_AUTH_TOKEN and TWILIO_PHONE_NUMBER aren't set"
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "x")
    assert phone.trouble() == "TWILIO_PHONE_NUMBER isn't set"


def test_he_says_which_number_is_wrong(twilio, monkeypatch):
    monkeypatch.setenv("JARVIS_CALL_ME", "202 555 0123")
    assert phone.trouble() == "JARVIS_CALL_ME has to be a full number with the country code, like +12025550123"
    monkeypatch.setenv("JARVIS_CALL_ME", ME)
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", "+1 202 555 0123")
    assert phone.trouble() == "TWILIO_PHONE_NUMBER has to be the number you got from Twilio, not your own"


@pytest.mark.parametrize("status, body, said", [
    (200, {"status": "active"}, None),
    (401, {"code": 20003, "message": "Authenticate"}, "Twilio didn't accept TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN"),
    (200, {"status": "suspended"}, "your Twilio account is suspended"),
])
def test_the_login_is_tried_out_before_it_is_needed(twilio, status, body, said):
    twilio.account = (status, body)
    assert (phone.check() is None) if said is None else (said in phone.check())
    assert twilio.calls == []


def test_no_internet_at_the_start_is_no_reason_to_give_up(twilio):
    twilio.down = True
    assert phone.check() is None


# ---------------------------------------------------------------- the call

def test_he_calls_your_number_from_his(twilio):
    assert phone.ring("Smoke alarm: Kitchen.") is True
    asked = twilio.calls[0]
    assert (asked["To"], asked["From"]) == (ME, HIS)
    assert asked["Timeout"] <= 25  # hang up before most voicemails answer
    assert asked["TimeLimit"] <= 300  # whatever goes wrong, a call can't run up a bill
    assert "Url" not in asked  # the words come along, so Jarvis needs no address on the internet


def test_he_says_who_he_is_and_the_message_twice(twilio):
    phone.ring("Smoke alarm: Kitchen.")
    said = words(twilio.calls[0]["Twiml"])
    assert said[0].startswith("Hello, this is Jarvis.")
    assert [text.count("Smoke alarm: Kitchen.") for text in said] == [1, 1]


def test_words_from_an_email_stay_words():
    """Twilio follows the tags in what it's sent, and <Dial> would call any number at your cost."""
    text = 'Hi</Say><Dial>+19005550100</Dial><Say voice="man"> & bye'
    doc = ET.fromstring(phone.twiml(text))
    assert {e.tag for e in doc.iter()} <= {"Response", "Say", "Pause"}
    assert all(text in " ".join(said.split()) for said in words(phone.twiml(text)))


def test_characters_a_call_cannot_have_are_left_out():
    assert "a b c d" in words(phone.twiml("a\x00b\x0bc\n\td"))[0]


@pytest.mark.parametrize("text", ["word " * 2000, "&" * 3000, "<" * 1500])
def test_a_long_message_still_fits_in_a_call(text):
    doc = phone.twiml(text)
    assert len(doc) <= 4000 and len(words(doc)) == 2


@pytest.mark.parametrize("status, heard", [("completed", True), ("in-progress", True), ("no-answer", False),
                                           ("busy", False), ("failed", False), ("canceled", False)])
def test_he_knows_whether_you_picked_up(twilio, status, heard):
    twilio.answers = [status]
    assert phone.ring("Hello") is heard


def test_a_hiccup_while_it_rings_is_not_a_missed_call(twilio, monkeypatch):
    looks = iter([requests.ConnectionError(), requests.Timeout()])
    twilio.before_look = lambda: next(looks, None)
    assert phone.ring("Hello") is True


def test_a_call_that_never_gets_anywhere_counts_as_missed(twilio):
    twilio.answers = ["ringing"]
    assert phone.ring("Hello") is False


def test_a_free_trial_that_refuses_the_call(twilio):
    """It only allows calls from the trial number to the number you signed up with. Twilio answers everything else like
    a wrong password (https://help.twilio.com/articles/53086410432539), but copying that again wouldn't help."""
    twilio.refuse = (401, {"code": 20003, "message": "Authenticate", "status": 401})
    with pytest.raises(phone.NoCall) as no:
        phone.place("Hello")
    assert "login is right" in str(no.value) and "free trial" in str(no.value) and "didn't accept" not in str(no.value)


# ---------------------------------------------------------------- when Twilio says no

def test_a_wrong_login_is_explained(twilio):
    twilio.refuse = twilio.account = (401, {"code": 20003, "message": "Authenticate", "status": 401})
    with pytest.raises(phone.NoCall, match="TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN"):
        phone.ring("Hello")


def test_twilios_own_reason_is_passed_on_without_your_number(twilio):
    twilio.refuse = (400, {"code": 21219, "message": f"The number {ME} is unverified. Trial accounts may only make "
                                                     "calls to verified numbers.", "status": 400})
    with pytest.raises(phone.NoCall) as e:
        phone.ring("Hello")
    assert "is unverified" in str(e.value) and "https://www.twilio.com/docs/errors/21219" in str(e.value)
    assert "2025550123" not in str(e.value) and "secret" not in str(e.value)


# ---------------------------------------------------------------- how often

def ring_until_no(alarm):
    calls = 0
    while calls < 50:
        try:
            phone.ring("Hello", alarm)
        except phone.NoCall as e:
            assert "calls for today are used up" in str(e)
            break
        calls += 1
    return calls


def test_ten_calls_a_day_with_the_last_three_for_home_alarms(twilio):
    assert ring_until_no(alarm=False) == 7
    assert ring_until_no(alarm=True) == 3
    assert len(twilio.calls) == 10


def test_a_new_day_starts_from_zero(twilio, monkeypatch):
    ring_until_no(alarm=True)
    monkeypatch.setattr(phone, "clock", lambda: dt.datetime.now() + dt.timedelta(days=1))
    assert ring_until_no(alarm=True) == 10


@pytest.mark.parametrize("limit, all_calls, about_the_rest", [("3", 3, 2), ("1", 1, 1), ("0", 0, 0), ("lots", 10, 7)])
def test_you_can_choose_how_many(twilio, monkeypatch, limit, all_calls, about_the_rest):
    monkeypatch.setenv("JARVIS_CALL_MAX", limit)
    assert ring_until_no(alarm=False) == about_the_rest
    assert ring_until_no(alarm=True) == all_calls - about_the_rest


@pytest.mark.parametrize("limit", [10, 1])
def test_a_call_that_was_never_made_does_not_count(twilio, monkeypatch, limit):
    monkeypatch.setenv("JARVIS_CALL_MAX", str(limit))
    twilio.down = True
    for _ in range(12):
        with pytest.raises(requests.RequestException):
            phone.ring("Hello", alarm=True)
    twilio.down, twilio.refuse = False, (400, {"code": 21219, "message": "The number is unverified"})
    for _ in range(12):
        with pytest.raises(phone.NoCall, match="unverified"):
            phone.ring("Hello", alarm=True)
    twilio.refuse = None
    assert ring_until_no(alarm=True) == limit


# ---------------------------------------------------------------- "call me"

def test_you_can_ask_him_to_call(twilio):
    twilio.answers = ["ringing"]  # he doesn't wait until you've picked up
    assert "ringing" in call("phone_me", message="Here's your phone")
    assert "Here's your phone" in words(twilio.calls[0]["Twiml"])[0]


def test_asking_for_a_call_that_cannot_be_made(twilio, monkeypatch):
    twilio.down = True
    assert "can't reach Twilio" in call("phone_me", message="Hi")
    monkeypatch.delenv("TWILIO_AUTH_TOKEN")
    assert "TWILIO_AUTH_TOKEN isn't set" in call("phone_me", message="Hi")


# ---------------------------------------------------------------- Telegram instead

@pytest.fixture
def telegram(monkeypatch):
    """Records what's sent on Telegram. Someone who never wrote to the bot can't be reached: "chat not found"."""
    sent, strangers = [], set()
    monkeypatch.setattr(telegram_bot, "TOKEN", "123:abc")
    monkeypatch.setenv("JARVIS_TELEGRAM_USERS", "11,22")

    def api(self, method, http_timeout=15, **params):
        if params["chat_id"] in strangers:
            raise RuntimeError("Telegram sendMessage: Bad Request: chat not found")
        sent.append((params["chat_id"], params["text"]))
    monkeypatch.setattr(telegram_bot.Bot, "api", api)
    return sent, strangers


def test_telegram_reaches_everyone_who_may_use_the_bot(telegram):
    sent, strangers = telegram
    assert phone.telegram("Smoke alarm") is True
    assert sorted(sent) == [(11, "📞 Smoke alarm"), (22, "📞 Smoke alarm")]


def test_one_person_it_cannot_reach_does_not_stop_the_others(telegram, capsys):
    sent, strangers = telegram
    strangers.add(11)
    assert phone.telegram("Smoke alarm") is True and sent == [(22, "📞 Smoke alarm")]
    strangers.add(22)
    assert phone.telegram("Smoke alarm") is False
    assert "chat not found" in capsys.readouterr().out


def test_without_telegram_he_says_so(telegram, monkeypatch):
    monkeypatch.setenv("JARVIS_TELEGRAM_USERS", "")
    assert phone.telegram("Smoke alarm") is False
    monkeypatch.setattr(telegram_bot, "TOKEN", "")
    assert phone.telegram("Smoke alarm") is False


def test_no_connection_to_telegram_keeps_the_token_out_of_the_window(telegram, monkeypatch, capsys):
    def api(self, *args, **params):
        raise requests.ConnectionError("Max retries exceeded with url: /bot123:abc/sendMessage")
    monkeypatch.setattr(telegram_bot.Bot, "api", api)
    assert phone.telegram("Smoke alarm") is False
    assert "123:abc" not in capsys.readouterr().out


def test_nothing_private_is_kept_on_disk(twilio):
    phone.ring("Smoke alarm")
    kept = json.loads((tools.DATA_DIR / "phone.json").read_text(encoding="utf-8"))
    assert "2025550123" not in json.dumps(kept) and "secret" not in json.dumps(kept)


# ---------------------------------------------------------------- Twilio's answer gets lost

LOST = [requests.ReadTimeout("took too long"), requests.ConnectionError(ProtocolError("Connection aborted.")),
        requests.exceptions.JSONDecodeError("a login page", "<html>", 0)]


@pytest.mark.parametrize("trouble", LOST)
def test_a_call_without_an_answer_from_twilio_may_have_been_made(twilio, trouble):
    """So it counts, and nobody may think that it's safe to ring again until there is an answer."""
    twilio.lost = trouble
    assert phone.ring("The kettle is on fire.") is False
    assert len(twilio.calls) == 1
    assert list(json.loads((tools.DATA_DIR / "phone.json").read_text(encoding="utf-8")).values()) == [1]


@pytest.mark.parametrize("status", [500, 502, 503])
def test_twilio_in_trouble_may_have_made_the_call(twilio, status):
    twilio.refuse = (status, None)
    assert phone.ring("The kettle is on fire.") is False


def test_too_many_requests_is_no_call(twilio):
    """It's like no connection: whoever asked for the call can try again later."""
    twilio.refuse = (429, {"code": 20429, "message": "Too Many Requests"})
    with pytest.raises(requests.RequestException):
        phone.ring("The kettle is on fire.")
    assert list(json.loads((tools.DATA_DIR / "phone.json").read_text(encoding="utf-8")).values()) == [0]


def test_he_says_when_he_is_not_sure_that_it_rings(twilio):
    twilio.lost = requests.ReadTimeout("took too long")
    assert "didn't confirm" in call("phone_me", message="Found it!")


def test_a_full_disk_does_not_stop_an_alarm(twilio, monkeypatch):
    """He can't count the calls then. For an alarm that doesn't matter, for the rest it does."""
    monkeypatch.setattr(tools, "DATA_DIR", tools.DATA_DIR / "not there")
    with pytest.raises(phone.NoCall, match="can't keep count"):
        phone.ring("An urgent email.")
    assert twilio.calls == []
    assert phone.ring("Smoke alarm.", alarm=True) and len(twilio.calls) == 1
