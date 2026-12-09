"""Turn uploaded files into plain text with section headings. Uploaded content is UNTRUSTED:
size and page limits apply, nothing is executed, and no external references are fetched."""

import io
import json
import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

MAX_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 200
MAX_UNZIPPED = 20 * 1024 * 1024
TYPES = {"pdf", "docx", "txt", "md", "json"}


class LoaderError(ValueError):
    pass


@dataclass
class Section:
    heading: str
    text: str


def detect_type(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "markdown":
        ext = "md"
    if ext not in TYPES:
        raise LoaderError(f"Unsupported file type .{ext}. Use PDF, DOCX, TXT, MD or JSON.")
    return ext


def load(data: bytes, kind: str) -> list[Section]:
    if len(data) > MAX_BYTES:
        raise LoaderError("File is larger than 5 MB.")
    fn = {"pdf": _pdf, "docx": _docx, "txt": _txt, "md": _md, "json": _json}[kind]
    sections = [s for s in fn(data) if s.text.strip()]
    if not sections:
        raise LoaderError("No readable text found in the file.")
    return sections


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LoaderError("Text files must be UTF-8.") from exc


def _txt(data: bytes) -> list[Section]:
    return [Section("", _decode(data))]


def _md(data: bytes) -> list[Section]:
    sections, heading, buf = [], "", []
    for line in _decode(data).splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            if buf:
                sections.append(Section(heading, "\n".join(buf)))
            heading, buf = m.group(2).strip()[:200], []
        else:
            buf.append(line)
    if buf:
        sections.append(Section(heading, "\n".join(buf)))
    return sections


def _json(data: bytes) -> list[Section]:
    try:
        obj = json.loads(_decode(data))
    except json.JSONDecodeError as exc:
        raise LoaderError("Invalid JSON.") from exc
    items = obj if isinstance(obj, list) else [obj]
    out = []
    for i, it in enumerate(items[:2000]):
        if isinstance(it, dict):
            title = str(it.get("title") or it.get("name") or f"Record {i + 1}")[:200]
            body = "\n".join(f"{k}: {v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False)}"
                             for k, v in it.items() if k not in ("title", "name"))
            out.append(Section(title, body))
        else:
            out.append(Section(f"Record {i + 1}", str(it)))
    return out


def _pdf(data: bytes) -> list[Section]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise LoaderError("Encrypted PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise LoaderError(f"PDF has more than {MAX_PDF_PAGES} pages.")
        return [Section(f"Page {i + 1}", p.extract_text() or "") for i, p in enumerate(reader.pages)]
    except PdfReadError as exc:
        raise LoaderError("Could not read the PDF.") from exc


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx(data: bytes) -> list[Section]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_UNZIPPED:  # zip-bomb guard
                raise LoaderError("Document is too large once unpacked.")
            root = ElementTree.fromstring(z.read(info))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        raise LoaderError("Could not read the DOCX file.") from exc
    sections, heading, buf = [], "", []
    for p in root.iter(f"{_W}p"):
        text = "".join(t.text or "" for t in p.iter(f"{_W}t")).strip()
        style = p.find(f"{_W}pPr/{_W}pStyle")
        is_heading = style is not None and (style.get(f"{_W}val") or "").lower().startswith(("heading", "title"))
        if is_heading and text:
            if buf:
                sections.append(Section(heading, "\n".join(buf)))
            heading, buf = text[:200], []
        elif text:
            buf.append(text)
    if buf:
        sections.append(Section(heading, "\n".join(buf)))
    return sections
