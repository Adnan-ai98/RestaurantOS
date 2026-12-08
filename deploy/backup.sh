#!/usr/bin/env bash
# Manual backup + verification. Usage: ./backup.sh [outdir]
set -euo pipefail
OUT="${1:-./backups}"; mkdir -p "$OUT"; F="$OUT/restaurantos-$(date +%Y%m%d-%H%M%S).dump"
docker compose exec -T db pg_dump -U restaurantos -Fc restaurantos > "$F"
pg_restore --list "$F" >/dev/null 2>&1 || docker compose exec -T db pg_restore --list < "$F" >/dev/null
echo "Backup OK and verified: $F"
