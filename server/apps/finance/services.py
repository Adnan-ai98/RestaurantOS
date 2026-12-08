"""Central posting service for the Django app. Mirrors server/domain/accounting.py (tested) with DB
persistence: every posting is atomic and idempotent (unique idempotency_key), balanced, and period-checked."""
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction, IntegrityError
from django.db.models import Sum
from rest_framework.exceptions import ValidationError

from .models import Account, JournalEntry, JournalLine, FiscalPeriod

C = Decimal("0.01")
COA = {"1000": ("Cash on Hand", "asset"), "1010": ("Card Clearing", "asset"), "1200": ("Inventory", "asset"),
       "2000": ("Accounts Payable", "liability"), "2100": ("Sales Tax Payable", "liability"),
       "3000": ("Owner Equity", "equity"), "4000": ("Sales Revenue", "revenue"), "4100": ("Sales Discounts", "revenue"),
       "4200": ("Sales Returns", "revenue"), "5000": ("Cost of Goods Sold", "expense"),
       "5100": ("Operating Expenses", "expense"), "5200": ("Waste and Spoilage", "expense"),
       "5300": ("Cash Over/Short", "expense")}
PAY_ACCT = {"cash": "1000", "card": "1010"}


def m(v):
    return Decimal(str(v)).quantize(C, rounding=ROUND_HALF_UP)


def seed_chart_of_accounts(org):
    for code, (name, typ) in COA.items():
        Account.objects.get_or_create(organization=org, code=code, defaults={"name": name, "type": typ})


@transaction.atomic
def post(org, key, source_type, source_id, date, lines, memo="", branch=None, reversal_of=None):
    """lines: [(account_code, debit, credit)]"""
    existing = JournalEntry.objects.filter(idempotency_key=key).first()
    if existing:
        return existing
    if FiscalPeriod.objects.filter(organization=org, closed=True, start__lte=date, end__gte=date).exists():
        raise ValidationError("fiscal period is closed")
    norm = [(c, m(d), m(cr)) for c, d, cr in lines]
    if any(d < 0 or cr < 0 or (d > 0) == (cr > 0) for _, d, cr in norm):
        raise ValidationError("each line needs exactly one positive side")
    if sum(d for _, d, _ in norm) != sum(cr for _, _, cr in norm):
        raise ValidationError("journal entry does not balance")
    accts = {a.code: a for a in Account.objects.filter(organization=org, code__in={c for c, _, _ in norm})}
    try:
        e = JournalEntry.objects.create(organization=org, branch=branch, date=date, memo=memo, source_type=source_type,
                                        source_id=str(source_id), idempotency_key=key, reversal_of=reversal_of)
    except IntegrityError:  # concurrent duplicate
        return JournalEntry.objects.get(idempotency_key=key)
    JournalLine.objects.bulk_create([JournalLine(entry=e, account=accts[c], debit=d, credit=cr) for c, d, cr in norm])
    return e


@transaction.atomic
def reverse(entry, date, reason=""):
    if entry.reversal_of_id:
        raise ValidationError("cannot reverse a reversal")
    lines = [(l.account.code, l.credit, l.debit) for l in entry.lines.select_related("account")]
    return post(entry.organization, f"reversal:{entry.id}", "reversal", entry.id, date, lines,
                f"Reversal: {reason}", entry.branch, entry)


def post_sale(order):
    tax, net = order.tax_total, order.taxable_total
    disc = order.discount_total
    pays = [(p.method, p.amount) for p in order.payments.filter(amount__gt=0)]
    lines = [(PAY_ACCT[meth], amt, 0) for meth, amt in pays]
    if disc:
        lines.append(("4100", disc, 0))
    lines.append(("4000", 0, net + disc))
    if tax:
        lines.append(("2100", 0, tax))
    return post(order.organization, f"sale:{order.id}", "order", order.id, order.created_at.date(), lines,
                "Sale", order.branch)


def post_refund(refund):
    o = refund.order
    ratio = refund.amount / o.total if o.total else Decimal("0")
    tax = m(o.tax_total * ratio); net = refund.amount - tax
    lines = [("4200", net, 0)] + ([("2100", tax, 0)] if tax else []) + [(PAY_ACCT[refund.method], 0, refund.amount)]
    return post(o.organization, f"refund:{refund.id}", "refund", refund.id, refund.created_at.date(), lines, "Refund", o.branch)


def post_goods_receipt(gr):
    return post(gr.organization, f"grn:{gr.id}", "goods_receipt", gr.id, gr.created_at.date(),
                [("1200", gr.total_cost, 0), ("2000", 0, gr.total_cost)], "Goods received", gr.purchase_order.branch)


def post_supplier_payment(p):
    return post(p.organization, f"supplierpay:{p.id}", "supplier_payment", p.id, p.created_at.date(),
                [("2000", p.amount, 0), (PAY_ACCT[p.method], 0, p.amount)], "Supplier payment")


def post_expense(e):
    return post(e.organization, f"expense:{e.id}", "expense", e.id, e.date,
                [("5100", e.amount, 0), (PAY_ACCT[e.method], 0, e.amount)], e.description, e.branch)


def post_cogs(org, branch, item_id, cost, date):
    cost = m(cost)
    if cost > 0:
        post(org, f"cogs:{item_id}", "order_item", item_id, date, [("5000", cost, 0), ("1200", 0, cost)], "COGS", branch)


def post_cash_variance(session):
    diff = session.actual_cash - session.expected_cash
    if diff == 0:
        return None
    lines = [("5300", -diff, 0), ("1000", 0, -diff)] if diff < 0 else [("1000", diff, 0), ("5300", 0, diff)]
    return post(session.organization, f"cashvar:{session.id}", "cash_session", session.id, session.closed_at.date(),
                lines, "Cash variance", session.branch)


def trial_balance(org, branch=None, date_from=None, date_to=None):
    qs = JournalLine.objects.filter(entry__organization=org)
    if branch:
        qs = qs.filter(entry__branch=branch)
    if date_from:
        qs = qs.filter(entry__date__gte=date_from)
    if date_to:
        qs = qs.filter(entry__date__lte=date_to)
    rows = qs.values("account__code", "account__name", "account__type").annotate(d=Sum("debit"), c=Sum("credit")).order_by("account__code")
    out = []
    for r in rows:
        bal = r["d"] - r["c"]
        out.append({"code": r["account__code"], "name": r["account__name"], "type": r["account__type"],
                    "debit": bal if bal > 0 else Decimal("0.00"), "credit": -bal if bal < 0 else Decimal("0.00")})
    return out
