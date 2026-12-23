"""
Jarvis's voice.

Piper:   natural-sounding neural speech that runs on your computer (no internet after
         the voice is downloaded once, ~60 MB). Used automatically when installed.
System:  pyttsx3, the robotic speech engine built into Windows / macOS / Linux.
         Used when Piper isn't installed, or if it fails.

Try it:
    python tts.py "Good evening. All systems are online."
    python tts.py --list          # English voices you can choose from
"""

import os
import re
import sys
import threading
from pathlib import Path

VOICES_DIR = Path(__file__).parent / "data" / "voices"
DEFAULT_VOICE = "en_GB-alan-medium"  # a calm British man; see --list for others

_lock = threading.Lock()   # one sentence at a time, even if a timer goes off mid-reply
_engine = None             # "piper" or "system", decided on first use
_piper = None              # the loaded Piper voice
_why_not_piper = ""


# ---------------------------------------------------------------- text clean-up

EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F\u200D]")


def clean_for_speech(text):
    """Turn a chat-style reply into something that sounds right out loud."""
    text = re.sub(r"\[([^\]]+)\]\((?:https?://)?[^)]+\)", r"\1", text)   # [label](url) -> label
    text = re.sub(r"https?://\S+?(?=[.,;:!?)]*(\s|$))", "a link", text)  # keep the full stop after it
    text = re.sub(r"`+([^`]*)`+", r"\1", text)                          # `code`
    text = re.sub(r"(\*\*|__|\*|~~)(.+?)\1", r"\2", text)               # **bold**, *italic*
    text = re.sub(r"^\s*(#+|[-*•]|\d+[.)])\s+", "", text, flags=re.M)   # headings, bullets
    text = EMOJI.sub("", text)
    # each line of a list or heading becomes its own sentence, so it gets a pause
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    text = " ".join(line if line[-1] in ".!?:;," else line + "." for line in lines)
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)                        # "sunny 🌞," -> "sunny,"
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- choosing an engine

def _import_piper():
    try:  # piper-tts 1.9 and newer
        from piper_tts import PiperVoice, SynthesisConfig
        from piper_tts.download_voices import download_voice
    except ImportError:  # older piper-tts releases used the name "piper"
        from piper import PiperVoice, SynthesisConfig
        from piper.download_voices import download_voice
    return PiperVoice, SynthesisConfig, download_voice


def _voice_files(download_voice):
    """Find the voice model, downloading it the first time. Returns (model, config)."""
    choice = os.getenv("JARVIS_PIPER_VOICE", DEFAULT_VOICE).strip()
    if choice.endswith(".onnx"):  # a voice file you downloaded or trained yourself
        model = Path(choice).expanduser()
        if not model.exists():
            raise FileNotFoundError(f"no voice file at {model}")
        return model, Path(str(model) + ".json")

    model = VOICES_DIR / f"{choice}.onnx"
    config = VOICES_DIR / f"{choice}.onnx.json"
    if not (model.exists() and config.exists()):
        print(f"🗣️  Downloading the Piper voice '{choice}' (first run only, ~60 MB)...")
        VOICES_DIR.mkdir(parents=True, exist_ok=True)
        name = download_voice(choice, VOICES_DIR)  # returns the new name if the voice was renamed
        model, config = VOICES_DIR / f"{name}.onnx", VOICES_DIR / f"{name}.onnx.json"
    return model, config


def _load_piper(need_speaker=True):
    global _piper
    PiperVoice, _, download_voice = _import_piper()
    if need_speaker:
        import audio  # noqa: F401  (fail now, not mid-sentence, if audio output is missing)
    if _piper is None:
        model, config = _voice_files(download_voice)
        _piper = PiperVoice.load(model, config_path=config)


def prepare():
    """Pick the engine (downloading the Piper voice if needed). Returns a status line.
    Called at start-up so the first reply isn't delayed; speak() calls it too."""
    global _engine, _why_not_piper
    with _lock:
        if _engine is None:
            _why_not_piper = ""
            wanted = os.getenv("JARVIS_TTS", "auto").strip().lower()
            if wanted != "system":
                try:
                    _load_piper()
                    _engine = "piper"
                except ImportError as e:
                    _why_not_piper = f"missing {e.name} (pip install -r requirements-voice.txt)"
                except Exception as e:  # no internet for the download, unknown voice name...
                    _why_not_piper = str(e) or type(e).__name__
                if _engine is None and wanted == "piper":
                    print(f"(Piper voice unavailable: {_why_not_piper}. Using the system voice.)")
            if _engine is None:
                import pyttsx3  # noqa: F401  (raises ImportError if there's no voice at all)
                _engine = "system"
    return status_line()


def status_line():
    if _engine == "piper":
        return f"Voice: Piper ({os.getenv('JARVIS_PIPER_VOICE', DEFAULT_VOICE)})"
    if _engine == "system":
        hint = f" - Piper not used: {_why_not_piper}" if _why_not_piper else ""
        return f"Voice: system{hint}"
    return "Voice: not started"


# ---------------------------------------------------------------- speaking

def speak(text):
    """Say something out loud. Blocks until it's finished."""
    text = clean_for_speech(text)
    if not text:
        return
    if _engine is None:
        prepare()
    with _lock:
        if _engine == "piper":
            try:
                return _speak_piper(text)
            except Exception as e:  # e.g. the audio device disappeared
                print(f"\n(Piper couldn't speak: {e}. Using the system voice for this.)")
        _speak_system(text)


def _speak_piper(text):
    import numpy as np

    import audio

    _, SynthesisConfig, _ = _import_piper()
    speed = float(os.getenv("JARVIS_VOICE_SPEED", "1.0")) or 1.0
    settings = SynthesisConfig(length_scale=1.0 / speed)
    rate = _piper.config.sample_rate

    # Piper yields one chunk per sentence; writing them to one stream plays them back to back
    out, convert = audio.open_output(rate)  # JARVIS_SPEAKER picks the device
    with out:
        for chunk in _piper.synthesize(text, syn_config=settings):
            out.write(convert(chunk.audio_int16_array).reshape(-1, 1))
        out.write(convert(np.zeros(int(rate * 0.15), dtype=np.int16)).reshape(-1, 1))  # don't clip the last word


def synthesize(text):
    """Piper's voice as audio, without playing it (e.g. for a Telegram voice note).
    Returns (int16 numpy array, sample rate). Raises ImportError or another error if Piper can't run."""
    import numpy as np

    text = clean_for_speech(text)
    with _lock:
        _load_piper(need_speaker=False)
        _, SynthesisConfig, _ = _import_piper()
        speed = float(os.getenv("JARVIS_VOICE_SPEED", "1.0")) or 1.0
        chunks = [c.audio_int16_array for c in _piper.synthesize(text, syn_config=SynthesisConfig(length_scale=1.0 / speed))]
    rate = _piper.config.sample_rate
    chunks.append(np.zeros(int(rate * 0.15), dtype=np.int16))
    return np.concatenate(chunks), rate


def _speak_system(text):
    import pyttsx3

    # A fresh engine each time avoids a known hang on macOS with repeated runAndWait()
    engine = pyttsx3.init()
    engine.setProperty("rate", 185)
    engine.say(text)
    engine.runAndWait()
    engine.stop()


# ---------------------------------------------------------------- try it out

def _list_voices():
    try:
        from piper_tts.download_voices import get_voices
    except ImportError:
        from piper.download_voices import get_voices
    for name, info in sorted(get_voices().items()):
        if name.startswith("en_"):
            print(f"{name:40} {info.get('language', {}).get('country_english', '')}")
    print("\nPick one with JARVIS_PIPER_VOICE=<name>. Hear samples at https://rhasspy.github.io/piper-samples/")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:] == ["--list"]:
        _list_voices()
    else:
        try:
            print(prepare())
            speak(" ".join(sys.argv[1:]) or "Good evening. All systems are online.")
        except ImportError as e:
            sys.exit(f"No voice available (missing {e.name}). Run: pip install -r requirements-voice.txt")
