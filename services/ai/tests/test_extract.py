import pytest

from app.documents.extract import (
    ExtractionError,
    clean_text,
    extract,
    split_long,
)
from tests.helpers import make_docx, make_encrypted_pdf, make_pdf, make_restricted_pdf


def write(tmp_path, name, content: bytes):
    path = tmp_path / name
    path.write_bytes(content)
    return path


# ---------------------------------------------------------------- helpers


def test_clean_text_removes_nul_and_normalizes_whitespace():
    assert clean_text("a\x00b\r\n\r\n\r\n\r\nc  \nd") == "ab\n\nc\nd"


def test_clean_text_drops_lone_surrogates():
    assert clean_text("ok\ud800ok") == "okok"


def test_split_long_respects_the_limit_and_keeps_all_text():
    text = "\n\n".join(f"paragraph {i} " + "word " * 40 for i in range(30))
    pieces = split_long(text, limit=500)
    assert all(len(p) <= 500 for p in pieces)
    assert len(pieces) > 1
    assert "".join(pieces).replace("\n", "").replace(" ", "") == text.replace("\n", "").replace(" ", "")


def test_split_long_handles_a_single_huge_paragraph():
    pieces = split_long("word " * 1000, limit=300)
    assert all(len(p) <= 300 for p in pieces)


# ---------------------------------------------------------------- text and markdown


def test_plain_text(tmp_path):
    result = extract(write(tmp_path, "a.txt", "Hello wörld\n\nSecond paragraph".encode()), "txt")
    assert [s.text for s in result.segments] == ["Hello wörld\n\nSecond paragraph"]
    assert result.title is None and result.page_count is None


def test_empty_text_is_rejected(tmp_path):
    with pytest.raises(ExtractionError, match="no text"):
        extract(write(tmp_path, "a.txt", b"   \n\n  "), "txt")


def test_markdown_sections_and_title(tmp_path):
    md = "intro line\n\n# Main Title\n\nbody one\n\n## Details\n\nbody two\n"
    result = extract(write(tmp_path, "a.md", md.encode()), "md")

    assert result.title == "Main Title"
    assert [(s.section, s.text) for s in result.segments] == [
        (None, "intro line"),
        ("Main Title", "# Main Title\n\nbody one"),
        ("Details", "## Details\n\nbody two"),
    ]


def test_markdown_ignores_hashes_inside_code_fences(tmp_path):
    md = "# Real\n\n```bash\n# just a comment\necho hi\n```\n\nafter\n"
    result = extract(write(tmp_path, "a.md", md.encode()), "md")
    assert len(result.segments) == 1
    assert "# just a comment" in result.segments[0].text


def test_non_utf8_text_gives_a_clear_error(tmp_path):
    with pytest.raises(ExtractionError, match="UTF-8"):
        extract(write(tmp_path, "a.txt", b"caf\xe9"), "txt")


def test_extracted_text_limit(tmp_path):
    with pytest.raises(ExtractionError, match="too large"):
        extract(write(tmp_path, "a.txt", b"word " * 100), "txt", max_chars=50)


# ---------------------------------------------------------------- PDF


def test_pdf_keeps_page_numbers(tmp_path):
    path = write(tmp_path, "a.pdf", make_pdf(["Hello page one", "Second page text"]))

    result = extract(path, "pdf")

    assert result.page_count == 2
    assert [s.page for s in result.segments] == [1, 2]
    assert "Hello page one" in result.segments[0].text
    assert "Second page text" in result.segments[1].text


def test_pdf_without_text_is_reported_as_scanned(tmp_path):
    with pytest.raises(ExtractionError, match="scanned"):
        extract(write(tmp_path, "a.pdf", make_pdf([""])), "pdf")


def test_damaged_pdf_gives_a_friendly_error(tmp_path):
    with pytest.raises(ExtractionError, match="damaged"):
        extract(write(tmp_path, "a.pdf", b"%PDF-1.4\nthis is not really a pdf"), "pdf")


def test_password_protected_pdf_is_reported(tmp_path):
    with pytest.raises(ExtractionError, match="password"):
        extract(write(tmp_path, "a.pdf", make_encrypted_pdf(["Secret text"])), "pdf")


def test_aes_encrypted_pdf_that_opens_without_a_password_is_extracted(tmp_path):
    path = write(tmp_path, "a.pdf", make_restricted_pdf(["Hello page one", "Second page text"]))

    result = extract(path, "pdf")

    assert result.page_count == 2
    assert "Hello page one" in result.segments[0].text
    assert "Second page text" in result.segments[1].text


def test_pdf_page_limit(tmp_path):
    path = write(tmp_path, "a.pdf", make_pdf(["one", "two", "three"]))
    with pytest.raises(ExtractionError, match="limit is 2"):
        extract(path, "pdf", max_pdf_pages=2)


# ---------------------------------------------------------------- DOCX


def test_docx_sections_table_and_title(tmp_path):
    path = tmp_path / "a.docx"
    make_docx(path)

    result = extract(path, "docx")

    assert result.title == "Quarterly Report"
    by_section = {s.section: s.text for s in result.segments}
    assert "Opening remarks" in by_section["Quarterly Report"]
    assert "Revenue grew twelve percent." in by_section["Revenue"]
    assert "Costs were flat." in by_section["Revenue"]
    assert "We hired four engineers." in by_section["Team"]
    assert "Region | Sales" in by_section["Team"]
    assert "North | 42" in by_section["Team"]


def test_docx_core_title_wins_over_heading(tmp_path):
    path = tmp_path / "a.docx"
    make_docx(path, title="Official Title")
    assert extract(path, "docx").title == "Official Title"


def test_corrupt_docx_gives_a_friendly_error(tmp_path):
    with pytest.raises(ExtractionError, match="damaged"):
        extract(write(tmp_path, "a.docx", b"PK\x03\x04 not really a docx"), "docx")
