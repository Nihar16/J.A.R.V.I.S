"""
Spoken reminders: "remind me to call Mom at 6", "remind me every weekday at 8 to take my pills".

Reminders are saved in data/reminders.json, so they survive restarts (handy on an always-on
Raspberry Pi). When one is due, Jarvis says it out loud (or prints it in text mode).
If Jarvis was off when a reminder was due, it still gives it when it starts, unless it's
more than 12 hours late. Repeating reminders simply move on to their next time.
"""

import datetime as dt
import json
import threading
import time

import tools
from tools import DATA_DIR, tool

REMINDERS_FILE = DATA_DIR / "reminders.json"
REPEATS = ["none", "daily", "weekdays", "weekly"]
LATE_LIMIT = dt.timedelta(hours=12)  # still worth saying if Jarvis was off when it was due
CHECK_EVERY = 15                     # seconds

_lock = threading.RLock()  # the scheduler thread and the tools both read and write the file


# ---------------------------------------------------------------- storage
# Times are stored as local clock times ("2026-12-23T18:00"), so "every day at 8"
# stays at 8 when the clocks change.

def _load():
    try:
        return json.loads(REMINDERS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(items):
    REMINDERS_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def _due(item):
    return dt.datetime.fromisoformat(item["due"])


def _fmt(when, now=None):
    now = now or dt.datetime.now()
    clock = when.strftime("%I:%M %p").lstrip("0")
    if when.date() == now.date():
        return f"today at {clock}"
    if when.date() == now.date() + dt.timedelta(days=1):
        return f"tomorrow at {clock}"
    return f"{when.strftime('%A %d %B').replace(' 0', ' ')} at {clock}"


def _describe(item, now=None):
    repeat = "" if item["repeat"] == "none" else f" (repeats {item['repeat']})"
    return f"#{item['id']} {_fmt(_due(item), now)}: {item['text']}{repeat}"


def next_time(when, repeat, now):
    """The first time after `now` that a repeating reminder should go off."""
    step = dt.timedelta(weeks=1) if repeat == "weekly" else dt.timedelta(days=1)
    while when <= now or (repeat == "weekdays" and when.weekday() >= 5):
        when += step
    return when


def _parse_at(text, now):
    """'2026-12-23T18:00', '2026-12-23 18:00' or just '18:00' (the next time it's 18:00)."""
    text = text.strip().replace("Z", "")
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        clock = dt.time.fromisoformat(text)  # raises ValueError if this isn't a time either
        when = dt.datetime.combine(now.date(), clock)
        if when <= now:
            when += dt.timedelta(days=1)
    if when.tzinfo:  # convert "...+05:30" to local clock time
        when = when.astimezone().replace(tzinfo=None)
    return when.replace(second=0, microsecond=0)


# ---------------------------------------------------------------- tools

@tool("Set a reminder that Jarvis will say out loud at a given time. Use `at` for a clock time "
      "(e.g. 'at 6pm', 'tomorrow at 9', 'every weekday at 8') or `minutes_from_now` for 'in 20 minutes'. "
      "Reminders are saved, so they still go off after a restart.",
      {"text": {"type": "string", "description": "What to remind the user about, e.g. 'call Mom'."},
       "at": {"type": "string",
              "description": "Local date and time in ISO format, e.g. 2026-12-23T18:00, or just 18:00 for the "
                             "next time it's 18:00. Leave out when using minutes_from_now."},
       "minutes_from_now": {"type": "integer", "description": "Minutes from now. Leave out when using `at`."},
       "repeat": {"type": "string", "enum": REPEATS, "description": "How often it repeats (default: none)."}},
      optional=("at", "minutes_from_now", "repeat"))
def set_reminder(text, at=None, minutes_from_now=None, repeat="none"):
    now = dt.datetime.now().replace(second=0, microsecond=0)
    if (at is None) == (minutes_from_now is None):
        raise ValueError("give exactly one of `at` or `minutes_from_now`")
    if minutes_from_now is not None:
        if minutes_from_now < 1:
            raise ValueError("minutes_from_now must be at least 1")
        when = now + dt.timedelta(minutes=minutes_from_now)
    else:
        try:
            when = _parse_at(at, now)
        except ValueError:
            raise ValueError(f"couldn't read the time {at!r}; use a form like 2026-12-23T18:00")
    if when <= now:
        if repeat == "none":
            when_text = _fmt(when, now)
            return f"{when_text[0].upper() + when_text[1:]} has already passed. Ask the user for a time in the future."
        when = next_time(when, repeat, now)
    elif repeat == "weekdays":
        when = next_time(when, repeat, when - dt.timedelta(minutes=1))

    with _lock:
        items = _load()
        item = {"id": max([i["id"] for i in items], default=0) + 1, "text": text.strip(),
                "due": when.isoformat(timespec="minutes"), "repeat": repeat}
        items.append(item)
        _save(items)
    return f"Reminder set: {_describe(item, now)}."


@tool("List the user's upcoming reminders.")
def list_reminders():
    with _lock:
        items = sorted(_load(), key=_due)
    if not items:
        return "No reminders set."
    return "Upcoming reminders:\n" + "\n".join(_describe(i) for i in items)


@tool("Cancel reminders. `which` is a reminder number (from list_reminders), a few words from its text, or 'all'.",
      {"which": {"type": "string", "description": "e.g. '3', 'call Mom' or 'all'."}})
def cancel_reminder(which):
    which = which.strip().lstrip("#").lower()
    with _lock:
        items = _load()
        if which == "all":
            gone = items
        elif which.isdigit():
            gone = [i for i in items if i["id"] == int(which)]
        else:
            gone = [i for i in items if which in i["text"].lower()]
        if not gone:
            return f"No reminder matches '{which}'. " + (list_reminders() if items else "")
        if len(gone) > 1 and which != "all":
            return ("Several reminders match. Ask the user which one, or call again with its number:\n"
                    + "\n".join(_describe(i) for i in gone))
        _save([i for i in items if i not in gone])
    return "Cancelled: " + "; ".join(i["text"] for i in gone) + "."


# ---------------------------------------------------------------- for the morning briefing

def today_section():
    now = dt.datetime.now()
    with _lock:
        items = sorted((i for i in _load() if _due(i).date() == now.date() and _due(i) > now), key=_due)
    if not items:
        return None
    return "Reminders today: " + "; ".join(
        f"{i['text']} at {_due(i).strftime('%I:%M %p').lstrip('0')}" for i in items) + "."


# ---------------------------------------------------------------- saying them on time

def check(now=None):
    """Say every reminder that's due. Returns what was said (used by the tests)."""
    now = now or dt.datetime.now()
    said = []
    with _lock:
        items, keep = _load(), []
        for item in items:
            when = _due(item)
            if when > now:
                keep.append(item)
                continue
            if now - when <= LATE_LIMIT:
                late = now - when > dt.timedelta(minutes=5)
                said.append(f"Reminder{' from ' + _fmt(when, now) if late else ''}: {item['text']}")
            if item["repeat"] != "none":
                keep.append({**item, "due": next_time(when, item["repeat"], now).isoformat(timespec="minutes")})
        if keep != items:
            _save(keep)
    for message in said:  # outside the lock: speaking takes a while
        tools.notify(message)
    return said


def start_scheduler():
    """Check for due reminders in the background. Returns a status line."""
    def loop():
        time.sleep(5)  # let Jarvis say hello before any reminders it missed while it was off
        while True:
            try:
                check()
            except Exception as e:  # a bad file shouldn't stop future reminders
                print(f"(reminder check failed: {e})")
            time.sleep(CHECK_EVERY)

    with _lock:
        count = len(_load())
    threading.Thread(target=loop, daemon=True).start()
    return f"Reminders: {count} set" if count else "Reminders: none yet (try \"remind me to stretch in 30 minutes\")"
