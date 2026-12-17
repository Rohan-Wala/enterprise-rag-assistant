# Phase 2: document upload and text extraction

Upload PDF, DOCX, TXT and Markdown files, extract their text with page or section locations, and track processing status. Nothing is embedded or searchable yet (Phase 3).

## API

Browser calls go to Next.js (`/api/documents...`). Next.js adds the service token and the tenant identity and forwards to FastAPI.

| Method and path | Result |
| --- | --- |
| `POST /v1/documents` (multipart field `file`) | `202` with the document (status `processing`). Extraction continues in the background. |
| `GET /v1/documents` | The organization's documents, newest first |
| `GET /v1/documents/{id}` | One document plus `segment_count` and a short text preview |
| `POST /v1/documents/{id}/reprocess` | `202`. Re-runs extraction on the stored file. |
| `DELETE /v1/documents/{id}` | `204`. Removes the row, its segments and the stored file. |

Errors: `400` empty file, `404` not found (also for another organization's document), `409` duplicate or already processing, `413` too large, `415` unsupported or mismatched type, `422` malformed request, `503` database unavailable.

## How an upload is handled

1. **Next.js** rejects empty, oversized and wrong-extension files immediately.
2. **FastAPI** streams the body to disk under `<org_id>/<document_id>` while counting bytes and computing SHA-256. The user's filename is never part of a path.
3. The **content is checked against the extension**: `%PDF-` header for PDFs, a ZIP containing `word/document.xml` for DOCX (with entry-count and unpacked-size limits against zip bombs), UTF-8 without NUL bytes for text.
4. A row is inserted with status `processing`. A duplicate in the same organization is refused and the file removed.
5. A **background task** extracts the text and stores segments, or records a failure reason. It never raises: every problem becomes a visible status.
6. At startup, any document still `processing` is marked `failed` ("interrupted by a restart"), because its worker died with the process.

## Extraction

| Type | Method | Location metadata |
| --- | --- | --- |
| PDF | `pypdf`, page by page | page number |
| DOCX | `python-docx`: paragraphs, headings, tables in order | nearest heading |
| Markdown | Heading-based sections, ignoring `#` inside code fences | heading |
| TXT | Paragraph-based pieces | none |

Failures are reported in plain language: scanned PDF (no text layer, OCR is not supported), password-protected PDF, damaged file, too many pages, too much text, not UTF-8.

PDF encryption: many PDFs are "encrypted" only to set permissions (no copying, no editing) and open without a password. These are read using the empty password, which needs the `cryptography` package (pinned in `requirements.txt`). The permission flags themselves are **not enforced**, so only upload documents you are allowed to index. A PDF that needs a real password fails with "password-protected".

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `MAX_UPLOAD_MB` | `20` | Largest upload. Keep `apps/web/lib/upload-rules.ts` equal. |
| `STORAGE_DIR` (container) | `/data/storage` | Upload directory, a Docker volume named `uploads` |
| `max_pdf_pages` (code default) | `500` | Page limit |
| `max_extracted_chars` (code default) | `5,000,000` | Text size limit |

## Security notes

- Tenant isolation: every query filters by `org_id`. Another organization's document answers `404`. Tests cover list, read, delete, reprocess and background processing across two organizations.
- Until Phase 5, Next.js sends one fixed development identity (`apps/web/lib/identity.ts`). The browser cannot set identity headers.
- Extracted text is never written to logs.
- Not done yet: malware scanning, OCR, per-document permissions inside an organization, a download endpoint for original files.

## Phase 2 is done when

- [ ] `make test-ai` passes with Postgres running (database tests are skipped, not failed, without it)
- [ ] Upload a normal PDF, a multi-page PDF, a DOCX with headings and a table, a Markdown file and a TXT file. Each reaches "Text extracted", and **View text** matches the original.
- [ ] A scanned or image-only PDF fails with a message mentioning OCR
- [ ] A password-protected PDF fails with a message saying so
- [ ] A renamed file (for example a `.png` renamed to `.pdf`) is refused
- [ ] A file over 20 MB is refused
- [ ] Uploading the same file twice is refused with the original's name
- [ ] Delete removes the document from the list. The file also disappears from the `uploads` volume.
- [ ] You have noted, for your real PDFs, how long extraction took and where text quality was poor (multi-column layouts and tables are the usual weak spots)

## Known limitations

- **Image-only PDFs fail.** A PDF whose pages are pictures has no text to read and needs OCR, which is not built. This includes PDFs made by "printing" another PDF to PDF from a browser's viewer, which often rasterizes every page. Upload the original file instead.
- **Table structure is flattened.** `pypdf` keeps reading order and every number, one table row per line, but loses the grid. Column headers end up on their own lines, and empty cells disappear, so a row such as `Staff costs (200,000) (150,000)` no longer says which year each figure belongs to. Retrieval can still find these rows. Answers that depend on the column are the risk, and Phase 6 evaluation should include table questions.
- `pypdf` reads text in content-stream order. Multi-column pages, tables and unusual fonts can come out in the wrong order or with odd spacing. Phase 6 evaluation will show whether this matters.
- Processing is a background task inside the API process, not a queue. Phase 7 moves it to a worker with retries.
- Extraction cannot be cancelled once started.
- Docker volumes keep their contents between runs. `docker compose down -v` resets everything, including the database, uploads and downloaded models.
