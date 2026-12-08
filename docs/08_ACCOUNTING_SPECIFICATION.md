# Accounting
Default chart: 1000 Cash, 1010 Card clearing, 1200 Inventory, 2000 AP, 2100 Sales tax payable, 3000 Equity, 4000 Revenue, 4100 Discounts, 4200 Returns, 5000 COGS, 5100 Opex, 5200 Waste, 5300 Cash over/short.
Rules: entries balance; one-sided positive lines (DB check constraint); unique idempotency key; immutable (model save/delete raise); reversal once per entry and never of a reversal; closed fiscal periods reject postings.
Mappings are in apps/finance/services.py and mirrored by server/domain/accounting.py, whose 10 tests were executed.
Gaps: no automatic period-close entries, no accounts receivable postings (customer balances unused), tax-inclusive pricing unsupported, opening balances must be posted manually.
