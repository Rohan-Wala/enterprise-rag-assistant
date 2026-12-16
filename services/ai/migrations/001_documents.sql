-- Documents and their extracted text.
-- Every row carries org_id. Every query in the application filters by it.
-- (Organizations and users get their own tables in Phase 5; foreign keys are added then.)

CREATE TABLE documents (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      uuid NOT NULL,
    owner_id    uuid NOT NULL,
    filename    text NOT NULL,
    media_type  text NOT NULL CHECK (media_type IN ('pdf', 'docx', 'txt', 'md')),
    size_bytes  bigint NOT NULL CHECK (size_bytes > 0),
    sha256      text NOT NULL,
    storage_key text NOT NULL,
    status      text NOT NULL CHECK (status IN ('processing', 'extracted', 'failed')),
    error       text,
    title       text,
    page_count  integer,
    char_count  integer,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX documents_org_created_idx ON documents (org_id, created_at DESC);

-- The same file cannot be uploaded twice into one organization.
CREATE UNIQUE INDEX documents_org_sha256_key ON documents (org_id, sha256);

CREATE TABLE document_segments (
    id          bigserial PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    org_id      uuid NOT NULL,
    ordinal     integer NOT NULL,
    page        integer,
    section     text,
    text        text NOT NULL,
    UNIQUE (document_id, ordinal)
);

CREATE INDEX document_segments_org_doc_idx ON document_segments (org_id, document_id, ordinal);
