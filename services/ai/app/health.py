import logging
import time
from typing import Any

import httpx
import psycopg
from fastapi import APIRouter, Depends, Response

from .config import Settings, get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])

CHECK_TIMEOUT_SECONDS = 3


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def check_database(settings: Settings) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        with psycopg.connect(settings.database_url, connect_timeout=CHECK_TIMEOUT_SECONDS) as conn:
            row = conn.execute(
                "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
            ).fetchone()
    except Exception as exc:  # report the type only; details go to the log
        logger.warning("Database check failed: %s", exc)
        return {"ok": False, "error": f"Cannot connect ({type(exc).__name__})"}

    if row is None:
        return {"ok": False, "error": "pgvector extension is not installed"}
    return {"ok": True, "pgvector": row[0], "latency_ms": _elapsed_ms(started)}


def check_ollama(settings: Settings) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=CHECK_TIMEOUT_SECONDS) as client:
            response = client.get(f"{settings.ollama_base_url}/api/tags")
            response.raise_for_status()
            installed = {m.get("name") for m in response.json().get("models", [])}
    except Exception as exc:
        logger.warning("Ollama check failed: %s", exc)
        return {"ok": False, "error": f"Cannot reach Ollama ({type(exc).__name__})"}

    model = settings.ollama_model
    available = model in installed or f"{model}:latest" in installed
    return {
        "ok": True,
        "model": model,
        "model_available": available,
        "latency_ms": _elapsed_ms(started),
    }


@router.get("/health")
def liveness() -> dict[str, str]:
    """Process is up. Used by the container healthcheck; touches no dependencies."""
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(response: Response, settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """Dependencies are reachable. A missing model is reported but does not fail readiness."""
    database = check_database(settings)
    ollama = check_ollama(settings)
    ready = database["ok"] and ollama["ok"]
    if not ready:
        response.status_code = 503
    return {"status": "ready" if ready else "not_ready", "database": database, "ollama": ollama}
