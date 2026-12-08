# Product requirements
Target: Windows 10/11 desktop POS for restaurants and cafes, English UI, local-server deployment, offline-capable terminals.
Modules and where they live (implemented = code exists; "unverified" = never executed, see STATUS.md):
| Module | Backend | Desktop UI |
|---|---|---|
| Auth, roles, audit | apps/identity | Login, Setup, Settings > Users |
| Orgs, branches, terminals, tables | apps/tenancy | Tables, Settings |
| Menu, variants, modifiers, branch prices | apps/menu | Menu |
| Recipes, ingredients, stock ledger | apps/inventory | Inventory |
| Purchasing, receipts, supplier payments | apps/inventory | Purchasing |
| Orders, payments, refunds, kitchen, cash, delivery, employees | apps/sales | POS, Orders, Kitchen, Cash, Delivery, Employees |
| Accounting, expenses, dashboard, reports | apps/finance | Dashboard, Accounting, Expenses, Reports |
| Offline sync | apps/syncapp + desktop/electron | Sync badge |
Added in the second build pass (written, not yet executed): split-bill UI with item-level payment allocation, reservations (with overlap rejection), shift schedule + clock-in/out,
loyalty points on full payment (1 point per whole currency unit), customer purchase history endpoint, PDF export (sales, trial balance), expiring-batch report, one-time password reset by managers,
terminal registration with device secret (hash stored, required for sync), dark-mode toggle, barcode scanner (keyboard wedge, SKU match), customer-facing display window.
Still not implemented: customer balances/credit, loyalty redemption, expense attachment upload (path string only), drag-and-drop floor-plan editor, product image upload, tax-inclusive pricing,
automatic conflict *resolution* UI (conflicts are reported and parked), accounts receivable, customer history screen (endpoint exists), FIFO per-batch depletion.
