#!/usr/bin/env python3
"""Jarvis voice server (Piper, fully offline after the first voice download).

  GET  /health          -> {"ok": true, "voice": "..."}
  POST /tts {"text":..} -> audio/wav

Settings (environment variables):
  PIPER_VOICE   voice name, default en_GB-alan-medium (British male).
                Other British male option: en_GB-northern_english_male-medium
  VOICE_DIR     where voice files are kept, default ./voices
  LENGTH_SCALE  speaking speed, below 1.0 is faster, default 0.95
  PORT          default 5000
"""
import io, json, os, subprocess, sys, threading, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import piper_tts as piper_pkg
    from piper_tts import PiperVoice
except ImportError:  # older releases
    import piper as piper_pkg
    from piper import PiperVoice

NAME = os.environ.get("PIPER_VOICE", "en_GB-alan-medium")
VOICE_DIR = os.environ.get("VOICE_DIR", "voices")
PORT = int(os.environ.get("PORT", "5000"))
MAX_CHARS = 1500

os.makedirs(VOICE_DIR, exist_ok=True)
model = os.path.join(VOICE_DIR, NAME + ".onnx")
if not os.path.exists(model):
    print(f"Downloading voice {NAME} (one time)...", flush=True)
    subprocess.run([sys.executable, "-m", piper_pkg.__name__ + ".download_voices", NAME,
                    "--download-dir", VOICE_DIR], check=True)
voice = PiperVoice.load(model)
lock = threading.Lock()

syn_config = None
try:
    from piper_tts.config import SynthesisConfig
    syn_config = SynthesisConfig(length_scale=float(os.environ.get("LENGTH_SCALE", "0.95")))
except Exception:  # noqa: BLE001 - older releases have no SynthesisConfig
    pass


def synth(text):
    buf = io.BytesIO()
    with lock, wave.open(buf, "wb") as wf:
        if hasattr(voice, "synthesize_wav"):
            voice.synthesize_wav(text, wf, syn_config=syn_config) if syn_config else voice.synthesize_wav(text, wf)
        else:
            voice.synthesize(text, wf)
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def _head(self, code, ctype, length=0):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        if length:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def do_OPTIONS(self):
        self._head(204, "text/plain")

    def do_GET(self):
        if self.path.rstrip("/") in ("/health", ""):
            body = json.dumps({"ok": True, "voice": NAME}).encode()
            self._head(200, "application/json", len(body)); self.wfile.write(body)
        else:
            self._head(404, "text/plain")

    def do_POST(self):
        if self.path.rstrip("/") not in ("/tts", ""):
            return self._head(404, "text/plain")
        try:
            n = min(int(self.headers.get("Content-Length", "0")), 20000)
            text = str(json.loads(self.rfile.read(n) or b"{}").get("text", "")).strip()[:MAX_CHARS]
            if not text:
                return self._head(400, "text/plain")
            audio = synth(text)
            self._head(200, "audio/wav", len(audio)); self.wfile.write(audio)
        except Exception as e:  # noqa: BLE001
            print("tts error:", e, flush=True)
            self._head(500, "text/plain")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Jarvis voice server on :{PORT} using {NAME}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
