# Enterprise RAG Assistant

A self-hosted, multi-tenant knowledge assistant: upload private documents, ask questions, get answers with citations. It runs entirely locally with open-source components and needs no paid AI subscription.

**Status: Phase 0 (setup).** The stack starts, every service reports its health, and Next.js can securely call the AI service. There is no chat or RAG yet. See [`docs/Project_Blueprint.docx`](docs/Project_Blueprint.docx) for the full roadmap.

## Architecture (Phase 0)

```
Browser ──► Next.js (UI + Route Handlers, on the host, :3000)
                │  server-to-server, Bearer service token
                ▼
            FastAPI AI service (Docker, :8000)
                │                    │
                ▼                    ▼
        PostgreSQL + pgvector      Ollama (local LLM)
```

Only Next.js is meant to be reached by users. FastAPI, Postgres and Ollama are bound to `127.0.0.1`. See [`docs/architecture.md`](docs/architecture.md) and [`docs/decisions/`](docs/decisions).

## Prerequisites

- Docker with the Compose plugin
- Node.js 20+ and npm
- `openssl` and `curl` (for `make init` and `make health`)
- About 10 GB of free disk, 8 GB RAM (see [`docs/hardware.md`](docs/hardware.md))

Check your machine: `make doctor`

## Quick start

```bash
make init          # creates .env and apps/web/.env.local with generated secrets
make up            # builds and starts postgres, ollama, ai
make pull-model    # downloads llama3.2:1b (~1.3 GB, first time only)
make web-install   # npm install
make web-dev       # http://localhost:3000
```

Open <http://localhost:3000>. When everything is working, the page reads **"The local stack is ready."** and every row is green.

You can also check from a terminal:

```bash
make ps       # all services should be "healthy"
make health   # readiness report from the AI service
```

## Commands

Run `make help` for the full list.

| Command                             | What it does                                                 |
| ----------------------------------- | ------------------------------------------------------------ |
| `make init`                         | Generate `.env` and `apps/web/.env.local` (never overwrites) |
| `make doctor`                       | Read-only check of RAM, disk, ports and tools                |
| `make up` / `make down`             | Start / stop the stack (data and models persist)             |
| `make logs`                         | Follow logs                                                  |
| `make pull-model MODEL=llama3.2:3b` | Download another model                                       |
| `make test-ai`                      | Run AI service tests in a local virtualenv                   |

To wipe everything, including the database and downloaded models: `docker compose down -v`.

## Configuration

| File                  | Purpose                                                                  |
| --------------------- | ------------------------------------------------------------------------ |
| `.env`                | Compose settings: database credentials, service token, model, memory cap |
| `apps/web/.env.local` | Next.js server settings: `AI_SERVICE_URL`, `AI_SERVICE_TOKEN`            |

`AI_SERVICE_TOKEN` must be identical in both files. `make init` takes care of this.

## Troubleshooting

| Symptom                                                      | Likely cause and fix                                                                                             |
| ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------- |
| `POSTGRES_PASSWORD` or `AI_SERVICE_TOKEN` error from compose | No `.env` yet. Run `make init`.                                                                                  |
| "AI service: Down" on the page                               | Stack not running (`make up`), or `AI_SERVICE_URL` is wrong in `.env.local`.                                     |
| "Service token: Down, token rejected"                        | `AI_SERVICE_TOKEN` differs between `.env` and `apps/web/.env.local`. Make them equal and restart `make web-dev`. |
| "Ollama: Needs attention"                                    | The model is not downloaded. Run `make pull-model`.                                                              |
| Port already in use                                          | Another service holds 3000, 8000, 5432 or 11434. Change the `*_PORT` values in `.env`.                           |
| Ollama container is killed                                   | It hit `OLLAMA_MEM_LIMIT`. Use a smaller model or close other apps.                                              |
| Changed the Postgres password after first start              | The volume keeps the old one. Run `docker compose down -v` and start again.                                      |

## Repository layout

```
apps/web/              Next.js: UI and server-side API (Route Handlers)
services/ai/           FastAPI: RAG and model service (internal only)
packages/shared/       Shared contracts (later)
infra/docker/          Container assets (Postgres init scripts)
infra/observability/   Tracing and dashboards (later)
docs/                  Architecture, decisions, hardware notes, blueprint
scripts/               init-env.sh, doctor.sh
```

## Roadmap

- [x] Phase 0: Setup, Compose, health checks
- [x] Phase 1: LLM chat (streaming)
- [x] Phase 2: Document upload and extraction
- [ ] Phase 3: Embeddings and vector search
- [ ] Phase 4: Basic RAG with citations
- [ ] Phase 5: Tenancy, roles and permissions
- [ ] Phases 6-11: Advanced retrieval, async processing, evaluation, agents, MCP, packaging
