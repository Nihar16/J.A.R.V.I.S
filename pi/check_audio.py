"""
Check Jarvis's microphone and speaker. Run from the jarvis folder:

    .venv/bin/python pi/check_audio.py          # record 3 seconds, play it back, then speak
    .venv/bin/python pi/check_audio.py --list   # list devices (for JARVIS_MIC / JARVIS_SPEAKER)

It reads jarvis.env, so it tests the same devices the background service will use.
Stop the service first if it's running (systemctl --user stop jarvis): only one
program can use a USB microphone at a time.
"""

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load_settings():
    env = ROOT / "jarvis.env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def main():
    load_settings()
    import numpy as np
    import sounddevice as sd

    import audio
    import tts

    if "--list" in sys.argv:
        print(sd.query_devices())
        print("\n> = default microphone, < = default speaker, * = both. Set JARVIS_MIC / JARVIS_SPEAKER in jarvis.env")
        print("to a number from the left, or part of a name (e.g. USB).")
        return

    mic, speaker = audio.mic(), audio.speaker()
    print(f"Microphone: {sd.query_devices(mic, 'input')['name']}")
    print(f"Speaker:    {sd.query_devices(speaker, 'output')['name']}")

    rate, chunks = 16000, []
    print("\n🎙️  Recording for 3 seconds: say something!")
    stream = audio.open_input(rate, 1280, chunks.append)
    time.sleep(3)
    stream.stop()
    stream.close()
    if not chunks:
        sys.exit("No audio came from the microphone. Try another JARVIS_MIC (see --list).")
    recording = np.concatenate(chunks)
    level = float(np.sqrt(np.mean((recording / 32768.0) ** 2)))
    print(f"   Loudness: {level:.3f}", end="  ")
    if level < 0.003:
        print("(very quiet: is the right mic selected? Turn it up with `alsamixer`, F4 for capture)")
    elif level < 0.01:
        print("(quiet: Jarvis may miss you. Move closer or turn the mic up with `alsamixer`)")
    else:
        print("(good)")

    print("🔊 Playing it back...")
    audio.play(recording, rate)

    print("🗣️  " + tts.prepare())
    tts.speak("Hello. If you can hear me, the speaker works.")
    print("\nDone. If something was wrong, see 'Raspberry Pi' in the README.")


if __name__ == "__main__":
    main()
