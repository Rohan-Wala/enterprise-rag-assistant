from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import connect, run_migrations
from app.documents import repository
from app.main import app
from tests.helpers import make_docx, make_pdf

client = TestClient(app)

ORG_A = "11111111-1111-1111-1111-111111111111"
ORG_B = "22222222-2222-2222-2222-222222222222"
USER = "99999999-9999-9999-9999-999999999999"


def headers(org=ORG_A):
    return {"Authorization": "Bearer test-token", "X-Org-Id": org, "X-User-Id": USER}


def upload(name, content, org=ORG_A):
    return client.post(
        "/v1/documents",
        files={"file": (name, content, "application/octet-stream")},
        headers=headers(org),
    )


def listing(org=ORG_A):
    response = client.get("/v1/documents", headers=headers(org))
    assert response.status_code == 200
    return response.json()["documents"]


def stored_files():
    root = Path(get_settings().storage_dir)
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


# ------------------------------------------------- rejected before touching the database


def test_requires_the_service_token():
    response = client.get("/v1/documents", headers={"X-Org-Id": ORG_A, "X-User-Id": USER})
    assert response.status_code == 401


def test_requires_organization_and_user_identity():
    response = client.get("/v1/documents", headers={"Authorization": "Bearer test-token"})
    assert response.status_code == 422


def test_identity_must_be_a_uuid():
    bad = {**headers(), "X-Org-Id": "not-a-uuid"}
    assert client.get("/v1/documents", headers=bad).status_code == 422


def test_document_id_must_be_a_uuid():
    assert client.get("/v1/documents/not-a-uuid", headers=headers()).status_code == 422


def test_unsupported_extension_is_rejected():
    response = upload("virus.exe", b"MZ...")
    assert response.status_code == 415
    assert "Unsupported file type" in response.json()["detail"]
    assert stored_files() == []


def test_content_must_match_the_extension():
    response = upload("fake.pdf", b"this is plain text")
    assert response.status_code == 415
    assert "valid PDF" in response.json()["detail"]
    assert stored_files() == []


def test_empty_file_is_rejected():
    response = upload("empty.txt", b"")
    assert response.status_code == 400
    assert stored_files() == []


def test_oversized_file_is_rejected_and_not_kept(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()

    response = upload("big.txt", b"x" * (1024 * 1024 + 10))

    assert response.status_code == 413
    assert "1 MB" in response.json()["detail"]
    assert stored_files() == []


# ------------------------------------------------- full flows (need Postgres)


def test_text_upload_is_extracted(db):
    response = upload("notes.txt", b"Meeting notes\n\nWe agreed on the plan.")

    assert response.status_code == 202
    created = response.json()
    assert created["status"] == "processing"
    assert created["filename"] == "notes.txt"
    assert created["media_type"] == "txt"
    for internal in ("sha256", "storage_key", "org_id", "owner_id"):
        assert internal not in created

    [doc] = listing()  # the background task has finished by the time the response returns
    assert doc["id"] == created["id"]
    assert doc["status"] == "extracted"
    assert doc["error"] is None
    assert doc["char_count"] > 0

    detail = client.get(f"/v1/documents/{doc['id']}", headers=headers()).json()
    assert detail["segment_count"] == 1
    assert "We agreed on the plan." in detail["preview"][0]["text"]


def test_pdf_upload_keeps_page_numbers(db):
    upload("report.pdf", make_pdf(["Hello page one", "Second page text"]))

    [doc] = listing()
    assert doc["status"] == "extracted"
    assert doc["page_count"] == 2

    detail = client.get(f"/v1/documents/{doc['id']}", headers=headers()).json()
    assert [s["page"] for s in detail["preview"]] == [1, 2]


def test_docx_upload_keeps_sections_and_title(db, tmp_path):
    path = tmp_path / "report.docx"
    make_docx(path)
    upload("report.docx", path.read_bytes())

    [doc] = listing()
    assert doc["status"] == "extracted"
    assert doc["title"] == "Quarterly Report"

    detail = client.get(f"/v1/documents/{doc['id']}", headers=headers()).json()
    assert {s["section"] for s in detail["preview"]} >= {"Revenue", "Team"}


def test_markdown_upload_uses_the_first_heading_as_title(db):
    upload("readme.md", b"# Project Guide\n\nHow to use it.")
    [doc] = listing()
    assert doc["title"] == "Project Guide"


def test_hostile_filename_is_sanitized_and_never_used_as_a_path(db):
    response = upload("../../evil.txt", b"harmless text")

    created = response.json()
    assert created["filename"] == "evil.txt"
    expected = Path(get_settings().storage_dir) / ORG_A / created["id"]
    assert expected.is_file()
    assert stored_files() == [expected]


def test_duplicate_upload_is_rejected_per_organization(db):
    assert upload("a.txt", b"same content").status_code == 202

    duplicate = upload("copy.txt", b"same content")
    assert duplicate.status_code == 409
    assert "a.txt" in duplicate.json()["detail"]
    assert len(stored_files()) == 1  # the rejected copy was not kept

    assert upload("a.txt", b"same content", org=ORG_B).status_code == 202


def test_documents_are_listed_newest_first(db):
    upload("first.txt", b"one")
    upload("second.txt", b"two")
    assert [d["filename"] for d in listing()] == ["second.txt", "first.txt"]


# ------------------------------------------------- failures are recorded, not raised


def test_scanned_pdf_is_marked_failed_with_a_reason(db):
    upload("scan.pdf", make_pdf([""]))

    [doc] = listing()
    assert doc["status"] == "failed"
    assert "scanned" in doc["error"]
    detail = client.get(f"/v1/documents/{doc['id']}", headers=headers()).json()
    assert detail["segment_count"] == 0 and detail["preview"] == []


def test_corrupt_pdf_is_marked_failed(db):
    upload("broken.pdf", b"%PDF-1.4\nnot really a pdf")
    [doc] = listing()
    assert doc["status"] == "failed"
    assert "damaged" in doc["error"]


def test_reprocess_a_document(db):
    doc_id = upload("notes.txt", b"Some text").json()["id"]

    response = client.post(f"/v1/documents/{doc_id}/reprocess", headers=headers())

    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    [doc] = listing()
    assert doc["status"] == "extracted"


def test_reprocess_reports_a_missing_stored_file(db):
    doc_id = upload("notes.txt", b"Some text").json()["id"]
    (Path(get_settings().storage_dir) / ORG_A / doc_id).unlink()

    client.post(f"/v1/documents/{doc_id}/reprocess", headers=headers())

    [doc] = listing()
    assert doc["status"] == "failed"
    assert "missing" in doc["error"]


def test_reprocess_is_refused_while_processing(db):
    doc_id = upload("notes.txt", b"Some text").json()["id"]
    with connect() as conn:
        conn.execute("UPDATE documents SET status = 'processing' WHERE id = %s", (doc_id,))

    response = client.post(f"/v1/documents/{doc_id}/reprocess", headers=headers())

    assert response.status_code == 409


def test_documents_stuck_in_processing_are_failed_at_startup(db):
    doc_id = upload("notes.txt", b"Some text").json()["id"]
    with connect() as conn:
        conn.execute("UPDATE documents SET status = 'processing' WHERE id = %s", (doc_id,))
        assert repository.fail_interrupted(conn) == 1

    [doc] = listing()
    assert doc["status"] == "failed"
    assert "restart" in doc["error"]


# ------------------------------------------------- deletion


def test_delete_removes_the_row_and_the_file(db):
    doc_id = upload("notes.txt", b"Some text").json()["id"]
    assert len(stored_files()) == 1

    assert client.delete(f"/v1/documents/{doc_id}", headers=headers()).status_code == 204

    assert listing() == []
    assert stored_files() == []
    assert client.get(f"/v1/documents/{doc_id}", headers=headers()).status_code == 404
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM document_segments").fetchone()["n"] == 0


# ------------------------------------------------- tenant isolation


def test_one_organization_cannot_see_or_change_anothers_documents(db):
    doc_id = upload("secret.txt", b"Confidential plans").json()["id"]

    assert listing(ORG_B) == []
    assert client.get(f"/v1/documents/{doc_id}", headers=headers(ORG_B)).status_code == 404
    assert client.delete(f"/v1/documents/{doc_id}", headers=headers(ORG_B)).status_code == 404
    assert client.post(f"/v1/documents/{doc_id}/reprocess", headers=headers(ORG_B)).status_code == 404

    # Organization A's document is untouched.
    [doc] = listing(ORG_A)
    assert doc["id"] == doc_id and doc["status"] == "extracted"
    assert len(stored_files()) == 1


def test_background_processing_is_tenant_scoped(db):
    from app.documents.service import process_document

    doc_id = upload("notes.txt", b"Some text").json()["id"]
    with connect() as conn:
        conn.execute("UPDATE documents SET status = 'processing', char_count = NULL")

    process_document(UUID(ORG_B), UUID(doc_id))  # wrong organization: must do nothing

    with connect() as conn:
        row = conn.execute("SELECT status, char_count FROM documents").fetchone()
    assert row["status"] == "processing" and row["char_count"] is None


def test_migrations_are_idempotent(db):
    assert run_migrations() == []
