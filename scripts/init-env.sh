#!/usr/bin/env bash
# Creates .env and apps/web/.env.local with generated secrets. Never overwrites existing files.
set -euo pipefail
cd "$(dirname "$0")/.."

command -v openssl >/dev/null || { echo "openssl is required to generate secrets." >&2; exit 1; }

if [ -e .env ]; then
  echo ".env already exists; leaving it untouched."
else
  pw=$(openssl rand -hex 16)
  token=$(openssl rand -hex 32)
  sed -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${pw}|" \
      -e "s|^AI_SERVICE_TOKEN=.*|AI_SERVICE_TOKEN=${token}|" .env.example > .env
  chmod 600 .env
  echo "Created .env with generated secrets."
fi

if [ -e apps/web/.env.local ]; then
  echo "apps/web/.env.local already exists; leaving it untouched."
else
  token=$(grep '^AI_SERVICE_TOKEN=' .env | cut -d= -f2-)
  sed -e "s|^AI_SERVICE_TOKEN=.*|AI_SERVICE_TOKEN=${token}|" apps/web/.env.example > apps/web/.env.local
  chmod 600 apps/web/.env.local
  echo "Created apps/web/.env.local."
fi
