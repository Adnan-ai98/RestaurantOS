from decimal import Decimal
from django.db.models import Sum, F
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.common.api import TenantViewSet, get_membership, HasModulePermission
from apps.common.factory import make_viewset
from apps.tenancy.models import Branch
from . import services
from .models import (Unit, Ingredient, Recipe, RecipeIngredient, StockMovement, WasteRecord, Supplier, PurchaseOrder,
                     PurchaseOrderItem, GoodsReceipt, SupplierPayment, StockTransfer)

r = DefaultRouter()
r.register("units", make_viewset(Unit, "inventory"), basename="unit")
r.register("ingredients", make_viewset(Ingredient, "inventory", search=("name", "sku")), basename="ingredient")
r.register("recipes", make_viewset(Recipe, "recipes"), basename="recipe")
r.register("recipe-lines", make_viewset(RecipeIngredient, "recipes"), basename="recipeline")
r.register("suppliers", make_viewset(Supplier, "purchasing", search=("name",)), basename="supplier")


class MovementViewSet(make_viewset(StockMovement, "inventory", "branch", extra_readonly=[f.name for f in StockMovement._meta.fields]
                                   )):
    http_method_names = ["get", "head", "options"]  # ledger is append-only through services

    @action(detail=False, methods=["get"])
    def balances(self, request):
        m = get_membership(request)
        branches = Branch.objects.filter(organization=m.organization)
        if not m.all_branches:
            branches = branches.filter(pk__in=m.branches.all())
        if request.query_params.get("branch"):
            branches = branches.filter(pk=request.query_params["branch"])
        out = []
        for b in branches:
            for ing in Ingredient.objects.filter(organization=m.organization, active=True):
                oh, rs = services.on_hand(b, ing), services.reserved(b, ing)
                out.append({"branch": str(b.id), "ingredient": str(ing.id), "name": ing.name, "on_hand": oh, "reserved": rs,
                            "available": oh - rs, "min_stock": ing.min_stock, "low": oh - rs <= ing.min_stock})
        if request.query_params.get("low") == "true":
            out = [o for o in out if o["low"]]
        return Response(out)

    @action(detail=False, methods=["get"])
    def expiring(self, request):
        """Batches with an expiry date within N days (default 7), with remaining estimate = receipt qty (FIFO consumption is not tracked per batch)."""
        from datetime import date, timedelta
        m = get_membership(request)
        days = int(request.query_params.get("days", 7))
        rows = StockMovement.objects.filter(organization=m.organization, kind="receipt", expires_on__isnull=False,
                                            expires_on__lte=date.today() + timedelta(days=days)).select_related("ingredient", "branch").order_by("expires_on")
        return Response([{"ingredient": r.ingredient.name, "branch": r.branch.name, "batch": r.batch_code, "expires_on": r.expires_on,
                          "received": r.quantity, "expired": r.expires_on < date.today()} for r in rows])

    @action(detail=False, methods=["get"])
    def valuation(self, request):
        m = get_membership(request)
        rows = StockMovement.objects.filter(organization=m.organization, kind="receipt").values("branch", "ingredient").annotate(
            q=Sum("quantity"), v=Sum(F("quantity") * F("unit_cost")))
        res = []
        for row in rows:
            ing = Ingredient.objects.get(pk=row["ingredient"]); br = Branch.objects.get(pk=row["branch"])
            avg = row["v"] / row["q"] if row["q"] else Decimal("0")
            res.append({"branch": br.name, "ingredient": ing.name, "avg_cost": avg.quantize(Decimal("0.0001")),
                        "on_hand": services.on_hand(br, ing), "value": (avg * services.on_hand(br, ing)).quantize(Decimal("0.01"))})
        return Response(res)


r.register("stock-movements", MovementViewSet, basename="stockmovement")


@api_view(["POST"])
def adjust_stock(request):
    m = get_membership(request)
    if not (m and m.has_perm("inventory.manage")):
        raise PermissionDenied()
    b = get_object_or_404(Branch, pk=request.data["branch"], organization=m.organization)
    ing = get_object_or_404(Ingredient, pk=request.data["ingredient"], organization=m.organization)
    mv = services.record(m.organization, b, ing, "adjustment", request.data["delta"], "adjustment", request.data["operation_id"],
                         f"adj:{request.data['operation_id']}")
    return Response({"movement": str(mv.id)}, status=201)


@api_view(["POST"])
def record_waste(request):
    m = get_membership(request)
    if not (m and m.has_perm("inventory.manage")):
        raise PermissionDenied()
    b = get_object_or_404(Branch, pk=request.data["branch"], organization=m.organization)
    ing = get_object_or_404(Ingredient, pk=request.data["ingredient"], organization=m.organization)
    w = services.waste(m.organization, b, ing, request.data["quantity"], request.data.get("reason", ""), request.user)
    from apps.finance.services import post_cogs  # waste cost expensed to 5200 below
    from apps.sales.services import avg_cost
    from apps.finance import services as fin
    cost = fin.m(w.quantity * avg_cost(b, ing))
    if cost > 0:
        fin.post(m.organization, f"waste:{w.id}", "waste_record", w.id, w.created_at.date(), [("5200", cost, 0), ("1200", 0, cost)], "Waste", b)
    return Response({"waste": str(w.id)}, status=201)


@api_view(["POST"])
def transfer_stock(request):
    m = get_membership(request)
    if not (m and m.has_perm("inventory.manage")):
        raise PermissionDenied()
    src = get_object_or_404(Branch, pk=request.data["from_branch"], organization=m.organization)
    dst = get_object_or_404(Branch, pk=request.data["to_branch"], organization=m.organization)
    ing = get_object_or_404(Ingredient, pk=request.data["ingredient"], organization=m.organization)
    if not m.all_branches and not m.branches.filter(pk=src.pk).exists():
        raise PermissionDenied()
    t = services.transfer(m.organization, src, dst, ing, request.data["quantity"], request.user)
    return Response({"transfer": str(t.id)}, status=201)


class POItemSer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseOrderItem; fields = ["id", "ingredient", "quantity", "unit_cost", "received_quantity"]; read_only_fields = ["received_quantity"]


class POSer(serializers.ModelSerializer):
    items = POItemSer(many=True)

    class Meta:
        model = PurchaseOrder; fields = ["id", "branch", "supplier", "status", "items", "created_at", "created_by", "approved_by"]
        read_only_fields = ["status", "created_by", "approved_by"]

    def create(self, v):
        items = v.pop("items"); req = self.context["request"]; m = get_membership(req)
        if v["supplier"].organization_id != m.organization_id or v["branch"].organization_id != m.organization_id:
            raise serializers.ValidationError("invalid supplier or branch")
        po = PurchaseOrder.objects.create(organization=m.organization, created_by=req.user, **v)
        for it in items:
            if it["ingredient"].organization_id != m.organization_id:
                raise serializers.ValidationError("invalid ingredient")
            PurchaseOrderItem.objects.create(organization=m.organization, purchase_order=po, **it)
        return po


class POViewSet(TenantViewSet):
    queryset = PurchaseOrder.objects.all(); serializer_class = POSer; permission_module = "purchasing"; branch_field = "branch"
    permission_verbs = {"approve": "approve", "receive": "manage", "submit": "manage"}
    http_method_names = ["get", "post", "head", "options"]

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        po = self.get_object(); po.status = "submitted"; po.save(); return Response(POSer(po).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return Response(POSer(services.approve_po(self.get_object(), request.user)).data)

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        po = self.get_object(); lines = []
        for l in request.data["lines"]:
            lines.append((get_object_or_404(PurchaseOrderItem, pk=l["item"], purchase_order=po), l["quantity"], l.get("batch"), l.get("expires_on")))
        gr = services.receive_goods(po, lines, request.user)
        return Response({"receipt": str(gr.id), "total": gr.total_cost}, status=201)


r.register("purchase-orders", POViewSet, basename="purchaseorder")


class SupplierPaymentViewSet(make_viewset(SupplierPayment, "purchasing", extra_readonly=["created_at"])):
    def perform_create(self, s):
        super().perform_create(s)
        from apps.finance.services import post_supplier_payment
        post_supplier_payment(s.instance)

    http_method_names = ["get", "post", "head", "options"]

    @action(detail=False, methods=["get"])
    def balances(self, request):
        m = get_membership(request)
        out = []
        for s in Supplier.objects.filter(organization=m.organization):
            bought = sum((g.total_cost for g in GoodsReceipt.objects.filter(purchase_order__supplier=s)), Decimal("0"))
            paid = s.payments.aggregate(t=Sum("amount"))["t"] or Decimal("0")
            out.append({"supplier": s.name, "billed": bought, "paid": paid, "balance": bought - paid})
        return Response(out)


r.register("supplier-payments", SupplierPaymentViewSet, basename="supplierpayment")
urlpatterns = r.urls + [
    __import__("django.urls", fromlist=["path"]).path("stock/adjust/", adjust_stock),
    __import__("django.urls", fromlist=["path"]).path("stock/waste/", record_waste),
    __import__("django.urls", fromlist=["path"]).path("stock/transfer/", transfer_stock),
]
