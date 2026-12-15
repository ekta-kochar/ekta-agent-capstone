"""Local upload parsing. Never extract archive members to disk or follow links."""
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024
MAX_CHARS = 60000
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class DocumentError(ValueError):
    pass


def validate_text(text, label="CV"):
    if not text.strip() or not any(c.isalnum() for c in text):
        raise DocumentError(f"{label} needs readable text.")
    if len(text) > MAX_CHARS:
        raise DocumentError(f"{label} exceeds {MAX_CHARS:,} characters. Shorten it and try again.")
    if any(ord(c) < 32 and c not in "\r\n\t\f" for c in text) or "\ufffd" in text:
        raise DocumentError(f"{label} contains unreadable characters. Paste clean text instead.")
    return text.strip()


def _pdf(raw):
    if not raw.startswith(b"%PDF-"):
        raise DocumentError("Invalid PDF file.")
    reader = PdfReader(BytesIO(raw))
    if reader.is_encrypted:
        raise DocumentError("Upload an unlocked PDF or paste its text.")
    if len(reader.pages) > 30:
        raise DocumentError("PDF exceeds 30 pages. Paste the relevant text instead.")
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if not text.strip():
            raise DocumentError(f"No readable text on page {i}. Use OCR or paste the full CV.")
        pages.append(text)
    return "\n\n".join(pages)


def _docx(raw):
    with ZipFile(BytesIO(raw)) as archive:
        files = archive.infolist()
        if len(files) > 1500 or sum(f.file_size for f in files) > 25 * 1024 * 1024:
            raise DocumentError("DOCX exceeds the safe unpacked size limit.")
        names = archive.namelist()
        if ("[Content_Types].xml" not in names or names.count("word/document.xml") != 1
                or any(n.endswith("vbaProject.bin") for n in names)):
            raise DocumentError("Upload a standard DOCX without macros.")
        lines = []
        for name in names:
            if not re.fullmatch(r"word/(document|header\d+|footer\d+|footnotes|endnotes)\.xml", name):
                continue
            root = fromstring(archive.read(name), forbid_dtd=True)
            if name == "word/document.xml" and root.tag != WORD + "document":
                raise DocumentError("Invalid DOCX structure.")
            for para in root.iter(WORD + "p"):
                line = "".join(n.text or "" if n.tag == WORD + "t" else " "
                               for n in para.iter() if n.tag in
                               (WORD+"t", WORD+"tab", WORD+"br", WORD+"cr"))
                if line.strip():
                    lines.append(line)
        return "\n".join(lines)


def parse_cv(name: str, raw: bytes) -> str:
    if not raw or len(raw) > MAX_BYTES:
        raise DocumentError("Upload a nonempty CV of at most 5 MB.")
    suffix = Path(name).suffix.lower()
    try:
        if suffix == ".pdf":
            text = _pdf(raw)
        elif suffix == ".docx":
            text = _docx(raw)
        elif suffix == ".txt" and not raw.startswith((b"%PDF-", b"PK\x03\x04")):
            text = raw.decode("utf-8-sig")
        else:
            raise DocumentError("Choose a PDF, DOCX or UTF-8 TXT file.")
        return validate_text(text)
    except DocumentError:
        raise
    except Exception:
        raise DocumentError("Unable to read this CV. Try a different file or paste plain text.") from None


def chunks(text, budget=850):
    """Pack sections intact when possible. Estimate tokens, reserving room for JSON."""
    def cost(value):
        return sum((len(t)+2)//3 if t.isascii() and t.isalpha() else
                   (1 if t.isascii() else 3) for t in re.findall(r"[a-zA-Z]+|[^ \t]", value))

    blocks = re.split(r"(?im)(?<=\n)(?=\n|(?:essential|desirable|preferred|required|"
                      r"responsibilities|qualifications|benefits|about us)\b|[^\n]{1,60}:\s*$)", text)
    current, used = "", 0
    for block in blocks:
        size = cost(block)
        if used + size > budget and current:
            yield current
            current, used = "", 0
        units = block.splitlines(True) if size > budget else [block]
        for line in units:
            parts = re.findall(r"\S+\s*|\s+", line) if cost(line) > budget else [line]
            for part in parts:
                n = cost(part)
                if n > budget:
                    raise DocumentError("Text has a very long unbroken field. Paste clean text.")
                if used + n > budget:
                    yield current
                    current, used = "", 0
                current += part
                used += n
    if current:
        yield current
