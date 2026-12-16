import logging
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .config import get_settings

logger = logging.getLogger(__name__)

# /srv/migrations in the container, services/ai/migrations on the host.
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

# Arbitrary constant: serializes concurrent migration runs (for example on a hot reload).
_MIGRATION_LOCK_ID = 727274


def connect(database_url: str | None = None) -> psycopg.Connection:
    """Open a connection. Use as `with connect() as conn:` (commits on success, closes always)."""
    return psycopg.connect(
        database_url or get_settings().database_url, row_factory=dict_row, connect_timeout=5
    )


def run_migrations(database_url: str | None = None, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending *.sql files in filename order, all in one transaction. Returns what ran."""
    files = sorted(directory.glob("*.sql"))
    applied_now: list[str] = []

    with connect(database_url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_MIGRATION_LOCK_ID,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}

        for file in files:
            if file.stem in done:
                continue
            logger.info("Applying migration %s", file.name)
            conn.execute(file.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (file.stem,))
            applied_now.append(file.stem)

    return applied_now
