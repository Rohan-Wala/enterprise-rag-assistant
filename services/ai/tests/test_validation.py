import zipfile

import pytest

from app.documents.validation import UnsupportedFile, detect_media_type, sanitize_filename


def write(tmp_path, name, content: bytes):
    path = tmp_path / "upload"
    path.write_bytes(content)
    return name, path


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("report.pdf", "report.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\notes.txt", "notes.txt"),
        ("bad\x00name\x07.txt", "badname.txt"),
        ("  spaced name.md  ", "spaced name.md"),
        ("", "document"),
        (None, "document"),
        ("..", "document"),
    ],
)
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


def test_sanitize_filename_limits_length_and_keeps_extension():
    result = sanitize_filename("a" * 500 + ".pdf")
    assert len(result) <= 200
    assert result.endswith(".pdf")


def test_accepts_each_supported_type(tmp_path):
    assert detect_media_type(*write(tmp_path, "a.pdf", b"%PDF-1.4\n...")) == "pdf"
    assert detect_media_type(*write(tmp_path, "a.txt", "héllo wörld".encode())) == "txt"
    assert detect_media_type(*write(tmp_path, "a.md", b"# Title\ntext")) == "md"
    assert detect_media_type(*write(tmp_path, "a.MARKDOWN", b"# Title")) == "md"
    assert detect_media_type(*write(tmp_path, "a.txt", b"\xef\xbb\xbfwith bom")) == "txt"


def test_accepts_a_real_docx_structure(tmp_path):
    path = tmp_path / "upload"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
    assert detect_media_type("report.docx", path) == "docx"


@pytest.mark.parametrize("filename", ["virus.exe", "photo.png", "archive.zip", "noextension", ".md"])
def test_rejects_unsupported_extensions(tmp_path, filename):
    with pytest.raises(UnsupportedFile, match="Unsupported file type"):
        detect_media_type(*write(tmp_path, filename, b"hello"))


def test_rejects_content_that_does_not_match_the_extension(tmp_path):
    with pytest.raises(UnsupportedFile, match="valid PDF"):
        detect_media_type(*write(tmp_path, "fake.pdf", b"just some text"))
    with pytest.raises(UnsupportedFile, match="valid DOCX"):
        detect_media_type(*write(tmp_path, "fake.docx", b"just some text"))


def test_rejects_a_zip_that_is_not_a_docx(tmp_path):
    path = tmp_path / "upload"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("readme.txt", "hello")
    with pytest.raises(UnsupportedFile, match="valid DOCX"):
        detect_media_type("sneaky.docx", path)


def test_rejects_binary_and_non_utf8_text(tmp_path):
    with pytest.raises(UnsupportedFile, match="UTF-8"):
        detect_media_type(*write(tmp_path, "a.txt", b"\x00\x01\x02binary"))
    with pytest.raises(UnsupportedFile, match="UTF-8"):
        detect_media_type(*write(tmp_path, "a.txt", "hi".encode("utf-16")))
    with pytest.raises(UnsupportedFile, match="UTF-8"):
        detect_media_type(*write(tmp_path, "a.txt", b"caf\xe9 latin-1"))
