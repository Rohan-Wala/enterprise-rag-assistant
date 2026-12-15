# 0001: Next.js serves the application API (no separate NestJS service)

Status: accepted

## Context

The original plan had Next.js for the UI, NestJS for the application API and FastAPI for AI work. That is three runtimes and two Node services for a solo developer on an 8 GB machine.

## Decision

Next.js serves both the UI and the application API through Route Handlers. FastAPI stays as a separate internal service for AI work.

## Consequences

- One fewer service to run, test and document.
- Auth, tenancy and RBAC logic must live in server-only modules (`import "server-only"`), never in client components.
- FastAPI is never exposed to the browser. Next.js calls it with a service token.
- Long-running work, such as the BullMQ ingestion worker (Phase 7), runs as a separate Node process in the same repo and not inside request handlers.
- If the API outgrows Route Handlers, extracting it into its own service later is possible because the logic lives in separate server-only modules.
