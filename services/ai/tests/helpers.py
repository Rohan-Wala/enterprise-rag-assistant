"""Builders for test documents, so the tests need no binary fixtures or extra libraries."""

import io


def make_pdf(page_texts: list[str]) -> bytes:
    """A minimal valid PDF with one line of text per page. Avoid parentheses in the text."""
    n = len(page_texts)
    font_id = 3 + 2 * n
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: f"<< /Type /Pages /Kids [{' '.join(f'{3 + 2 * i} 0 R' for i in range(n))}] /Count {n} >>".encode(),
        font_id: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for i, text in enumerate(page_texts):
        page_id, content_id = 3 + 2 * i, 4 + 2 * i
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        ).encode()
        objects[content_id] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for object_id in range(1, font_id + 1):
        offsets[object_id] = len(out)
        out += f"{object_id} 0 obj\n".encode() + objects[object_id] + b"\nendobj\n"

    xref_position = len(out)
    out += f"xref\n0 {font_id + 1}\n".encode() + b"0000000000 65535 f \n"
    for object_id in range(1, font_id + 1):
        out += f"{offsets[object_id]:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {font_id + 1} /Root 1 0 R >>\nstartxref\n{xref_position}\n%%EOF\n"
    ).encode()
    return bytes(out)


def make_encrypted_pdf(page_texts: list[str], password: str = "secret") -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf(page_texts))))
    writer.encrypt(password, algorithm="RC4-128")  # RC4 needs no extra crypto library
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_restricted_pdf(page_texts: list[str]) -> bytes:
    """Opens without a password but is AES-encrypted with an owner password, like many
    government and corporate PDFs that forbid copying or editing."""
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf(page_texts))))
    writer.encrypt(user_password="", owner_password="owner-secret", algorithm="AES-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_docx(path, *, title: str | None = None) -> None:
    """Write a small DOCX: a title, two headed sections and a table."""
    import docx

    document = docx.Document()
    document.core_properties.title = title or ""  # the default template's title is not guaranteed empty
    document.add_heading("Quarterly Report", level=0)
    document.add_paragraph("Opening remarks before any section.")
    document.add_heading("Revenue", level=1)
    document.add_paragraph("Revenue grew twelve percent.")
    document.add_paragraph("Costs were flat.")
    document.add_heading("Team", level=1)
    document.add_paragraph("We hired four engineers.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Region"
    table.cell(0, 1).text = "Sales"
    table.cell(1, 0).text = "North"
    table.cell(1, 1).text = "42"
    document.save(str(path))
