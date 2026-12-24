"""
Know who's talking: recognize each person in the house by their voice, offline.

    python voiceid.py enroll Nihar     # say 4 short sentences (one is the digits); repeat for everyone
    python voiceid.py list
    python voiceid.py test             # say something: who does Jarvis think it is?
    python voiceid.py remove Nihar

Then, in the voice modes, Jarvis knows who asked: the AI is told ("Nihar is talking"), so it
can say "Nihar's sister is Priya" in a memory, and reminders are said with the person's name.
With JARVIS_VOICE_ID_APPROVERS=Nihar, only Nihar's spoken PIN approves risky actions: the PIN
*and* the voice must match. A voice alone never approves anything, because it can be recorded.

Needs `pip install -r requirements-voiceid.txt` (sherpa-onnx). The first enrollment downloads a
28 MB voice model (CAM++ from 3D-Speaker) into data/voices/. Everything runs on this computer.
Voice prints are saved in data/voice_ids.json: numbers that describe a voice, not recordings.
"""

import json
import os
import sys
import threading
import urllib.request

from tools import DATA_DIR

MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx")
MODEL_FILE = DATA_DIR / "voices" / "speaker_campplus_en_16k.onnx"
PEOPLE_FILE = DATA_DIR / "voice_ids.json"
SAMPLE_RATE = 16000
MIN_SECONDS = 1.0  # shorter than this, a voice can't be told apart reliably
SENTENCES = ["Jarvis, this is what my voice sounds like.",
             "The quick brown fox jumps over the lazy dog.",
             "What's the weather like tomorrow morning?",
             # digits too: a spoken PIN is short, and matches much better when they're in the voice print
             "One, two, three, four, five, six, seven, eight, nine, zero."]

_lock = threading.Lock()
_extractor = None
_manager = None
_here = threading.local()  # who is talking, per thread: the voice loop's, never a Telegram chat's


def threshold():
    try:
        return float(os.getenv("JARVIS_VOICE_ID_THRESHOLD", "0.45"))
    except ValueError:
        return 0.45


def approvers():
    """The names whose spoken PIN may approve risky actions (lower case), or an empty set: anyone's."""
    return {n.strip().lower() for n in os.getenv("JARVIS_VOICE_ID_APPROVERS", "").split(",") if n.strip()}


def people():
    """{name: [voice print, ...]} of everyone enrolled."""
    if not PEOPLE_FILE.exists():
        return {}
    return json.loads(PEOPLE_FILE.read_text(encoding="utf-8"))


def _save(everyone):
    PEOPLE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PEOPLE_FILE.write_text(json.dumps(everyone), encoding="utf-8")


def problem():
    """Why voice ID can't run here, or None."""
    try:
        import sherpa_onnx  # noqa: F401
    except ImportError:
        return "missing sherpa-onnx (pip install -r requirements-voiceid.txt)"
    return None


def enabled():
    return bool(people()) and problem() is None


def _model():
    if not MODEL_FILE.exists():
        print("🗣️  Downloading the voice ID model (first time only, 28 MB)...")
        MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
        partial = MODEL_FILE.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, partial)
        partial.replace(MODEL_FILE)
    return MODEL_FILE


def _load():
    """The embedding model, and a matcher filled with everyone enrolled."""
    global _extractor, _manager
    import numpy as np
    import sherpa_onnx
    if _extractor is None:
        config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(_model()), num_threads=1)
        _extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
    if _manager is None:
        _manager = sherpa_onnx.SpeakerEmbeddingManager(_extractor.dim)
        for name, prints in people().items():
            _manager.add(name, [np.array(p, dtype=np.float32) for p in prints])
    return _extractor, _manager


def voice_print(samples):
    """16 kHz mono float samples -> the numbers that describe that voice."""
    import numpy as np
    with _lock:
        extractor, _ = _load()
        stream = extractor.create_stream()
        stream.accept_waveform(SAMPLE_RATE, np.asarray(samples, dtype=np.float32))
        stream.input_finished()
        return np.array(extractor.compute(stream), dtype=np.float32)


def identify(samples):
    """Who said this (a name), or None: nobody enrolled is close enough, or it's too short to tell."""
    if samples is None or len(samples) < MIN_SECONDS * SAMPLE_RATE or not enabled():
        return None
    embedding = voice_print(samples)
    with _lock:
        _, manager = _load()
        name = manager.search(embedding, threshold())
    return name or None


def enroll(name, recordings):
    """Save a person's voice from a few recordings (16 kHz float arrays). Replaces an earlier enrollment."""
    global _manager
    prints = [voice_print(r).tolist() for r in recordings if len(r) >= MIN_SECONDS * SAMPLE_RATE]
    if not prints:
        raise ValueError("Those recordings were too short. Say each sentence in full.")
    everyone = {k: v for k, v in people().items() if k.lower() != name.lower()}
    everyone[name] = prints
    _save(everyone)
    with _lock:
        _manager = None  # rebuilt with the new voice on next use
    return len(prints)


def remove(name):
    global _manager
    everyone = people()
    match = [k for k in everyone if k.lower() == name.lower()]
    if not match:
        return False
    del everyone[match[0]]
    _save(everyone)
    with _lock:
        _manager = None
    return True


# --------------------------------------------------------------------------- in the voice modes

def notice(voice):
    """After voice.listen(): remember who said it, on this thread. Returns the name or None."""
    if not enabled():
        _here.name = None
        return None
    try:
        _here.name = identify(getattr(voice, "last_audio", None))
    except Exception as e:  # never let voice ID stop Jarvis from answering
        print(f"(voice ID failed: {e.__class__.__name__}: {e})")
        _here.name = None
    return _here.name


def typed():
    """A typed message on this thread: there's no voice to recognize."""
    if hasattr(_here, "name"):
        del _here.name


def speaker():
    """Who is talking on this thread, if Jarvis recognized them."""
    return getattr(_here, "name", None)


def prompt_hint():
    if not enabled() or not hasattr(_here, "name"):
        return ""  # not the voice loop (e.g. typed, Telegram): nothing to say
    name = speaker()
    if name:
        return (f" The person talking now is {name} (recognized by their voice). Address them by name when it's natural, "
                f"and write memories about them with their name (\"{name}'s sister is Priya\"), not as 'the user'.")
    return (" Jarvis didn't recognize the voice of the person talking now: it may be a guest. "
            "Don't assume who it is.")


def check_approver(samples):
    """For approval.VoicePin: None if the PIN in this recording may be accepted, else why not.
    It's the voice saying the PIN that counts, not whoever asked for the action."""
    allowed = approvers()
    if not allowed:
        return None
    try:
        name = identify(samples)
    except Exception as e:
        print(f"(voice ID failed: {e.__class__.__name__}: {e})")
        name = None
    if name and name.lower() in allowed:
        return None
    names = " or ".join(sorted(n.title() for n in allowed))
    return f"I only take the PIN from {names}, and that didn't sound like {names}, so I won't do that."


def status_line():
    names = list(people())
    trouble = problem()
    if approvers() and (not names or trouble):  # nobody's voice can match, so every spoken PIN is refused
        why = trouble or "nobody is enrolled yet: python voiceid.py enroll YourName"
        return f"Voice ID: JARVIS_VOICE_ID_APPROVERS is set, but {why}. Until then, no spoken PIN is accepted."
    if not names:
        return None
    if trouble:
        return f"Voice ID: off ({trouble})"
    who = ", ".join(names)
    extra = f"; only {', '.join(sorted(n.title() for n in approvers()))} can approve" if approvers() else ""
    return f"Voice ID: knows {who}{extra}"


# --------------------------------------------------------------------------- python voiceid.py ...

def _main(argv):
    command = argv[1] if len(argv) > 1 else "help"
    if command == "list":
        names = list(people())
        print("Enrolled: " + (", ".join(names) if names else "nobody yet"))
        return
    if command == "remove" and len(argv) > 2:
        print("Removed." if remove(" ".join(argv[2:])) else "Nobody by that name.")
        return
    if command not in ("enroll", "test") or (command == "enroll" and len(argv) < 3):
        print(__doc__)
        return
    trouble = problem()
    if trouble:
        raise SystemExit(f"Voice ID can't run: {trouble}.")
    from voice import Voice
    voice = Voice()
    if command == "test":
        if not people():
            raise SystemExit("Nobody is enrolled yet. Run: python voiceid.py enroll YourName")
        input("Press Enter, then say something...")
        text = voice.listen()
        if voice.last_audio is None:
            raise SystemExit("I didn't hear anything.")
        _load()
        embedding = voice_print(voice.last_audio)
        scores = {n: round(_manager.score(n, embedding), 2) for n in people()}
        print(f'You said: "{text}"')
        print(f"Scores: {scores} (a match needs {threshold()} or more)")
        print(f"That's {identify(voice.last_audio) or 'nobody I know'}.")
        return
    name = " ".join(argv[2:]).strip()
    print(f"Enrolling {name}. Say each sentence when asked, in your normal voice, in the room where you'll use Jarvis.")
    recordings = []
    for sentence in SENTENCES:
        input(f'\nPress Enter, then say:  "{sentence}"')
        voice.listen()
        if voice.last_audio is None or len(voice.last_audio) < MIN_SECONDS * SAMPLE_RATE:
            print("   That was too short, so it's skipped.")
            continue
        recordings.append(voice.last_audio)
        print("   Got it.")
    count = enroll(name, recordings)
    print(f"\n✅ Enrolled {name} from {count} recording{'s' * (count != 1)}. Try it: python voiceid.py test")


if __name__ == "__main__":
    _main(sys.argv)
