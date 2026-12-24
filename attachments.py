"""
Files you give Jarvis in a conversation: photos, PDFs, Word, Excel, PowerPoint and LibreOffice files,
text of any kind (notes, CSV, code...) and recordings.

read(name, data) turns a file into something a brain can take in: a photo or a PDF stays as it is,
anything else becomes text. What a file is gets decided by what's in it, not by its name.
Office files are zip files full of XML, so they need no extra packages. Recordings are written down
with Whisper (needs requirements-voice.txt). Files aren't saved: they live in the conversation and
are gone when it ends.
"""

import datetime
import io
import re
import zipfile
from typing import NamedTuple
from xml.etree import ElementTree

MAX_FILES = 10
MAX_BYTES = 20_000_000       # one message's files together
MAX_IMAGE = 7_000_000        # one photo: Claude takes 10 MB, and the way it's sent adds a third
MAX_TEXT = 400_000           # characters of one file, roughly 100,000 tokens
MAX_UNPACKED = 60_000_000    # a zip can unpack to far more than its size
CAN_READ = "I can read photos, PDFs, Word, Excel, PowerPoint and LibreOffice files, text and recordings."


class Unreadable(ValueError):
    """A file Jarvis can't take in. The message is for the user."""


class Attachment(NamedTuple):
    kind: str       # "image/jpeg" and so on, "application/pdf" or "text/plain"
    data: bytes     # the file itself, or its text in UTF-8
    name: str = ""


def read(name, data):
    """A file's name and bytes -> an Attachment, or Unreadable with the reason."""
    name = clean_name(name)
    if not data:
        raise Unreadable(f"{name} is empty.")
    if len(data) > MAX_BYTES:
        raise Unreadable(f"{name} is too big. Files can be {MAX_BYTES // 1_000_000} MB together.")
    kind = _image_kind(data)
    if kind:
        if len(data) > MAX_IMAGE:
            raise Unreadable(f"{name} is too big for a photo. The limit is {MAX_IMAGE // 1_000_000} MB.")
        return Attachment(kind, data, name)
    if b"%PDF-" in data[:1024]:
        return Attachment("application/pdf", data, name)
    if data[:4] == b"PK\x03\x04":
        text = _office(name, data)
    elif data[:4] == b"\xd0\xcf\x11\xe0" and name.lower().endswith((".docx", ".xlsx", ".pptx")):
        raise Unreadable(f"{name} is locked with a password. Save a copy without one and send me that.")
    elif data[:4] == b"\xd0\xcf\x11\xe0":
        raise Unreadable(f"{name} is in the old Office format. Save it as .docx, .xlsx or .pptx and send that.")
    elif data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"avif"):
        raise Unreadable(f"{name} is a photo format I can't open (HEIC or AVIF). Save it as JPEG and send that.")
    elif _is_recording(data):
        text = _listen(name, data)
    else:
        text = _plain(data)
        if text is None:
            raise Unreadable(f"I can't read {name}. {CAN_READ}")
    text = text.lstrip("\ufeff").strip()
    if not text:
        raise Unreadable(f"I found no text in {name}.")
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "\n[The file goes on, but only this first part fits. Tell the user that.]"
    return Attachment("text/plain", text.encode("utf-8"), name)


def read_all(files):
    """[(name, bytes)] of one message -> (the Attachments, what to tell the user about the ones that can't be read)."""
    if len(files) > MAX_FILES:
        return [], [f"That's {len(files)} files. I can take {MAX_FILES} files at a time."]
    if sum(len(data) for _, data in files) > MAX_BYTES:
        return [], [f"Those files are too big. I can take {MAX_BYTES // 1_000_000} MB at a time."]
    good, problems = [], []
    for name, data in files:
        try:
            good.append(read(name, data))
        except Unreadable as e:
            problems.append(str(e))
    return good, problems


def clean_name(name):
    """A file name that's safe to show and to put in a message: one line, no brackets, not too long."""
    name = re.sub(r"[\x00-\x1f\x7f\[\]<>]+", " ", str(name or "")).replace("\\", "/").split("/")[-1].strip()
    return (name if len(name) <= 80 else name[:60] + "..." + name[-17:]) or "unnamed file"


def as_text(file, limit):
    """The words of a PDF or text attachment, for a brain that only reads text."""
    if file.kind == "application/pdf":
        try:
            import pypdf
        except ImportError:
            raise Unreadable("To read PDFs with Ollama I need one more package: pip install pypdf")
        try:
            text = "\n\n".join(page.extract_text() or "" for page in pypdf.PdfReader(io.BytesIO(file.data)).pages).strip()
        except Exception as e:  # damaged or locked with a password
            raise Unreadable(f"I couldn't open {file.name} ({e.__class__.__name__}).")
        if not text:
            raise Unreadable(f"{file.name} has no text in it, only pictures of pages. Claude can read those; Ollama can't.")
    else:
        text = file.data.decode("utf-8")
    if len(text) > limit:
        text = text[:limit] + "\n[The file goes on, but only this first part fits. Tell the user that.]"
    return text


def _image_kind(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _plain(data):
    """Text in the usual encodings, or None if this isn't text."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    odd = sum(b < 9 or 13 < b < 32 and b != 27 for b in data[:8000])
    if odd > len(data[:8000]) * 0.02:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")  # older Windows files


# ---------------------------------------------------------------- recordings

def _is_recording(data):
    return (data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xf1", b"\xff\xf9")
            or data[:4] in (b"OggS", b"fLaC", b"\x1aE\xdf\xa3") or data[4:8] == b"ftyp"
            or data[:4] == b"RIFF" and data[8:12] == b"WAVE")


def _listen(name, data):
    import voicenotes

    trouble = voicenotes.available()
    if trouble:
        raise Unreadable(f"I can't listen to recordings here yet: {trouble}.")
    try:
        words = voicenotes.transcribe(data)
    except Exception as e:  # a video without sound, a damaged file...
        raise Unreadable(f"I couldn't get any sound out of {name} ({e.__class__.__name__}).")
    if not words:
        raise Unreadable(f"I couldn't make out any words in {name}.")
    return f"What is said in the recording {name}:\n{words}"


# ---------------------------------------------------------------- Office files

def _office(name, data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            inside = set(z.namelist())
            for part, reader in (("word/document.xml", _word), ("xl/workbook.xml", _excel),
                                 ("ppt/presentation.xml", _powerpoint), ("content.xml", _libreoffice)):
                if part in inside:
                    return reader(z)
    except Unreadable:
        raise
    except Exception:  # damaged, locked, or not quite what it claims to be
        raise Unreadable(f"I couldn't open {name}. It may be damaged or locked with a password.")
    raise Unreadable(f"{name} is a zip file. Unzip it and send me the files inside.")


def _xml(z, part):
    with z.open(part) as f:
        data = f.read(MAX_UNPACKED + 1)
    if len(data) > MAX_UNPACKED:
        raise Unreadable("That file is far too big once it's unpacked.")
    return ElementTree.fromstring(data)


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]


def _word(z):
    def words(paragraph):
        return "".join({"t": e.text or "", "tab": "\t", "br": "\n"}.get(_tag(e), "") for e in paragraph.iter())

    def lines(parent):
        for e in parent:
            if _tag(e) == "p":
                yield words(e)
            elif _tag(e) == "tbl":
                for row in (r for r in e.iter() if _tag(r) == "tr"):
                    yield " | ".join(" ".join(filter(None, (words(p) for p in cell.iter() if _tag(p) == "p")))
                                     for cell in row if _tag(cell) == "tc")
            elif _tag(e) in ("body", "sdt", "sdtContent"):
                yield from lines(e)

    return "\n".join(lines(_xml(z, "word/document.xml")))


def _excel(z):
    book = _xml(z, "xl/workbook.xml")
    inside = set(z.namelist())
    strings = []
    if "xl/sharedStrings.xml" in inside:
        strings = ["".join(t.text or "" for t in s.iter() if _tag(t) == "t") for s in _xml(z, "xl/sharedStrings.xml")]
    dates = _date_styles(_xml(z, "xl/styles.xml")) if "xl/styles.xml" in inside else set()
    start = datetime.datetime(1904, 1, 1) if any(e.get("date1904") in ("1", "true") for e in book.iter()) \
        else datetime.datetime(1899, 12, 30)
    where = {r.get("Id"): r.get("Target") for r in _xml(z, "xl/_rels/workbook.xml.rels")}

    def value(cell):
        kind = cell.get("t")
        raw = "".join(e.text or "" for e in cell.iter() if _tag(e) == ("t" if kind == "inlineStr" else "v"))
        if kind == "s" and raw:
            return strings[int(raw)]
        if kind == "b":
            return "TRUE" if raw == "1" else "FALSE"
        if kind in (None, "n") and raw and cell.get("s") in dates:
            when = start + datetime.timedelta(seconds=round(float(raw) * 86400))
            return when.strftime("%Y-%m-%d" if when.time() == datetime.time.min else "%Y-%m-%d %H:%M")
        return raw

    out = []
    for sheet in (e for e in book.iter() if _tag(e) == "sheet"):
        target = where[next(v for k, v in sheet.attrib.items() if k.endswith("}id"))]
        out.append(f"\nSheet: {sheet.get('name')}")
        page = _xml(z, target.lstrip("/") if target.startswith("/") else "xl/" + target)
        for row in (e for e in page.iter() if _tag(e) == "row"):
            cells = {}
            for i, cell in enumerate(c for c in row if _tag(c) == "c"):
                letters = re.match(r"[A-Z]+", cell.get("r") or "")
                column = i
                if letters:  # "C7" -> 2: empty cells are left out of the file, so keep the columns in place
                    column = 0
                    for letter in letters.group():
                        column = column * 26 + ord(letter) - 64
                    column -= 1
                cells[column] = value(cell)
            if any(cells.values()):
                out.append("\t".join(cells.get(i, "") for i in range(min(max(cells) + 1, 500))))
    return "\n".join(out)


def _date_styles(styles):
    """The cell styles that show a number as a date. Excel saves 24 December 2026 as 46380."""
    custom = {f.get("numFmtId"): re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", f.get("formatCode") or "")
              for f in styles.iter() if _tag(f) == "numFmt"}
    built_in = {str(n) for n in (*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59))}
    formats = next((e for e in styles.iter() if _tag(e) == "cellXfs"), [])
    return {str(i) for i, f in enumerate(formats)
            if f.get("numFmtId") in built_in or re.search(r"[dmyh]", custom.get(f.get("numFmtId"), ""), re.I)}


def _powerpoint(z):
    slides = sorted((int(m.group(1)), m.group()) for m in map(re.compile(r"ppt/slides/slide(\d+)\.xml$").match, z.namelist()) if m)
    out = []
    for number, part in slides:
        out.append(f"\nSlide {number}")
        out += ["".join(t.text or "" for t in p.iter() if _tag(t) == "t") for p in _xml(z, part).iter() if _tag(p) == "p"]
    return "\n".join(line for line in out if line.strip())


def _libreoffice(z):
    def lines(parent):
        for e in parent:
            if _tag(e) in ("p", "h"):
                yield "".join(e.itertext())
            elif _tag(e) == "table":
                yield f"\nSheet: {next((v for k, v in e.attrib.items() if k.endswith('}name')), '')}"
                yield from lines(e)
            elif _tag(e) == "table-row":
                cells = [" ".join("".join(p.itertext()) for p in c if _tag(p) == "p") for c in e if _tag(c) == "table-cell"]
                if any(cells):
                    yield "\t".join(cells)
            else:
                yield from lines(e)

    return "\n".join(lines(_xml(z, "content.xml")))
