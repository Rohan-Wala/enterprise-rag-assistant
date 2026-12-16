"""All SQL for documents. Every function takes org_id and filters by it: tenant isolation
is enforced here, not left to callers."""

from typing import Any
from uuid import UUID

import psycopg

from .extract import Segment

# Columns safe to return to API clients (no sha256, storage_key, org_id or owner_id).
PUBLIC_COLUMNS = (
    "id, filename, media_type, size_bytes, status, error, title, page_count, char_count, "
    "created_at, updated_at"
)

Row = dict[str, Any]


def insert_document(
    conn: psycopg.Connection,
    *,
    doc_id: UUID,
    org_id: UUID,
    owner_id: UUID,
    filename: str,
    media_type: str,
    size_bytes: int,
    sha256: str,
    storage_key: str,
) -> Row:
    return conn.execute(
        f"""
        INSERT INTO documents
            (id, org_id, owner_id, filename, media_type, size_bytes, sha256, storage_key, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'processing')
        RETURNING {PUBLIC_COLUMNS}
        """,
        (doc_id, org_id, owner_id, filename, media_type, size_bytes, sha256, storage_key),
    ).fetchone()


def find_by_sha256(conn: psycopg.Connection, org_id: UUID, sha256: str) -> Row | None:
    return conn.execute(
        "SELECT id, filename FROM documents WHERE org_id = %s AND sha256 = %s", (org_id, sha256)
    ).fetchone()


def list_documents(conn: psycopg.Connection, org_id: UUID) -> list[Row]:
    return conn.execute(
        f"SELECT {PUBLIC_COLUMNS} FROM documents WHERE org_id = %s ORDER BY created_at DESC, id",
        (org_id,),
    ).fetchall()


def get_document(conn: psycopg.Connection, org_id: UUID, doc_id: UUID) -> Row | None:
    return conn.execute(
        f"SELECT {PUBLIC_COLUMNS} FROM documents WHERE org_id = %s AND id = %s", (org_id, doc_id)
    ).fetchone()


def get_for_processing(conn: psycopg.Connection, org_id: UUID, doc_id: UUID) -> Row | None:
    return conn.execute(
        "SELECT id, media_type, storage_key FROM documents WHERE org_id = %s AND id = %s",
        (org_id, doc_id),
    ).fetchone()


def delete_document(conn: psycopg.Connection, org_id: UUID, doc_id: UUID) -> str | None:
    """Delete the row (segments cascade). Returns the storage key, or None if not found."""
    row = conn.execute(
        "DELETE FROM documents WHERE org_id = %s AND id = %s RETURNING storage_key",
        (org_id, doc_id),
    ).fetchone()
    return row["storage_key"] if row else None


def begin_processing(conn: psycopg.Connection, org_id: UUID, doc_id: UUID) -> Row | None:
    return conn.execute(
        f"""
        UPDATE documents SET status = 'processing', error = NULL, updated_at = now()
        WHERE org_id = %s AND id = %s AND status <> 'processing'
        RETURNING {PUBLIC_COLUMNS}
        """,
        (org_id, doc_id),
    ).fetchone()


def mark_extracted(
    conn: psycopg.Connection,
    org_id: UUID,
    doc_id: UUID,
    *,
    title: str | None,
    page_count: int | None,
    segments: list[Segment],
) -> bool:
    """Store the result. Returns False if the document was deleted while being processed."""
    char_count = sum(len(s.text) for s in segments)
    updated = conn.execute(
        """
        UPDATE documents
        SET status = 'extracted', error = NULL, title = %s, page_count = %s, char_count = %s,
            updated_at = now()
        WHERE org_id = %s AND id = %s
        RETURNING id
        """,
        (title, page_count, char_count, org_id, doc_id),
    ).fetchone()
    if updated is None:
        return False

    conn.execute(
        "DELETE FROM document_segments WHERE org_id = %s AND document_id = %s", (org_id, doc_id)
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO document_segments (document_id, org_id, ordinal, page, section, text) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [
                (doc_id, org_id, ordinal, s.page, s.section, s.text)
                for ordinal, s in enumerate(segments)
            ],
        )
    return True


def mark_failed(conn: psycopg.Connection, org_id: UUID, doc_id: UUID, message: str) -> None:
    conn.execute(
        "UPDATE documents SET status = 'failed', error = %s, updated_at = now() "
        "WHERE org_id = %s AND id = %s",
        (message, org_id, doc_id),
    )
    conn.execute(
        "DELETE FROM document_segments WHERE org_id = %s AND document_id = %s", (org_id, doc_id)
    )


def segment_count(conn: psycopg.Connection, org_id: UUID, doc_id: UUID) -> int:
    row = conn.execute(
        "SELECT count(*) AS n FROM document_segments WHERE org_id = %s AND document_id = %s",
        (org_id, doc_id),
    ).fetchone()
    return row["n"]


def preview_segments(
    conn: psycopg.Connection, org_id: UUID, doc_id: UUID, *, limit: int, max_chars: int
) -> list[Row]:
    return conn.execute(
        "SELECT page, section, left(text, %s) AS text FROM document_segments "
        "WHERE org_id = %s AND document_id = %s ORDER BY ordinal LIMIT %s",
        (max_chars, org_id, doc_id, limit),
    ).fetchall()


def fail_interrupted(conn: psycopg.Connection) -> int:
    """Called at startup (system-wide, all organizations). Anything still 'processing' lost
    its worker in a restart and would otherwise stay in that state forever."""
    cursor = conn.execute(
        "UPDATE documents SET status = 'failed', updated_at = now(), "
        "error = 'Processing was interrupted by a restart. Use Retry.' "
        "WHERE status = 'processing'"
    )
    return cursor.rowcount
