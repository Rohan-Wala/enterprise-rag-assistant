# Architecture

This document describes what exists today. It grows with each phase.

## Phase 0 components

| Component | Runs as | Responsibility today |
| --- | --- | --- |
| Next.js (`apps/web`) | Host process, port 3000 | Status page. Route Handlers will hold auth, tenancy and RBAC. |
| FastAPI (`services/ai`) | Docker, port 8000 | Health endpoints and a token-protected ping. Will own parsing, embeddings, retrieval and generation. |
| PostgreSQL + pgvector | Docker, port 5432 | Database with the `vector` extension enabled. No tables yet. |
| Ollama | Docker, port 11434 | Local model runtime. |
| Redis | Docker, `queue` profile | Not started until Phase 7. |

## Trust boundaries

- The browser talks only to Next.js.
- Next.js talks to FastAPI server-to-server using `Authorization: Bearer <AI_SERVICE_TOKEN>`.
- FastAPI health endpoints are open (needed by container healthchecks). Everything else requires the token.
- All published ports are bound to `127.0.0.1`.
- From Phase 5, Next.js verifies the user session and passes tenant and user identity to FastAPI. FastAPI must never accept identity from the browser or from model output.

## Health endpoints

| Endpoint | Auth | Meaning |
| --- | --- | --- |
| `GET /health` (FastAPI) | none | Process is alive. No dependencies touched. |
| `GET /health/ready` (FastAPI) | none | Postgres + pgvector and Ollama reachable. `503` if not. A missing model is reported, not fatal. |
| `GET /internal/ping` (FastAPI) | service token | Verifies the Next.js to FastAPI handshake. |
| `GET /api/health` (Next.js) | none (dev only) | Aggregated status used by the home page. Gate or remove before public exposure. |

## Phase 1: chat endpoints

| Endpoint | Auth | Meaning |
| --- | --- | --- |
| `POST /api/chat` (Next.js) | none yet (session check arrives in Phase 5) | Validates input, forwards to FastAPI with the service token, streams the reply back. |
| `POST /v1/chat` (FastAPI) | service token | Adds the server-side system prompt, trims history to the budget, streams tokens from the model as Server-Sent Events. |

The model sits behind the `ChatModel` interface in `services/ai/app/llm/`. `OllamaChatModel` is the only implementation today. See [`phase-1-chat.md`](phase-1-chat.md) for the stream format and settings.

## Phase 2: documents

| Endpoint | Auth | Meaning |
| --- | --- | --- |
| `/api/documents...` (Next.js) | none yet (session check arrives in Phase 5) | Validates uploads, adds the service token and tenant identity, forwards to FastAPI. |
| `/v1/documents...` (FastAPI) | service token + `X-Org-Id` / `X-User-Id` | Upload, list, read, delete, reprocess. Every query is filtered by organization. |

New components: the `uploads` Docker volume (original files, keyed `<org_id>/<document_id>`), the `documents` and `document_segments` tables, and a background task that extracts text. See [`phase-2-documents.md`](phase-2-documents.md), [`data-model.md`](data-model.md) and [`decisions/0003-schema-ownership-and-migrations.md`](decisions/0003-schema-ownership-and-migrations.md).

