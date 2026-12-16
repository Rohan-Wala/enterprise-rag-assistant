#!/usr/bin/env bash
# Prints a host-side connection URL for the compose Postgres, built from .env.
# Prints nothing if .env is missing; database tests are then skipped.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || exit 0
get() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true; }
user=$(get POSTGRES_USER); password=$(get POSTGRES_PASSWORD); db=$(get POSTGRES_DB); port=$(get POSTGRES_PORT)
echo "postgresql://${user:-rag}:${password}@localhost:${port:-5432}/${db:-rag}"
