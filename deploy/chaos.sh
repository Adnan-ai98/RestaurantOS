#!/usr/bin/env bash
# Failure drills against a DISPOSABLE stack. Each step prints what to verify. Not executed in the authoring environment.
set -uo pipefail
echo "1) Redis restart: kitchen WebSocket should reconnect; REST keeps working."; docker compose restart redis; sleep 5; curl -sf localhost:8000/api/health/ && echo " health ok"
echo "2) Server restart: terminals keep queueing, then flush with no duplicates."; docker compose restart web; sleep 8; curl -sf localhost:8000/api/health/ && echo " health ok"
echo "3) Database restart: requests fail then recover."; docker compose restart db; sleep 10; curl -sf localhost:8000/api/health/ && echo " health ok"
echo "4) Network cut: docker compose pause web (terminal shows Offline + pending), then unpause and watch Sync status drain."; docker compose pause web; sleep 20; docker compose unpause web
echo "5) Duplicate event: replay the same POST /api/v1/sync/events/ body twice; second response must be duplicate_acked."
echo "6) Backup/restore drill: ./backup.sh && ./restore.sh <file>; then verify /api/health/ and the trial balance."
