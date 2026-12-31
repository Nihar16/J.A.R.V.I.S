"""
Jarvis phones you: a real call that makes your phone ring, through your own Twilio account.
What he calls about is in alerts.py.

Setup (see README):
    1. Open an account at https://www.twilio.com and get a phone number there. He calls you from that one.
    2. TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN   both are on the first page of the Twilio Console
    3. TWILIO_PHONE_NUMBER                        the number you got there, like +12025550199
    4. JARVIS_CALL_ME                             your own number, like +12025550123

The words are sent along with the call, so Jarvis needs no address on the internet for this. He can't hear you:
he says his message twice and hangs up. If a voicemail answers, it gets the message, and he can't tell the difference.
"""

import datetime as dt
import json
import os
import re
import threading
import time
from xml.sax.saxutils import escape

import requests
from urllib3.exceptions import MaxRetryError

import tools
from tools import tool

API = os.getenv("JARVIS_TWILIO_API", "https://api.twilio.com").rstrip("/")  # or a stand-in, to try things out
SETTINGS = ("JARVIS_CALL_ME", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER")
VOICE = "Polly.Brian"  # British, like him
RING = 20       # seconds: enough to get to the phone, and he hangs up before most voicemails answer
LONGEST = 240   # seconds, then the call ends whatever happens
MOST_TWIML = 4000  # characters, Twilio's limit
POLL = 2        # seconds between two looks at how the call is going...
LOOKS = 30      # ...and how often he looks before he calls it missed
MAX_CALLS = 10  # a day (JARVIS_CALL_MAX)

clock = dt.datetime.now
_lock = threading.Lock()


class NoCall(Exception):
    """He can't phone, and trying again won't help. Says why, in words for the user."""


# ---------------------------------------------------------------- settings

def number(text):
    """'+1 (202) 555-0123' -> '+12025550123'. ValueError if it isn't a full number."""
    digits = re.sub(r"\(0\)|[^\d+]", "", text)  # +44 (0)20...: that 0 is only for calls inside the country
    digits = re.sub(r"^00", "+", digits)
    if not re.fullmatch(r"\+[1-9]\d{6,14}", digits):
        raise ValueError(f"not a full phone number: {text}")
    return digits


def setting(name):
    return os.getenv(name, "").strip()


def trouble():
    """What's wrong with the settings, or None."""
    missing = [name for name in SETTINGS if not setting(name)]
    if len(missing) > 1:
        return f"{', '.join(missing[:-1])} and {missing[-1]} aren't set"
    if missing:
        return f"{missing[0]} isn't set"
    for name in ("JARVIS_CALL_ME", "TWILIO_PHONE_NUMBER"):
        try:
            number(setting(name))
        except ValueError:
            return f"{name} has to be a full number with the country code, like +12025550123"
    if number(setting("JARVIS_CALL_ME")) == number(setting("TWILIO_PHONE_NUMBER")):
        return "TWILIO_PHONE_NUMBER has to be the number you got from Twilio, not your own"
    return None


def check():
    """Try the Twilio login out, so a typo shows up now and not during a fire. What's wrong with it, or None."""
    try:
        status = _twilio("GET", "").get("status", "active")
    except NoCall as e:
        return str(e)
    except requests.RequestException:
        return None  # no internet yet. It's asked for again with every call
    return None if status == "active" else f"your Twilio account is {status}: see the Twilio Console"


class Busy(requests.HTTPError):
    """Twilio had no time for the question, so nothing has happened."""


def _twilio(method, path, **kwargs):
    """Ask Twilio something. NoCall if it says no, RequestException if there's no proper answer at the moment."""
    account, token = setting("TWILIO_ACCOUNT_SID"), setting("TWILIO_AUTH_TOKEN")
    r = requests.request(method, f"{API}/2010-04-01/Accounts/{account}{path}.json", auth=(account, token),
                         timeout=15, **kwargs)
    if r.status_code < 400:
        return r.json()
    if r.status_code == 429:
        raise Busy("Twilio is busy")
    if r.status_code >= 500:
        raise requests.HTTPError(f"Twilio has trouble ({r.status_code})")
    if r.status_code == 401:
        if path and not check():
            raise NoCall("Twilio refuses the call, although the login is right. With a free trial, JARVIS_CALL_ME has to "
                         "be the number you signed up with, and TWILIO_PHONE_NUMBER the one that Twilio gave you for the "
                         "trial (https://help.twilio.com/articles/53086410432539)")
        raise NoCall("Twilio didn't accept TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN. Copy both again from the "
                     "first page of the Twilio Console")
    try:
        body = r.json()
    except ValueError:
        body = {}
    # Twilio explains it well, but with the whole phone number in it: only its last digits are shown
    reason = re.sub(r"\+?\d{7,}", lambda m: "..." + m[0][-2:], body.get("message") or f"error {r.status_code}")
    if body.get("code"):
        reason += f" (https://www.twilio.com/docs/errors/{body['code']})"
    raise NoCall(f"Twilio says: {reason}")


# ---------------------------------------------------------------- how many calls a day

def _most():
    try:
        return max(0, int(setting("JARVIS_CALL_MAX") or MAX_CALLS))
    except ValueError:
        return MAX_CALLS


def _count(step, alarm=False):
    """One more call today (or one fewer, if it wasn't made after all). NoCall when that's too many.
    The last few are kept for home alarms, so a busy inbox can't use them all up."""
    file, today = tools.DATA_DIR / "phone.json", clock().date().isoformat()
    with _lock:
        try:
            made = json.loads(file.read_text(encoding="utf-8")).get(today, 0)
        except (OSError, ValueError, AttributeError):
            made = 0
        most = _most()
        if step > 0 and made >= most - (0 if alarm else most // 3):
            raise NoCall(f"the calls for today are used up ({made} of {most}, set JARVIS_CALL_MAX to change that)"
                         if alarm or made >= most else
                         f"the calls for today are used up (the last {most - made} are kept for home alarms)")
        try:
            file.write_text(json.dumps({today: max(0, made + step)}), encoding="utf-8")
        except OSError as e:
            if not alarm:
                raise NoCall(f"Jarvis can't keep count of the calls: {e}")


# ---------------------------------------------------------------- the call

def twiml(text):
    """What Twilio should say. It follows the tags in here, so the ones in `text` have to stay plain words."""
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    while True:
        words = escape(text)
        doc = (f'<Response><Pause length="1"/><Say voice="{VOICE}">Hello, this is Jarvis. {words}</Say>'
               f'<Pause length="1"/><Say voice="{VOICE}">Once more: {words} Goodbye.</Say></Response>')
        if len(doc) <= MOST_TWIML:
            return doc
        text = text[:len(text) * 3 // 4].rstrip() + "..."


def _never_sent(error):
    """Whether Twilio can't have got the question. When only its answer is lost, the phone may ring all the same."""
    return isinstance(error, Busy) or \
        isinstance(error, requests.ConnectionError) and bool(error.args) and isinstance(error.args[0], MaxRetryError)


def place(text, alarm=False):
    """Make the phone ring. Returns Twilio's id for the call, or None if it isn't sure that there is one."""
    problem = trouble()
    if problem:
        raise NoCall(problem)
    _count(1, alarm)
    try:
        return _twilio("POST", "/Calls", data={
            "To": number(setting("JARVIS_CALL_ME")), "From": number(setting("TWILIO_PHONE_NUMBER")),
            "Twiml": twiml(text), "Timeout": RING, "TimeLimit": LONGEST}).get("sid")
    except NoCall:
        _count(-1, alarm)
        raise
    except requests.RequestException as e:
        if not _never_sent(e):
            return None
        _count(-1, alarm)
        raise


def ring(text, alarm=False):
    """Phone once, and wait until somebody picks up. True if they did. A RequestException means that he couldn't even
    try, for example without internet."""
    call = place(text, alarm)
    for _ in range(LOOKS if call else 0):
        time.sleep(POLL)
        try:
            status = _twilio("GET", f"/Calls/{call}").get("status")
        except (NoCall, requests.RequestException):
            continue  # it rings all the same
        if status in ("in-progress", "completed"):
            return True
        if status in ("busy", "no-answer", "failed", "canceled"):
            return False
    return False


def telegram(text):
    """Send it on Telegram, if that's set up. True if it got through to somebody."""
    import telegram_bot  # not at the top: it needs the brains, and they need this
    users = telegram_bot.allowed_users()
    if not telegram_bot.TOKEN or not users:
        return False
    bot, through = telegram_bot.Bot(telegram_bot.TOKEN, users, None), False
    for user in users:
        try:
            bot.api("sendMessage", chat_id=user, text=f"📞 {text}")
            through = True
        except requests.RequestException as e:  # its text has the bot's token in it
            print(f"(couldn't reach Telegram: {e.__class__.__name__})")
        except (RuntimeError, PermissionError) as e:
            print(f"(couldn't send a Telegram message: {e})")
    return through


if setting("JARVIS_CALL_ME"):

    @tool("Make the user's own phone ring right now, and say a message to them when they pick up. Only when they ask "
          "to be phoned ('give me a call', 'ring my phone, I can't find it'), not when they tell you what to call "
          "them. It can't call anyone else, and it can't call later.",
          {"message": {"type": "string", "description": "What to say, as one or two spoken sentences."}})
    def phone_me(message):
        try:
            call = place(message)
        except NoCall as e:
            return f"The phone can't be called: {e}."
        except requests.RequestException:
            return "The phone can't be called: Jarvis can't reach Twilio, the phone service, at the moment."
        return "The phone is ringing now." if call else \
            "The phone may be ringing now, but Twilio, the phone service, didn't confirm it."
