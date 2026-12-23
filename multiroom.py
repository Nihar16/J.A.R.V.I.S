"""
Jarvis in more than one room: when "Hey Jarvis" is heard by the Jarvis in the kitchen AND the one
in the living room, only the one that heard it best answers.

Each Jarvis says on your home network how well it heard the wake word (a small UDP broadcast),
waits a moment to hear from the others, and goes back to sleep if another heard it better.
Nothing is sent outside your network, and no audio is ever sent.

It's on when JARVIS_ROOM is set. Settings (optional):
    JARVIS_MULTIROOM=0          turn the coordination off
    JARVIS_MULTIROOM_PORT       UDP port (default 50505); the same on every Jarvis
    JARVIS_MULTIROOM_ADDRESS    where to broadcast (default 255.255.255.255, your whole network)
    JARVIS_MULTIROOM_BOOST      if this room's mic is quieter than the others, e.g. 1.5 (default 1)
"""

import json
import os
import socket
import threading
import time

ROOM = os.getenv("JARVIS_ROOM", "").strip()
PORT = int(os.getenv("JARVIS_MULTIROOM_PORT", "50505"))
ADDRESS = os.getenv("JARVIS_MULTIROOM_ADDRESS", "255.255.255.255")
BOOST = float(os.getenv("JARVIS_MULTIROOM_BOOST", "1"))
WAIT = 0.35  # seconds to hear from the other rooms; short enough not to be noticed
SAME_MOMENT = 1.5  # wake words heard this close together are the same "Hey Jarvis"

enabled = bool(ROOM) and os.getenv("JARVIS_MULTIROOM", "1").strip() != "0"
_heard = []  # (when we received it, room, strength) from the other rooms
_lock = threading.Lock()
_sock = None


def _listen(sock):
    while True:
        try:
            data, _ = sock.recvfrom(1024)
            msg = json.loads(data)
            if msg.get("jarvis") == 1 and msg.get("room") != ROOM:
                with _lock:
                    _heard.append((time.monotonic(), str(msg["room"]), float(msg["strength"])))
                    del _heard[:-50]
        except (ValueError, KeyError, TypeError):
            continue  # not one of ours
        except OSError:
            return


def start():
    """Start listening for the other rooms. Returns a status line."""
    global _sock, enabled
    if not enabled or _sock is not None:
        return None
    try:
        _sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            _sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        _sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        _sock.bind(("", PORT))
    except OSError as e:
        enabled = False
        return f"Rooms: couldn't open UDP port {PORT} ({e}), so every Jarvis that hears you will answer"
    threading.Thread(target=_listen, args=(_sock,), daemon=True).start()
    return f"Rooms: this is the {ROOM} Jarvis; the one that hears you best answers"


def claim(strength):
    """Tell the other rooms how well we heard the wake word. True if this room should answer."""
    if not enabled or _sock is None:
        return True
    strength = round(strength * BOOST, 6)
    started = time.monotonic()
    try:
        _sock.sendto(json.dumps({"jarvis": 1, "room": ROOM, "strength": strength}).encode(), (ADDRESS, PORT))
    except OSError:
        return True  # can't reach the network: better to answer twice than not at all
    time.sleep(WAIT)
    with _lock:
        others = [(room, s) for when, room, s in _heard if abs(when - started) <= SAME_MOMENT]
    # louder wins; on a tie, the room name decides, so exactly one answers
    return all((strength, ROOM) > (s, room) for room, s in others)
