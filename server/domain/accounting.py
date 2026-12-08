"""Double-entry accounting core: immutable journal entries, idempotent posting,
reversals, fiscal period locking, and a central PostingService for business events."""
from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
import uuid

from .money import money

# Default chart of accounts (code -> (name, type)). type in asset/liability/equity/revenue/expense
DEFAULT_COA = {
    "1000": ("Cash on Hand", "asset"),
    "1010": ("Card Clearing", "asset"),
    "1200": ("Inventory", "asset"),
    "2000": ("Accounts Payable", "liability"),
    "2100": ("Sales Tax Payable", "liability"),
    "3000": ("Owner Equity", "equity"),
    "4000": ("Sales Revenue", "revenue"),
    "4100": ("Sales Discounts", "revenue"),   # contra revenue (debit normal)
    "4200": ("Sales Returns", "revenue"),     # contra revenue (debit normal)
    "5000": ("Cost of Goods Sold", "expense"),
    "5100": ("Operating Expenses", "expense"),
    "5200": ("Waste and Spoilage", "expense"),
    "5300": ("Cash Over/Short", "expense"),
}
CONTRA_REVENUE = {"4100", "4200"}
PAYMENT_ACCOUNTS = {"cash": "1000", "card": "1010"}


class AccountingError(Exception):
    pass


@dataclass(frozen=True)
class JournalLine:
    account: str
    debit: Decimal = Decimal("0.00")
    credit: Decimal = Decimal("0.00")


@dataclass(frozen=True)
class JournalEntry:
    id: str
    idempotency_key: str
    source_type: str
    source_id: str
    date: str  # ISO date YYYY-MM-DD
    lines: Tuple[JournalLine, ...]
    memo: str = ""
    reversal_of: Optional[str] = None


class Ledger:
    """In-memory reference ledger. The Django implementation persists the same rules
    inside a database transaction with unique constraints on idempotency_key."""

    def __init__(self, coa: Dict[str, Tuple[str, str]] = None):
        self.coa = dict(coa or DEFAULT_COA)
        self.entries: Dict[str, JournalEntry] = {}
        self._by_key: Dict[str, str] = {}
        self._reversed: Dict[str, str] = {}
        self.closed_through: Optional[str] = None  # dates <= this are locked

    # ---- period control ----
    def close_period(self, through_date: str) -> None:
        if self.closed_through and through_date < self.closed_through:
            raise AccountingError("cannot reopen or shrink a closed period")
        self.closed_through = through_date

    # ---- posting ----
    def post(self, idempotency_key, source_type, source_id, date, lines, memo="", reversal_of=None) -> JournalEntry:
        if idempotency_key in self._by_key:
            return self.entries[self._by_key[idempotency_key]]  # idempotent replay
        if self.closed_through and date <= self.closed_through:
            raise AccountingError(f"period closed through {self.closed_through}")
        norm: List[JournalLine] = []
        for ln in lines:
            if ln.account not in self.coa:
                raise AccountingError(f"unknown account {ln.account}")
            d, c = money(ln.debit), money(ln.credit)
            if d < 0 or c < 0:
                raise AccountingError("negative amounts are not allowed")
            if (d > 0) == (c > 0):
                raise AccountingError("each line must have exactly one of debit or credit")
            norm.append(JournalLine(ln.account, d, c))
        if len(norm) < 2:
            raise AccountingError("entry needs at least two lines")
        if sum(l.debit for l in norm) != sum(l.credit for l in norm):
            raise AccountingError("entry does not balance")
        entry = JournalEntry(str(uuid.uuid4()), idempotency_key, source_type, source_id,
                             date, tuple(norm), memo, reversal_of)
        self.entries[entry.id] = entry
        self._by_key[idempotency_key] = entry.id
        return entry

    def reverse(self, entry_id: str, date: str, reason: str = "") -> JournalEntry:
        orig = self.entries.get(entry_id)
        if orig is None:
            raise AccountingError("entry not found")
        if orig.reversal_of:
            raise AccountingError("cannot reverse a reversal entry")
        if entry_id in self._reversed:
            return self.entries[self._reversed[entry_id]]
        lines = [JournalLine(l.account, l.credit, l.debit) for l in orig.lines]
        rev = self.post(f"reversal:{entry_id}", "reversal", entry_id, date, lines,
                        memo=f"Reversal: {reason}", reversal_of=entry_id)
        self._reversed[entry_id] = rev.id
        return rev

    def delete(self, *_a, **_k):
        raise AccountingError("posted journal entries can never be deleted; post a reversal")

    # ---- reporting ----
    def balances(self) -> Dict[str, Decimal]:
        """Signed balance per account: debit - credit."""
        out: Dict[str, Decimal] = {}
        for e in self.entries.values():
            for l in e.lines:
                out[l.account] = out.get(l.account, Decimal("0.00")) + l.debit - l.credit
        return out

    def trial_balance(self):
        rows, td, tc = [], Decimal("0.00"), Decimal("0.00")
        for acct, bal in sorted(self.balances().items()):
            d, c = (bal, Decimal("0.00")) if bal >= 0 else (Decimal("0.00"), -bal)
            rows.append((acct, self.coa[acct][0], d, c))
            td += d
            tc += c
        return rows, td, tc

    def profit_and_loss(self):
        bal = self.balances()
        revenue = sum((-v for a, v in bal.items() if self.coa[a][1] == "revenue"), Decimal("0.00"))
        expenses = sum((v for a, v in bal.items() if self.coa[a][1] == "expense"), Decimal("0.00"))
        cogs = bal.get("5000", Decimal("0.00"))
        return {"net_revenue": revenue, "cogs": cogs, "gross_profit": revenue - cogs,
                "expenses": expenses, "net_income": revenue - expenses}

    def balance_sheet(self):
        bal = self.balances()
        assets = sum((v for a, v in bal.items() if self.coa[a][1] == "asset"), Decimal("0.00"))
        liab = sum((-v for a, v in bal.items() if self.coa[a][1] == "liability"), Decimal("0.00"))
        equity = sum((-v for a, v in bal.items() if self.coa[a][1] == "equity"), Decimal("0.00"))
        ni = self.profit_and_loss()["net_income"]
        return {"assets": assets, "liabilities": liab, "equity": equity + ni,
                "balanced": assets == liab + equity + ni}


class PostingService:
    """Central mapping of business events to journal entries. Callers pass the business
    document id; the idempotency key is derived so retries never double-post."""

    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    def _pay_lines(self, payments):
        lines = []
        for method, amount in payments:
            if method not in PAYMENT_ACCOUNTS:
                raise AccountingError(f"no account mapped for payment method {method}")
            lines.append(JournalLine(PAYMENT_ACCOUNTS[method], debit=money(amount)))
        return lines

    def post_sale(self, order_id, date, net, tax, discount, payments):
        """net = sales after discount (excluding tax). Revenue is recorded gross,
        discount separately, so reports show both."""
        net, tax, discount = money(net), money(tax), money(discount)
        total = net + tax
        if sum((money(a) for _, a in payments), Decimal("0.00")) != total:
            raise AccountingError("payments must equal order total")
        lines = self._pay_lines(payments)
        if discount:
            lines.append(JournalLine("4100", debit=discount))
        lines.append(JournalLine("4000", credit=net + discount))
        if tax:
            lines.append(JournalLine("2100", credit=tax))
        return self.ledger.post(f"sale:{order_id}", "order", order_id, date, lines, "Sale")

    def post_refund(self, refund_id, date, net, tax, method):
        net, tax = money(net), money(tax)
        lines = [JournalLine("4200", debit=net)]
        if tax:
            lines.append(JournalLine("2100", debit=tax))
        lines.append(JournalLine(PAYMENT_ACCOUNTS[method], credit=net + tax))
        return self.ledger.post(f"refund:{refund_id}", "refund", refund_id, date, lines, "Refund")

    def post_purchase_receipt(self, receipt_id, date, amount):
        a = money(amount)
        return self.ledger.post(f"grn:{receipt_id}", "goods_receipt", receipt_id, date,
                                [JournalLine("1200", debit=a), JournalLine("2000", credit=a)], "Goods received")

    def post_supplier_payment(self, payment_id, date, amount, method="cash"):
        a = money(amount)
        return self.ledger.post(f"supplierpay:{payment_id}", "supplier_payment", payment_id, date,
                                [JournalLine("2000", debit=a), JournalLine(PAYMENT_ACCOUNTS[method], credit=a)],
                                "Supplier payment")

    def post_consumption(self, consumption_id, date, cost, waste=False):
        c = money(cost)
        if c == 0:
            raise AccountingError("zero-cost consumption is not posted")
        debit = "5200" if waste else "5000"
        return self.ledger.post(f"consume:{consumption_id}", "stock_consumption", consumption_id, date,
                                [JournalLine(debit, debit=c), JournalLine("1200", credit=c)], "Ingredient consumption")

    def post_expense(self, expense_id, date, amount, method="cash"):
        a = money(amount)
        return self.ledger.post(f"expense:{expense_id}", "expense", expense_id, date,
                                [JournalLine("5100", debit=a), JournalLine(PAYMENT_ACCOUNTS[method], credit=a)], "Expense")

    def post_cash_variance(self, session_id, date, expected, actual):
        diff = money(actual) - money(expected)
        if diff == 0:
            return None
        if diff < 0:  # shortage
            lines = [JournalLine("5300", debit=-diff), JournalLine("1000", credit=-diff)]
        else:
            lines = [JournalLine("1000", debit=diff), JournalLine("5300", credit=diff)]
        return self.ledger.post(f"cashvar:{session_id}", "cash_session", session_id, date, lines, "Cash variance")
