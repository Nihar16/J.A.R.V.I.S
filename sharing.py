"""
Shared memory between rooms: one Jarvis (the "main" one) keeps the memories and reminders,
and the Jarvises in the other rooms use them. Tell the kitchen Jarvis your sister's name,
and the bedroom Jarvis knows it too. A reminder is still said in the room where you set it.

On the main Jarvis (it must always be on, e.g. the Raspberry Pi service):
    JARVIS_SHARE=1
    JARVIS_SHARE_TOKEN=a-long-random-phrase      the same on every Jarvis
On every other Jarvis:
    JARVIS_MAIN=http://kitchen-pi.local:8765     the main Jarvis's address
    JARVIS_SHARE_TOKEN=a-long-random-phrase

Only memories and reminders are shared, and every request needs the token. Run it on your
home network only: the token is sent unencrypted, like the web dashboard's.
Optional: JARVIS_SHARE_PORT (default 8765) on the main Jarvis.
"""

import collections
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import requests

import tools

SHARED_TOOLS = ("remember", "forget", "set_reminder", "list_reminders", "cancel_reminder", "set_place_reminder",
                "phone_rules")
TOKEN = os.getenv("JARVIS_SHARE_TOKEN", "").strip()
PORT = int(os.getenv("JARVIS_SHARE_PORT", "8765"))
MAIN_URL = os.getenv("JARVIS_MAIN", "").strip().rstrip("/")
ROOM = os.getenv("JARVIS_ROOM", "").strip()
COLLECT_WITHIN = 60  # seconds a room has to pick up its reminder before the main Jarvis says it instead
POLL_EVERY = 10

active = False  # set by start() when the settings are right
role = "main" if os.getenv("JARVIS_SHARE", "").strip().lower() in ("1", "true", "yes", "on") else \
       "satellite" if MAIN_URL else None
_request = threading.local()  # the room a shared request came from, while the main Jarvis handles it
_outbox = collections.defaultdict(list)  # room -> [(time queued, message)]
_outbox_lock = threading.Lock()


def problem():
    """What's wrong with the settings, or None."""
    if role is None:
        return None
    if len(TOKEN) < 12:
        return "set JARVIS_SHARE_TOKEN to the same long random phrase (12+ characters) on every Jarvis"
    if role == "satellite" and not ROOM:
        return "set JARVIS_ROOM on this Jarvis, so its reminders are said in the right room"
    return None


def request_room():
    """The room a reminder is being set from: the room that asked, or this Jarvis's own room."""
    if not active:
        return None
    return getattr(_request, "room", None) or ROOM or None


# ---------------------------------------------------------------- saying reminders in the right room

def deliver(message, room):
    """Say a reminder. On the main Jarvis, one set in another room waits for that room to collect it."""
    if active and role == "main" and room and room.lower() != ROOM.lower():
        with _outbox_lock:
            _outbox[room.lower()].append((time.monotonic(), message))
        return
    tools.notify(message)


def _say_uncollected():
    """A room that's switched off doesn't lose its reminders: the main Jarvis says them after a minute."""
    while True:
        time.sleep(5)
        late = []
        with _outbox_lock:
            for room, items in _outbox.items():
                late += [(room, m) for t, m in items if time.monotonic() - t > COLLECT_WITHIN]
                items[:] = [(t, m) for t, m in items if time.monotonic() - t <= COLLECT_WITHIN]
        for room, message in late:
            tools.notify(f"(For the {room}) {message}")


# ---------------------------------------------------------------- the main Jarvis

class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # keep the console for Jarvis

    def _reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self):
        given = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(given.encode(), TOKEN.encode()):
            self._reply(401, {"error": "wrong token"})
            return False
        return True

    def do_GET(self):
        if not self._allowed():
            return
        url = urlparse(self.path)
        if url.path == "/memories":
            return self._reply(200, tools.load_memories())
        if url.path == "/reminders/today":
            import reminders
            return self._reply(200, {"text": reminders.today_section()})
        if url.path == "/outbox":
            room = parse_qs(url.query).get("room", [""])[0].lower()
            with _outbox_lock:
                messages = [m for t, m in _outbox.pop(room, [])]
            return self._reply(200, messages)
        self._reply(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            return
        if urlparse(self.path).path != "/tool":
            return self._reply(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 65536)))
            name, args, room = body["name"], body.get("args") or {}, str(body.get("room") or "")[:60]
        except (ValueError, KeyError, TypeError):
            return self._reply(400, {"error": "bad request"})
        if name not in SHARED_TOOLS or name not in tools.TOOLS:
            return self._reply(403, {"error": f"{name} isn't shared"})
        _request.room = room or None
        try:
            text, is_error = tools.run_tool(name, args)
        finally:
            _request.room = None
        self._reply(200, {"text": text, "is_error": is_error})


def start_main():
    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), _Handler)
    except OSError as e:
        return f"Sharing: couldn't open port {PORT} ({e}), so the other rooms can't use this Jarvis's memory"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=_say_uncollected, daemon=True).start()
    return f"Sharing: memories and reminders are shared with the other rooms (port {PORT})"


# ---------------------------------------------------------------- the other rooms

_memories = {"at": 0.0, "list": [], "warned": False}


def _ask(method, path, **kwargs):
    r = requests.request(method, MAIN_URL + path, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=10, **kwargs)
    if r.status_code == 401:
        raise PermissionError("the main Jarvis rejected JARVIS_SHARE_TOKEN; it must be the same on every Jarvis")
    r.raise_for_status()
    return r.json()


def _proxy(name):
    def run(**args):
        try:
            answer = _ask("POST", "/tool", json={"name": name, "args": args, "room": ROOM})
        except requests.RequestException as e:
            return (f"Couldn't reach the main Jarvis ({e.__class__.__name__}), which keeps the memories and "
                    "reminders. Tell the user to try again in a moment, or check the main Jarvis is on.")
        if name in ("remember", "forget"):
            _memories["at"] = 0.0  # so the next reply already knows
        return answer["text"]
    return run


def _shared_memories():
    if time.monotonic() - _memories["at"] < 30:
        return _memories["list"]
    try:
        _memories.update(list=_ask("GET", "/memories"), at=time.monotonic(), warned=False)
    except (requests.RequestException, PermissionError) as e:
        if not _memories["warned"]:
            print(f"(can't reach the main Jarvis for memories: {e}; using the last ones it sent)")
            _memories["warned"] = True
    return _memories["list"]


def _shared_today():
    try:
        return _ask("GET", "/reminders/today")["text"]
    except (requests.RequestException, PermissionError):
        return None


def _collect():
    """Pick up the reminders the main Jarvis is holding for this room, and say them."""
    reported = False
    while True:
        time.sleep(POLL_EVERY)
        try:
            for message in _ask("GET", "/outbox", params={"room": ROOM}):
                tools.notify(message)
            reported = False
        except (requests.RequestException, PermissionError) as e:
            if not reported:
                print(f"(can't reach the main Jarvis for reminders: {e}; will keep trying)")
                reported = True


def start_satellite():
    """Use the main Jarvis's memories and reminders instead of this one's own."""
    for name in SHARED_TOOLS:
        if name in tools.TOOLS:
            tools.TOOLS[name]["func"] = _proxy(name)
    tools.load_memories = _shared_memories  # brains.py and /memory look it up on tools each time
    threading.Thread(target=_collect, daemon=True).start()
    try:
        count = len(_ask("GET", "/memories"))
        return f"Sharing: using the memories and reminders of the main Jarvis at {MAIN_URL} ({count} memories)"
    except (requests.RequestException, PermissionError) as e:
        return f"Sharing: can't reach the main Jarvis at {MAIN_URL} yet ({e.__class__.__name__}); will keep trying"


def start():
    """Called once at startup. Returns a status line, or None when sharing is off."""
    if role is None:
        return None
    global active
    trouble = problem()
    if trouble:
        return f"Sharing: off ({trouble})"
    active = True
    return start_main() if role == "main" else start_satellite()
