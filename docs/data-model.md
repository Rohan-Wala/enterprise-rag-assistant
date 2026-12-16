# Data model

Defined in [`services/ai/migrations/`](../services/ai/migrations). Every organization-owned table has `org_id`, and every query filters by it.

## documents

One row per uploaded file.

| Column | Meaning |
| --- | --- |
| `id` | UUID, also the file's storage name |
| `org_id`, `owner_id` | Tenant and uploader. Foreign keys arrive with organizations in Phase 5. |
| `filename` | Sanitized original name. Display only, never used in a path. |
| `media_type` | `pdf`, `docx`, `txt` or `md`, detected from the content, not the client |
| `size_bytes`, `sha256` | Used for display and duplicate detection |
| `storage_key` | `<org_id>/<document_id>` under the storage directory |
| `status` | `processing`, `extracted` or `failed` (Phase 3 adds `indexed`) |
| `error` | Reason shown to the user when `status = failed` |
| `title`, `page_count`, `char_count` | Metadata found during extraction |
| `created_at`, `updated_at` | Timestamps |

A unique index on `(org_id, sha256)` stops the same file being added twice to one organization. Different organizations may hold the same file.

## document_segments

The extracted text, split into pieces of at most 8,000 characters, each with its location. Phase 3 chunks and embeds these. Citations will use `page` and `section`.

| Column | Meaning |
| --- | --- |
| `document_id` | Parent document. Deleting the document deletes its segments. |
| `org_id` | Repeated here so queries never need a join to stay tenant-scoped |
| `ordinal` | Reading order within the document |
| `page` | 1-based page number (PDF only) |
| `section` | Nearest heading (DOCX and Markdown) |
| `text` | The text. Never logged. |

## Status lifecycle

```mermaid
stateDiagram-v2
    [*] --> processing: upload
    processing --> extracted: text found
    processing --> failed: unreadable, scanned, protected, too large
    failed --> processing: Retry
    extracted --> processing: Re-extract
    processing --> failed: service restarted mid-way
```
