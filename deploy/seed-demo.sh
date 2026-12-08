#!/usr/bin/env bash
# Loads demo data into your existing organization (or creates "Demo Bistro" if none). Safe to run once; refuses to run twice.
set -euo pipefail
cd "$(dirname "$0")"
docker compose exec web python manage.py seed_demo "$@"
