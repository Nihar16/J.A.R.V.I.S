"""
Follow me: Jarvis works out which room you're in from Home Assistant's motion and presence
sensors, so music can move with you from room to room, and "announce it here" reaches you.

Rooms are Home Assistant areas: put each motion sensor and speaker in its room under
Settings > Areas, labels & zones. A sensor or speaker without an area is matched by the
first word of its name instead ("Kitchen Motion" goes with "Kitchen Speaker").

Motion sensors can't tell people apart, so this works best when you're the one moving.
Music only moves when exactly one speaker is playing, so it won't take over someone else's.

With a Jarvis in more than one room, set JARVIS_ROOM on each (e.g. JARVIS_ROOM=kitchen). Then
"turn on the light" means that room's light, and "here" means that room, without motion sensors.

Settings (optional):
    JARVIS_FOLLOW_ME=1   start with music following you (otherwise say "follow me with the music")
    JARVIS_ROOM          the room this Jarvis is in, e.g. kitchen
"""

import datetime as dt
import os
import threading
import time

import smarthome
from smarthome import _name
from tools import tool

PRESENCE_CLASSES = ("motion", "occupancy", "presence")
RECENT = dt.timedelta(minutes=15)  # motion older than this doesn't say where you are
CHECK_EVERY = 10  # seconds between checks while music follows you
SETTLE = 2  # a room must be the latest for this many checks before music moves (not just passing through)
GENERIC_WORDS = {"the", "motion", "presence", "occupancy", "sensor", "detector", "speaker", "speakers",
                 "room", "mini", "home", "nest", "echo", "sonos", "homepod", "player"}

following = os.getenv("JARVIS_FOLLOW_ME", "").strip().lower() in ("1", "true", "yes", "on")
THIS_ROOM = os.getenv("JARVIS_ROOM", "").strip()
_devices_cache = {"at": 0, "devices": None}
_thread = None
_last = {"room": None, "seen": 0, "moved_to": None}


def _when(ent):
    try:
        when = dt.datetime.fromisoformat(ent.get("last_changed", "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def _room_key(ent, area):
    """The room an entity is in: its Home Assistant area, or the first real word of its name."""
    if area:
        return area.strip().lower()
    words = [w for w in _name(ent).lower().replace("_", " ").split() if w not in GENERIC_WORDS]
    return words[0] if words else None


def rooms():
    """{room: {"name", "sensors": [entity], "speakers": [entity]}} for rooms with a presence sensor or speaker."""
    states = smarthome.home.states()
    sensors = [e for e in states if e["entity_id"].startswith("binary_sensor.")
               and e["attributes"].get("device_class") in PRESENCE_CLASSES]
    speakers = [e for e in states if e["entity_id"].startswith("media_player.")
                and e["attributes"].get("device_class") != "tv"]
    try:
        areas = smarthome.home.areas([e["entity_id"] for e in sensors + speakers])
    except Exception:  # an old Home Assistant without the template API: names only
        areas = {}
    found = {}
    for kind, ents in (("sensors", sensors), ("speakers", speakers)):
        for ent in ents:
            area = areas.get(ent["entity_id"])
            key = _room_key(ent, area)
            if key:
                room = found.setdefault(key, {"name": area or key.title(), "sensors": [], "speakers": []})
                room[kind].append(ent)
    return found


def current_room(all_rooms=None):
    """The room with the most recent motion (still on, or within RECENT), or None."""
    all_rooms = all_rooms or rooms()
    now = dt.datetime.now(dt.timezone.utc)
    best, best_score = None, None
    for key, room in all_rooms.items():
        for s in room["sensors"]:
            when = _when(s)
            if not when or (s["state"] != "on" and now - when > RECENT):
                continue
            score = (s["state"] == "on", when)  # a sensor that's on now beats one that saw motion earlier
            if best_score is None or score > best_score:
                best, best_score = key, score
    return best


def _this_room_key(all_rooms):
    """The key in rooms() for JARVIS_ROOM ('Living Room', 'living room' and 'living_room' all match), or None."""
    wanted = THIS_ROOM.lower().replace("_", " ")
    for key, room in all_rooms.items():
        if wanted in (key, room["name"].lower()):
            return key
    return None


def room_devices():
    """Devices in JARVIS_ROOM's area (or with the room's name in theirs). Cached for 5 minutes."""
    if not THIS_ROOM or smarthome.home is None:
        return []
    if _devices_cache["devices"] is not None and time.monotonic() - _devices_cache["at"] < 300:
        return _devices_cache["devices"]
    ents = [e for e in smarthome.home.states() if e["entity_id"].split(".")[0] in smarthome.DOMAINS]
    try:
        areas = smarthome.home.areas([e["entity_id"] for e in ents])
    except Exception:
        areas = {}
    wanted = THIS_ROOM.lower().replace("_", " ")
    found = [e for e in ents if (areas.get(e["entity_id"]) or "").lower() == wanted
             or (not areas.get(e["entity_id"]) and wanted in (_name(e) + " " + e["entity_id"]).lower().replace("_", " "))]
    _devices_cache.update(at=time.monotonic(), devices=found)
    return found


def prompt_hint():
    """For the system prompt: where this Jarvis is, and what's in that room."""
    if not THIS_ROOM:
        return ""
    hint = (f" You are the Jarvis in the {THIS_ROOM}, so the user is in the {THIS_ROOM}. When they don't say which "
            f"room ('turn on the light', 'close the blinds'), they mean devices in the {THIS_ROOM}.")
    try:
        devices = room_devices()
    except Exception:
        return hint
    if devices:
        hint += f" Devices in the {THIS_ROOM}: " + ", ".join(f"{_name(d)} ({d['entity_id']})" for d in devices[:40]) + "."
    return hint


def _speakers_here():
    all_rooms = rooms()
    if THIS_ROOM:  # the room this Jarvis is in: no guessing needed
        key = _this_room_key(all_rooms)
        speakers = [s for s in all_rooms[key]["speakers"] if s["state"] != "unavailable"] if key else []
        if not speakers:
            raise ValueError(f"there's no speaker in the {THIS_ROOM} in Home Assistant, so name a room instead")
        import music
        return [s for s in speakers if music._is_music_assistant(s)] or speakers
    key = current_room(all_rooms)
    if key is None:
        raise ValueError("no motion sensor has seen anyone recently, so Jarvis doesn't know which room the user "
                         "is in. Ask them which room, or use 'everywhere'")
    speakers = [s for s in all_rooms[key]["speakers"] if s["state"] != "unavailable"]
    if not speakers:
        raise ValueError(f"the user seems to be in the {all_rooms[key]['name']}, which has no speaker. "
                         "Ask which room to use, or use 'everywhere'")
    import music  # here, not at the top: music needs smarthome first
    ma = [s for s in speakers if music._is_music_assistant(s)]
    return ma or speakers


smarthome.here = _speakers_here


def check():
    """Move the music to the room you're in, once you've been there a little while. Returns what it did."""
    import music
    all_rooms = rooms()
    key = current_room(all_rooms)
    if key != _last["room"]:
        _last.update(room=key, seen=1)
        return None
    _last["seen"] += 1
    if key is None or _last["seen"] < SETTLE or key == _last["moved_to"]:
        return None
    targets = [s for s in all_rooms[key]["speakers"] if s["state"] != "unavailable"]
    targets = [s for s in targets if music._is_music_assistant(s)] or targets
    playing = [p for p in smarthome.home.states()
               if p["entity_id"].startswith("media_player.") and p["state"] == "playing"
               and p["attributes"].get("device_class") != "tv"]
    if not targets or len(playing) != 1:
        return None  # a room with no speaker (a hallway), nothing playing, or several people listening
    source = playing[0]
    _last["moved_to"] = key
    if source["entity_id"] in [t["entity_id"] for t in targets]:
        return None  # already playing here
    smarthome.home.call("music_assistant", "transfer_queue",
                        {"entity_id": targets[0]["entity_id"], "source_player": source["entity_id"], "auto_play": True})
    return f"Moved the music from {_name(source)} to {_name(targets[0])}"


def _loop():
    while True:
        time.sleep(CHECK_EVERY)
        if not following:
            continue
        try:
            moved = check()
            if moved:
                print(f"   🚶 {moved}")
        except Exception as e:  # Home Assistant restarting, Wi-Fi blip... try again next time
            print(f"(follow me check failed: {e.__class__.__name__}: {e})")


def start():
    global _thread
    if _thread is None:
        _thread = threading.Thread(target=_loop, daemon=True)
        _thread.start()


def status_line():
    lines = []
    if THIS_ROOM:
        try:
            count = len(room_devices()) if smarthome.home is not None else 0
            lines.append(f"Room: {THIS_ROOM}" + (f" ({count} smart home device{'s' if count != 1 else ''} here)" if count else
                         " (no smart home devices found here: put them in this area in Home Assistant)"
                         if smarthome.home is not None else ""))
        except Exception as e:
            lines.append(f"Room: {THIS_ROOM} (couldn't read its devices: {e.__class__.__name__})")
    if smarthome.home is not None and following:
        lines.append("Follow me: music follows you from room to room")
    return "\n".join(lines) or None


if smarthome.home is not None:

    @tool("Say which room the user seems to be in, from the motion and presence sensors.")
    def which_room():
        if THIS_ROOM:
            return f"The {THIS_ROOM}: the user is talking to the Jarvis there."
        all_rooms = rooms()
        key = current_room(all_rooms)
        if key is None:
            return "No motion sensor has seen anyone in the last 15 minutes."
        room = all_rooms[key]
        speakers = ", ".join(sorted({_name(s) for s in room["speakers"]})) or "no speaker"
        return f"Probably the {room['name']} (speakers there: {speakers})."

    @tool("Turn 'follow me' on or off: while on, music that's playing moves to whichever room the user walks into "
          "(rooms with a motion or presence sensor and a speaker). For one announcement or song in the room "
          "they're in now, use speakers='here' in announce or play_music instead.",
          {"on": {"type": "boolean", "description": "true to start following, false to stop."}})
    def follow_me(on):
        global following
        if on and "music_assistant" not in smarthome.home.services():
            return "Moving music between rooms needs Music Assistant in Home Assistant, and it isn't set up yet."
        following = bool(on)
        _last.update(room=None, seen=0, moved_to=None)
        if not on:
            return "Okay, the music stays where it is now."
        start()
        all_rooms = rooms()
        usable = sorted(r["name"] for r in all_rooms.values() if r["sensors"] and r["speakers"])
        if not usable:
            following = False
            return ("No room has both a motion or presence sensor and a speaker, so there's nothing to follow with. "
                    "The user can put sensors and speakers in rooms under Settings > Areas, labels & zones.")
        return f"Music will follow you between: {', '.join(usable)}."

    if following:
        start()
