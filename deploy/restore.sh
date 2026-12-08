#!/usr/bin/env bash
# Restore into a database. DESTRUCTIVE: replaces current data. Usage: ./restore.sh backup.dump
set -euo pipefail
[ -f "${1:-}" ] || { echo "usage: $0 backup.dump"; exit 1; }
read -p "This will REPLACE the current database. Type RESTORE to continue: " ok; [ "$ok" = RESTORE ]
docker compose stop web worker beat
docker compose exec -T db psql -U restaurantos -d postgres -c "DROP DATABASE IF EXISTS restaurantos;" -c "CREATE DATABASE restaurantos OWNER restaurantos;"
docker compose exec -T db pg_restore -U restaurantos -d restaurantos --no-owner < "$1"
docker compose start web worker beat
echo "Restore finished. Verify with: curl localhost:8000/api/health/"
