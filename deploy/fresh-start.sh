#!/usr/bin/env bash
# DELETES all RestaurantOS containers, volumes (database!) and local images, then rebuilds and starts clean.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || { echo "Create deploy/.env first (copy .env.example)"; exit 1; }
docker compose down -v --remove-orphans --rmi local
docker compose up -d --build
echo "Waiting for the API (first start generates migrations and loads demo data; can take 1-3 minutes)..."
until curl -sf http://localhost:8000/api/health/ >/dev/null; do sleep 5; done
echo "Ready: UI http://localhost:8080"
