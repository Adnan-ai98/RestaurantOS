# API (base /api/v1, Token auth). Key endpoints
Auth: POST auth/setup/ (once), auth/login/, auth/logout/, auth/change-password/, GET auth/setup-status/
CRUD (tenant+branch scoped, permission-checked): branches, terminals, dining-areas, tables, reservations, categories, kitchen-stations, menu-items, variants,
modifier-groups, modifiers, branch-menu, units, ingredients, recipes, recipe-lines, suppliers, customers, customer-addresses, employees, shifts, attendance,
delivery-zones, accounts, fiscal-periods, expense-categories, expenses, roles, users, audit-logs(read)
Orders: POST orders/ ; POST orders/{id}/transition|pay|refund|move-table|merge|resume ; GET orders/{id}/receipt
Kitchen: GET kitchen-tickets/?active=true ; POST kitchen-tickets/{id}/advance ; GET kitchen-tickets/performance ; WS /ws/kitchen/{branch}/?token=
Cash: cash-sessions (POST open) ; POST cash-sessions/{id}/close|movement
Delivery: deliveries ; POST deliveries/{id}/assign|progress ; GET deliveries/driver-performance
Inventory: GET stock-movements/ (read-only), /balances, /valuation ; POST stock/adjust|waste|transfer
Purchasing: purchase-orders ; POST {id}/submit|approve|receive ; supplier-payments (+/balances)
Accounting: journal-entries (GET, POST manual) ; POST journal-entries/{id}/reverse ; POST accounting/close-period
Reports: reports/dashboard|trial-balance|profit-loss|balance-sheet|cash-flow|accounts-payable|tax, reports/sales.csv
Sync: POST sync/events/ ; GET sync/bootstrap/?terminal= ; GET sync/status/
Health: GET /api/health/
No machine-readable OpenAPI file has been generated (needs drf-spectacular installed and run); this page is the current contract.
