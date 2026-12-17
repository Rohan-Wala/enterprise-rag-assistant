"""Turn an uploaded file into text segments with page/section metadata.

Segments are the unit later phases chunk and cite. Parser libraries are imported lazily so
the cheap text paths work (and are testable) without them.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_SEGMENT_CHARS = 8000
MAX_TITLE_CHARS = 300


class ExtractionError(Exception):
    """The message is safe to show to the person who uploaded the file."""


@dataclass(frozen=True)
class Segment:
    text: str
    page: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class Extracted:
    title: str | None
    page_count: int | None
    segments: list[Segment]


# ---------------------------------------------------------------- text helpers


def clean_text(text: str) -> str:
    """Normalize text so PostgreSQL accepts it and later steps see consistent whitespace."""
    text = text.replace("\x00", "")  # PostgreSQL text columns cannot hold NUL
    text = text.encode("utf-8", "ignore").decode("utf-8")  # drops lone surrogates from parsers
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _hard_split(text: str, limit: int) -> list[str]:
    parts: list[str] = []
    while len(text) > limit:
        cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].strip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


def split_long(text: str, limit: int = MAX_SEGMENT_CHARS) -> list[str]:
    """Split on paragraph boundaries into pieces of at most `limit` characters."""
    parts: list[str] = []
    current = ""
    for paragraph in text.split("\n\n"):
        if len(paragraph) > limit:
            if current:
                parts.append(current)
                current = ""
            parts.extend(_hard_split(paragraph, limit))
            continue
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) > limit:
            parts.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        parts.append(current)
    return [p for p in parts if p.strip()]


def _short_title(value: object) -> str | None:
    title = clean_text(str(value)) if value else ""
    return title[:MAX_TITLE_CHARS] if title else None


# ---------------------------------------------------------------- PDF


def _is_missing_dependency(exc: Exception) -> bool:
    # pypdf raises DependencyError when an optional library (cryptography) is needed but absent.
    return type(exc).__name__ == "DependencyError"


def _unsupported_encryption() -> ExtractionError:
    return ExtractionError("This PDF uses an encryption method this server cannot read.")


def _extract_pdf(path: Path, max_pages: int) -> Extracted:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            # Many PDFs are "encrypted" only to set permissions (no copying, no editing). They open
            # with an empty password, so that is what we try. Permission flags are not enforced.
            try:
                unlocked = reader.decrypt("")
            except Exception as exc:
                if _is_missing_dependency(exc):
                    raise _unsupported_encryption() from exc
                unlocked = 0
            if not unlocked:
                raise ExtractionError("This PDF is password-protected.")

        page_count = len(reader.pages)
        if page_count > max_pages:
            raise ExtractionError(f"This PDF has {page_count} pages. The limit is {max_pages}.")

        segments: list[Segment] = []
        for number, page in enumerate(reader.pages, start=1):
            text = clean_text(page.extract_text() or "")
            segments.extend(Segment(piece, page=number) for piece in split_long(text))

        title = _short_title(reader.metadata.title) if reader.metadata else None
    except ExtractionError:
        raise
    except Exception as exc:
        logger.warning("PDF could not be parsed: %s", type(exc).__name__)
        if _is_missing_dependency(exc):
            raise _unsupported_encryption() from exc
        raise ExtractionError("Could not read this PDF. The file may be damaged.") from exc

    if not segments:
        raise ExtractionError(
            "No text could be extracted. This looks like a scanned or image-only PDF, and OCR is "
            "not supported yet. If you made it by printing another PDF to PDF, upload the original."
        )
    return Extracted(title=title, page_count=page_count, segments=segments)


# ---------------------------------------------------------------- DOCX


def _extract_docx(path: Path) -> Extracted:
    import docx
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(str(path))
        title = _short_title(document.core_properties.title)

        sections: list[tuple[str | None, list[str]]] = [(None, [])]
        first_heading: str | None = None

        for child in document.element.body.iterchildren():
            if child.tag == qn("w:p"):
                paragraph = Paragraph(child, document)
                text = clean_text(paragraph.text)
                if not text:
                    continue
                style = paragraph.style.name if paragraph.style is not None else ""
                if style == "Title" and title is None:
                    title = _short_title(text)
                if style == "Title" or style.startswith("Heading"):
                    sections.append((text, []))
                    first_heading = first_heading or text
                else:
                    sections[-1][1].append(text)
            elif child.tag == qn("w:tbl"):
                rows = []
                for row in Table(child, document).rows:
                    cells = [clean_text(cell.text).replace("\n", " ") for cell in row.cells]
                    if any(cells):
                        rows.append(" | ".join(cells))
                if rows:
                    sections[-1][1].append("\n".join(rows))
    except Exception as exc:
        logger.warning("DOCX could not be parsed: %s", type(exc).__name__)
        raise ExtractionError("Could not read this DOCX file. It may be damaged.") from exc

    segments: list[Segment] = []
    for heading, paragraphs in sections:
        if not paragraphs:
            continue
        body = "\n\n".join([heading, *paragraphs] if heading else paragraphs)
        segments.extend(Segment(piece, section=heading) for piece in split_long(body))

    if not segments:
        raise ExtractionError("No text could be found in this document.")
    return Extracted(title=title or _short_title(first_heading), page_count=None, segments=segments)


# ---------------------------------------------------------------- TXT / Markdown

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")


def _markdown_sections(text: str) -> tuple[list[tuple[str | None, str]], str | None]:
    """Split into (heading, body) sections. '#' lines inside code fences are not headings."""
    sections: list[tuple[str | None, str]] = []
    title: str | None = None
    heading: str | None = None
    lines: list[str] = []
    fence: str | None = None

    def flush() -> None:
        body = "\n".join(lines).strip()
        heading_only = heading is not None and len(lines) == 1
        if body and not heading_only:
            sections.append((heading, body))

    for line in text.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            lines.append(line)
            continue

        match = None if fence else _HEADING.match(line)
        if match:
            flush()
            heading = match.group(2).strip()
            if title is None and len(match.group(1)) == 1:
                title = _short_title(heading)
            lines = [line]
        else:
            lines.append(line)
    flush()
    return sections, title


def _extract_text(path: Path, media_type: str) -> Extracted:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractionError("This text file is not valid UTF-8.") from exc

    text = clean_text(text)
    if not text:
        raise ExtractionError("This file contains no text.")

    if media_type == "md":
        sections, title = _markdown_sections(text)
        segments = [
            Segment(piece, section=heading)
            for heading, body in sections
            for piece in split_long(body)
        ]
        return Extracted(title=title, page_count=None, segments=segments)

    return Extracted(
        title=None, page_count=None, segments=[Segment(piece) for piece in split_long(text)]
    )


# ---------------------------------------------------------------- entry point


def extract(
    path: Path, media_type: str, *, max_pdf_pages: int = 500, max_chars: int = 5_000_000
) -> Extracted:
    if media_type == "pdf":
        result = _extract_pdf(path, max_pdf_pages)
    elif media_type == "docx":
        result = _extract_docx(path)
    elif media_type in ("txt", "md"):
        result = _extract_text(path, media_type)
    else:
        raise ExtractionError("Unsupported file type.")

    total = sum(len(segment.text) for segment in result.segments)
    if total > max_chars:
        raise ExtractionError(f"The extracted text is too large. The limit is {max_chars:,} characters.")
    return result
