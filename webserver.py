"""
J.A.R.V.I.S. web dashboard server - run it with:

    python webserver.py                     # http://localhost:8000, this computer only
    python webserver.py --host 0.0.0.0      # reachable from other devices on your network
    python webserver.py --brain ollama      # force the local brain

It serves the dashboard in web/ and answers the dashboard's chat with the same
brain, tools and memory as jarvis.py. Only Python's standard library is used here,
on top of the packages jarvis.py already needs.

Safety: nobody is at a keyboard to approve risky actions (like terminal commands),
so they are refused, exactly as in --always-on mode. Set JARVIS_WEB_TOKEN to require
"Authorization: Bearer <token>" on every chat message (put the same value in
web/js/config.js as apiToken).
"""

import argparse
import hmac
import json
import os
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import brains
import tools

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_BODY = 16 * 1024  # a chat message, not an upload

brain = None
brain_lock = threading.Lock()  # one conversation, one turn at a time
token = os.getenv("JARVIS_WEB_TOKEN", "")


class Handler(SimpleHTTPRequestHandler):
    server_version = "Jarvis"
    sys_version = ""

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.path.startswith(("/data/", "/js/config.js")):
            self.send_header("Cache-Control", "no-store")
        else:  # browsers may keep a copy, but must ask if it's still good: an update never mixes with old files
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def _json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _line(self, payload):
        """One line of a line-by-line answer (application/x-ndjson)."""
        try:
            self.wfile.write(json.dumps(payload).encode() + b"\n")
            self.wfile.flush()
        except OSError:
            pass  # the browser tab was closed: let Jarvis finish what he's doing anyway

    def _authorized(self):
        if not token:
            return True
        given = self.headers.get("Authorization", "")
        return hmac.compare_digest(given, f"Bearer {token}")

    def do_GET(self):
        if self.path.split("?")[0] == "/api/health":
            return self._json(200, {"ok": True, "brain": brain.name, "model": brain.model})
        return super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        if path not in ("/api/chat", "/api/reset"):
            return self._json(404, {"error": "not found"})
        if not self._authorized():
            return self._json(401, {"error": "missing or wrong token"})
        if path == "/api/reset":
            with brain_lock:
                brain.reset()
            return self._json(200, {"reply": "Conversation cleared."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            return self._json(400, {"error": "send a JSON body under 16 KB"})
        try:
            text = str(json.loads(self.rfile.read(length)).get("text", "")).strip()
        except (ValueError, AttributeError):
            return self._json(400, {"error": "body must be JSON like {\"text\": \"...\"}"})
        if not text:
            return self._json(400, {"error": "text is empty"})
        print(f"🌐 You: {text}")
        # The dashboard asks for lines: {"tool": name} the moment Jarvis uses something, so that part of
        # the network lights up, then {"reply": text}. Anyone else gets one plain {"reply": text}.
        live = "application/x-ndjson" in self.headers.get("Accept", "")
        if live:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("X-Accel-Buffering", "no")  # nginx (the Docker setup): pass each line on at once
            self.end_headers()

        def on_tool(name, args):
            print(f"   🔧 {name}")
            if live:
                self._line({"tool": name})  # the name only, never what it was called with

        with brain_lock:
            try:
                reply = brain.chat(text, on_tool=on_tool)
            except Exception as e:  # one bad turn shouldn't take the server down
                print(f"(error: {e})")
                reply = "Sorry, something went wrong with that one."
        print(f"🤖 Jarvis: {reply}")
        return self._line({"reply": reply}) if live else self._json(200, {"reply": reply})

    def log_message(self, fmt, *args):
        if os.getenv("JARVIS_WEB_LOG"):
            super().log_message(fmt, *args)


def main():
    global brain
    parser = argparse.ArgumentParser(description="Serve the Jarvis web dashboard")
    parser.add_argument("--host", default=os.getenv("JARVIS_WEB_HOST", "127.0.0.1"),
                        help="127.0.0.1 = this computer only (default); 0.0.0.0 = your whole network")
    parser.add_argument("--port", type=int, default=int(os.getenv("JARVIS_WEB_PORT", "8000")))
    parser.add_argument("--brain", choices=["auto", "claude", "ollama"],
                        default=os.getenv("JARVIS_BRAIN", "auto"))
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    tools.keyboard = False  # no one can type "y" in a browser tab, so risky actions are refused
    tools.notify = lambda msg: print(f"🔔 {msg}")
    brain = brains.make_brain(args.brain)

    server = ThreadingHTTPServer((args.host, args.port), partial(Handler, directory=WEB_DIR))
    shown = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    print(f"J.A.R.V.I.S. web dashboard - brain: {brain.name} ({brain.model})")
    print(f"Open http://{shown}:{args.port}")
    if args.host == "0.0.0.0" and not token:
        print("⚠️  Reachable from your network with no token. Set JARVIS_WEB_TOKEN to lock the chat.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGoodbye.")


if __name__ == "__main__":
    main()
