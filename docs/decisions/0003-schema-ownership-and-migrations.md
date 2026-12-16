# 0003: The AI service owns the schema; migrations are plain SQL

Status: accepted

## Context

Phase 2 is the first phase with application tables. Two services could touch PostgreSQL (Next.js and FastAPI), and a migration tool has to be chosen.

## Decision

- FastAPI owns the `documents` and `document_segments` tables and, later, chunks and embeddings. Retrieval needs those tables next to pgvector queries, and extraction writes them.
- Next.js does not connect to the database in Phases 2 to 4. It talks to FastAPI only.
- Migrations are numbered `.sql` files in `services/ai/migrations/`. They are applied at startup in one transaction, under an advisory lock, and recorded in `schema_migrations`. There is no ORM and no migration framework.
- Every table that holds organization data has an `org_id` column, and every repository function takes `org_id` and filters by it.

## Consequences

- One migration mechanism, no second toolchain to learn or break, and the SQL is visible in code review.
- No automatic rollback. A mistake is fixed with a new migration.
- Adding a migration needs `make up` so the file is copied into the image.
- Phase 5 adds users, organizations and memberships. It will need a decision about where login and session tables live. The likely choice is the same migration folder, with Next.js reading them through the AI service or a small shared module. Revisit then.
