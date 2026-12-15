from fastapi import Depends, FastAPI

from . import chat, health
from .security import require_service_token

app = FastAPI(title="Enterprise RAG AI service", version="0.1.0")

app.include_router(health.router)
app.include_router(chat.router)


@app.get("/internal/ping", dependencies=[Depends(require_service_token)])
def ping() -> dict[str, bool]:
    """Proves the Next.js -> FastAPI service-token handshake works."""
    return {"pong": True}
