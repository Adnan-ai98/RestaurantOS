#!/usr/bin/env bash
# Generates the Django migration files inside Docker and writes them to ../server/apps/*/migrations (bind mount).
# Normally not needed: the web container does this automatically on first start if they are missing.
set -euo pipefail
cd "$(dirname "$0")"
docker compose run --rm --no-deps -e ROLE=tools --entrypoint "" web \
  python manage.py makemigrations identity tenancy menu inventory sales finance syncapp
ls ../server/apps/*/migrations/0001_*.py
