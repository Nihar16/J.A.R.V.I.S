"""Files and folders: what Jarvis and the dashboard's Files region may look at, and that they only look."""

import json
import os
import re
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from urllib.parse import quote

import pytest

import folders
import tools
import webserver
from test_webserver import FakeBrain, WEB, request


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A small home folder: Documents with a note and a CV, Downloads, a hidden .ssh, and a file outside it."""
    root = tmp_path / "home"
    (root / "Documents" / "Taxes").mkdir(parents=True)
    (root / "Documents" / "notes.txt").write_text("Buy milk. Call Sam.")
    (root / "Documents" / "cv.md").write_text("# My CV")
    (root / "Downloads").mkdir()
    (root / "Downloads" / "page.html").write_text("<script>alert(1)</script>")
    (root / ".ssh").mkdir()
    (root / ".ssh" / "id_rsa").write_text("PRIVATE")
    (tmp_path / "secret.txt").write_text("TOPSECRET")
    monkeypatch.setenv("JARVIS_FILES", str(root))
    return root


def test_a_folder_lists_folders_first_and_leaves_hidden_ones_out(home):
    d = folders.listing("")
    assert [i["name"] for i in d["items"]] == ["Documents", "Downloads"]
    assert d["parent"] is None and d["roots"] == [{"name": "home", "path": str(home.resolve())}]
    docs = folders.listing("Documents")
    assert [(i["name"], i["dir"]) for i in docs["items"]] == [("Taxes", True), ("cv.md", False), ("notes.txt", False)]
    assert docs["parent"] == str(home.resolve())


@pytest.mark.parametrize("path", ["../secret.txt", "{tmp}/secret.txt", ".ssh", ".ssh/id_rsa", "Documents/../../secret.txt", "/etc"])
def test_nothing_outside_or_hidden_can_be_reached(home, path):
    path = path.replace("{tmp}", str(home.parent))
    with pytest.raises(folders.NotAllowed):
        folders.file_for_page(path) if "." in path.split("/")[-1] else folders.listing(path)
    assert "PRIVATE" not in folders.read_file(path) and "TOPSECRET" not in folders.read_file(path)


@pytest.mark.skipif(os.name == "nt", reason="links need admin rights on Windows")
def test_a_link_out_of_the_folders_is_left_out(home):
    (home / "Documents" / "escape").symlink_to(home.parent)
    assert "escape" not in [i["name"] for i in folders.listing("Documents")["items"]]
    with pytest.raises(folders.NotAllowed):
        folders.listing("Documents/escape")


def test_jarvis_can_list_find_and_read(home):
    assert "Documents/" in tools.run_tool("list_folder", {})[0]
    assert "notes.txt" in tools.run_tool("list_folder", {"folder": "Documents"})[0]
    found, error = tools.run_tool("find_files", {"name": "NOTES"})
    assert not error and str(home.resolve() / "Documents" / "notes.txt") in found and "id_rsa" not in tools.run_tool("find_files", {"name": "id"})[0]
    assert "Buy milk" in tools.run_tool("read_file", {"path": "Documents/notes.txt"})[0]
    assert "isn't in the folders" in tools.run_tool("read_file", {"path": str(home.parent / "secret.txt")})[0]


def test_the_folder_tools_never_ask_and_never_change_anything(home):
    before = sorted(p.relative_to(home) for p in home.rglob("*"))
    for name, args in [("list_folder", {"folder": "Downloads"}), ("find_files", {"name": "a"}), ("read_file", {"path": "Downloads/page.html"})]:
        tools.run_tool(name, args)
    assert sorted(p.relative_to(home) for p in home.rglob("*")) == before


# ---------------------------------------------------------------- the dashboard's api/files

@pytest.fixture
def site(home, monkeypatch):
    monkeypatch.setattr(webserver, "brain", FakeBrain())
    monkeypatch.setattr(webserver, "token", "")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(webserver.Handler, directory=str(WEB)))
    threading.Thread(target=server.serve_forever, args=(.01,), daemon=True).start()
    yield server.server_address
    server.shutdown()
    server.server_close()


def test_the_page_gets_a_folder_and_a_file(site, home):
    r = request(site, "GET", "/api/files?path=Documents")
    assert r.status == 200 and r.getheader("Cache-Control") == "no-store"
    assert [i["name"] for i in json.loads(r.read())["items"]] == ["Taxes", "cv.md", "notes.txt"]
    r = request(site, "GET", "/api/files/open?path=" + quote(str(home / "Documents" / "notes.txt")))
    assert r.status == 200 and r.read() == b"Buy milk. Call Sam." and r.getheader("Content-Type").startswith("text/plain")


def test_a_web_page_in_your_folders_never_runs_as_the_dashboard(site):
    r = request(site, "GET", "/api/files/open?path=Downloads/page.html")
    assert r.getheader("Content-Type").startswith("text/plain") and r.getheader("Content-Security-Policy") == "sandbox"
    assert r.getheader("X-Content-Type-Options") == "nosniff"


def test_hidden_and_outside_files_are_refused(site):
    for path in (".ssh/id_rsa", "../secret.txt"):
        r = request(site, "GET", "/api/files/open?path=" + quote(path))
        body = r.read()
        assert r.status == 404 and b"PRIVATE" not in body and b"TOPSECRET" not in body


def test_other_websites_cant_read_your_files(site):
    assert request(site, "GET", "/api/files", Origin="https://evil.example").status == 403
    assert request(site, "GET", "/api/files", Sec_Fetch_Site="cross-site").status == 403
    assert request(site, "GET", "/api/files", Origin="http://localhost:5500").status == 200


def test_the_token_guards_files_too(site, monkeypatch):
    monkeypatch.setattr(webserver, "token", "secret")
    assert request(site, "GET", "/api/files").status == 401
    assert request(site, "GET", "/api/files", Authorization="Bearer secret").status == 200


def test_without_a_token_only_this_computer_sees_files(site, monkeypatch):
    real = webserver.Handler._files

    def from_phone(self, path):
        self.client_address = ("192.168.1.30", 5000)
        return real(self, path)
    monkeypatch.setattr(webserver.Handler, "_files", from_phone)
    r = request(site, "GET", "/api/files")
    assert r.status == 403 and "JARVIS_WEB_TOKEN" in json.loads(r.read())["error"]


@pytest.mark.parametrize("name, value", [("X-Forwarded-For", "192.168.1.30"), ("Forwarded", "for=192.168.1.30"), ("X-Real-IP", "192.168.1.30"),
                                         ("Via", "1.1 caddy"), ("Host", "pc.tail1234.ts.net"), ("Host", "evil.example:8000")])
def test_without_a_token_nobody_gets_files_through_a_program_in_between(site, monkeypatch, name, value):
    """nginx, Caddy or Tailscale on this computer ask from this computer, but for somebody else. And a website
    can point its own name at this computer: the browser then asks from here too, with that name as the Host."""
    for path in ("/api/files", "/api/files/open?path=notes.txt"):
        response = request(site, "GET", path, **{name.replace("-", "_"): value})
        assert response.status == 403 and "JARVIS_WEB_TOKEN" in json.loads(response.read())["error"]
    monkeypatch.setattr(webserver, "token", "secret")
    assert request(site, "GET", "/api/files", Authorization="Bearer secret", **{name.replace("-", "_"): value}).status == 200


@pytest.mark.parametrize("host", ["localhost:8000", "127.0.0.1:8000", "[::1]:8000", "my-pc:8000", "my-pc.local:8000"])
def test_every_way_to_open_the_page_on_this_computer_still_works(site, host):
    assert request(site, "GET", "/api/files", Host=host).status == 200


def test_the_nginx_setup_says_who_asked():
    api = re.search(r"location /api/ \{(.*?)\}", (WEB / "nginx.conf").read_text(encoding="utf-8"), re.S).group(1)
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in api
