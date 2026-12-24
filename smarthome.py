"""
Smart home control through Home Assistant (https://www.home-assistant.io).

Home Assistant works with 3000+ brands (Philips Hue, TP-Link/Kasa, Tuya, Sonoff,
Google Nest, Ecobee, IKEA, Xiaomi, Chromecast...), so Jarvis only has to talk to one API.

Setup (see README): set two environment variables
    HA_URL    e.g. http://homeassistant.local:8123
    HA_TOKEN  a Long-Lived Access Token from your Home Assistant profile page

No smart home yet? Set HA_URL=demo to control a pretend house and learn how it works.
If HA_URL isn't set, these tools are not loaded at all.
"""

import copy
import datetime as dt
import json
import os

import requests

from tools import confirm, tool

# Device types Jarvis is allowed to see. Add more Home Assistant domains here if you like.
DOMAINS = ("light", "switch", "fan", "climate", "cover", "lock", "media_player",
           "scene", "script", "sensor", "binary_sensor", "input_boolean", "vacuum")


class HomeAssistant:
    """Talks to a real Home Assistant server through its REST API."""

    def __init__(self, url, token):
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    @staticmethod
    def _check(r):
        if r.status_code == 401:
            raise PermissionError("Home Assistant rejected the token. Check HA_TOKEN.")
        r.raise_for_status()

    def states(self):
        r = requests.get(f"{self.url}/api/states", headers=self.headers, timeout=10)
        self._check(r)
        return r.json()

    def state(self, entity_id):
        r = requests.get(f"{self.url}/api/states/{entity_id}", headers=self.headers, timeout=10)
        if r.status_code == 404:
            return None
        self._check(r)
        return r.json()

    def areas(self, entity_ids):
        """Which area (room) each entity is in, as set in Home Assistant: {entity_id: 'Kitchen' or None}."""
        template = ("{% for e in " + json.dumps(list(entity_ids)) + " %}{{ e }}|{{ area_name(e) }}\n{% endfor %}")
        r = requests.post(f"{self.url}/api/template", headers=self.headers, json={"template": template}, timeout=10)
        self._check(r)
        found = dict(line.split("|", 1) for line in r.text.splitlines() if "|" in line)
        return {e: (None if found.get(e, "None") in ("None", "") else found[e]) for e in entity_ids}

    def services(self):
        """The integrations' action domains, e.g. {'light', 'tts', 'music_assistant'}."""
        r = requests.get(f"{self.url}/api/services", headers=self.headers, timeout=10)
        self._check(r)
        return {d["domain"] for d in r.json()}

    def call(self, domain, service, data):
        r = requests.post(f"{self.url}/api/services/{domain}/{service}",
                          headers=self.headers, json=data, timeout=15)
        if r.status_code == 400:
            raise ValueError(f"Home Assistant rejected {domain}.{service}: {r.text[:200]}")
        self._check(r)

    def ask(self, domain, service, data):
        """An action that answers, like todo.get_items: returns its response (Home Assistant 2024.8+)."""
        r = requests.post(f"{self.url}/api/services/{domain}/{service}?return_response",
                          headers=self.headers, json=data, timeout=15)
        if r.status_code == 400:
            raise ValueError(f"Home Assistant rejected {domain}.{service}: {r.text[:200]}")
        self._check(r)
        return r.json().get("service_response", {})


class DemoHome:
    """A pretend house with the same interface, so you can try everything without hardware."""

    def __init__(self):
        hour_ago = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).isoformat()

        def e(entity_id, state, name, **attrs):
            return {"entity_id": entity_id, "state": state, "attributes": {"friendly_name": name, **attrs},
                    "last_changed": hour_ago}

        self.todo = {
            "todo.shopping_list": [{"summary": "Milk", "uid": "u1", "status": "needs_action"},
                                   {"summary": "Eggs", "uid": "u2", "status": "needs_action"},
                                   {"summary": "Coffee", "uid": "u3", "status": "completed"}],
            "todo.chores": [{"summary": "Take out the bins", "uid": "u4", "status": "needs_action"}],
        }
        self._next_uid = 4
        self.entities = {x["entity_id"]: x for x in [
            e("light.living_room", "on", "Living Room Light", brightness=200, color_name="warm white"),
            e("light.bedroom", "off", "Bedroom Light", brightness=0),
            e("light.kitchen", "off", "Kitchen Light", brightness=0),
            e("switch.coffee_maker", "off", "Coffee Maker"),
            e("fan.bedroom_fan", "off", "Bedroom Fan"),
            e("climate.thermostat", "heat", "Thermostat", temperature=21, current_temperature=19.5),
            e("cover.garage_door", "closed", "Garage Door", device_class="garage"),
            e("cover.living_room_blinds", "open", "Living Room Blinds"),
            e("lock.front_door", "locked", "Front Door Lock"),
            e("todo.shopping_list", "2", "Shopping List"),
            e("todo.chores", "1", "Chores"),
            e("media_player.tv", "off", "Living Room TV", device_class="tv"),
            e("media_player.kitchen_speaker", "idle", "Kitchen Speaker", device_class="speaker"),
            e("media_player.bedroom_speaker", "idle", "Bedroom Speaker", device_class="speaker"),
            e("media_player.office_speaker", "unavailable", "Office Speaker", device_class="speaker"),
            e("tts.piper", "unknown", "Piper"),  # a text-to-speech engine, used for announcements
            e("sensor.outdoor_temperature", "12.4", "Outdoor Temperature", unit_of_measurement="°C"),
            e("binary_sensor.front_door_motion", "off", "Front Door Motion", device_class="motion"),
            e("binary_sensor.kitchen_motion", "off", "Kitchen Motion", device_class="motion"),
            e("binary_sensor.bedroom_presence", "off", "Bedroom Presence", device_class="occupancy"),
            e("binary_sensor.hallway_motion", "off", "Hallway Motion", device_class="motion"),
            e("scene.movie_night", "scening", "Movie Night"),
            # where people are (from the Home Assistant phone app) and the places it knows
            e("person.me", "Work", "Me"),
            e("zone.home", "0", "Home"),
            e("zone.work", "0", "Work"),
            e("zone.gym", "0", "Gym"),
        ]}

    def move(self, place):
        """Demo only: pretend your phone moved (try `/pretend home` in the chat)."""
        p = place.lower().strip()
        if p in ("away", "out", "not home", "not_home"):
            state = "not_home"
        elif p == "home":
            state = "home"
        else:
            zone = self.entities.get("zone." + p.replace(" ", "_"))
            if not zone:
                raise ValueError("no such place in the demo house: try home, work, gym or away")
            state = zone["attributes"]["friendly_name"]
        self.entities["person.me"]["state"] = state
        return state

    def states(self):
        return copy.deepcopy(list(self.entities.values()))

    def ask(self, domain, service, data):
        if (domain, service) != ("todo", "get_items"):
            raise ValueError(f"{domain}.{service} doesn't return anything")
        wanted = data.get("status") or ["needs_action", "completed"]
        ids = data["entity_id"] if isinstance(data["entity_id"], list) else [data["entity_id"]]
        return {i: {"items": [dict(x) for x in self.todo[i] if x["status"] in wanted]} for i in ids}

    def _todo(self, entity_id, service, data):
        items = self.todo[entity_id]
        names = data["item"] if isinstance(data["item"], list) else [data["item"]]
        if service == "add_item":
            self._next_uid += 1
            items.append({"summary": data["item"], "uid": f"u{self._next_uid}", "status": "needs_action"})
        for name in names:
            match = [x for x in items if name in (x["summary"], x["uid"])]
            if service in ("remove_item", "update_item") and not match:
                raise ValueError(f"Unable to find to-do list item: {name}")
            if service == "remove_item":
                items.remove(match[0])
            elif service == "update_item":
                match[0].update({k: v for k, v in data.items() if k in ("status", "rename")})
                if "rename" in data:
                    match[0]["summary"] = data["rename"]
        self.entities[entity_id]["state"] = str(sum(x["status"] == "needs_action" for x in items))
        print(f"   📝 [demo] todo.{service} {entity_id}: {data['item']}")

    def state(self, entity_id):
        return copy.deepcopy(self.entities.get(entity_id))

    def services(self):
        return {x.split(".")[0] for x in self.entities} | {"notify", "music_assistant"}

    AREAS = {"kitchen": "Kitchen", "bedroom": "Bedroom", "hallway": "Hallway", "living_room": "Living Room",
             "front_door": "Outside", "tv": "Living Room", "office": "Office"}

    def areas(self, entity_ids):
        """Rooms come from the entity ids here; a real home uses its Home Assistant areas."""
        return {i: next((room for key, room in self.AREAS.items() if key in i), None) for i in entity_ids}

    def walk_into(self, room):
        """Demo only: pretend a room's motion sensor saw you (try `/pretend room kitchen`)."""
        sensors = [i for i in self.entities if i.startswith("binary_sensor.") and room.lower().replace(" ", "_") in i]
        if not sensors:
            raise ValueError("no motion sensor in that room: try kitchen, bedroom or hallway")
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        for i, ent in self.entities.items():
            if ent["attributes"].get("device_class") in ("motion", "occupancy") and ent["state"] == "on":
                ent.update(state="off", last_changed=now)  # you've left the other rooms
        for i in sensors:
            self.entities[i].update(state="on", last_changed=now)
        return self.areas(sensors)[sensors[0]]

    def call(self, domain, service, data):
        if domain == "tts":  # an announcement
            names = [_name(self.entities[i]) for i in data["media_player_entity_id"]]
            print(f"   📢 [demo] {', '.join(names)}: \"{data['message']}\"")
            return
        if domain == "notify":  # e.g. a reminder sent to the phone app
            print(f"   📱 [demo] phone notification ({service}): {data.get('message')}")
            return
        ids = data["entity_id"]
        if domain == "todo":
            return self._todo(ids, service, data)
        if domain == "music_assistant" and service == "transfer_queue":
            source, target = self.entities[data["source_player"]], self.entities[data["entity_id"]]
            target["state"] = "playing"
            for key in ("media_title", "media_artist", "volume_level"):
                if key in source["attributes"]:
                    target["attributes"][key] = source["attributes"][key]
            source["state"] = "idle"
            print(f"   🎵 [demo] music moved from {_name(source)} to {_name(target)}")
            return
        if domain == "music_assistant" and service == "play_media":
            for entity_id in ids if isinstance(ids, list) else [ids]:
                self.entities[entity_id]["state"] = "playing"
                self.entities[entity_id]["attributes"].update(
                    media_title=data["media_id"].title(), media_artist=data.get("artist") or "Demo Artist")
            print(f"   🎵 [demo] music_assistant.play_media {data}")
            return
        for entity_id in ids if isinstance(ids, list) else [ids]:
            ent = self.entities.get(entity_id)
            if not ent:
                raise ValueError(f"No such entity: {entity_id}")
            a = ent["attributes"]
            if domain == "scene" and entity_id == "scene.movie_night":
                self.entities["light.living_room"].update(state="on")
                self.entities["light.living_room"]["attributes"].update(brightness=40)
                self.entities["media_player.tv"]["state"] = "on"
                self.entities["cover.living_room_blinds"]["state"] = "closed"
            elif service == "toggle":
                ent["state"] = {"on": "off", "off": "on", "open": "closed", "closed": "open"}.get(ent["state"], ent["state"])
            elif service in ("turn_on", "turn_off"):
                ent["state"] = "on" if service == "turn_on" else "off"
                if "brightness_pct" in data:
                    a["brightness"] = round(data["brightness_pct"] * 2.55)
                if "color_name" in data:
                    a["color_name"] = data["color_name"]
                if "color_temp_kelvin" in data:
                    a["color_name"] = "warm white" if data["color_temp_kelvin"] < 4000 else "cool white"
            elif service in ("open_cover", "close_cover"):
                ent["state"] = "open" if service == "open_cover" else "closed"
            elif service in ("lock", "unlock"):
                ent["state"] = service + "ed"
            elif service == "set_temperature":
                a["temperature"] = data["temperature"]
            elif service in ("media_play", "media_pause", "media_stop"):
                ent["state"] = {"media_play": "playing", "media_pause": "paused", "media_stop": "idle"}[service]
            elif service in ("media_next_track", "media_previous_track"):
                a["media_title"] = ("Next" if service == "media_next_track" else "Previous") + " Song"
            elif service == "volume_set":
                a["volume_level"] = data["volume_level"]
            elif service in ("volume_up", "volume_down"):
                step = 0.1 if service == "volume_up" else -0.1
                a["volume_level"] = round(min(1, max(0, a.get("volume_level", 0.5) + step)), 2)
        print(f"   🏠 [demo] {domain}.{service} {data}")


def _connect():
    url, token = os.getenv("HA_URL", ""), os.getenv("HA_TOKEN", "")
    if url.lower() == "demo":
        return DemoHome()
    if url and token:
        return HomeAssistant(url, token)
    return None


home = _connect()


def _name(ent):
    return ent["attributes"].get("friendly_name", ent["entity_id"])


def _describe(ent):
    a = ent["attributes"]
    text = f"{_name(ent)} ({ent['entity_id']}): {ent['state']}{a.get('unit_of_measurement', '')}"
    extras = []
    if a.get("brightness"):
        extras.append(f"brightness {round(a['brightness'] / 2.55)}%")
    if a.get("color_name"):
        extras.append(a["color_name"])
    if "temperature" in a:
        extras.append(f"set to {a['temperature']}°")
    if "current_temperature" in a:
        extras.append(f"currently {a['current_temperature']}°")
    return text + (f" [{', '.join(extras)}]" if extras else "")


def _resolve(device, domains=DOMAINS, prefer=None):
    """Accept an entity id ('light.bedroom') or a spoken name ('bedroom light').
    `domains` limits the search to device types that make sense for the action.
    `prefer(entity)` picks between several matches, e.g. Music Assistant's copy of a speaker."""
    if "." in device and " " not in device:
        ent = home.state(device)
        if ent:
            return ent
    words = device.lower().replace("_", " ").split()
    matches = [ent for ent in home.states() if ent["entity_id"].split(".")[0] in domains
               and all(w in (_name(ent) + " " + ent["entity_id"]).lower().replace("_", " ") for w in words)]
    exact = [m for m in matches if _name(m).lower() == device.lower()]
    if len(exact) == 1:
        return exact[0]
    if len(matches) == 1:
        return matches[0]
    preferred = [m for m in (exact or matches) if prefer and prefer(m)]
    if len(preferred) == 1:
        return preferred[0]
    if not matches:
        raise ValueError(f"No device matches '{device}'. Use list_devices to see what's available.")
    raise ValueError(f"'{device}' could mean: " + ", ".join(m["entity_id"] for m in matches[:8]) + ". Be more specific.")


def _is_risky(ent, service):
    """Actions that affect home security need a human 'yes' first.
    Decided on the Home Assistant service that will run, not on the word used for it:
    "off" on a lock unlocks it and "on" on a garage door opens it, so those must ask too."""
    entity_id = ent["entity_id"]
    if entity_id.startswith("lock."):
        return service in ("unlock", "open")  # lock.open unlatches the door on locks that can
    if entity_id.startswith("cover.") and service in ("open_cover", "toggle", "set_cover_position"):
        return ent["attributes"].get("device_class") in ("garage", "gate", "door") or "garage" in entity_id
    return False


if home is not None:

    @tool("List smart home devices and their current state. Use this to find device names before controlling them.",
          {"filter": {"type": "string",
                      "description": "Optional word to filter by, e.g. 'light', 'bedroom', 'sensor'. Leave out to list everything."}},
          optional=("filter",))
    def list_devices(filter=""):
        ents = [x for x in home.states() if x["entity_id"].split(".")[0] in DOMAINS]
        if filter:
            f = filter.lower()
            ents = [x for x in ents if f in (x["entity_id"] + " " + _name(x)).lower()]
        if not ents:
            return "No matching devices."
        lines = sorted(_describe(x) for x in ents)
        more = f"\n...and {len(lines) - 60} more (use a filter)" if len(lines) > 60 else ""
        return "\n".join(lines[:60]) + more

    @tool("Get the current state of one device or sensor.",
          {"device": {"type": "string", "description": "Device name or entity id, e.g. 'kitchen light' or 'sensor.outdoor_temperature'."}})
    def device_status(device):
        return _describe(_resolve(device))

    @tool("Turn a device on/off, open/close blinds or garage doors, lock/unlock doors, or activate a scene.",
          {"device": {"type": "string", "description": "Device name or entity id."},
           "action": {"type": "string", "enum": ["on", "off", "toggle", "open", "close", "lock", "unlock", "activate"],
                      "description": "What to do."}})
    def control_device(device, action):
        if action in ("lock", "unlock"):
            candidates = ("lock",)
        elif action in ("open", "close"):
            candidates = ("cover",)
        else:  # anything controllable (sensors can only be read)
            candidates = tuple(d for d in DOMAINS if d not in ("sensor", "binary_sensor"))
        try:
            ent = _resolve(device, candidates)
        except ValueError:
            ent = _resolve(device)  # fall back so we can explain why it can't be controlled
        entity_id = ent["entity_id"]
        domain = entity_id.split(".")[0]
        service = {
            "cover": {"open": "open_cover", "close": "close_cover", "on": "open_cover", "off": "close_cover", "toggle": "toggle"},
            "lock": {"lock": "lock", "unlock": "unlock", "on": "lock", "off": "unlock"},
            "scene": {"activate": "turn_on", "on": "turn_on"},
            "script": {"activate": "turn_on", "on": "turn_on"},
            "vacuum": {"on": "start", "activate": "start", "off": "return_to_base"},
        }.get(domain, {"on": "turn_on", "off": "turn_off", "toggle": "toggle", "activate": "turn_on"}).get(action)
        if domain in ("sensor", "binary_sensor"):
            return f"{_name(ent)} is a sensor; it can only be read, not controlled."
        if not service:
            return f"Can't '{action}' a {domain} device."
        # say what really happens: "off" on a lock is an unlock, "on" on a cover opens it
        does = {"unlock": "unlock", "lock": "lock", "open_cover": "open", "close_cover": "close"}.get(service, action)
        if _is_risky(ent, service) and not confirm(f"Jarvis wants to {does} {_name(ent)}. Allow?"):
            return "The user declined, so nothing was changed."
        home.call(domain, service, {"entity_id": entity_id})
        verb = {"on": "turned on", "off": "turned off", "toggle": "toggled", "open": "opened", "close": "closed",
                "lock": "locked", "unlock": "unlocked", "activate": "activated"}[does]
        return f"Done: {verb} {_name(ent)}."

    @tool("Set a light's brightness and/or color.",
          {"device": {"type": "string", "description": "Light name or entity id."},
           "brightness_percent": {"type": "integer", "description": "0-100. Optional."},
           "color": {"type": "string", "description": "A color name like 'red', 'blue', 'warm white'. Optional."}},
          optional=("brightness_percent", "color"))
    def set_light(device, brightness_percent=None, color=None):
        ent = _resolve(device, ("light",))
        if not ent["entity_id"].startswith("light."):
            return f"{_name(ent)} is not a light."
        data = {"entity_id": ent["entity_id"]}
        if brightness_percent is not None:
            data["brightness_pct"] = max(0, min(100, int(brightness_percent)))
        if color:
            name = color.lower().replace(" ", "")
            if name in ("warmwhite", "coolwhite", "daylight"):  # whites are color temperatures, not color names
                data["color_temp_kelvin"] = 2700 if name == "warmwhite" else 6000
            else:
                data["color_name"] = name  # any CSS color name: red, blue, orange, purple...
        home.call("light", "turn_on", data)
        changes = ([f"{data['brightness_pct']}% brightness"] if "brightness_pct" in data else []) + ([color.lower()] if color else [])
        return f"Set {_name(ent)} to {' and '.join(changes) or 'on'}."

    @tool("Set a thermostat's target temperature.",
          {"device": {"type": "string", "description": "Thermostat name or entity id."},
           "temperature": {"type": "number", "description": "Target temperature in the home's units."}})
    def set_temperature(device, temperature):
        ent = _resolve(device, ("climate",))
        if not ent["entity_id"].startswith("climate."):
            return f"{_name(ent)} is not a thermostat."
        home.call("climate", "set_temperature", {"entity_id": ent["entity_id"], "temperature": temperature})
        return f"{_name(ent)} set to {temperature}°."


# ---------------------------------------------------------------- intercom announcements

EVERYWHERE = ("everywhere", "all", "everyone", "the whole house", "whole house", "all speakers", "every room", "")
HERE = ("here", "where i am", "near me", "this room", "my room", "the room i'm in", "the room i am in")
here = None  # set by rooms.py: returns the speakers in the room you're in


def _speakers(where, prefer=None):
    """'everywhere' -> every speaker that's on the network (JARVIS_ANNOUNCE_SPEAKERS if set; TVs are left out).
    Otherwise a list of names: 'kitchen', 'kitchen and bedroom', 'media_player.den'."""
    players = [e for e in home.states() if e["entity_id"].startswith("media_player.")]
    if where.lower().strip() in HERE:
        if here is None:
            raise ValueError("Jarvis doesn't know which room the user is in. Name a room instead")
        return here()
    if where.lower().strip() in EVERYWHERE:
        chosen = os.getenv("JARVIS_ANNOUNCE_SPEAKERS", "").strip()
        if chosen:
            where = chosen
        else:
            found = [p for p in players if p["attributes"].get("device_class") != "tv"
                     and p["state"] != "unavailable"]
            if not found:
                raise ValueError("Home Assistant has no speakers available (media players that aren't TVs)")
            return found
    found = []
    for part in where.replace(" and ", ",").split(","):
        # "the kids' room" -> "kids": match on the room or speaker's own name
        words = [w for w in part.lower().replace("'s", "").replace("'", "").split()
                 if w not in ("the", "in", "room", "speaker", "speakers")]
        part = " ".join(words)
        if part:
            ent = _resolve(part, ("media_player",), prefer)
            if ent not in found:
                found.append(ent)
    if not found:
        raise ValueError("say which speakers, or 'everywhere'")
    return found


def _tts_engine():
    """The Home Assistant text-to-speech engine to use: JARVIS_TTS_ENGINE, or the first one it has."""
    chosen = os.getenv("JARVIS_TTS_ENGINE", "").strip()
    if chosen:
        return chosen if chosen.startswith("tts.") else "tts." + chosen
    engines = sorted(e["entity_id"] for e in home.states() if e["entity_id"].startswith("tts."))
    if not engines:
        raise ValueError("Home Assistant has no text-to-speech engine. Add one under Settings > Devices & services, "
                         "e.g. Piper or Google Translate text-to-speech")
    return engines[0]


if home is not None:

    @tool("Announce a message out loud on the speakers around the house, like an intercom: 'tell everyone dinner's "
          "ready', 'tell the kids' room to get ready for school'. Speaks the exact message, so word it the way it "
          "should be heard.",
          {"message": {"type": "string", "description": "What to say, e.g. 'Dinner is ready!'"},
           "speakers": {"type": "string",
                        "description": "Where: 'everywhere' (default), 'here' (the room the user is in), "
                                       "or room or speaker names, e.g. 'kitchen and bedroom'."}},
          optional=("speakers",))
    def announce(message, speakers="everywhere"):
        targets = _speakers(speakers)
        down = [_name(t) for t in targets if t["state"] == "unavailable"]
        targets = [t for t in targets if t["state"] != "unavailable"]
        if not targets:
            return f"Couldn't announce: {', '.join(down)} {'is' if len(down) == 1 else 'are'} offline."
        home.call("tts", "speak", {"entity_id": _tts_engine(), "message": message.strip(),
                                   "media_player_entity_id": [t["entity_id"] for t in targets]})
        note = f" ({', '.join(down)} {'is' if len(down) == 1 else 'are'} offline.)" if down else ""
        return f"Announced on {', '.join(_name(t) for t in targets)}.{note}"


def status_line():
    if isinstance(home, DemoHome):
        return "Smart home: DEMO house (set HA_URL and HA_TOKEN to use your real one)"
    if home:
        return f"Smart home: Home Assistant at {home.url}"
    return "Smart home: off (set HA_URL=demo to try it)"
