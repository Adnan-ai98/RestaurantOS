#!/bin/sh
# ROLE=web (default): create migrations if the repo has none, apply them, start the ASGI server.
# Any other ROLE (worker, beat): just exec the given command.
set -e
APPS="identity tenancy menu inventory sales finance syncapp"
if [ "${ROLE:-web}" = "web" ]; then
  missing=0
  for a in $APPS; do ls apps/$a/migrations/0001_*.py >/dev/null 2>&1 || missing=1; done
  if [ "$missing" = "1" ]; then
    echo ">> No migrations found. Generating them now (they are written to ./server/apps/*/migrations on the host - commit them)."
    python manage.py makemigrations $APPS --noinput
  fi
  python manage.py migrate --noinput
  # Optional demo data, only into an EMPTY database (set SEED_DEMO=1 in deploy/.env; leave 0 for a real restaurant)
  if [ "${SEED_DEMO:-0}" = "1" ]; then
    echo ">> SEED_DEMO=1: loading demo data if the database is empty"
    python manage.py seed_demo --if-empty ${DEMO_PASSWORD:+--password "$DEMO_PASSWORD"}
  fi
  exec daphne -b 0.0.0.0 -p 8000 config.asgi:application
fi
exec "$@"
