"""
Jarvis's ears and voice (optional - see "Talk to it" in the README).

Wake word: openWakeWord's built-in "hey jarvis" model (runs locally, ~1% of one CPU core)
Ears:      faster-whisper speech-to-text (runs locally, free, no internet needed)
Voice:     Piper (natural, offline) or your system's built-in voice - see tts.py

One microphone stream feeds everything, so you can say "Hey Jarvis, turn on the lights"
in one breath without the start of your command getting cut off.
"""

import collections
import os
import queue
import re
import threading

import numpy as np
from faster_whisper import WhisperModel

import audio
import tts

SAMPLE_RATE = 16000
CHUNK = 1280                      # 80 ms of audio: the frame size openWakeWord expects
CHUNK_SECONDS = CHUNK / SAMPLE_RATE


class Voice:
    def __init__(self, wake_word=False, whisper_model=None, silence_threshold=0.01):
        print("🎙️  Loading speech recognition model (the first run downloads it)...")
        # "tiny.en" is fastest, "small.en" is more accurate. int8 runs well on any CPU.
        self.whisper = WhisperModel(whisper_model or os.getenv("JARVIS_WHISPER_MODEL", "base.en"),
                                    device="cpu", compute_type="int8")
        self.silence_threshold = silence_threshold
        self.speak_lock = threading.Lock()  # timers can speak from another thread
        self.wake_model = self._load_wake_model() if wake_word else None
        self.last_audio = None  # what the last listen() recorded (16 kHz floats), e.g. for voice ID

        # ~16 s buffer; older audio is dropped so memory never grows
        self.audio_q = queue.Queue(maxsize=200)
        self.stream = audio.open_input(SAMPLE_RATE, CHUNK, self._on_audio)

    # ---------------------------------------------------------------- audio input

    def _on_audio(self, chunk):
        try:
            self.audio_q.put_nowait(chunk)
        except queue.Full:
            try:
                self.audio_q.get_nowait()
                self.audio_q.put_nowait(chunk)
            except (queue.Empty, queue.Full):
                pass

    def drain(self):
        """Throw away audio recorded while Jarvis was busy (or talking)."""
        while not self.audio_q.empty():
            try:
                self.audio_q.get_nowait()
            except queue.Empty:
                break

    # ---------------------------------------------------------------- wake word

    @staticmethod
    def _load_wake_model():
        import openwakeword.utils
        from openwakeword.model import Model

        custom = os.getenv("JARVIS_WAKE_MODEL")  # path to your own .onnx wake word model
        if custom:
            return Model(wakeword_models=[custom], inference_framework="onnx")
        print("👂 Loading the 'hey jarvis' wake word model (the first run downloads ~7 MB)...")
        openwakeword.utils.download_models(model_names=["hey_jarvis"])
        return Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")

    def wait_for_wake_word(self):
        """Block until someone says the wake word. Returns the confidence score.
        Also sets self.wake_loudness: how loud the last second was, to compare rooms (multiroom.py)."""
        threshold = float(os.getenv("JARVIS_WAKE_THRESHOLD", "0.5"))
        self.drain()
        self.wake_model.reset()
        recent = collections.deque(maxlen=12)  # about a second of audio
        while True:
            chunk = self.audio_q.get()
            recent.append(chunk)
            scores = self.wake_model.predict(chunk)
            best = max(scores.values())
            if best >= threshold:
                self.wake_model.reset()  # so the same "hey jarvis" doesn't trigger twice
                samples = np.concatenate(recent).astype(np.float32) / 32768
                self.wake_loudness = float(np.sqrt(np.mean(samples ** 2)))
                return best

    def chime(self):
        """A short 'I'm listening' beep."""
        t = np.linspace(0, 0.12, int(SAMPLE_RATE * 0.12), endpoint=False)
        tone = (8000 * np.sin(2 * np.pi * 880 * t) * np.hanning(t.size)).astype(np.int16)

        def beep():
            try:
                audio.play(tone, SAMPLE_RATE)
            except Exception:
                pass  # no speakers? no problem
        threading.Thread(target=beep, daemon=True).start()  # don't make listening wait

    # ---------------------------------------------------------------- speech to text

    def listen(self, drain=True, wait_seconds=6.0, max_seconds=20.0, silence_seconds=1.2, quiet=False):
        """Record until the user stops talking, then transcribe.
        Returns "" if nobody spoke within `wait_seconds`."""
        self.last_audio = None
        if drain:
            self.drain()
        if not quiet:
            print("👂 Listening...")
        chunks, loud_seconds, silent_for, waited, total = [], 0.0, 0.0, 0.0, 0.0
        while total < max_seconds:
            chunk = self.audio_q.get()
            total += CHUNK_SECONDS
            audio = chunk.astype(np.float32) / 32768.0
            loud = float(np.sqrt(np.mean(audio ** 2))) > self.silence_threshold

            if loud:
                loud_seconds += CHUNK_SECONDS
                silent_for = 0.0
            elif chunks:
                silent_for += CHUNK_SECONDS

            if chunks or loud:
                chunks.append(audio)
                if silent_for >= silence_seconds:
                    if loud_seconds >= 0.3:
                        break  # a real phrase followed by a pause: done
                    # just a click, cough or the chime: ignore it and keep waiting
                    chunks, loud_seconds, silent_for = [], 0.0, 0.0
            else:
                waited += CHUNK_SECONDS
                if waited >= wait_seconds:
                    return ""

        if loud_seconds < 0.3:
            return ""
        self.last_audio = np.concatenate(chunks)
        segments, _ = self.whisper.transcribe(self.last_audio, language="en", vad_filter=True)
        text = " ".join(s.text for s in segments).strip()
        # drop the wake phrase if Whisper caught the end of it
        return re.sub(r"^(hey|hi|okay|ok)?[\s,.!]*jarvis[\s,.!?]*", "", text, flags=re.I).strip()

    # ---------------------------------------------------------------- text to speech

    def speak(self, text):
        with self.speak_lock:
            tts.speak(text)
        self.drain()  # don't let Jarvis hear itself

    def close(self):
        self.stream.stop()
        self.stream.close()

