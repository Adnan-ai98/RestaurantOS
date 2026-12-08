# Build status (honest ledger)

## Implemented AND executed
- 29 Python unittest tests (domain rules) and 8 Node tests (SQLite outbox, ESC/POS, TCP printer): all passing
- All 24 frontend TS/TSX files pass a syntax-only check (not a type check)

### Domain modules covered by the executed Python tests
- server/domain/money.py: Decimal-only money/quantity helpers (floats rejected)
- server/domain/accounting.py: double-entry ledger, immutable entries, idempotent posting, reversals,
  period locking, PostingService (sale, split payments, refund, purchase, supplier payment,
  consumption/waste, expense, cash variance), trial balance, P&L, balance sheet
- server/domain/inventory.py: append-only stock ledger, reserve/consume/release/reverse, waste,
  transfers, unit conversion, weighted-average valuation, mandatory source references
- server/domain/orders.py: order state machine, separate payment status, idempotent payments, refunds, split bills
- server/domain/sync.py: SQLite durable outbox (atomic business write + event), exponential backoff,
  restart recovery, idempotent server ingestion, per-device sequence cursor, conflict handling

## Written but NEVER EXECUTED (high risk of bugs)
Django project (apps/*: models, services, APIs, websocket consumer, sync endpoint), pytest suite (server/django_tests/test_api.py), Dockerfile/compose/backup scripts,
Electron main process wiring (better-sqlite3, IPC), the whole React app (POS, Kitchen, Tables, Orders, Inventory, Purchasing, Cash, Delivery, Accounting, Dashboard, Settings) and Vitest tests.
Django MIGRATIONS are not generated.

## Added in pass two (all written, only PDF render + syntax checked)
Split-bill (API + UI), reservations with overlap check, shifts/attendance/clock, loyalty accrual, customer history endpoint, PDF export (ReportLab render verified once),
expiring-batch report, manager password reset, terminal device secrets, dark mode, barcode input, customer display window, API workflow tests (django_tests/test_workflows.py),
Playwright workflows (e2e/workflows.spec.ts), failure drills (deploy/chaos.sh), docs/openapi.yaml (hand-written).

## Pass three fixes
CORS middleware (cause of 'Failed to fetch' on first-run setup), public auth endpoints ignore stale tokens, anonymous requests get 401 instead of a crash,
frontend added to Docker Compose (nginx + proxy), web container auto-generates and applies migrations, make-migrations.sh. Static checks run: no undefined names, no unresolved imports, no bad model references (Django itself still never run).

## Pass four
`manage.py seed_demo` (+ deploy/seed-demo.sh): loads demo data through the real services (menu, recipes, stock via approved POs, staff per role, tables, customers, a week of paid orders, live kitchen/delivery orders). Written and statically checked, never executed.
docs/13_HOW_TO_USE.md explains the workflows.

## NOT built
Windows installer binary (needs npm + Windows), Django migrations (need Django), FIFO batch depletion, loyalty redemption, customer balances, floor-plan drag editor, product image upload,
tax-inclusive pricing, conflict-resolution UI, automated Electron integration tests, scenarios 20-22 of the E2E suite (marked skipped with reasons).

## Cannot be verified in the current sandbox
No network: Django, DRF, PostgreSQL, Redis, npm packages cannot be installed. Python here is 3.12 (spec says 3.13).
Therefore Django tests, Vitest, Playwright, Vite build, Electron Builder and the Windows installer
cannot run here. Printer/cash-drawer hardware cannot be tested.

## Next phases
1. Django apps (identity, tenancy, menu, orders, inventory, accounting, sync) wrapping domain/ modules
2. React design system + POS/KDS/floor plan/dashboard
3. Electron main process, secure IPC, SQLite integration, printing
4. Docker Compose, backup/restore, docs, E2E
