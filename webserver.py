"""
J.A.R.V.I.S. web dashboard server - run it with:

    python webserver.py                     # opens http://localhost:8000, this computer only
    python webserver.py --host 0.0.0.0      # reachable from other devices on your network
    python webserver.py --brain ollama      # force the local brain
    python webserver.py --no-browser        # don't open the browser

It serves the dashboard in web/ and answers the dashboard's chat, and the files you send
with it, with the same brain, tools and memory as jarvis.py. Only Python's standard library
is used here, on top of the packages jarvis.py already needs.

Safety: nobody is at a keyboard to approve risky actions (like terminal commands),
so they are refused, exactly as in --always-on mode. Browsers let any website send
requests to this computer, so only pages from this computer or your own network may
talk to Jarvis. Set JARVIS_WEB_TOKEN to require "Authorization: Bearer <token>" on
every chat message instead (put the same value in web/js/config.js as apiToken).

Files: the dashboard's Files region asks /api/files for the folders in JARVIS_FILES (or your home
folder), and /api/files/open for one file. They only look, never change anything. With no token
they answer only a browser on this computer itself: from your phone, through Docker, or with a
program in between (nginx, Caddy, Tailscale), set JARVIS_WEB_TOKEN first, so that nobody else on
your Wi-Fi can read your files.

Reminders and timers: every open page keeps a question waiting at /api/notices, which is answered the
moment one is due. While no page is open, reminders wait in their file, unless jarvis.py or a bot runs too.
"""

import argparse
import base64
import datetime as dt
import hmac
import ipaddress
import json
import os
import sys
import threading
import time
import webbrowser
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import alerts
import attachments
import brains
import folders
import reminders
import tools

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_BODY = attachments.MAX_BYTES * 4 // 3 + 100_000  # files grow by a third on the way here, plus the message
# What /api/files/open may say a file is. Anything else is sent as a download, so a web page in your
# folders can never run as part of the dashboard.
SHOWN = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
         ".pdf": "application/pdf", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav", ".ogg": "audio/ogg",
         ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
TEXT = {".txt", ".md", ".csv", ".log", ".json", ".py", ".js", ".css", ".ini", ".yaml", ".yml", ".toml", ".xml", ".html", ".htm", ".sh", ".bat"}
HOME_NAMES = (".local", ".localhost", ".lan", ".home", ".home.arpa", ".internal", ".localdomain")  # never a website
# A program in between, like nginx, Caddy or Tailscale, says so in one of these
PASSED_ON = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP", "Forwarded", "Via")

brain = None
brain_lock = threading.Lock()  # one conversation, one turn at a time
token = os.getenv("JARVIS_WEB_TOKEN", "")
clock = dt.datetime.now


class Notices:
    """What Jarvis says by himself: reminders and timers. The open pages wait here for the next one."""
    WAIT = 25    # seconds until a page gets an empty answer and asks again: nothing in between hangs up that soon
    BREATH = 5   # seconds a page may take to do that

    def __init__(self):
        self.news = threading.Condition()
        self.items = []   # (id, text). The id is the time in milliseconds, so it also goes up when he's started again
        self.heard = 0    # the id of the last one a page has shown
        self.waiting, self.asked = 0, float("-inf")  # how many pages wait now, and when the last one stopped

    def add(self, text):
        with self.news:
            last = self.items[-1][0] if self.items else 0
            self.items = [*self.items[-20:], (max(int(clock().timestamp() * 1000), last + 1), text)]
            self.news.notify_all()

    def listening(self):
        """Whether a page is open."""
        return self.waiting > 0 or time.monotonic() - self.asked < self.BREATH

    def after(self, shown):
        """What no page has shown yet, as soon as there is something. `shown`: the last one this page has shown.
        Only then does it count as heard, because the answer is lost if the page is closed at that moment."""
        with self.news:
            if self.items:
                self.heard = max(self.heard, min(shown, self.items[-1][0]))
            heard = self.heard  # as it is now, so that two pages that wait both get the next one

            def fresh():
                return [(number, dt.datetime.fromtimestamp(number / 1000), text) for number, text in self.items
                        if number > heard and clock().timestamp() - number / 1000 < reminders.LATE_LIMIT.total_seconds()]
            self.waiting += 1
            try:
                self.news.wait_for(fresh, self.WAIT)
            finally:
                self.waiting -= 1
                self.asked = time.monotonic()
            now = clock()
            return [{"id": number, "text": text if now - when < dt.timedelta(minutes=2) else
                     f"You missed this {reminders._fmt(when, now)}. {text}"} for number, when, text in fresh()]


notices = Notices()


def at_home(origin):
    """Whether a page's address (the Origin a browser sends along) is on this computer or your own network."""
    try:
        parts = urlsplit(origin)
        host = parts.hostname or ""
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:  # a name
        return "." not in host or host.endswith(HOME_NAMES)
    return not (getattr(address, "ipv4_mapped", None) or address).is_global


class Handler(SimpleHTTPRequestHandler):
    server_version = "Jarvis"
    sys_version = ""
    path, headers = "", {}  # until a request has been understood
    # Windows can have these wrong in its registry, and with nosniff a wrong type stops the page's scripts
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript",
                      ".css": "text/css", ".wasm": "application/wasm", ".task": "application/octet-stream"}

    def end_headers(self):
        origin = self.headers.get("Origin", "")
        if self.path.startswith("/api/"):  # a page opened another way, like Live Server, may use this Jarvis too
            self.send_header("Vary", "Origin")
            if at_home(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.path.startswith(("/data/", "/js/config.js", "/api/files", "/api/notices")):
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
        return hmac.compare_digest(given.encode(), f"Bearer {token}".encode())

    def _from_home(self):
        """Whether a page from this computer or your own network is asking, not another website."""
        origin = self.headers.get("Origin")  # left out when a page asks its own address
        if origin is not None:
            return at_home(origin)
        return self.headers.get("Sec-Fetch-Site") != "cross-site" and at_home("http://" + self.headers.get("Host", "localhost"))

    def _from_here(self):
        """Whether a browser on this computer itself is asking. A program in between runs here too, but asks for
        somebody else. And a website can point its own name at this computer, so the name has to be one from home."""
        return (ipaddress.ip_address(self.client_address[0].split("%")[0]).is_loopback
                and not any(name in self.headers for name in PASSED_ON)
                and at_home("http://" + self.headers.get("Host", "localhost")))

    def _refuse(self, status, error, unread=0):
        """Say no. What the browser is still sending is read first, or it would never see the answer."""
        while unread > 0:
            piece = self.rfile.read(min(unread, 65536))
            if not piece:
                break
            unread -= len(piece)
        return self._json(status, {"error": error})

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/health":
            return self._json(200, {"ok": True, "brain": brain.name, "model": brain.model, "files": attachments.MAX_BYTES,
                                    "notices": True})
        if path == "/api/notices":
            return self._notices()
        if path in ("/api/files", "/api/files/open"):
            return self._files(path)
        return super().do_GET()

    def _notices(self):
        """What Jarvis says by himself. There's no answer until there is something, or until Notices.WAIT is over."""
        if not self._authorized():
            return self._json(401, {"error": "missing or wrong token"})
        if not token and not self._from_home():
            return self._json(403, {"error": "only a page from this computer or your own network may listen. "
                                             "To use another address, set JARVIS_WEB_TOKEN"})
        try:
            shown = int(parse_qs(urlsplit(self.path).query).get("shown", ["0"])[0])
        except ValueError:
            shown = 0
        news = notices.after(shown)
        try:
            self._json(200, {"notices": news})
        except OSError:
            pass  # the page was closed while it waited

    def _files(self, path):
        """The Files region: one folder as JSON, or one file. Read-only."""
        if not self._authorized():
            return self._json(401, {"error": "missing or wrong token"})
        origin = self.headers.get("Origin")
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or (origin is not None and not token and not at_home(origin)):
            return self._json(403, {"error": "only this dashboard may look at your files"})
        if not token and not self._from_here():
            return self._json(403, {"error": "To see your files from another device, start Jarvis with JARVIS_WEB_TOKEN "
                                             "set and put the same value in web/js/config.js as apiToken."})
        asked = (parse_qs(urlsplit(self.path).query).get("path") or [""])[0]
        try:
            if path == "/api/files":
                return self._json(200, folders.listing(asked))
            f = folders.file_for_page(asked)
            size = f.stat().st_size
            handle = open(f, "rb")
        except folders.NotAllowed as e:
            return self._json(404, {"error": str(e)})
        except OSError as e:
            return self._json(403, {"error": f"I'm not allowed to open that ({e.strerror or e})."})
        ext = f.suffix.lower()
        kind = SHOWN.get(ext) or ("text/plain; charset=utf-8" if ext in TEXT else "application/octet-stream")
        with handle:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Security-Policy", "sandbox")  # even opened on its own, nothing in it runs
            self.send_header("Content-Disposition", ("inline" if kind != "application/octet-stream" else "attachment")
                             + "; filename*=UTF-8''" + quote(f.name))
            self.end_headers()
            try:
                shutil.copyfileobj(handle, self.wfile)
            except OSError:
                pass  # the tab was closed

    def do_OPTIONS(self):
        """A page from another address asks first. end_headers adds the yes, if it's one from here."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        coming = min(length, MAX_BODY)
        if path not in ("/api/chat", "/api/reset"):
            return self._refuse(404, "not found", coming)
        if not self._authorized():
            return self._refuse(401, "missing or wrong token", coming)
        origin = self.headers.get("Origin")  # browsers always send it with a message; scripts don't
        if origin is not None and not token and not at_home(origin):
            return self._refuse(403, "only a page from this computer or your own network may talk to Jarvis. "
                                     "To use another address, set JARVIS_WEB_TOKEN", coming)
        if path == "/api/reset":
            with brain_lock:
                brain.reset()
            return self._json(200, {"reply": "Conversation cleared."})
        if length > MAX_BODY:
            return self._refuse(413, f"that's too big: files can be {attachments.MAX_BYTES // 1_000_000} MB together", coming)
        try:
            body = json.loads(self.rfile.read(max(length, 0)))
            text = str(body.get("text") or "").strip()
            files = [(attachments.clean_name(f["name"]), base64.b64decode(f["data"], validate=True))
                     for f in body.get("files") or ()]
        except (ValueError, AttributeError, KeyError, TypeError):
            return self._json(400, {"error": 'body must be JSON like {"text": "..."}, and files like '
                                             '[{"name": "a.pdf", "data": "<base64>"}]'})
        if not text and not files:
            return self._json(400, {"error": "text is empty"})
        print(f"🌐 You: {text}" + "".join(f" 📎 {name}" for name, _ in files))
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

        try:
            readable, problems = attachments.read_all(files)
            with brain_lock:
                try:
                    problems += brain.attach(readable)
                    if files and not brain.files:  # nothing to look at
                        reply = "\n".join(problems)
                    else:
                        reply = brain.chat(text or "What's in {} Answer briefly.".format(
                            "this file?" if len(brain.files) == 1 else "these files?"), on_tool=on_tool)
                        reply = "\n".join([*problems, reply])
                finally:
                    brain.attach([])  # a turn that failed mustn't leave its files for the next message
        except Exception as e:  # one bad turn shouldn't take the server down
            print(f"(error: {e})")
            reply = "Sorry, something went wrong with that one."
        print(f"🤖 Jarvis: {reply}")
        return self._line({"reply": reply}) if live else self._json(200, {"reply": reply})

    def log_message(self, fmt, *args):
        if os.getenv("JARVIS_WEB_LOG"):
            super().log_message(fmt, *args)


class Server(ThreadingHTTPServer):
    # On Windows this setting lets two servers share a port, and an old one you forgot keeps answering
    allow_reuse_address = os.name != "nt"


def open_browser(address):
    """Show the dashboard, if there's a screen here to show it on."""
    if sys.platform in ("win32", "darwin") or os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"):
        threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()


def main():
    global brain
    parser = argparse.ArgumentParser(description="Serve the Jarvis web dashboard")
    parser.add_argument("--host", default=os.getenv("JARVIS_WEB_HOST", "127.0.0.1"),
                        help="127.0.0.1 = this computer only (default); 0.0.0.0 = your whole network")
    parser.add_argument("--port", type=int, default=int(os.getenv("JARVIS_WEB_PORT", "8000")))
    parser.add_argument("--brain", choices=["auto", "claude", "ollama"],
                        default=os.getenv("JARVIS_BRAIN", "auto"))
    parser.add_argument("--no-browser", action="store_true", help="don't open the dashboard in your browser")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

    tools.keyboard = False  # no one can type "y" in a browser tab, so risky actions are refused

    def notify(message):
        print(f"🔔 {message}")
        notices.add(message)
    tools.notify = notify
    brain = brains.make_brain(args.brain)

    try:
        server = Server((args.host, args.port), partial(Handler, directory=WEB_DIR))
    except OSError as e:
        sys.exit(f"Port {args.port} is already in use, probably by another Jarvis. Stop that one first (Ctrl+C in its "
                 f"window), or use another port: python webserver.py --port {args.port + 1}\n({e})")
    shown = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    address = f"http://{shown}:{server.server_port}"
    print(f"J.A.R.V.I.S. web dashboard - brain: {brain.name} ({brain.model})")
    print(f"Open {address}  (this window has to stay open; Ctrl+C stops Jarvis)")
    print("To give Jarvis his own app window and icon: Control > App > Install Jarvis")
    print(reminders.start_scheduler(ready=notices.listening))
    calls = alerts.start(lambda: brain)
    if calls:
        print(calls)
    if args.host == "0.0.0.0" and not token:
        print("⚠️  Reachable from your network with no token. Set JARVIS_WEB_TOKEN to lock the chat.")
        print("   Until then, Files on the dashboard only works on this computer itself.")
    if args.host in ("127.0.0.1", "localhost") and not args.no_browser:
        open_browser(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGoodbye.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
