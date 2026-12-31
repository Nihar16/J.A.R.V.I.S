"""
Spoken reminders: "remind me to call Mom at 6", "remind me every weekday at 8 to take my pills",
and with Home Assistant, by place: "remind me to take the bins out when I get home".

Reminders are saved in data/reminders.json, so they survive restarts (handy on an always-on
Raspberry Pi). When one is due, Jarvis says it out loud (or prints it in text mode).
If Jarvis was off when a reminder was due, it still gives it when it starts, unless it's
more than 12 hours late. Repeating reminders simply move on to their next time.
On the website they wait until a page is open.
"""

import datetime as dt
import json
import os
import threading
import time

import requests

import sharing
import smarthome
import tools
import voiceid
from tools import DATA_DIR, tool

REMINDERS_FILE = DATA_DIR / "reminders.json"
PLACE_STATE_FILE = DATA_DIR / "place_state.json"  # where each person was at the last check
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


def _timed(items):
    return [i for i in items if "due" in i]


def _describe(item, now=None):
    if "place" in item:  # a place reminder: "#4 when you get home: take the bins out"
        you = item.get("is_user", True)
        if item["event"] == "leave":
            when = f"you leave {item['place_name']}" if you else f"{item['person_name']} leaves {item['place_name']}"
        elif item["place"] == "home":
            when = "you get home" if you else f"{item['person_name']} gets home"
        else:
            when = f"you get to {item['place_name']}" if you else f"{item['person_name']} gets to {item['place_name']}"
        repeat = " (every time)" if item["repeat"] != "none" else ""
        return f"#{item['id']} when {when}: {item['text']}{repeat}{_in_room(item)}"
    repeat = "" if item["repeat"] == "none" else f" (repeats {item['repeat']})"
    return f"#{item['id']} {_fmt(_due(item), now)}: {item['text']}{repeat}{_in_room(item)}"


def _in_room(item):
    """With shared memory, say which room a reminder will be said in (and with voice ID, whose it is)."""
    whose = f" (for {item['for']})" if item.get("for") else ""
    return whose + (f" [said in the {item['room']}]" if sharing.active and item.get("room") else "")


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

    item = _add({"text": text.strip(), "due": when.isoformat(timespec="minutes"), "repeat": repeat})
    return f"Reminder set: {_describe(item, now)}."


def _add(item):
    room = sharing.request_room()  # with shared memory: say it in the room where it was set
    if room:
        item["room"] = room
    who = voiceid.speaker()  # with voice ID: whose reminder it is
    if who:
        item["for"] = who
    with _lock:
        items = _load()
        item = {"id": max([i["id"] for i in items], default=0) + 1, **item}
        items.append(item)
        _save(items)
    return item


@tool("List the user's upcoming reminders.")
def list_reminders():
    with _lock:
        loaded = _load()
    items = sorted(_timed(loaded), key=_due) + [i for i in loaded if "place" in i]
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
    if sharing.active and sharing.role == "satellite":
        return sharing._shared_today()
    now = dt.datetime.now()
    with _lock:
        items = sorted((i for i in _timed(_load()) if _due(i).date() == now.date() and _due(i) > now), key=_due)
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
            if "due" not in item:  # place reminders are handled by check_places()
                keep.append(item)
                continue
            when = _due(item)
            if when > now:
                keep.append(item)
                continue
            if now - when <= LATE_LIMIT:
                late = now - when > dt.timedelta(minutes=5)
                said.append((f"Reminder{' for ' + item['for'] if item.get('for') else ''}"
                             f"{' from ' + _fmt(when, now) if late else ''}: {item['text']}",
                             item.get("room")))
            if item["repeat"] != "none":
                keep.append({**item, "due": next_time(when, item["repeat"], now).isoformat(timespec="minutes")})
        if keep != items:
            _save(keep)
    for message, room in said:  # outside the lock: speaking takes a while
        sharing.deliver(message, room)
    return [message for message, room in said]


_mine = None  # held by a Jarvis that can always reach you, for as long as it runs: the website then leaves them to it


def give(ready=None):
    """Give what's due now. `ready` is for the website: see start_scheduler."""
    global _mine
    jobs, turn = [check, check_places], None
    if ready is None:
        _mine = _mine or tools.claim("reminders")
    else:
        if not ready():  # nobody would hear them. The phone still gets the ones by place
            jobs = [check_places] if os.getenv("JARVIS_PHONE_NOTIFY", "").strip() else []
        turn = tools.claim("reminders") if jobs else None
        if not turn:
            return
    for job in jobs:
        try:
            job()
        except Exception as e:  # a bad file shouldn't stop future reminders
            print(f"(reminder check failed: {e})")
    if turn:
        turn.close()


def start_scheduler(ready=None):
    """Check for due reminders in the background. Returns a status line.
    The website can only give them while a page is open, so it passes `ready`, which says if one is. The rest of the
    time they wait in the file. If the voice or a bot runs on this computer too, it leaves them to that one."""
    def loop():
        time.sleep(5)  # let Jarvis say hello before any reminders it missed while it was off
        while True:
            give(ready)
            time.sleep(CHECK_EVERY)

    with _lock:
        count = len(_load())
    threading.Thread(target=loop, daemon=True).start()
    return f"Reminders: {count} set" if count else "Reminders: none yet (try \"remind me to stretch in 30 minutes\")"


# ---------------------------------------------------------------- reminders by place
# Home Assistant knows where each person is from the Home Assistant app on their phone:
# a person's state is "home", "not_home", or the name of a zone they're in ("Work", "Gym").
# Zones are set up in Home Assistant under Settings > Areas, labels & zones > Zones.

_ha_down = False  # so a Home Assistant outage is reported once, not every 15 seconds


def _people():
    return [e for e in smarthome.home.states() if e["entity_id"].startswith("person.")]


def _find_person(name):
    """'' = the user (JARVIS_PERSON, or the only person in Home Assistant). Returns (entity, is_user)."""
    people = _people()
    if not people:
        raise ValueError("Home Assistant has no people set up (Settings > People), so it can't tell where anyone is")
    user_id = os.getenv("JARVIS_PERSON", "").strip()
    if user_id and not user_id.startswith("person."):
        user_id = "person." + user_id.lower().replace(" ", "_")
    if not name or name.lower() in ("me", "i", "myself", "the user"):
        if user_id:
            match = [p for p in people if p["entity_id"] == user_id]
        else:
            match = people if len(people) == 1 else []
        if not match:
            names = ", ".join(smarthome._name(p) for p in people)
            raise ValueError(f"not sure which person is the user (people: {names}). "
                             "Set JARVIS_PERSON to theirs, e.g. JARVIS_PERSON=person.sam")
        return match[0], True
    n = name.lower()
    match = [p for p in people if n in (p["entity_id"] + " " + smarthome._name(p)).lower()]
    if len(match) != 1:
        names = ", ".join(smarthome._name(p) for p in people)
        raise ValueError(f"no single person matches '{name}' (people: {names})")
    return match[0], match[0]["entity_id"] == user_id


def _find_place(place):
    """'home', 'work', 'the gym'... -> (state value to watch for, name to say)."""
    p = place.lower().strip()
    p = p[4:] if p.startswith("the ") else p
    if p in ("home", "my home", "house", "my house", "the house"):
        return "home", "home"
    zones = [e for e in smarthome.home.states() if e["entity_id"].startswith("zone.")]
    for z in zones:
        name = smarthome._name(z)
        if p in (name.lower(), z["entity_id"][5:].replace("_", " ")):
            return ("home", "home") if z["entity_id"] == "zone.home" else (name.lower(), name)
    known = ", ".join(["home"] + [smarthome._name(z) for z in zones if z["entity_id"] != "zone.home"])
    raise ValueError(f"'{place}' isn't a zone in Home Assistant (known places: {known}). "
                     "The user can add it under Settings > Areas, labels & zones > Zones")


def _say_place(item):
    you, name, place = item.get("is_user", True), item["person_name"], item["place_name"]
    if item["event"] == "leave":
        return f"Reminder, now that {'you' if you else name} left {place}: {item['text']}"
    if you:
        return f"Reminder, now that you're {'home' if item['place'] == 'home' else 'at ' + place}: {item['text']}"
    return f"Reminder, {name} {'got home' if item['place'] == 'home' else 'got to ' + place}: {item['text']}"


def _push_to_phone(message):
    """Also send it to the phone (Home Assistant app) if JARVIS_PHONE_NOTIFY is set,
    e.g. mobile_app_pixel_8: useful for reminders when you're out."""
    service = os.getenv("JARVIS_PHONE_NOTIFY", "").strip().removeprefix("notify.")
    if service:
        try:
            smarthome.home.call("notify", service, {"title": "Jarvis", "message": message})
        except Exception as e:
            print(f"(couldn't send the reminder to the phone: {e})")


def check_places():
    """Compare where everyone is now with the last check, and give matching reminders.
    The last positions are saved, so arriving while Jarvis was off still counts."""
    global _ha_down
    with _lock:
        items = [i for i in _load() if "place" in i]
    if not items or smarthome.home is None:
        return []
    try:
        now = {p: (smarthome.home.state(p) or {}).get("state", "").lower() for p in {i["person"] for i in items}}
    except requests.RequestException as e:
        if not _ha_down:
            print(f"(can't reach Home Assistant for place reminders: {e.__class__.__name__}; will keep trying)")
        _ha_down = True
        return []
    _ha_down = False

    try:
        before = json.loads(PLACE_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = {}
    said = []
    with _lock:
        all_items, keep = _load(), []
        for item in all_items:
            if "place" in item:
                old, new = before.get(item["person"]), now.get(item["person"], "")
                if old is not None and new and old != new and new not in ("unknown", "unavailable"):
                    arrived = item["event"] == "arrive" and new == item["place"]
                    left = item["event"] == "leave" and old == item["place"]
                    if arrived or left:
                        said.append((_say_place(item), item.get("room")))
                        if item["repeat"] == "none":
                            continue
            keep.append(item)
        if keep != all_items:
            _save(keep)
    # unknown/unavailable (phone off): keep the last real position instead
    PLACE_STATE_FILE.write_text(json.dumps({**before, **{p: s for p, s in now.items()
                                                         if s and s not in ("unknown", "unavailable")}}),
                                encoding="utf-8")
    for message, room in said:
        sharing.deliver(message, room)
        _push_to_phone(message)
    return [message for message, room in said]


if smarthome.home is not None:

    @tool("Set a reminder for when someone arrives at or leaves a place, e.g. 'remind me to take the bins out "
          "when I get home' or 'when Sam leaves work, remind me to call her'. Places are home or zones set up in "
          "Home Assistant (work, gym...); it uses the location of their phone.",
          {"text": {"type": "string", "description": "What to remind about."},
           "place": {"type": "string", "description": "'home' or a Home Assistant zone name, e.g. 'work'."},
           "event": {"type": "string", "enum": ["arrive", "leave"], "description": "Arriving at or leaving the place."},
           "person": {"type": "string", "description": "Whose location to watch. Leave out for the user."},
           "every_time": {"type": "boolean", "description": "Repeat every time (default: only once)."}},
          optional=("person", "every_time"))
    def set_place_reminder(text, place, event, person="", every_time=False):
        who, is_user = _find_person(person)
        state, place_name = _find_place(place)
        item = _add({"text": text.strip(), "place": state, "place_name": place_name, "event": event,
                     "person": who["entity_id"], "person_name": smarthome._name(who), "is_user": is_user,
                     "repeat": "every time" if every_time else "none"})
        # remember where they are now, so only a real arrival or departure from here on counts
        try:
            before = json.loads(PLACE_STATE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            before = {}
        before[who["entity_id"]] = who["state"].lower()
        PLACE_STATE_FILE.write_text(json.dumps(before), encoding="utf-8")
        note = ""
        if event == "arrive" and who["state"].lower() == state:
            note = f" ({'You are' if is_user else smarthome._name(who) + ' is'} there now, so it's for the next arrival.)"
        return f"Reminder set: {_describe(item)}.{note}"
