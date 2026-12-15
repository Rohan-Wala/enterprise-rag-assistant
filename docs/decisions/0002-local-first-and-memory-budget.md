# 0002: Local-first stack with an 8 GB memory budget

Status: accepted

## Context

Development machine: Intel Core i3-8100 (4 threads), 8 GB RAM, Intel UHD 630 (no usable GPU for inference).

## Decision

- Run models locally with Ollama on CPU. Develop with `llama3.2:1b`; use `llama3.2:3b` for demos and evaluation.
- Run Postgres, Ollama and FastAPI in Docker with per-container memory limits. Run Next.js on the host.
- Do not start Redis, observability tooling or extra services until the phase that needs them.
- Keep the generation model behind an interface so an optional hosted free-tier API can be added without touching callers. Ollama remains the default.

## Consequences

- Generation will be slow. Streaming is required for a usable UI.
- Small models follow "answer only from context" less reliably. Evaluation will measure retrieval automatically and review answers manually.
