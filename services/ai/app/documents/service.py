import logging
from pathlib import Path
from uuid import UUID

from ..config import get_settings
from ..db import connect
from . import repository as repo
from .extract import ExtractionError, extract
from .storage import get_file_store

logger = logging.getLogger(__name__)


def process_document(org_id: UUID, doc_id: UUID) -> None:
    """Extract text from a stored upload and record the outcome.

    Runs as a background task after the upload response is sent. It never raises: any
    failure is recorded on the document so the UI can show it. In Phase 7 this function
    moves into a queued worker unchanged.
    """
    settings = get_settings()
    try:
        with connect() as conn:
            doc = repo.get_for_processing(conn, org_id, doc_id)
        if doc is None:
            return  # deleted before processing started

        store = get_file_store(settings)
        if not store.exists(doc["storage_key"]):
            raise ExtractionError("The stored file is missing. Please upload it again.")

        result = extract(
            Path(store.path(doc["storage_key"])),
            doc["media_type"],
            max_pdf_pages=settings.max_pdf_pages,
            max_chars=settings.max_extracted_chars,
        )
        with connect() as conn:
            repo.mark_extracted(
                conn,
                org_id,
                doc_id,
                title=result.title,
                page_count=result.page_count,
                segments=result.segments,
            )
    except ExtractionError as exc:
        _record_failure(org_id, doc_id, str(exc))
    except Exception:
        # Logged with the document id only. File contents are never written to logs.
        logger.exception("Unexpected failure while processing document %s", doc_id)
        _record_failure(org_id, doc_id, "Something went wrong while reading this file.")


def _record_failure(org_id: UUID, doc_id: UUID, message: str) -> None:
    try:
        with connect() as conn:
            repo.mark_failed(conn, org_id, doc_id, message)
    except Exception:
        logger.exception("Could not record the failure for document %s", doc_id)
