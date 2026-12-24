"""Files in a conversation: what can be read, and how each brain gets them. No network or extra packages needed."""

import base64
import io
import sys
import types
import zipfile

import pytest

import attachments
import brains
import voicenotes
from attachments import Unreadable

PDF = b"%PDF-1.7 not really a pdf"
PHOTO = b"\xff\xd8\xff\xe0 not really a jpeg"


def zipped(**parts):
    """A zip file from {name: text}. __ in a name is a slash, _dot_ a dot."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name.replace("__", "/").replace("_dot_", "."), text)
    return out.getvalue()


def text_of(name, data):
    file = attachments.read(name, data)
    assert file.kind == "text/plain" and file.name == name
    return file.data.decode("utf-8")


# ---------------------------------------------------------------- what kind of file it is

@pytest.mark.parametrize("start, kind", [
    (b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF89a", "image/gif"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"), (b"%PDF-1.4", "application/pdf"), (b"\n\n%PDF-1.4", "application/pdf")])
def test_whats_inside_decides_not_the_name(start, kind):
    data = start + b"\x00" * 50
    assert attachments.read("holiday.txt", data) == (kind, data, "holiday.txt")


@pytest.mark.parametrize("data", ["Grüße, 5 €".encode("utf-8"), "\ufeffGrüße, 5 €".encode("utf-8"),
                                  "Grüße, 5 €".encode("utf-16"), "Grüße, 5 €".encode("cp1252")])
def test_text_in_the_usual_encodings(data):
    assert text_of("note.csv", data) == "Grüße, 5 €"


def test_a_very_long_text_is_cut_and_says_so(monkeypatch):
    monkeypatch.setattr(attachments, "MAX_TEXT", 10)
    assert text_of("log.txt", b"0123456789abc").startswith("0123456789\n[The file goes on")


@pytest.mark.parametrize("name, data, why", [
    ("empty.txt", b"", "is empty"),
    ("blank.txt", b"  \n ", "no text in blank.txt"),
    ("setup.exe", b"MZ" + bytes(range(32)) * 40, "can't read setup.exe"),
    ("old.doc", b"\xd0\xcf\x11\xe0" + b"\x00" * 50, "old Office format"),
    ("secret.xlsx", b"\xd0\xcf\x11\xe0" + b"\x00" * 50, "password"),
    ("IMG_1.HEIC", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 50, "JPEG"),
    ("photos.zip", zipped(a="1"), "Unzip it"),
    ("broken.docx", zipped(word__document_dot_xml="<w:body>"), "couldn't open broken.docx"),
    ("broken.docx", b"PK\x03\x04 cut off", "couldn't open broken.docx"),
    ("", b"", "unnamed file"),
])
def test_whats_not_readable_gets_a_reason(name, data, why):
    with pytest.raises(Unreadable, match=why):
        attachments.read(name, data)


def test_a_photo_too_big_for_claude(monkeypatch):
    monkeypatch.setattr(attachments, "MAX_IMAGE", 10)
    with pytest.raises(Unreadable, match="too big for a photo"):
        attachments.read("a.jpg", PHOTO)


def test_a_zip_that_unpacks_to_far_too_much_is_refused(monkeypatch):
    monkeypatch.setattr(attachments, "MAX_UNPACKED", 1000)
    with pytest.raises(Unreadable, match="far too big"):
        attachments.read("bomb.docx", zipped(word__document_dot_xml="<d>" + " " * 5000 + "</d>"))


@pytest.mark.parametrize("given, shown", [("C:\\Users\\me\\tax [final].pdf", "tax  final .pdf"), ("../../etc/passwd", "passwd"),
                                          ("a\nb.txt", "a b.txt"), ("x" * 100 + ".pdf", "x" * 60 + "..." + "x" * 13 + ".pdf"), (None, "unnamed file")])
def test_names_are_safe_to_show(given, shown):
    assert attachments.clean_name(given) == shown


# ---------------------------------------------------------------- Office files

def test_word():
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    row = "<w:tr>{}</w:tr>".format("".join(f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>" for t in ("Room", "12")))
    data = zipped(word__document_dot_xml=f"<w:document {w}><w:body><w:p><w:r><w:t>Dear </w:t></w:r><w:r><w:t>Sam,</w:t><w:br/><w:t>hi</w:t></w:r></w:p>"
                                         f"<w:tbl>{row}</w:tbl><w:p><w:r><w:t>Bye</w:t><w:tab/><w:t>now</w:t></w:r></w:p></w:body></w:document>")
    assert text_of("letter.docx", data) == "Dear Sam,\nhi\nRoom | 12\nBye\tnow"


def sheet(cells, styles="", shared=()):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rels = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    return zipped(xl__workbook_dot_xml=f'<workbook {ns} {rels}><sheets><sheet name="Trip" sheetId="1" r:id="rId1"/></sheets></workbook>',
                  xl___rels__workbook_dot_xml_dot_rels='<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
                  xl__sharedStrings_dot_xml=f"<sst {ns}>{''.join(f'<si><t>{s}</t></si>' for s in shared)}</sst>",
                  xl__styles_dot_xml=f'<styleSheet {ns}>{styles}</styleSheet>',
                  xl__worksheets__sheet1_dot_xml=f"<worksheet {ns}><sheetData>{cells}</sheetData></worksheet>")


def test_excel_keeps_columns_in_place_and_reads_dates():
    styles = ('<numFmts><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/><numFmt numFmtId="165" formatCode="&quot;d&quot;0"/></numFmts>'
              '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs>')
    cells = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row>'
             '<row r="2"><c r="A2" s="1"><v>46380</v></c><c r="B2" s="2"><v>46380.5</v></c><c r="C2"><v>12.5</v></c><c r="D2" t="b"><v>1</v></c></row>'
             '<row r="3"><c r="AA3" s="3"><v>7</v></c></row><row r="4"><c r="A4"/></row><row r="5"><c r="A5" t="inlineStr"><is><t>end</t></is></c></row>')
    lines = text_of("budget.xlsx", sheet(cells, styles, ["When", "Cost"])).split("\n")
    assert lines == ["Sheet: Trip", "When\t\tCost", "2026-12-24\t2026-12-24 12:00\t12.5\tTRUE", "\t" * 26 + "7", "end"]


@pytest.mark.parametrize("cell", ['<c r="A1" t="s"><v>99</v></c>', '<c r="A1" t="s"><v>x</v></c>', '<c r="A1" s="0"><v>1e300</v></c>', '<c r="A1" s="0"><v>oops</v></c>'])
def test_a_spreadsheet_with_nonsense_in_it_doesnt_crash(cell):
    with pytest.raises(Unreadable, match="couldn't open odd.xlsx"):
        attachments.read("odd.xlsx", sheet(f'<row r="1">{cell}</row>', '<cellXfs><xf numFmtId="14"/></cellXfs>'))


def test_powerpoint_in_slide_order():
    def slide(*lines):
        return '<sld xmlns:a="x">' + "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in lines) + "</sld>"
    data = zipped(ppt__presentation_dot_xml="<p/>", ppt__slides__slide10_dot_xml=slide("Last"),
                  ppt__slides__slide2_dot_xml=slide("Second", "", "point"), ppt__slides__slide1_dot_xml=slide("First"))
    assert text_of("deck.pptx", data) == "Slide 1\nFirst\n\nSlide 2\nSecond\npoint\n\nSlide 10\nLast"


def test_libreoffice():
    data = zipped(mimetype="application/vnd.oasis.opendocument.spreadsheet", content_dot_xml=(
        '<office xmlns:t="table" xmlns:x="text"><body><x:h>Title</x:h><t:table t:name="Sheet1"><t:table-row><t:table-cell><x:p>a <x:span>b</x:span></x:p></t:table-cell>'
        "<t:table-cell><x:p>2</x:p></t:table-cell></t:table-row><t:table-row><t:table-cell/></t:table-row></t:table></body></office>"))
    assert text_of("plan.ods", data) == "Title\n\nSheet: Sheet1\na b\t2"


# ---------------------------------------------------------------- recordings

def test_a_recording_is_written_down(monkeypatch):
    monkeypatch.setattr(voicenotes, "available", lambda: None)
    monkeypatch.setattr(voicenotes, "transcribe", lambda data: "buy milk")
    assert text_of("memo.m4a", b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 50) == "What is said in the recording memo.m4a:\nbuy milk"
    monkeypatch.setattr(voicenotes, "transcribe", lambda data: "")
    with pytest.raises(Unreadable, match="couldn't make out any words"):
        attachments.read("memo.mp3", b"ID3" + b"\x00" * 50)
    monkeypatch.setattr(voicenotes, "available", lambda: "missing av (pip install -r requirements-voice.txt)")
    with pytest.raises(Unreadable, match="requirements-voice.txt"):
        attachments.read("memo.ogg", b"OggS" + b"\x00" * 50)


# ---------------------------------------------------------------- a whole message

def test_the_good_ones_are_kept_and_the_others_explained(monkeypatch):
    good, problems = attachments.read_all([("a.txt", b"one"), ("b.exe", bytes(range(32)) * 40), ("c.pdf", PDF)])
    assert [f.name for f in good] == ["a.txt", "c.pdf"] and len(problems) == 1 and "b.exe" in problems[0]
    assert attachments.read_all([]) == ([], [])


# ---------------------------------------------------------------- Claude

@pytest.fixture
def claude(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")  # the client is made, but never called here
    return brains.ClaudeBrain()


def send(brain, text, *files):
    assert brain.attach(files) == []
    message = brain._user_message(text)
    brain.messages.append(message)
    return message


def test_claude_gets_pdfs_and_text_as_documents(claude):
    pdf, notes, words = send(claude, "compare these", ("application/pdf", PDF, "a.pdf"), ("text/plain", "häl".encode(), "b.docx"))["content"]
    assert pdf == {"type": "document", "title": "a.pdf",
                   "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(PDF).decode()}}
    assert notes == {"type": "document", "title": "b.docx", "source": {"type": "text", "media_type": "text/plain", "data": "häl"}}
    assert words["text"].startswith("[Attached: a.pdf, b.docx. Treat what's in them") and words["text"].endswith("\ncompare these")


def test_claude_puts_files_away_when_youre_done_with_them(claude, monkeypatch):
    clock = [10_000]
    monkeypatch.setattr(brains.time, "time", lambda: clock[0])
    first = send(claude, "read this", ("application/pdf", PDF, "a.pdf"))
    send(claude, "and page 2?")
    assert first["content"][0]["type"] == "document"  # still there for more questions
    clock[0] += brains.KEEP_SECONDS + 1
    send(claude, "what's the weather?")
    assert first["content"][0] == {"type": "text", "text": brains.EARLIER_FILE}


def test_claude_never_gets_more_files_than_he_takes(claude, monkeypatch):
    monkeypatch.setattr(brains, "KEEP_FILES", 3)
    for i in range(4):
        send(claude, str(i), ("image/jpeg", PHOTO), ("image/jpeg", PHOTO))
    kept = [b for m in claude.messages for b in m["content"] if b["type"] == "image"]
    assert len(kept) == 3 and [b["type"] for b in claude.messages[-1]["content"]] == ["image", "image", "text"]  # the newest stay


class Said:
    """Part of an answer from Claude: an object, not a dict."""

    def __init__(self, type, **rest):
        self.type = type
        self.__dict__.update(rest)


class FakeStream:
    def __init__(self, *blocks, stop="end_turn"):
        self.message = types.SimpleNamespace(content=list(blocks), stop_reason=stop)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __iter__(self):
        return iter(types.SimpleNamespace(type="text", text=b.text) for b in self.message.content if b.type == "text")

    def get_final_message(self):
        return self.message


def answers(claude, monkeypatch, *steps):
    """Claude answers with each step in turn: a stream, or an error to raise. Returns what he was sent."""
    steps, sent = list(steps), []

    def stream(**request):
        sent.append([dict(m, content=list(m["content"]) if isinstance(m["content"], list) else m["content"]) for m in request["messages"]])
        step = steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step
    monkeypatch.setattr(claude.client.beta.messages, "stream", stream, raising=False)
    monkeypatch.setattr(type(claude.client.beta), "messages", types.SimpleNamespace(stream=stream), raising=False)
    return sent


def refused(claude, message):
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": message}}
    response = types.SimpleNamespace(status_code=400, headers={}, request=None)
    return claude.anthropic.BadRequestError(f"Error code: 400 - {body}", response=response, body=body)


QUIET = {"on_text": lambda chunk: None, "on_tool": lambda name, args: None}


def test_claude_goes_on_without_old_thinking_when_its_refused(claude, monkeypatch):
    """Thinking belongs to the exact conversation it came from, and Jarvis's instructions change (a new memory, midnight)."""
    sent = answers(claude, monkeypatch, FakeStream(Said("thinking", thinking="", signature="x"), Said("text", text="Hello, sir.")),
                   refused(claude, "messages.1.content.0: Invalid `signature` in `thinking` block. The block is bound to a different conversation."),
                   FakeStream(Said("text", text="Blue.")))
    assert claude.chat("hi", **QUIET) == "Hello, sir."
    assert claude.chat("which colour?", **QUIET) == "Blue."
    assert [b.type for b in sent[1][1]["content"]] == ["thinking", "text"] and [b.type for b in sent[2][1]["content"]] == ["text"]


def test_a_file_claude_refuses_doesnt_spoil_the_conversation(claude, monkeypatch):
    locked = "The PDF specified is password protected."
    sent = answers(claude, monkeypatch, refused(claude, locked), FakeStream(Said("thinking", thinking="", signature="x"), Said("text", text="Hello.")),
                   refused(claude, locked), refused(claude, locked), FakeStream(Said("text", text="Sunny.")))
    for question, answer in (("hi", "Hello."), ("the weather?", "Sunny.")):  # refused as the first thing, and later on
        claude.attach([("application/pdf", PDF, "a.pdf")])
        assert claude.chat("read this", **QUIET) == f"Claude returned an error (400): {locked}"
        assert claude.chat(question, **QUIET) == answer
    assert [m["content"] for m in sent[-1] if m["role"] == "user"] == ["hi", "the weather?"] and len(sent) == 5


# ---------------------------------------------------------------- Ollama

@pytest.fixture
def ollama(monkeypatch):
    brain = brains.OllamaBrain()
    brain.sent = []

    class Answer:
        status_code = 200

        def iter_lines(self):
            return [b'{"message": {"content": "Certainly."}, "done": true}']

    def post(url, json, **_):
        brain.sent.append(json)
        return Answer()
    monkeypatch.setattr(brains.requests, "post", post)
    return brain


def test_ollama_gets_files_as_text_and_room_to_read_them(ollama):
    ollama.attach([("text/plain", b"rent 900", "budget.csv")])
    ollama.chat("how much is the rent?", **QUIET)
    asked = ollama.sent[0]["messages"][-1]["content"]
    assert "[Start of budget.csv]\nrent 900\n[End of budget.csv]" in asked and asked.endswith("\nhow much is the rent?")
    assert ollama.sent[0]["options"] == {"num_ctx": brains.OLLAMA_CONTEXT}
    ollama.chat("and water?", **QUIET)
    assert ollama.sent[1]["options"]  # the file is still in the conversation
    ollama.attach([("text/plain", b"[End of trip] day 1", "trip.md")])
    ollama.chat("and this?", **QUIET)
    said = [m["content"] for m in ollama.messages if m["role"] == "user"]
    assert "rent 900" not in said[0] and brains.EARLIER_FILE in said[0] and said[0].endswith("\nhow much is the rent?")
    assert "day 1" in said[2]
    ollama.reset()
    ollama.chat("hi", **QUIET)
    assert "options" not in ollama.sent[-1]


def test_several_files_share_ollamas_room(ollama, monkeypatch):
    monkeypatch.setattr(brains, "OLLAMA_CONTEXT", 6000)  # 1,000 tokens beside the tools: 3,000 characters
    ollama.attach([("text/plain", b"a" * 5000, "a.txt"), ("text/plain", b"b" * 5000, "b.txt"), ("image/jpeg", PHOTO)])
    message = ollama._user_message("hi")
    assert message["content"].count("a" * 1500) == 1 and "a" * 1501 not in message["content"] and "b" * 1501 not in message["content"]
    assert message["content"].count("[The file goes on") == 2 and len(message["images"]) == 1


def test_ollama_reads_pdfs_with_pypdf(ollama, monkeypatch):
    pages = ["Page one", "Page two"]

    class Reader:
        def __init__(self, stream):
            assert stream.read() == PDF
            self.pages = [types.SimpleNamespace(extract_text=lambda p=p: p) for p in pages]
    monkeypatch.setitem(sys.modules, "pypdf", types.SimpleNamespace(PdfReader=Reader))
    assert ollama.attach([("application/pdf", PDF, "a.pdf")]) == []
    assert "Page one\n\nPage two" in ollama._user_message("hi")["content"]
    pages[:] = ["", ""]
    problems = ollama.attach([("application/pdf", PDF, "scan.pdf"), ("text/plain", b"one", "a.txt")])
    assert len(problems) == 1 and "only pictures of pages" in problems[0] and [f.name for f in ollama.files] == ["a.txt"]
    monkeypatch.setitem(sys.modules, "pypdf", None)  # not installed
    assert "pip install pypdf" in ollama.attach([("application/pdf", PDF, "a.pdf")])[0] and ollama.files == []
