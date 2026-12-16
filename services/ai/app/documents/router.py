import logging
from datetime import datetime
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel

from ..config import Settings, get_settings
from ..context import RequestContext, get_context
from ..db import connect
from ..security import require_service_token
from . import repository as repo
from .service import process_document
from .storage import FileTooLarge, LocalFileStore, get_file_store
from .validation import UnsupportedFile, detect_media_type, sanitize_filename

logger = logging.getLogger(__name__)

PREVIEW_SEGMENTS = 3
PREVIEW_CHARS = 1000

router = APIRouter(
    prefix="/v1/documents", tags=["documents"], dependencies=[Depends(require_service_token)]
)


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    media_type: str
    size_bytes: int
    status: str
    error: str | None
    title: str | None
    page_count: int | None
    char_count: int | None
    created_at: datetime
    updated_at: datetime


class SegmentPreview(BaseModel):
    page: int | None
    section: str | None
    text: str


class DocumentDetail(DocumentOut):
    segment_count: int
    preview: list[SegmentPreview]


def _not_found() -> HTTPException:
    # Same answer for "does not exist" and "belongs to another organization".
    return HTTPException(status_code=404, detail="Document not found.")


def _too_large(settings: Settings) -> HTTPException:
    return HTTPException(
        status_code=413, detail=f"The file is too large. The limit is {settings.max_upload_mb} MB."
    )


@router.post("", status_code=202, response_model=DocumentOut)
def upload_document(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    ctx: RequestContext = Depends(get_context),
    settings: Settings = Depends(get_settings),
    store: LocalFileStore = Depends(get_file_store),
):
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if file.size is not None and file.size > max_bytes:
        raise _too_large(settings)

    filename = sanitize_filename(file.filename)
    doc_id = uuid4()
    key = f"{ctx.org_id}/{doc_id}"

    try:
        size, digest = store.save(key, file.file, max_bytes)
    except FileTooLarge:
        raise _too_large(settings) from None

    try:
        if size == 0:
            raise HTTPException(status_code=400, detail="The file is empty.")
        try:
            media_type = detect_media_type(filename, store.path(key))
        except UnsupportedFile as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from None

        with connect() as conn:
            row = repo.insert_document(
                conn,
                doc_id=doc_id,
                org_id=ctx.org_id,
                owner_id=ctx.user_id,
                filename=filename,
                media_type=media_type,
                size_bytes=size,
                sha256=digest,
                storage_key=key,
            )
    except psycopg.errors.UniqueViolation:
        store.delete(key)
        with connect() as conn:
            existing = repo.find_by_sha256(conn, ctx.org_id, digest)
        name = existing["filename"] if existing else "another document"
        raise HTTPException(
            status_code=409, detail=f"This file was already uploaded as “{name}”."
        ) from None
    except BaseException:
        store.delete(key)  # never leave an orphaned file behind
        raise

    background_tasks.add_task(process_document, ctx.org_id, doc_id)
    return row


@router.get("", response_model=dict[str, list[DocumentOut]])
def list_documents(ctx: RequestContext = Depends(get_context)):
    with connect() as conn:
        return {"documents": repo.list_documents(conn, ctx.org_id)}


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: UUID, ctx: RequestContext = Depends(get_context)):
    with connect() as conn:
        row = repo.get_document(conn, ctx.org_id, document_id)
        if row is None:
            raise _not_found()
        return {
            **row,
            "segment_count": repo.segment_count(conn, ctx.org_id, document_id),
            "preview": repo.preview_segments(
                conn, ctx.org_id, document_id, limit=PREVIEW_SEGMENTS, max_chars=PREVIEW_CHARS
            ),
        }


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: UUID,
    ctx: RequestContext = Depends(get_context),
    store: LocalFileStore = Depends(get_file_store),
):
    with connect() as conn:
        key = repo.delete_document(conn, ctx.org_id, document_id)
    if key is None:
        raise _not_found()
    try:
        store.delete(key)
    except OSError:
        logger.exception("Could not remove the stored file for document %s", document_id)
    return Response(status_code=204)


@router.post("/{document_id}/reprocess", status_code=202, response_model=DocumentOut)
def reprocess_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    ctx: RequestContext = Depends(get_context),
):
    with connect() as conn:
        current = repo.get_document(conn, ctx.org_id, document_id)
        if current is None:
            raise _not_found()
        if current["status"] == "processing":
            raise HTTPException(status_code=409, detail="This document is already being processed.")
        row = repo.begin_processing(conn, ctx.org_id, document_id)
    background_tasks.add_task(process_document, ctx.org_id, document_id)
    return row
