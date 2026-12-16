"""Upload validation. Never trust the client's filename extension or Content-Type alone."""

import codecs
import unicodedata
import zipfile
from pathlib import Path

ALLOWED_EXTENSIONS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
}
SUPPORTED_LABEL = "PDF, DOCX, TXT or Markdown"

MAX_FILENAME_CHARS = 200
MAX_DOCX_ENTRIES = 2000
MAX_DOCX_UNCOMPRESSED_BYTES = 150 * 1024 * 1024  # guards against zip bombs


class UnsupportedFile(Exception):
    """The message is safe to show to the person who uploaded the file."""


def sanitize_filename(name: str | None) -> str:
    """Return a display-safe name: no directories, no control characters, bounded length."""
    cleaned = unicodedata.normalize("NFC", name or "").replace("\\", "/").split("/")[-1]
    cleaned = "".join(ch for ch in cleaned if ch.isprintable()).strip()
    if cleaned in ("", ".", ".."):
        return "document"
    if len(cleaned) > MAX_FILENAME_CHARS:
        suffix = Path(cleaned).suffix[:20]
        cleaned = cleaned[: MAX_FILENAME_CHARS - len(suffix)] + suffix
    return cleaned


def detect_media_type(filename: str, path: Path) -> str:
    """Check that the content matches the extension. Returns 'pdf', 'docx', 'txt' or 'md'."""
    kind = ALLOWED_EXTENSIONS.get(Path(filename).suffix.lower())
    if kind is None:
        raise UnsupportedFile(f"Unsupported file type. Upload a {SUPPORTED_LABEL} file.")

    with path.open("rb") as handle:
        head = handle.read(8192)

    if kind == "pdf":
        if b"%PDF-" not in head[:1024]:
            raise UnsupportedFile("This file does not look like a valid PDF.")
    elif kind == "docx":
        _check_docx(path)
    else:
        _check_text(head)
    return kind


def _check_docx(path: Path) -> None:
    invalid = UnsupportedFile("This file does not look like a valid DOCX document.")
    if not zipfile.is_zipfile(path):
        raise invalid
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise invalid
            if len(entries) > MAX_DOCX_ENTRIES:
                raise UnsupportedFile("This DOCX file contains too many internal parts.")
            if sum(entry.file_size for entry in entries) > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise UnsupportedFile("This DOCX file is too large once unpacked.")
    except zipfile.BadZipFile as exc:
        raise invalid from exc


def _check_text(head: bytes) -> None:
    not_utf8 = UnsupportedFile("Text files must be UTF-8 encoded plain text.")
    if b"\x00" in head:  # binary data, or UTF-16/32 text
        raise not_utf8
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    try:
        decoder.decode(head, final=False)  # tolerates a multi-byte character cut at the end
    except UnicodeDecodeError as exc:
        raise not_utf8 from exc
