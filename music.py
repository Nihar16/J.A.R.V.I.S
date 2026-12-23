"""
Music on the speakers around the house, through Music Assistant in Home Assistant
(https://music-assistant.io): "play some jazz in the kitchen", "play Abbey Road",
"pause the music", "turn it up", "what's playing?".

Music Assistant is a free Home Assistant add-on. It plays from Spotify, YouTube Music,
Apple Music, Tidal, Deezer, Plex, Jellyfin, your own files and internet radio, on Sonos,
Google Cast, AirPlay, Squeezebox and more. Jarvis just tells it what to play and where.

Settings (optional):
    JARVIS_MUSIC_SPEAKER  where music plays when you don't say, e.g. kitchen
"""

import os

import smarthome
from smarthome import _name, _speakers
from tools import tool

ACTIONS = {"pause": "media_pause", "resume": "media_play", "play": "media_play", "stop": "media_stop",
           "next": "media_next_track", "previous": "media_previous_track",
           "volume_up": "volume_up", "volume_down": "volume_down", "set_volume": "volume_set"}
MEDIA_TYPES = ["track", "album", "artist", "playlist", "radio"]


def _is_music_assistant(player):
    """Music Assistant adds its own copy of each speaker to Home Assistant; music goes to that one."""
    return any(k.startswith("mass_") or k == "active_queue" for k in player["attributes"])


def _players():
    return [e for e in smarthome.home.states() if e["entity_id"].startswith("media_player.")]


def _active():
    return [p for p in _players() if p["state"] in ("playing", "paused")]


def _where(speakers, for_playing):
    """Which speakers to use. For new music: the named ones, or JARVIS_MUSIC_SPEAKER.
    For pause/skip/volume: the named ones, or whatever is playing now."""
    if speakers.strip():
        return _speakers(speakers, _is_music_assistant)
    if not for_playing:
        active = _active()
        if active:
            return active
        raise ValueError("nothing is playing right now")
    default = os.getenv("JARVIS_MUSIC_SPEAKER", "").strip()
    if default:
        return _speakers(default, _is_music_assistant)
    names = ", ".join(sorted({_name(p) for p in _players()
                              if p["attributes"].get("device_class") != "tv" and p["state"] != "unavailable"}))
    raise ValueError(f"ask the user which speaker to play on ({names}). "
                     "They can set JARVIS_MUSIC_SPEAKER so you don't have to ask")


def _music_assistant_ready():
    if "music_assistant" not in smarthome.home.services():
        return ("Music Assistant isn't set up in Home Assistant, so I can't play music yet. "
                "The user can install it from https://music-assistant.io, add their music services, "
                "then add the Music Assistant integration in Home Assistant.")
    return None


if smarthome.home is not None:

    @tool("Play music on the speakers in the house: a song, album, artist, playlist, genre or radio station. "
          "e.g. 'play some jazz in the kitchen', 'play Abbey Road', 'play BBC Radio 6 Music everywhere'.",
          {"what": {"type": "string",
                    "description": "What to play, e.g. 'Bohemian Rhapsody', 'Abbey Road', 'jazz', 'Discover Weekly'."},
           "speakers": {"type": "string",
                        "description": "Where: a room or speaker name, several ('kitchen and bedroom'), 'here' "
                                       "(the room the user is in) or 'everywhere'. "
                                       "Leave out for the usual speaker."},
           "media_type": {"type": "string", "enum": MEDIA_TYPES,
                          "description": "Only if clear: track, album, artist, playlist or radio."},
           "artist": {"type": "string", "description": "The artist, to find the right song or album. Optional."},
           "add_to_queue": {"type": "boolean", "description": "Add after what's playing instead of playing now."},
           "similar_music": {"type": "boolean",
                             "description": "Keep playing similar music afterwards (for 'play something like...', "
                                            "a genre, or a mood)."}},
          optional=("speakers", "media_type", "artist", "add_to_queue", "similar_music"))
    def play_music(what, speakers="", media_type="", artist="", add_to_queue=False, similar_music=False):
        problem = _music_assistant_ready()
        if problem:
            return problem
        targets = [t for t in _where(speakers, for_playing=True) if t["state"] != "unavailable"]
        if not targets:
            return "Those speakers are offline."
        data = {"entity_id": [t["entity_id"] for t in targets], "media_id": what.strip(),
                "enqueue": "add" if add_to_queue else "replace"}
        if media_type:
            data["media_type"] = media_type
        if artist:
            data["artist"] = artist.strip()
        if similar_music:
            data["radio_mode"] = True
        smarthome.home.call("music_assistant", "play_media", data)
        where = ", ".join(_name(t) for t in targets)
        return f"{'Added' if add_to_queue else 'Playing'} {what} {'to the queue on' if add_to_queue else 'on'} {where}."

    @tool("Control music that's playing: pause, resume, stop, next or previous track, or change the volume.",
          {"action": {"type": "string", "enum": list(ACTIONS),
                      "description": "What to do. volume_up and volume_down are small steps; set_volume needs volume_percent."},
           "speakers": {"type": "string", "description": "Which speakers. Leave out for whatever is playing now."},
           "volume_percent": {"type": "integer", "description": "0-100, only for set_volume."}},
          optional=("speakers", "volume_percent"))
    def music_control(action, speakers="", volume_percent=None):
        targets = _where(speakers, for_playing=False)
        data = {"entity_id": [t["entity_id"] for t in targets]}
        if action == "set_volume":
            if volume_percent is None:
                raise ValueError("set_volume needs volume_percent")
            data["volume_level"] = max(0, min(100, int(volume_percent))) / 100
        smarthome.home.call("media_player", ACTIONS[action], data)
        where = ", ".join(_name(t) for t in targets)
        done = {"pause": "Paused", "resume": "Resumed", "play": "Resumed", "stop": "Stopped",
                "next": "Skipped to the next track", "previous": "Went back a track",
                "volume_up": "Turned up", "volume_down": "Turned down",
                "set_volume": f"Set the volume to {data.get('volume_level', 0) * 100:.0f}%"}[action]
        return f"{done} on {where}."

    @tool("Say what music is playing on the speakers in the house.",
          outside_text=True)  # song and station names come from whoever published them
    def now_playing():
        active = _active()
        if not active:
            return "Nothing is playing."
        lines = []
        for p in active:
            a = p["attributes"]
            song = " by ".join(x for x in (a.get("media_title"), a.get("media_artist")) if x) or "something"
            paused = " (paused)" if p["state"] == "paused" else ""
            volume = f", volume {round(a['volume_level'] * 100)}%" if a.get("volume_level") is not None else ""
            lines.append(f"{_name(p)}: {song}{paused}{volume}")
        return "\n".join(lines)
