import os
import uuid

import pytest

# Must be set before app.config.get_settings() is first called.
os.environ["AI_SERVICE_TOKEN"] = "test-token"

from app.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Every test writes uploads into its own temporary directory, never into ./storage."""
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def db(monkeypatch):
    """A throwaway schema in the compose Postgres, with all migrations applied.

    Skipped when no database is reachable. `make test-ai` sets TEST_DATABASE_URL from .env.
    """
    import psycopg

    from app.db import run_migrations

    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.skip("TEST_DATABASE_URL is not set. Run `make test-ai` with the stack running.")
    try:
        admin = psycopg.connect(base, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"Postgres is not reachable ({type(exc).__name__}). Run `make up` first.")

    schema = f"t_{uuid.uuid4().hex[:12]}"
    admin.execute(f"CREATE SCHEMA {schema}")
    separator = "&" if "?" in base else "?"
    url = f"{base}{separator}options=-csearch_path%3D{schema}"

    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    run_migrations()
    try:
        yield url
    finally:
        get_settings.cache_clear()
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()
