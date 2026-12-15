# Phase 1: streaming chat

A plain chat with the local model. No documents and no retrieval yet (Phases 2 to 4).

## Request path

```
Browser /chat ──POST /api/chat──► Next.js Route Handler ──POST /v1/chat + Bearer token──► FastAPI ──POST /api/chat──► Ollama
        ◄────────── text/event-stream, passed through unchanged ◄──────────────────────────◄─────── NDJSON stream
```

- The browser sends only `user` and `assistant` turns. The system prompt is added by FastAPI, so a client cannot inject instructions by claiming to be the system.
- Next.js validates the request first (1 to 40 messages, 4000 characters each, last one from the user), then forwards it with the service token.
- Pressing **Stop** aborts the browser request. Next.js aborts its upstream fetch, FastAPI's generator is cancelled, the HTTP stream to Ollama closes and generation stops.

## Stream format

Server-Sent Events framing with one JSON object per `data:` line:

```
data: {"type":"token","text":"Hel"}

data: {"type":"token","text":"lo"}

data: {"type":"done","stats":{"ttft_ms":900,"total_ms":2500,"load_ms":0,"prompt_tokens":30,"completion_tokens":12,"tokens_per_second":7.5}}
```

A failure after the stream has started arrives as `{"type":"error","message":"..."}`. Messages are written for end users and never include internals.

`ttft_ms` is measured by the AI service (request start to first token). `tokens_per_second` comes from Ollama's own generation timing.

## Settings

| Variable | Default | Effect |
| --- | --- | --- |
| `OLLAMA_MODEL` | `llama3.2:1b` | Model used for chat |
| `OLLAMA_NUM_CTX` | `2048` | Context window in tokens. Higher costs RAM and CPU prompt time. |
| `OLLAMA_REQUEST_TIMEOUT` | `120` | Seconds to wait for each chunk. The first chunk includes model loading. |
| `chat_max_input_chars` (code default) | `6000` | History budget, about 4 characters per token. Oldest turns are dropped first. |
| `chat_default_max_tokens` (code default) | `512` | Reply length cap |

After changing `.env`, run `make up` so the container is recreated.

## Measuring performance

```bash
make bench                              # 1 warm-up + 3 measured runs
make bench ARGS="--runs 5 --max-tokens 300"
```

Paste the printed row into `docs/hardware.md`. Get peak RAM from `docker stats --no-stream` while a reply is generating. Repeat with `OLLAMA_MODEL=llama3.2:3b` for a second row.

## Known limitations

- Replies are shown as plain text. Markdown (lists, code blocks) is not rendered yet. Adding it needs a sanitizing renderer.
- Conversations live in the browser tab only. Persistence arrives with tenancy (Phase 5).
- History trimming counts characters, not tokens, so it is approximate.
- A 1B model is fast but often wrong. Do not judge the project's quality by its answers yet; retrieval in Phase 4 is what grounds them.

## Phase 1 is done when

- [ ] `make test-ai` passes
- [ ] `/chat` shows text appearing progressively, not all at once
- [ ] **Stop** ends generation (CPU use drops in `docker stats`)
- [ ] `docker compose stop ollama` then sending a message shows a readable error with **Try again**
- [ ] A model that is not installed produces "Run: make pull-model"
- [ ] `make bench` numbers are recorded in `docs/hardware.md`
