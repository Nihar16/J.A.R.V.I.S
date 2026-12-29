"""The web dashboard's server, and that the page's parts still fit together."""

import base64
import datetime as dt
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import attachments
import brains  # noqa: F401  (registers every tool)
import tools
import webserver

WEB = Path(webserver.WEB_DIR)


class FakeBrain:
    name, model = "fake", "test"
    files = ()

    def __init__(self):
        self.asked = []
        self.looked_at = []  # the files that came with each question
        self.carry_on = threading.Event()  # lets a test look at what has arrived before the answer is ready
        self.carry_on.set()

    def attach(self, files):
        self.files = list(files)
        return []

    def chat(self, text, on_text=None, on_tool=None):
        self.asked.append(text)
        self.looked_at.append(self.files)
        on_tool("list_events", {"days": 1})
        self.carry_on.wait(5)
        on_tool("check_email", {"query": "from:bank"})
        return "Nothing today, sir."


@pytest.fixture
def site(monkeypatch):
    """The real server on a free port, with a stand-in brain."""
    monkeypatch.setattr(webserver, "brain", FakeBrain())
    monkeypatch.setattr(webserver, "token", "")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(webserver.Handler, directory=str(WEB)))
    threading.Thread(target=server.serve_forever, args=(.01,), daemon=True).start()
    yield server.server_address
    server.shutdown()
    server.server_close()


def request(address, method, path, body=None, **headers):
    connection = http.client.HTTPConnection(*address, timeout=10)
    connection.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
    return connection.getresponse()


def ask(address, text="what's on?", files=None, **headers):
    """files: [(name, bytes)]"""
    body = {"text": text}
    if files is not None:
        body["files"] = [{"name": name, "data": base64.b64encode(data).decode()} for name, data in files]
    return request(address, "POST", "/api/chat", json.dumps(body), **headers)


def reply_to(address, *args, **kwargs):
    response = ask(address, *args, **kwargs)
    assert response.status == 200
    return json.loads(response.read())["reply"]


LINES = {"Accept": "application/x-ndjson, application/json"}


def test_a_plain_request_gets_one_json_reply(site):
    response = ask(site)
    assert response.status == 200 and response.getheader("Content-Type") == "application/json"
    assert json.loads(response.read()) == {"reply": "Nothing today, sir."}


def test_the_dashboard_hears_about_each_tool_as_it_starts(site):
    webserver.brain.carry_on.clear()
    response = ask(site, **LINES)
    assert response.getheader("Content-Type") == "application/x-ndjson"
    assert json.loads(response.readline()) == {"tool": "list_events"}  # here before the answer exists
    webserver.brain.carry_on.set()
    rest = [json.loads(line) for line in response.read().splitlines()]
    assert rest == [{"tool": "check_email"}, {"reply": "Nothing today, sir."}]  # names only, never the arguments


def test_closing_the_tab_doesnt_stop_jarvis_or_the_server(site):
    webserver.brain.carry_on.clear()
    response = ask(site, "first", **LINES)
    response.readline()
    response.close()
    webserver.brain.carry_on.set()
    assert json.loads(ask(site, "second").read())["reply"] == "Nothing today, sir."
    assert webserver.brain.asked == ["first", "second"]


def test_a_failed_turn_still_answers(site, monkeypatch):
    def broken(text, on_text=None, on_tool=None):
        raise RuntimeError("no")
    monkeypatch.setattr(webserver.brain, "chat", broken)
    assert "something went wrong" in json.loads(ask(site, **LINES).read())["reply"]


def test_the_token_is_checked_either_way(site, monkeypatch):
    monkeypatch.setattr(webserver, "token", "secret")
    assert ask(site, **LINES).status == 401 and ask(site).status == 401
    assert webserver.brain.asked == []
    assert ask(site, Authorization="Bearer secret", **LINES).status == 200


@pytest.mark.parametrize("path, rule", [("/", "no-cache"), ("/css/style.css?v=3", "no-cache"), ("/js/app.js?v=3", "no-cache"), ("/js/config.js", "no-store")])
def test_an_update_never_mixes_with_files_the_browser_saved(site, path, rule):
    connection = http.client.HTTPConnection(*site, timeout=10)
    connection.request("GET", path)
    response = connection.getresponse()
    assert response.status == 200 and response.getheader("Cache-Control") == rule and len(response.read()) > 200


# ---------------------------------------------------------------- files

PHOTO = b"\xff\xd8\xff\xe0 not really a jpeg"


def test_files_go_to_the_brain_with_their_message(site):
    assert reply_to(site, "is this my plant?", [("plant.jpg", PHOTO), ("notes.txt", "water it on Mondays".encode())]) == "Nothing today, sir."
    assert webserver.brain.asked == ["is this my plant?"]
    photo, notes = webserver.brain.looked_at[0]
    assert (photo.kind, photo.name, photo.data) == ("image/jpeg", "plant.jpg", PHOTO)
    assert (notes.kind, notes.name, notes.data) == ("text/plain", "notes.txt", b"water it on Mondays")
    reply_to(site, "thanks")
    assert webserver.brain.looked_at[1] == []  # sent once


def test_files_can_come_without_a_question(site):
    reply_to(site, "", [("a.txt", b"one")])
    reply_to(site, "  ", [("a.txt", b"one"), ("b.txt", b"two")])
    assert webserver.brain.asked == ["What's in this file? Answer briefly.", "What's in these files? Answer briefly."]
    assert ask(site, "").status == 400 and ask(site, "", []).status == 400


def test_a_file_jarvis_cant_read_gets_a_reason(site):
    alone = reply_to(site, "what's this?", [("setup.exe", bytes(range(32)) * 40)])
    assert "can't read setup.exe" in alone and webserver.brain.asked == []  # nothing to look at: no need to ask
    both = reply_to(site, "what's this?", [("setup.exe", bytes(range(32)) * 40), ("a.txt", b"one")])
    assert both.startswith("I can't read setup.exe") and both.endswith("Nothing today, sir.")
    assert [f.name for f in webserver.brain.looked_at[0]] == ["a.txt"]


def test_a_brain_can_turn_a_file_down(site, monkeypatch):
    monkeypatch.setattr(webserver.brain, "attach", lambda files: ["Not that one."] if files else [])
    assert reply_to(site, "what's this?", [("scan.pdf", b"%PDF-1.7")]) == "Not that one."
    assert webserver.brain.asked == []


def test_too_much_at_once_is_refused(site, monkeypatch):
    assert "10 files at a time" in reply_to(site, "hi", [(f"{i}.txt", b"one") for i in range(11)])
    monkeypatch.setattr(attachments, "MAX_BYTES", 10)
    assert "too big" in reply_to(site, "hi", [("a.txt", b"123456"), ("b.txt", b"123456")])
    monkeypatch.setattr(webserver, "MAX_BODY", 100)
    assert ask(site, "hi " * 100).status == 413
    assert webserver.brain.asked == []


def test_a_failed_turn_leaves_no_files_behind(site, monkeypatch):
    monkeypatch.setattr(webserver.brain, "chat", lambda *a, **k: 1 / 0)
    assert "something went wrong" in reply_to(site, "hi", [("a.txt", b"one")])
    assert webserver.brain.files == []


@pytest.mark.parametrize("body", ["nonsense", "[]", '{"text": "hi", "files": [{"name": "a.txt", "data": "***"}]}',
                                  '{"text": "hi", "files": [{"name": "a.txt"}]}', '{"text": "hi", "files": ["a.txt"]}',
                                  '{"text": "hi", "files": 3}'])
def test_a_garbled_message_is_refused(site, body):
    assert request(site, "POST", "/api/chat", body).status == 400 and webserver.brain.asked == []


# ---------------------------------------------------------------- where the page may be

HOME = ["http://localhost:5500", "http://127.0.0.1:5500", "http://[::1]:8000", "http://192.168.1.20:8080", "http://10.0.0.4", "http://100.101.102.103:8000",
        "http://homeserver:8080", "http://jarvis.local", "https://jarvis.home.arpa", "http://jarvis.lan:8000"]
AWAY = ["https://example.com", "http://203.0.113.9.nip.io", "http://93.184.216.34", "http://localhost.example.com", "http://[2606:2800:220:1::1]", "http://[::ffff:5db8:d822]",
        "null", "file://", "chrome-extension://abcdefgh", "http://", "nonsense", "http://[broken"]


@pytest.mark.parametrize("origin", HOME)
def test_the_page_can_be_opened_from_anywhere_at_home(site, origin):
    """For example with Live Server, on another port than Jarvis."""
    asked = request(site, "OPTIONS", "/api/chat", Origin=origin, Access_Control_Request_Method="POST", Access_Control_Request_Headers="content-type")
    assert asked.status == 204 and asked.getheader("Access-Control-Allow-Origin") == origin
    allowed = asked.getheader("Access-Control-Allow-Headers").lower()
    assert "content-type" in allowed and "authorization" in allowed and "POST" in asked.getheader("Access-Control-Allow-Methods")
    for response in (ask(site, Origin=origin), request(site, "GET", "/api/health", Origin=origin)):
        assert response.status == 200 and response.getheader("Access-Control-Allow-Origin") == origin and "Origin" in response.getheader("Vary")


@pytest.mark.parametrize("origin", AWAY)
def test_other_websites_cant_talk_to_jarvis(site, origin, monkeypatch):
    """A browser sends any website's request to localhost, so Jarvis has to be the one who says no."""
    assert request(site, "OPTIONS", "/api/chat", Origin=origin).getheader("Access-Control-Allow-Origin") is None
    assert request(site, "GET", "/api/health", Origin=origin).getheader("Access-Control-Allow-Origin") is None
    response = ask(site, Origin=origin, Host="localhost:8000")
    assert response.status == 403 and response.getheader("Access-Control-Allow-Origin") is None
    assert request(site, "POST", "/api/reset", Origin=origin).status == 403
    assert webserver.brain.asked == []
    monkeypatch.setattr(webserver, "token", "secret")  # with a token, the token decides: a proxy with a real domain name works
    assert ask(site, Origin=origin).status == 401 and ask(site, Origin=origin, Authorization="Bearer secret").status == 200


def test_garbage_gets_a_plain_no(site, capsys):
    """For example https:// typed instead of http://."""
    with socket.create_connection(site, timeout=10) as s:
        s.sendall(b"\x16\x03\x01\x02\x00\x01 garbage\r\n\r\n")
        assert b"400" in s.recv(1000)
    assert "Traceback" not in capsys.readouterr().err


def test_health_says_what_jarvis_can_take(site):
    health = json.loads(request(site, "GET", "/api/health").read())
    assert health == {"ok": True, "brain": "fake", "model": "test", "files": attachments.MAX_BYTES, "notices": True}


# ---------------------------------------------------------------- what he says by himself

@pytest.fixture
def notices(monkeypatch):
    """Reminders and timers for the open pages. Nobody waits long here."""
    monkeypatch.setattr(webserver, "notices", webserver.Notices())
    monkeypatch.setattr(webserver.Notices, "WAIT", .05)
    return webserver.notices


def news(address, shown=None, **headers):
    """What an open page is told, when the last thing it showed was `shown`."""
    response = request(address, "GET", "/api/notices" + ("" if shown is None else f"?shown={shown}"), **headers)
    assert response.status == 200 and response.getheader("Cache-Control") == "no-store"
    return json.loads(response.read())["notices"]


def in_the_background(ask, *args):
    """Start asking. Returns what waits for the answer."""
    answers = []
    thread = threading.Thread(target=lambda: answers.append(ask(*args)), daemon=True)
    thread.start()
    return lambda: (thread.join(5), answers[0])[1]


def until(condition):
    end = time.monotonic() + 5
    while not condition() and time.monotonic() < end:
        time.sleep(.005)
    assert condition()


def test_an_open_page_hears_about_a_timer_at_once(site, notices, monkeypatch):
    monkeypatch.setattr(webserver.Notices, "WAIT", 60)
    pages = [in_the_background(news, site) for _ in range(2)]  # your computer and your phone
    until(lambda: notices.waiting == 2)
    notices.add("Reminder: pizza")
    assert [[n["text"] for n in answer()] for answer in pages] == [["Reminder: pizza"]] * 2


def test_what_no_page_has_shown_goes_to_the_next_one(site, notices):
    notices.add("Reminder: pizza")
    [pizza] = news(site)
    assert news(site) == [pizza]  # the first page may have been closed at that very moment
    assert news(site, pizza["id"]) == [] == news(site)  # it has been shown now, and once is enough
    notices.add("Reminder: tea")
    [tea] = news(site, pizza["id"])
    assert tea["text"] == "Reminder: tea" and tea["id"] > pizza["id"]


def test_two_at_the_same_moment_both_arrive(site, notices):
    notices.add("Reminder: pizza")
    notices.add("Reminder: tea")
    assert [n["text"] for n in news(site)] == ["Reminder: pizza", "Reminder: tea"]


def test_a_page_that_stayed_open_hears_from_the_next_jarvis(site, notices, monkeypatch):
    notices.add("Reminder: pizza")
    [pizza] = news(site)
    monkeypatch.setattr(webserver, "notices", webserver.Notices())  # he was started again
    assert news(site, pizza["id"]) == []
    webserver.notices.add("Reminder: tea")
    assert [n["text"] for n in news(site, pizza["id"])] == ["Reminder: tea"]


def test_a_late_one_says_when_it_was(site, notices, monkeypatch):
    monkeypatch.setattr(webserver, "clock", lambda: dt.datetime(2026, 12, 23, 18, 2))
    notices.add("Reminder: pizza")
    monkeypatch.setattr(webserver, "clock", lambda: dt.datetime(2026, 12, 23, 20, 30))
    assert [n["text"] for n in news(site)] == ["You missed this today at 6:02 PM. Reminder: pizza"]
    monkeypatch.setattr(webserver, "clock", lambda: dt.datetime(2026, 12, 24, 6, 3))  # the pizza is long gone
    assert news(site) == []


def test_jarvis_knows_whether_a_page_is_open(site, notices, monkeypatch):
    assert not notices.listening()
    monkeypatch.setattr(webserver.Notices, "WAIT", 60)
    answer = in_the_background(news, site)
    until(notices.listening)
    notices.add("Reminder: pizza")
    answer()
    assert notices.listening()  # it asks again in a moment
    monkeypatch.setattr(webserver.Notices, "BREATH", 0)
    assert not notices.listening()  # it didn't


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Sec_Fetch_Site": "cross-site"}, {"Host": "evil.example:8000"}])
def test_other_websites_cant_listen_in(site, notices, headers, monkeypatch):
    notices.add("Reminder: call the doctor")
    assert request(site, "GET", "/api/notices?shown=99999999999999", **headers).status == 403
    assert not notices.listening() and len(news(site)) == 1  # and they can't make him think you've heard it
    monkeypatch.setattr(webserver, "token", "secret")
    assert request(site, "GET", "/api/notices", **headers).status == 401
    assert news(site, Authorization="Bearer secret", **headers)


@pytest.mark.parametrize("headers", [{"Origin": "http://localhost:5500", "Sec_Fetch_Site": "same-site"}, {"Host": "192.168.1.20:8000"},
                                     {"Host": "host.docker.internal:8000", "X_Forwarded_For": "192.168.1.30"}])
def test_your_own_pages_can_listen(site, notices, headers):
    notices.add("Reminder: pizza")
    response = request(site, "GET", "/api/notices", **headers)
    assert response.status == 200 and response.getheader("Access-Control-Allow-Origin") == headers.get("Origin")


def test_closing_the_page_while_it_waits_is_no_trouble(site, notices, monkeypatch, capsys):
    monkeypatch.setattr(webserver.Notices, "WAIT", 60)
    with socket.create_connection(site, timeout=10) as s:
        s.sendall(b"GET /api/notices HTTP/1.1\r\nHost: localhost\r\n\r\n")
        until(lambda: notices.waiting)
    for text in ("Reminder: pizza", "Reminder: tea"):
        notices.add(text)
    until(lambda: not notices.waiting)
    monkeypatch.setattr(webserver.Notices, "WAIT", .05)
    assert [n["text"] for n in news(site)] == ["Reminder: pizza", "Reminder: tea"]  # the next page has them
    assert "Traceback" not in capsys.readouterr().err


@pytest.mark.parametrize("shown", ["", "nonsense", "-5", "1e9"])
def test_a_garbled_question_still_gets_the_news(site, notices, shown):
    notices.add("Reminder: pizza")
    assert len(news(site, shown)) == 1


# ---------------------------------------------------------------- starting it

def start(monkeypatch, *args, screen=True):
    """Run main() without staying in it. Returns the addresses it opened in the browser."""
    opened, shown = [], threading.Event()
    monkeypatch.setattr(webserver.sys, "argv", ["webserver.py", "--brain", "ollama", *args])
    monkeypatch.setattr(webserver.sys, "platform", "win32" if screen else "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(webserver.webbrowser, "open", lambda address: (opened.append(address), shown.set()))
    monkeypatch.setattr(webserver.Server, "serve_forever", lambda self: shown.wait(.5))
    monkeypatch.setattr(webserver.reminders, "start_scheduler", lambda ready: f"Reminders: on, {ready.__name__}")
    monkeypatch.setattr(webserver.alerts, "start", lambda get_brain: f"Calls: on, with {get_brain().name}")
    monkeypatch.setattr(tools, "notify", None)
    webserver.main()
    return opened


def test_reminders_and_timers_go_to_the_open_page(notices, monkeypatch, capsys):
    start(monkeypatch, "--port", "0")
    assert "Reminders: on, listening" in capsys.readouterr().out  # they wait until a page is open
    tools.notify("Reminder: pizza")
    assert [text for _, text in notices.items] == ["Reminder: pizza"] and "Reminder: pizza" in capsys.readouterr().out


def test_the_website_keeps_watch_for_something_to_call_you_about(monkeypatch, capsys):
    start(monkeypatch, "--port", "0")
    assert "Calls: on, with Ollama" in capsys.readouterr().out


def test_starting_it_opens_the_dashboard(monkeypatch, capsys):
    opened = start(monkeypatch, "--port", "0")
    assert len(opened) == 1 and re.fullmatch(r"http://localhost:\d+", opened[0]) and opened[0] in capsys.readouterr().out
    assert start(monkeypatch, "--port", "0", "--no-browser") == []
    assert start(monkeypatch, "--port", "0", "--host", "0.0.0.0") == []  # a home server: nobody is looking at its screen
    assert start(monkeypatch, "--port", "0", screen=False) == []


def test_a_second_jarvis_on_the_same_port_says_so(site, monkeypatch):
    """After an update it's easy to start a new one while the old one still runs."""
    with pytest.raises(SystemExit) as stopped:
        start(monkeypatch, "--port", str(site[1]))
    assert f"Port {site[1]} is already in use" in str(stopped.value) and "Ctrl+C" in str(stopped.value)


# ---------------------------------------------------------------- the page

def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def table(path, name):
    """What's inside `var NAME = {...}` in one of the scripts, however an editor has laid the file out."""
    return re.search(rf"\bvar\s+{name}\s*=\s*\{{(.*?)\}}", read(path), re.S).group(1)


def region_tools():
    """REGION_TOOLS in js/app.js: which of Jarvis's tools light up which region."""
    return {region: names.split() for region, _, names in re.findall(r"""(\w+)\s*:\s*(['"])(.*?)\2""", table("js/app.js", "REGION_TOOLS"), re.S)}


def test_every_tool_lights_up_a_region():
    listed = [name for names in region_tools().values() for name in names]
    assert sorted(set(tools.TOOLS) - set(listed)) == [], "add these to REGION_TOOLS in web/js/app.js"
    assert sorted(set(listed) - set(tools.TOOLS)) == [], "these tools don't exist any more"
    assert len(listed) == len(set(listed))


def test_every_region_has_a_label_a_place_and_a_panel():
    page = read("index.html")
    labels = re.findall(r'class="node"\s+data-open="(\w+)"\s+style="--c:\s*(#[0-9a-fA-F]{6});?"', page)
    regions = [name for name, _ in labels]
    places = re.findall(r"(\w+)\s*:\s*\[", table("js/scene.js", "PLACE"))
    assert sorted(regions) == sorted(places) and len({colour for _, colour in labels}) == len(labels) == 11
    assert set(region_tools()) <= set(regions)
    panels = re.findall(r'class="mod"\s+data-m="(\w+)"', page)
    assert set(re.findall(r'data-open="(\w+)"', page)) == set(panels) and len(panels) == len(set(panels))


def test_the_page_is_there_only_once():
    """A Git conflict settled by keeping both sides leaves two pages in one file: half of it stops working."""
    page = read("index.html")
    ids = re.findall(r'\sid="([^"]+)"', re.sub(r"<!--.*?-->", "", page, flags=re.S))
    assert len(ids) == len(set(ids)) and len(ids) > 60
    assert page.count("<body") == page.count("</html>") == 1 and "<<<<<<<" not in page and ">>>>>>>" not in page


def test_the_conversation_stays_in_reach_when_the_card_fades():
    """The card with Jarvis's latest line fades out by itself. The button for the conversation would go with it if it were on there."""
    page = read("index.html")
    start, end = page.index('id="caption"'), page.index('id="cform"')
    assert 'data-open="talk"' not in page[start:end] and 'data-open="talk"' in page[end:]
    assert 'id="capclose"' in page[start:end]


def test_the_page_and_nginx_take_files_as_big_as_jarvis_does():
    script = read("js/app.js")
    assert re.search(rf"\bMAX_BYTES\s*=\s*{attachments.MAX_BYTES // 1_000_000}e6\b", script) and re.search(rf"\bMAX_FILES\s*=\s*{attachments.MAX_FILES}\b", script)
    api = re.search(r"location /api/ \{(.*?)\}", read("nginx.conf"), re.S).group(1)
    assert int(re.search(r"client_max_body_size (\d+)m;", api).group(1)) * 1024 * 1024 >= webserver.MAX_BODY >= attachments.MAX_BYTES * 4 / 3


def test_everything_the_page_loads_is_there_and_in_the_docker_image():
    page, css = read("index.html"), read("css/style.css")
    files = {name.split("?")[0] for name in re.findall(r'(?:src|href)="([^"#:]+)"', page)} | {u.replace("../", "") for u in re.findall(r"url\(([^)]+)\)", css)}
    assert {"js/scene.js", "js/app.js", "fonts/lexend.woff2", "fonts/departure-mono.woff2"} <= files
    dockerfile = read("Dockerfile")
    for name in files:
        assert (WEB / name).is_file(), name
        assert re.search(rf"^COPY .*\b{re.escape(name.split('/')[0])}\b", dockerfile, re.M), f"{name} isn't copied into the image"
    assert not re.search(r'(?:src|href)="(?:https?:)?//', page) and "http" not in "".join(re.findall(r"url\(([^)]+)\)", css))  # nothing from the internet


@pytest.mark.parametrize("script", sorted(p.relative_to(WEB).as_posix() for p in [*WEB.glob("*.js"), *WEB.glob("js/*.js")]))
def test_the_browser_can_read_every_script(script):
    """One bracket too few, and the browser skips the whole file without a word on the page."""
    node = shutil.which("node")
    if not node and not os.getenv("CI"):
        pytest.skip("needs Node.js")
    checked = subprocess.run([node, "--check", str(WEB / script)], capture_output=True, text=True)
    assert checked.returncode == 0, checked.stderr


# ---------------------------------------------------------------- install as an app

def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} isn't a PNG"
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def test_the_app_manifest_has_what_browsers_need_to_install_it():
    """Chrome and Edge install a page with a name, a start address, a window of its own and 192 and 512 pixel icons."""
    manifest = json.loads(read("manifest.json"))
    assert manifest["name"] and manifest["short_name"] and manifest["start_url"] and manifest["display"] == "standalone"
    sizes = {}
    for icon in manifest["icons"]:
        assert (WEB / icon["src"]).is_file(), icon["src"]
        if icon["type"] == "image/png":
            w, h = png_size(WEB / icon["src"])
            assert icon["sizes"] == f"{w}x{h}", icon["src"]
            sizes.setdefault(icon.get("purpose", "any"), set()).add(w)
    assert {192, 512} <= sizes["any"] and 512 in sizes["maskable"]
    page = read("index.html")
    assert 'rel="manifest" href="manifest.json"' in page
    touch = re.search(r'rel="apple-touch-icon" href="([^"]+)"', page).group(1)  # Safari's Add to Dock uses this, not the manifest
    assert png_size(WEB / touch) == (180, 180)


def test_the_app_shows_how_to_start_jarvis_when_he_is_not_running(site):
    worker = read("sw.js")
    kept = re.findall(r"'([\w.-]+\.html)'", re.search(r"KEEP = \[(.*?)\]", worker).group(1))
    assert kept == ["offline.html"] and "mode !== 'navigate'" in worker  # it only stands in for the page itself, never data or chat
    offline = read("offline.html")
    assert "webserver.py" in offline and not re.search(r'(?:src|href)="(?!data:)[^"#]+"', offline)  # nothing it would have to fetch
    response = request(site, "GET", "/sw.js")
    assert response.status == 200 and response.getheader("Content-Type").startswith("text/javascript")
    assert response.getheader("Cache-Control") == "no-cache"  # a new worker is picked up straight away
    dockerfile = read("Dockerfile")
    assert re.search(r"^COPY .*\bsw\.js\b.*\boffline\.html\b|^COPY .*\boffline\.html\b.*\bsw\.js\b", dockerfile, re.M)
    assert re.search(r"^COPY icons\b", dockerfile, re.M)


def test_the_install_button_is_on_the_control_panel():
    page, script = read("index.html"), read("js/install.js")
    assert 'id="inst"' in page and 'id="instnote"' in page and "js/install.js" in page
    assert "beforeinstallprompt" in script and "serviceWorker.register('sw.js')" in script
    assert "Add to Dock" in script  # Safari on a Mac has no install prompt: the button shows its menu steps instead


# ---------------------------------------------------------------- hand control

def test_scripts_and_the_hand_tracker_go_out_with_the_right_type(site):
    """With nosniff, a script sent as text/plain doesn't run (Windows can say that for .js), and the tracker's .wasm loads slowly or not at all."""
    connection = http.client.HTTPConnection(*site, timeout=10)
    connection.request("GET", "/js/hands.js")
    response = connection.getresponse()
    assert response.status == 200 and response.getheader("Content-Type").startswith("text/javascript")
    response.read()
    assert webserver.Handler.extensions_map[".wasm"] == "application/wasm"


def test_the_downloaded_hand_tracker_is_the_one_the_page_asks_for():
    page = read("js/hands.js")
    downloader = read("get_hands.py")
    version = re.search(r'VERSION = "([\d.]+)"', downloader).group(1)
    assert f"VER = '{version}'" in page
    for name in ("vision_bundle.js", "vision_wasm_internal", "hand_landmarker.task"):
        assert name in page and name in downloader
    assert "web/js/hands/" in (WEB.parent / ".gitignore").read_text().splitlines()  # 22 MB that anyone can download again


# ---------------------------------------------------------------- 3D Earth and live cameras

def cameras():
    """window.CAMS in js/cams.js, one dict per camera."""
    body = re.search(r"window\.CAMS\s*=\s*\[(.*)\];", read("js/cams.js"), re.S).group(1)
    field = r"(\w+):\s*(?:'((?:[^'\\]|\\.)*)'|(-?[\d.]+))"
    return [{key: text or number for key, text, number in re.findall(field, row)} for row in re.findall(r"\{(.*?)\}", body)]


def test_every_camera_has_a_place_on_earth_and_a_youtube_stream():
    cams = cameras()
    assert len(cams) >= 6
    for cam in cams:
        assert {"name", "where", "lat", "lon", "yt", "from"} <= set(cam), cam
        assert -90 <= float(cam["lat"]) <= 90 and -180 <= float(cam["lon"]) <= 180, cam["name"]
        assert re.fullmatch(r"[\w-]{11}", cam["yt"]), cam["name"]  # a YouTube video id
        assert cam["from"].startswith("https://"), cam["name"]
    assert len({c["yt"] for c in cams}) == len(cams)


def test_the_earth_opens_from_the_talk_bar_and_its_picture_ships_with_the_page():
    page, script, dockerfile = read("index.html"), read("js/earth.js"), read("Dockerfile")
    start, end = page.index('id="cform"'), page.index("</form>")
    assert 'id="earthbtn"' in page[start:end] and "data-earth" in page  # the talk bar, and the World panel
    assert page.index('src="js/cams.js') < page.index('src="js/earth.js')
    assert "img/earth-night.jpg" in script and (WEB / "img/earth-night.jpg").stat().st_size > 100_000
    assert re.search(r"^COPY img\b", dockerfile, re.M)
    assert "youtube-nocookie.com/embed/" in script  # the owners' own player, privacy-enhanced


def test_camera_windows_have_fixed_spots_and_cannot_be_dragged():
    """Nihar's rule for the panels holds for the camera windows too: they never move."""
    css, script = read("css/style.css"), read("js/earth.js")
    for slot in range(4):
        assert f'.cwin[data-slot="{slot}"]' in css
    assert "draggable" not in script and not re.search(r"\.cwin[^{]*\{[^}]*cursor:\s*(grab|move)", css)


def test_the_earth_follows_the_news():
    """The news panel tells the Earth which country each story is from; the Earth listens for it."""
    app, earth = read("js/app.js"), read("js/earth.js")
    assert "'jarvis:news'" in app and "'jarvis:news'" in earth
    assert re.search(r"lat: 80 - w\.y \* 2\.5, lon: w\.x \* 2\.5 - 180", app)  # the inverse of WORLD's x=(lon+180)/2.5, y=(80-lat)/2.5
    assert "(lon+180)/2.5" in read("js/data.js") and "(80-lat)/2.5" in read("js/data.js")
