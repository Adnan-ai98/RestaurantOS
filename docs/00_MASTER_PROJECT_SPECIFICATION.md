# RestaurantOS Master Specification
Scope and stack follow the product brief (Electron/React/TS client; Django/DRF/Channels/Celery/Redis/PostgreSQL
local server; SQLite outbox per terminal). This file records decisions already implemented.

## Core invariants (enforced in server/domain, tested)
1. Money and quantities are Decimal; floats are rejected.
2. Posted journal entries are immutable; corrections are reversals (once only). Entries must balance.
3. Every posting/stock/payment operation carries a deterministic idempotency key; replays are no-ops.
4. Closed fiscal periods reject new postings.
5. Every stock movement has a source type and id. On-hand, reserved and available are distinct.
6. Consumption occurs when the kitchen marks an item ready; it converts the reservation into an on-hand decrease.
7. Order status and payment status are separate; status changes go only through the transition table.
8. Offline: a business row and its outbox event commit in one SQLite transaction. The server applies events
   idempotently by event_id and rejects stale per-device sequence numbers. Conflicts are surfaced, not overwritten.

## Order lifecycle
draft -> open -> sent_to_kitchen -> preparing -> ready -> served -> completed; cancel allowed before ready
only when no net payment exists.

## Accounting map
Sale: Dr Cash/Card, Dr Discounts; Cr Revenue (gross), Cr Tax Payable. Refund: Dr Returns, Dr Tax; Cr Cash/Card.
Purchase receipt: Dr Inventory; Cr AP. Supplier payment: Dr AP; Cr Cash. Consumption: Dr COGS; Cr Inventory.
Waste: Dr Waste; Cr Inventory. Expense: Dr Expense; Cr Cash. Cash shortage: Dr Over/Short; Cr Cash.
