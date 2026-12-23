"""
Voice messages for the Telegram bot: what you said, and Jarvis's answer as a voice note.

- transcribe(audio bytes) uses the same Whisper model as the voice mode (JARVIS_WHISPER_MODEL).
- voice_note(text) reads the reply with Piper and encodes it as OGG/Opus, the format Telegram
  shows as a voice message with a play button.

Both need `pip install -r requirements-voice.txt` (faster-whisper brings PyAV, which decodes and
encodes the audio, so there's no ffmpeg to install). Neither needs a microphone or speaker.
"""

import io
import os
import re
import threading

_whisper = None
_whisper_lock = threading.Lock()  # one transcription at a time; the model isn't shared safely
OPUS_RATE = 48000  # Opus only takes 8, 12, 16, 24 or 48 kHz


def available():
    """None if voice messages can be understood, else the reason they can't."""
    try:
        import av  # noqa: F401
        import faster_whisper  # noqa: F401
    except ImportError as e:
        return f"missing {e.name} (pip install -r requirements-voice.txt)"
    return None


def transcribe(data):
    """The words in a voice message (any format PyAV reads: Telegram sends OGG/Opus)."""
    global _whisper
    from faster_whisper import WhisperModel

    with _whisper_lock:
        if _whisper is None:
            print("🎙️  Loading speech recognition for voice messages (the first run downloads it)...")
            _whisper = WhisperModel(os.getenv("JARVIS_WHISPER_MODEL", "base.en"), device="cpu", compute_type="int8")
        segments, _ = _whisper.transcribe(_decode(data), language="en", vad_filter=True)
        text = " ".join(s.text for s in segments).strip()
    return re.sub(r"^(hey|hi|okay|ok)?[\s,.!]*jarvis[\s,.!?]*", "", text, flags=re.I).strip()


def _decode(data):
    """Any audio file's bytes -> 16 kHz mono float32 samples, as Whisper wants them."""
    import av
    import numpy as np

    pieces = []
    with av.open(io.BytesIO(data)) as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            pieces += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
        pieces += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    if not pieces:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(pieces).astype(np.float32) / 32768.0


def voice_note(text):
    """Jarvis's reply read by Piper, as OGG/Opus bytes. Raises if Piper or PyAV can't run."""
    import av
    import numpy as np

    import tts

    samples, rate = tts.synthesize(text)
    if not len(samples):
        raise ValueError("nothing to say")
    out = io.BytesIO()
    with av.open(out, mode="w", format="ogg") as container:
        stream = container.add_stream("libopus", rate=OPUS_RATE, layout="mono")
        stream.bit_rate = 32000
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1).astype(np.int16), format="s16", layout="mono")
        frame.sample_rate = rate
        resampler = av.AudioResampler(format="s16", layout="mono", rate=OPUS_RATE)
        for resampled in resampler.resample(frame) + resampler.resample(None):
            for packet in stream.encode(resampled):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return out.getvalue()
