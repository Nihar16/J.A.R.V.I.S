"""
Microphone and speaker set-up, shared by voice.py (listening) and tts.py (talking).

Pick devices with JARVIS_MIC / JARVIS_SPEAKER: a device number or part of its name,
as listed by `python -m sounddevice` (e.g. JARVIS_MIC=USB). Unset = the system default.

Many USB microphones and speakers (common on a Raspberry Pi) only work at 44.1 or 48 kHz.
If a device refuses Jarvis's rate, we open it at its own rate and convert the audio.
"""

import os
from fractions import Fraction

import numpy as np
import sounddevice as sd


def _device(var):
    value = os.getenv(var, "").strip()
    if not value:
        return None
    return int(value) if value.isdigit() else value


def mic():
    return _device("JARVIS_MIC")


def speaker():
    return _device("JARVIS_SPEAKER")


def native_rate(device, kind):
    """The sample rate a device prefers. kind is "input" or "output"."""
    return int(sd.query_devices(device, kind)["default_samplerate"])


class Resampler:
    """Converts a stream of audio blocks from one sample rate to another without clicks
    at the block edges (each block is converted with a little audio from either side)."""

    def __init__(self, src, dst):
        ratio = Fraction(int(dst), int(src)).limit_denominator(1000)
        self.up, self.down = ratio.numerator, ratio.denominator
        # context on each side: enough for the filter, and a whole number of output samples
        self.context = self.down * -(-64 // self.down)
        self.history = np.zeros(2 * self.context, dtype=np.float32)

    def __call__(self, block):
        from scipy.signal import resample_poly

        buf = np.concatenate([self.history, block.astype(np.float32)])
        out = resample_poly(buf, self.up, self.down)
        start = self.context * self.up // self.down
        end = (self.context + len(block)) * self.up // self.down
        self.history = buf[-2 * self.context:]
        return out[start:end]


def open_input(rate, blocksize, callback):
    """Start recording mono int16 audio, calling callback(block) with `blocksize` samples
    at `rate`. Returns the running stream (call .stop() and .close() when done)."""
    device = mic()

    def plain(indata, frames, time_info, status):
        callback(indata[:, 0].copy())

    try:
        stream = sd.InputStream(device=device, samplerate=rate, channels=1, dtype="int16",
                                blocksize=blocksize, callback=plain)
    except sd.PortAudioError:
        native = native_rate(device, "input")
        if native == rate:
            raise
        convert = Resampler(native, rate)

        def converted(indata, frames, time_info, status):
            out = convert(indata[:, 0])
            callback(np.clip(out, -32768, 32767).astype(np.int16))

        stream = sd.InputStream(device=device, samplerate=native, channels=1, dtype="int16",
                                blocksize=round(blocksize * native / rate), callback=converted)
    stream.start()
    return stream


def open_output(rate):
    """Open the speaker for mono int16 audio at `rate`.
    Returns (stream, convert): write convert(samples) to the stream."""
    device = speaker()
    try:
        return sd.OutputStream(device=device, samplerate=rate, channels=1, dtype="int16"), lambda a: a
    except sd.PortAudioError:
        native = native_rate(device, "output")
        if native == rate:
            raise
        from scipy.signal import resample_poly

        ratio = Fraction(native, int(rate)).limit_denominator(1000)

        def convert(samples):
            out = resample_poly(samples.astype(np.float32), ratio.numerator, ratio.denominator)
            return np.clip(out, -32768, 32767).astype(np.int16)

        return sd.OutputStream(device=device, samplerate=native, channels=1, dtype="int16"), convert


def play(samples, rate):
    """Play mono int16 samples and wait until they finish."""
    stream, convert = open_output(rate)
    with stream:
        stream.write(convert(samples).reshape(-1, 1))
