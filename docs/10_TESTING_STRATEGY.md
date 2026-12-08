# Testing — what exists and what was run
| Suite | Location | Command | Executed? |
|---|---|---|---|
| Domain rules (accounting, inventory, orders, sync) | server/tests/test_*.py | python3 -m unittest discover -s tests -t . | YES, 29 passed |
| Electron layer (SQLite outbox, ESC/POS, TCP printer) | desktop/test/electron.test.js | npm run test:electron | YES, 8 passed (node:sqlite) |
| Django API/permission/tenancy/sync tests | server/django_tests/test_api.py | pytest | NO - Django unavailable in authoring sandbox |
| Frontend unit tests | desktop/src/lib/lib.test.ts | npm test | NO - packages unavailable; TS syntax check only (24 files, 0 errors) |
| API workflow tests | server/django_tests/test_workflows.py | pytest | NO - written, not executed |
| E2E | desktop/e2e/workflows.spec.ts | npm run e2e | NO - written (API-driven scenarios 1-19 + UI smoke); scenarios 20-22 are marked skipped (need packaged Electron / disposable stack) |
| Failure drills | deploy/chaos.sh | manual | NO - written, not executed |
| PDF export | apps/finance/pdf.py | - | Rendered once manually (valid %PDF output); no automated test |
Not written: automated concurrency tests, Electron _electron.launch integration tests.
