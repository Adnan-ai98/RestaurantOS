# Business rules (as implemented)
- Prices are server-authoritative; client totals are only compared and conflicts reported.
- One active order per table (DB partial unique constraint). Table transfer requires an empty target. Merge only unsent, unpaid orders; requires tables.merge.
- Items can only be added while draft/open. Modifier min/max enforced. Branch availability override enforced.
- Sending to kitchen reserves recipe ingredients (fails when insufficient). Marking a ticket ready releases the reservation and consumes stock and posts COGS at weighted-average cost.
- Cancel blocked while net payments exist; refund first. Completion requires full payment.
- Payments idempotent on operation_id; card requires a provider/terminal reference (no real authorization is performed by this software).
- Sale is posted to the ledger when the order becomes fully paid. Refunds post Dr Returns/Tax, Cr cash/card.
- Purchase orders: creator cannot approve; receipts may be partial; receipt posts Dr Inventory / Cr AP. Expenses: creator cannot approve; approval posts the entry.
- Cash sessions: one open per terminal; close computes expected cash; variance above 5.00 needs cash.approve_variance; closed sessions cannot change.
- Delivery: driver must be an available driver of the same branch; zone minimum order enforced; failure/delivery frees the driver.
Known gap: expected-cash uses payments linked to the session at payment time; payments taken with no open session are not counted.
