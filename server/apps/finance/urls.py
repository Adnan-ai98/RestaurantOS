from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Sum, Count, Avg, F
from django.shortcuts import get_object_or_404
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from django.urls import path
import csv
from django.http import HttpResponse

from apps.common.api import TenantViewSet, get_membership
from apps.common.factory import make_viewset
from apps.identity.models import audit
from apps.sales.models import Order, OrderItem, Payment
from apps.tenancy.models import Branch
from . import services
from .models import Account, JournalEntry, FiscalPeriod, Expense, ExpenseCategory, JournalLine

r = DefaultRouter()
r.register("accounts", make_viewset(Account, "accounting", search=("code", "name")), basename="account")
r.register("expense-categories", make_viewset(ExpenseCategory, "expenses"), basename="expensecat")
r.register("fiscal-periods", make_viewset(FiscalPeriod, "accounting", extra_readonly=["closed"]), basename="fiscalperiod")


class JournalViewSet(make_viewset(JournalEntry, "accounting", "branch", extra_readonly=[f.name for f in JournalEntry._meta.fields])):
    http_method_names = ["get", "post", "head", "options"]
    permission_verbs = {"reverse": "reverse"}

    def get_serializer_class(self):
        from rest_framework import serializers
        class L(serializers.ModelSerializer):
            account_code = serializers.CharField(source="account.code"); account_name = serializers.CharField(source="account.name")
            class Meta: model = JournalLine; fields = ["account_code", "account_name", "debit", "credit"]
        class E(serializers.ModelSerializer):
            lines = L(many=True, read_only=True)
            class Meta: model = JournalEntry; fields = ["id", "date", "memo", "source_type", "source_id", "reversal_of", "lines", "created_at"]
        return E

    def create(self, request):  # manual journal entry (accountants only), still balanced/idempotent
        m = get_membership(request)
        if not m.has_perm("accounting.manage"):
            raise PermissionDenied()
        d = request.data
        e = services.post(m.organization, f"manual:{d['operation_id']}", "manual", d["operation_id"], d["date"],
                          [(l["account"], l.get("debit", 0), l.get("credit", 0)) for l in d["lines"]], d.get("memo", ""))
        audit(request, m.organization, "journal.manual", e)
        return Response({"id": str(e.id)}, status=201)

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        e = services.reverse(self.get_object(), request.data["date"], request.data.get("reason", ""))
        audit(request, e.organization, "journal.reversed", e)
        return Response({"id": str(e.id)}, status=201)


r.register("journal-entries", JournalViewSet, basename="journal")


class ExpenseViewSet(make_viewset(Expense, "expenses", "branch", extra_readonly=["status", "created_by", "approved_by"])):
    permission_verbs = {"approve": "approve"}

    def perform_create(self, s):
        m = get_membership(self.request); self._check_branch(s, m)
        s.save(organization=m.organization, created_by=self.request.user)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        e = self.get_object()
        if e.status != "pending":
            raise ValidationError("already decided")
        if e.created_by_id == request.user.id:
            raise ValidationError("separation of duties: you cannot approve your own expense")
        e.status, e.approved_by = ("approved" if request.data.get("approve", True) else "rejected"), request.user
        e.save()
        if e.status == "approved":
            services.post_expense(e)
        audit(request, e.organization, f"expense.{e.status}", e)
        return Response({"status": e.status})


r.register("expenses", ExpenseViewSet, basename="expense")


def _range(request):
    p = request.query_params; today = date.today()
    preset = p.get("range", "today")
    if p.get("from") and p.get("to"):
        return date.fromisoformat(p["from"]), date.fromisoformat(p["to"])
    return {"today": (today, today), "yesterday": (today - timedelta(1), today - timedelta(1)),
            "7d": (today - timedelta(6), today), "30d": (today - timedelta(29), today)}.get(preset, (today, today))


def _scope(request, perm):
    m = get_membership(request)
    if not (m and m.has_perm(perm)):
        raise PermissionDenied()
    qs_branch = Branch.objects.filter(organization=m.organization)
    if not m.all_branches:
        qs_branch = qs_branch.filter(pk__in=m.branches.all())
    if request.query_params.get("branch"):
        qs_branch = qs_branch.filter(pk=request.query_params["branch"])
    return m, qs_branch


@api_view(["GET"])
def dashboard(request):
    m, branches = _scope(request, "dashboard.view")
    d0, d1 = _range(request)
    orders = Order.objects.filter(branch__in=branches, created_at__date__range=(d0, d1)).exclude(status__in=["draft", "cancelled"])
    paid = [o for o in orders.prefetch_related("payments") if o.payment_status in ("paid", "partially_refunded")]
    revenue = sum((o.taxable_total for o in paid), Decimal("0")); count = len(paid)
    lines = JournalLine.objects.filter(entry__organization=m.organization, entry__branch__in=branches, entry__date__range=(d0, d1))
    sums = {row["account__code"]: row["net"] for row in lines.values("account__code").annotate(net=Sum("debit") - Sum("credit"))}
    cogs, expenses = sums.get("5000", Decimal("0")), sums.get("5100", Decimal("0"))
    top = OrderItem.objects.filter(order__in=orders).values("name").annotate(qty=Sum("quantity"), sales=Sum(F("unit_price") * F("quantity"))).order_by("-qty")[:5]
    by_method = Payment.objects.filter(order__in=orders, amount__gt=0).values("method").annotate(total=Sum("amount"))
    trend = orders.values("created_at__date").annotate(total=Sum("total"), n=Count("id")).order_by("created_at__date")
    by_branch = orders.values("branch__name").annotate(total=Sum("total"), n=Count("id"))
    from apps.inventory.services import on_hand, reserved
    from apps.inventory.models import Ingredient
    low = [{"branch": b.name, "ingredient": i.name, "available": on_hand(b, i) - reserved(b, i)}
           for b in branches for i in Ingredient.objects.filter(organization=m.organization, active=True) if on_hand(b, i) - reserved(b, i) <= i.min_stock][:20]
    recent = [{"number": o.number, "total": o.total, "status": o.status, "at": o.created_at} for o in orders.order_by("-created_at")[:10]]
    return Response({"range": [d0, d1], "total_sales": sum((o.total for o in paid), Decimal("0")), "net_revenue": revenue,
                     "gross_profit": revenue - cogs, "orders": count, "avg_order_value": (revenue / count).quantize(Decimal("0.01")) if count else 0,
                     "expenses": expenses, "food_cost": cogs, "food_cost_pct": (cogs / revenue * 100).quantize(Decimal("0.1")) if revenue else 0,
                     "top_items": list(top), "payment_breakdown": list(by_method), "revenue_trend": list(trend),
                     "branch_comparison": list(by_branch), "recent": recent, "low_stock": low})


@api_view(["GET"])
def trial_balance(request):
    m, branches = _scope(request, "accounting.view")
    d0, d1 = _range(request)
    rows = services.trial_balance(m.organization, request.query_params.get("branch"), d0, d1)
    td, tc = sum((r_["debit"] for r_ in rows), Decimal("0")), sum((r_["credit"] for r_ in rows), Decimal("0"))
    return Response({"rows": rows, "total_debit": td, "total_credit": tc, "balanced": td == tc})


@api_view(["GET"])
def profit_and_loss(request):
    m, _ = _scope(request, "reports.view"); d0, d1 = _range(request)
    rows = services.trial_balance(m.organization, request.query_params.get("branch"), d0, d1)
    rev = sum((r_["credit"] - r_["debit"] for r_ in rows if r_["type"] == "revenue"), Decimal("0"))
    exp = sum((r_["debit"] - r_["credit"] for r_ in rows if r_["type"] == "expense"), Decimal("0"))
    cogs = sum((r_["debit"] - r_["credit"] for r_ in rows if r_["code"] == "5000"), Decimal("0"))
    return Response({"net_revenue": rev, "cogs": cogs, "gross_profit": rev - cogs, "expenses": exp, "net_income": rev - exp, "rows": rows})


@api_view(["GET"])
def balance_sheet(request):
    m, _ = _scope(request, "reports.view")
    rows = services.trial_balance(m.organization, None, None, request.query_params.get("as_of") or date.today())
    a = sum((r_["debit"] - r_["credit"] for r_ in rows if r_["type"] == "asset"), Decimal("0"))
    l = sum((r_["credit"] - r_["debit"] for r_ in rows if r_["type"] == "liability"), Decimal("0"))
    e = sum((r_["credit"] - r_["debit"] for r_ in rows if r_["type"] == "equity"), Decimal("0"))
    ni = sum((r_["credit"] - r_["debit"] for r_ in rows if r_["type"] == "revenue"), Decimal("0")) - sum((r_["debit"] - r_["credit"] for r_ in rows if r_["type"] == "expense"), Decimal("0"))
    return Response({"assets": a, "liabilities": l, "equity": e + ni, "balanced": a == l + e + ni})


@api_view(["GET"])
def cash_flow(request):
    m, _ = _scope(request, "reports.view"); d0, d1 = _range(request)
    cash = JournalLine.objects.filter(entry__organization=m.organization, entry__date__range=(d0, d1), account__code__in=["1000", "1010"])
    by_src = cash.values("entry__source_type").annotate(net=Sum("debit") - Sum("credit"))
    return Response({"net_cash_change": sum((x["net"] for x in by_src), Decimal("0")), "by_source": list(by_src)})


@api_view(["GET"])
def accounts_payable(request):
    m, _ = _scope(request, "accounting.view")
    ap = JournalLine.objects.filter(entry__organization=m.organization, account__code="2000").aggregate(c=Sum("credit"), d=Sum("debit"))
    return Response({"accounts_payable": (ap["c"] or 0) - (ap["d"] or 0)})


@api_view(["GET"])
def tax_report(request):
    m, _ = _scope(request, "reports.view"); d0, d1 = _range(request)
    t = JournalLine.objects.filter(entry__organization=m.organization, account__code="2100", entry__date__range=(d0, d1)).aggregate(c=Sum("credit"), d=Sum("debit"))
    return Response({"tax_collected": t["c"] or 0, "tax_refunded": t["d"] or 0, "tax_payable": (t["c"] or 0) - (t["d"] or 0)})


@api_view(["GET"])
def sales_report_csv(request):
    m, branches = _scope(request, "reports.view"); d0, d1 = _range(request)
    resp = HttpResponse(content_type="text/csv"); resp["Content-Disposition"] = 'attachment; filename="sales.csv"'
    w = csv.writer(resp); w.writerow(["number", "branch", "type", "status", "subtotal", "discount", "tax", "total", "date"])
    for o in Order.objects.filter(branch__in=branches, created_at__date__range=(d0, d1)).select_related("branch"):
        w.writerow([o.number, o.branch.name, o.order_type, o.status, o.subtotal, o.discount_total, o.tax_total, o.total, o.created_at.isoformat()])
    return resp


@api_view(["GET"])
def report_pdf(request, kind):
    """kind: trial-balance | sales"""
    from .pdf import render_table_pdf
    m, branches = _scope(request, "reports.view" if kind == "sales" else "accounting.view"); d0, d1 = _range(request)
    if kind == "trial-balance":
        rows = services.trial_balance(m.organization, request.query_params.get("branch"), d0, d1)
        pdf = render_table_pdf("Trial balance", ["Code", "Account", "Debit", "Credit"],
                               [(r_["code"], r_["name"], f'{r_["debit"]:.2f}', f'{r_["credit"]:.2f}') for r_ in rows], f"{d0} to {d1}", 2)
    elif kind == "sales":
        orders = Order.objects.filter(branch__in=branches, created_at__date__range=(d0, d1)).select_related("branch")
        pdf = render_table_pdf("Sales report", ["Order", "Branch", "Type", "Status", "Subtotal", "Tax", "Total"],
                               [(o.number, o.branch.name, o.order_type, o.status, o.subtotal, o.tax_total, o.total) for o in orders], f"{d0} to {d1}", 4)
    else:
        raise ValidationError("unknown report")
    resp = HttpResponse(pdf, content_type="application/pdf"); resp["Content-Disposition"] = f'attachment; filename="{kind}.pdf"'
    return resp


@api_view(["POST"])
def close_period(request):
    m = get_membership(request)
    if not m.has_perm("accounting.close_period"):
        raise PermissionDenied()
    p = get_object_or_404(FiscalPeriod, pk=request.data["period"], organization=m.organization)
    p.closed = True; p.save(); audit(request, m.organization, "period.closed", p)
    return Response({"closed": True})


urlpatterns = r.urls + [path("reports/dashboard/", dashboard), path("reports/trial-balance/", trial_balance),
                        path("reports/profit-loss/", profit_and_loss), path("reports/balance-sheet/", balance_sheet),
                        path("reports/cash-flow/", cash_flow), path("reports/accounts-payable/", accounts_payable),
                        path("reports/tax/", tax_report), path("reports/sales.csv", sales_report_csv), path("reports/<str:kind>.pdf", report_pdf),
                        path("accounting/close-period/", close_period)]
