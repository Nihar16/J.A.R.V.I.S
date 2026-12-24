"""The web dashboard's server, and that the page's parts still fit together."""

import http.client
import json
import re
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import brains  # noqa: F401  (registers every tool)
import tools
import webserver

WEB = Path(webserver.WEB_DIR)


class FakeBrain:
    name, model = "fake", "test"

    def __init__(self):
        self.asked = []
        self.carry_on = threading.Event()  # lets a test look at what has arrived before the answer is ready
        self.carry_on.set()

    def chat(self, text, on_text=None, on_tool=None):
        self.asked.append(text)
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
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address
    server.shutdown()
    server.server_close()


def ask(address, text="what's on?", **headers):
    connection = http.client.HTTPConnection(*address, timeout=10)
    connection.request("POST", "/api/chat", json.dumps({"text": text}), {k.replace("_", "-"): v for k, v in headers.items()})
    return connection.getresponse()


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


@pytest.mark.parametrize("path, rule", [("/", "no-cache"), ("/css/style.css?v=2", "no-cache"), ("/js/app.js?v=2", "no-cache"), ("/js/config.js", "no-store")])
def test_an_update_never_mixes_with_files_the_browser_saved(site, path, rule):
    connection = http.client.HTTPConnection(*site, timeout=10)
    connection.request("GET", path)
    response = connection.getresponse()
    assert response.status == 200 and response.getheader("Cache-Control") == rule and len(response.read()) > 200


# ---------------------------------------------------------------- the page

def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def region_tools():
    """REGION_TOOLS in js/app.js: which of Jarvis's tools light up which region."""
    block = re.search(r"var REGION_TOOLS=\{(.*?)\};", read("js/app.js"), re.S).group(1)
    return {region: names.split() for region, names in re.findall(r"(\w+):'([^']*)'", block)}


def test_every_tool_lights_up_a_region():
    listed = [name for names in region_tools().values() for name in names]
    assert sorted(set(tools.TOOLS) - set(listed)) == [], "add these to REGION_TOOLS in web/js/app.js"
    assert sorted(set(listed) - set(tools.TOOLS)) == [], "these tools don't exist any more"
    assert len(listed) == len(set(listed))


def test_every_region_has_a_label_a_place_and_a_panel():
    page = read("index.html")
    labels = re.findall(r'class="node" data-open="(\w+)" style="--c:(#[0-9a-f]{6})"', page)
    regions = [name for name, _ in labels]
    places = re.findall(r"(\w+):\[", re.search(r"var PLACE=\{(.*?)\};", read("js/scene.js")).group(1))
    assert sorted(regions) == sorted(places) and len({colour for _, colour in labels}) == len(labels) == 8
    assert set(region_tools()) <= set(regions)
    panels = re.findall(r'class="mod" data-m="(\w+)"', page)
    assert set(re.findall(r'data-open="(\w+)"', page)) == set(panels) and len(panels) == len(set(panels))


def test_everything_the_page_loads_is_there_and_in_the_docker_image():
    page, css = read("index.html"), read("css/style.css")
    files = {name.split("?")[0] for name in re.findall(r'(?:src|href)="([^"#:]+)"', page)} | {u.replace("../", "") for u in re.findall(r"url\(([^)]+)\)", css)}
    assert {"js/scene.js", "js/app.js", "fonts/lexend.woff2", "fonts/departure-mono.woff2"} <= files
    dockerfile = read("Dockerfile")
    for name in files:
        assert (WEB / name).is_file(), name
        assert re.search(rf"^COPY .*\b{re.escape(name.split('/')[0])}\b", dockerfile, re.M), f"{name} isn't copied into the image"
    assert not re.search(r'(?:src|href)="(?:https?:)?//', page) and "http" not in "".join(re.findall(r"url\(([^)]+)\)", css))  # nothing from the internet
