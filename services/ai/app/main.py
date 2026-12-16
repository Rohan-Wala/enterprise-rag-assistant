import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from . import chat, health
from .db import connect, run_migrations
from .documents import repository
from .documents.router import router as documents_router
from .security import require_service_token

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    applied = run_migrations()
    if applied:
        logger.warning("Applied database migrations: %s", ", ".join(applied))
    with connect() as conn:
        interrupted = repository.fail_interrupted(conn)
    if interrupted:
        logger.warning("Marked %d interrupted document(s) as failed", interrupted)
    yield


app = FastAPI(title="Enterprise RAG AI service", version="0.2.0", lifespan=lifespan)

app.include_router(health.router)
app.include_router(chat.router)
app.include_router(documents_router)


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(request: Request, exc: psycopg.OperationalError):
    logger.error("Database unavailable: %s", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "The database is unavailable."})


@app.get("/internal/ping", dependencies=[Depends(require_service_token)])
def ping() -> dict[str, bool]:
    """Proves the Next.js -> FastAPI service-token handshake works."""
    return {"pong": True}
