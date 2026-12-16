"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type {
  DocumentDetail,
  DocumentStatus,
  DocumentSummary,
} from "@/lib/document-types";
import { formatBytes } from "@/lib/format";
import { errorFromResponse } from "@/lib/http";
import {
  ALLOWED_EXTENSIONS,
  MAX_UPLOAD_MB,
  SUPPORTED_LABEL,
  checkUpload,
} from "@/lib/upload-rules";

interface Notice {
  id: number;
  kind: "ok" | "error";
  text: string;
}

const STATUS_LABEL: Record<DocumentStatus, string> = {
  processing: "Extracting text…",
  extracted: "Text extracted",
  failed: "Failed",
};

const TYPE_LABEL: Record<DocumentSummary["media_type"], string> = {
  pdf: "PDF",
  docx: "DOCX",
  txt: "Text",
  md: "Markdown",
};

function describe(doc: DocumentSummary): string {
  const parts = [TYPE_LABEL[doc.media_type], formatBytes(doc.size_bytes)];
  if (doc.page_count)
    parts.push(`${doc.page_count} ${doc.page_count === 1 ? "page" : "pages"}`);
  parts.push(
    `uploaded ${new Date(doc.created_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}`,
  );
  return parts.join(", ");
}

export default function DocumentsClient() {
  const [docs, setDocs] = useState<DocumentSummary[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [uploading, setUploading] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<string | null>(null);

  const noticeId = useRef(1);
  const fileInput = useRef<HTMLInputElement | null>(null);

  const addNotice = useCallback((kind: Notice["kind"], text: string) => {
    setNotices((current) => [
      ...current.slice(-4),
      { id: noticeId.current++, kind, text },
    ]);
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await fetch("/api/documents", { cache: "no-store" });
      if (!res.ok) throw new Error(await errorFromResponse(res));
      const body = (await res.json()) as { documents: DocumentSummary[] };
      setDocs(body.documents);
      setLoadError(null);
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Could not load documents.",
      );
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll while anything is still being processed.
  const anyProcessing = docs?.some((d) => d.status === "processing") ?? false;
  useEffect(() => {
    if (!anyProcessing) return;
    const timer = setInterval(() => void load(), 2000);
    return () => clearInterval(timer);
  }, [anyProcessing, load]);

  // Load (and refresh) the details of the open document.
  const openDoc = docs?.find((d) => d.id === openId);
  const openStatus = openDoc?.status;
  const openUpdated = openDoc?.updated_at;
  useEffect(() => {
    if (!openId || !openStatus) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`/api/documents/${openId}`, {
          cache: "no-store",
        });
        if (!res.ok) throw new Error(await errorFromResponse(res));
        const body = (await res.json()) as DocumentDetail;
        if (!cancelled) {
          setDetail(body);
          setDetailError(null);
        }
      } catch (err) {
        if (!cancelled)
          setDetailError(
            err instanceof Error ? err.message : "Could not load details.",
          );
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [openId, openStatus, openUpdated]);

  async function uploadFiles(files: File[]) {
    for (const file of files) {
      const problem = checkUpload(file);
      if (problem) {
        addNotice("error", `${file.name}: ${problem}`);
        continue;
      }
      setUploading(file.name);
      try {
        const form = new FormData();
        form.append("file", file);
        const res = await fetch("/api/documents", {
          method: "POST",
          body: form,
        });
        if (!res.ok) throw new Error(await errorFromResponse(res));
        addNotice("ok", `${file.name} uploaded. Extracting text…`);
      } catch (err) {
        addNotice(
          "error",
          `${file.name}: ${err instanceof Error ? err.message : "Upload failed."}`,
        );
      }
      await load();
    }
    setUploading(null);
  }

  async function reprocess(doc: DocumentSummary) {
    try {
      const res = await fetch(`/api/documents/${doc.id}/reprocess`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(await errorFromResponse(res));
    } catch (err) {
      addNotice(
        "error",
        `${doc.filename}: ${err instanceof Error ? err.message : "Could not retry."}`,
      );
    }
    await load();
  }

  async function remove(doc: DocumentSummary) {
    setConfirmId(null);
    try {
      const res = await fetch(`/api/documents/${doc.id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(await errorFromResponse(res));
      if (openId === doc.id) setOpenId(null);
      addNotice("ok", `${doc.filename} deleted.`);
    } catch (err) {
      addNotice(
        "error",
        `${doc.filename}: ${err instanceof Error ? err.message : "Could not delete."}`,
      );
    }
    await load();
  }

  return (
    <div className="docs-page">
      <header className="chat-head">
        <h1 className="chat-title">Documents</h1>
        <nav className="chat-nav">
          <a className="link" href="/chat">
            Chat
          </a>
          <a className="link" href="/">
            Stack status
          </a>
        </nav>
      </header>

      <div
        className={dragging ? "dropzone dropzone-active" : "dropzone"}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void uploadFiles(Array.from(e.dataTransfer.files));
        }}
      >
        <p className="dropzone-text">
          Drag files here, or{" "}
          <button
            type="button"
            className="link-button"
            onClick={() => fileInput.current?.click()}
            disabled={uploading !== null}
          >
            choose files
          </button>
          .
        </p>
        <p className="dropzone-hint">
          {SUPPORTED_LABEL}, up to {MAX_UPLOAD_MB} MB each.
        </p>
        <input
          ref={fileInput}
          type="file"
          multiple
          className="visually-hidden"
          accept={ALLOWED_EXTENSIONS.join(",")}
          aria-label="Choose documents to upload"
          tabIndex={-1}
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = ""; // allow choosing the same file again
            void uploadFiles(files);
          }}
        />
      </div>

      <div role="status" aria-live="polite">
        {uploading && <p className="notice">Uploading {uploading}…</p>}
        {notices.map((notice) => (
          <p
            key={notice.id}
            className={
              notice.kind === "error" ? "notice notice-error" : "notice"
            }
          >
            {notice.text}{" "}
            <button
              type="button"
              className="link-button"
              onClick={() =>
                setNotices((cur) => cur.filter((n) => n.id !== notice.id))
              }
            >
              Dismiss
            </button>
          </p>
        ))}
      </div>

      {loadError && (
        <div className="error" role="alert">
          <p>{loadError}</p>
          <button
            type="button"
            className="button button-quiet"
            onClick={() => void load()}
          >
            Try again
          </button>
        </div>
      )}

      {docs === null && !loadError && (
        <p className="empty">Loading documents…</p>
      )}
      {docs !== null && docs.length === 0 && (
        <p className="empty">
          No documents yet. Upload a {SUPPORTED_LABEL} file to get started.
        </p>
      )}

      {docs !== null && docs.length > 0 && (
        <ul className="doc-list">
          {docs.map((doc) => {
            const open = openId === doc.id;
            return (
              <li key={doc.id} className="doc">
                <div className="doc-row">
                  <div className="doc-main">
                    <h2 className="doc-name">{doc.filename}</h2>
                    <p className="doc-meta">{describe(doc)}</p>
                    <p className={`doc-status doc-status-${doc.status}`}>
                      <span className="dot" aria-hidden="true" />
                      {STATUS_LABEL[doc.status]}
                    </p>
                    {doc.error && <p className="doc-error">{doc.error}</p>}
                  </div>

                  <div className="doc-actions">
                    {doc.status === "extracted" && (
                      <button
                        type="button"
                        className="button button-quiet"
                        aria-expanded={open}
                        aria-label={`${open ? "Hide" : "View"} extracted text of ${doc.filename}`}
                        onClick={() => setOpenId(open ? null : doc.id)}
                      >
                        {open ? "Hide text" : "View text"}
                      </button>
                    )}
                    {doc.status !== "processing" && (
                      <button
                        type="button"
                        className="button button-quiet"
                        aria-label={`${doc.status === "failed" ? "Retry" : "Re-extract"} ${doc.filename}`}
                        onClick={() => void reprocess(doc)}
                      >
                        {doc.status === "failed" ? "Retry" : "Re-extract"}
                      </button>
                    )}
                    {confirmId === doc.id ? (
                      <>
                        <button
                          type="button"
                          className="button button-danger"
                          aria-label={`Confirm delete ${doc.filename}`}
                          onClick={() => void remove(doc)}
                        >
                          Confirm delete
                        </button>
                        <button
                          type="button"
                          className="button button-quiet"
                          onClick={() => setConfirmId(null)}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="button button-quiet"
                        aria-label={`Delete ${doc.filename}`}
                        onClick={() => setConfirmId(doc.id)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>

                {open && (
                  <div className="doc-detail">
                    {detailError && <p className="doc-error">{detailError}</p>}
                    {!detail && !detailError && (
                      <p className="doc-meta">Loading…</p>
                    )}
                    {detail && detail.id === doc.id && (
                      <>
                        <dl className="facts">
                          {detail.title && (
                            <>
                              <dt>Title</dt>
                              <dd>{detail.title}</dd>
                            </>
                          )}
                          {detail.page_count !== null && (
                            <>
                              <dt>Pages</dt>
                              <dd>{detail.page_count}</dd>
                            </>
                          )}
                          <dt>Characters</dt>
                          <dd>
                            {detail.char_count?.toLocaleString("en-GB") ??
                              "n/a"}
                          </dd>
                          <dt>Segments</dt>
                          <dd>{detail.segment_count}</dd>
                        </dl>
                        <p className="doc-meta">
                          Preview of the first {detail.preview.length} of{" "}
                          {detail.segment_count} segments, as the system read
                          them:
                        </p>
                        {detail.preview.map((segment, index) => (
                          <section key={index} className="segment">
                            <h3 className="segment-label">
                              {segment.page !== null
                                ? `Page ${segment.page}`
                                : segment.section
                                  ? `Section: ${segment.section}`
                                  : `Segment ${index + 1}`}
                            </h3>
                            <pre
                              className="segment-text"
                              tabIndex={0}
                              aria-label={`Extracted text, segment ${index + 1}`}
                            >
                              {segment.text}
                            </pre>
                          </section>
                        ))}
                      </>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
