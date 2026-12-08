from decimal import Decimal
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from django.shortcuts import get_object_or_404

from apps.common.api import TenantViewSet, get_membership
from apps.common.factory import make_viewset
from apps.common.serializers import TenantSerializer
from apps.identity.models import audit
from apps.menu.models import MenuItem, Variant, Modifier
from apps.tenancy.models import Table, Branch, Terminal
from . import services
from .models import (Customer, CustomerAddress, Order, OrderItem, KitchenTicket, CashSession, CashMovement,
                     DeliveryZone, Employee, Shift, Attendance, Delivery, Payment)

r = DefaultRouter()
class CustomerViewSet(make_viewset(Customer, "customers", search=("name", "phone", "email"), extra_readonly=("loyalty_points", "balance"))):
    permission_verbs = {"history": "view"}

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        c = self.get_object()
        orders = c.orders.order_by("-created_at")[:100]
        return Response({"customer": c.name, "loyalty_points": c.loyalty_points,
                         "orders": [{"id": str(o.id), "number": o.number, "total": o.total, "status": o.status, "at": o.created_at} for o in orders]})


r.register("customers", CustomerViewSet, basename="customer")
r.register("customer-addresses", make_viewset(CustomerAddress, "customers"), basename="customeraddr")
r.register("delivery-zones", make_viewset(DeliveryZone, "delivery", "branch"), basename="zone")
r.register("employees", make_viewset(Employee, "employees", "branch", search=("name",)), basename="employee")
r.register("shifts", make_viewset(Shift, "employees", "branch"), basename="shift")
r.register("attendance", make_viewset(Attendance, "employees", "branch"), basename="attendance")


class OrderItemSerializer(serializers.ModelSerializer):
    modifiers = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = OrderItem
        fields = ["id", "menu_item", "variant", "modifiers", "name", "unit_price", "quantity", "note", "status"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    payment_status = serializers.CharField(read_only=True)
    paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Order
        fields = ["id", "number", "branch", "order_type", "status", "table", "customer", "notes", "held", "discount_total",
                  "service_charge", "subtotal", "tax_total", "total", "paid", "payment_status", "items", "created_at"]
        read_only_fields = fields


class OrderViewSet(TenantViewSet):
    """Orders are created/mutated only through services; direct status writes are impossible."""
    queryset = Order.objects.all(); serializer_class = OrderSerializer; permission_module = "orders"
    branch_field = "branch"; http_method_names = ["get", "post", "head", "options"]
    permission_verbs = {"create": "manage", "transition": "manage", "pay": "manage"}

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related("items", "payments").order_by("-created_at")
        p = self.request.query_params
        for f in ("status", "order_type", "held"):
            if p.get(f):
                qs = qs.filter(**{f: p[f] if f != "held" else p[f] == "true"})
        return qs

    def create(self, request):
        m, d = get_membership(request), request.data
        if not m.has_perm("pos.manage"):
            raise PermissionDenied()
        branch = get_object_or_404(Branch, pk=d.get("branch"), organization=m.organization)
        if not m.all_branches and not m.branches.filter(pk=branch.pk).exists():
            raise PermissionDenied("branch not accessible")
        table = get_object_or_404(Table, pk=d["table"], organization=m.organization) if d.get("table") else None
        customer = get_object_or_404(Customer, pk=d["customer"], organization=m.organization) if d.get("customer") else None
        if d.get("discount") and Decimal(str(d["discount"])) > 0 and not m.has_perm("orders.discount"):
            raise PermissionDenied("discount permission required")
        items = []
        for raw in d.get("items", []):
            mi = get_object_or_404(MenuItem, pk=raw["menu_item"], organization=m.organization)
            var = get_object_or_404(Variant, pk=raw["variant"], item=mi) if raw.get("variant") else None
            mods = list(Modifier.objects.filter(pk__in=raw.get("modifiers", []), organization=m.organization))
            items.append(dict(menu_item=mi, quantity=int(raw["quantity"]), variant=var, modifiers=mods, note=raw.get("note", "")))
        order = services.create_order(m.organization, branch, request.user, d.get("order_type", "counter"), items, table,
                                      customer, d.get("notes", ""), d.get("id"), d.get("discount", 0))
        if d.get("hold"):
            order.held = True; order.save(update_fields=["held"])
        return Response(OrderSerializer(order).data, status=201)

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        order, to = self.get_object(), request.data.get("to")
        m = get_membership(request)
        if to == "cancelled" and not m.has_perm("orders.cancel"):
            raise PermissionDenied("cancel permission required")
        services.transition(order, to, request.user)
        order.refresh_from_db()
        return Response(OrderSerializer(order).data)

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        o = self.get_object(); o.held = False; o.save(update_fields=["held"]); return Response(OrderSerializer(o).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        o, d, m = self.get_object(), request.data, get_membership(request)
        if not m.has_perm("payments.manage"):
            raise PermissionDenied()
        session = CashSession.objects.filter(organization=m.organization, branch=o.branch, status="open", opened_by=request.user).first()
        p, created = services.pay(o, request.user, d["method"], d["amount"], d["operation_id"], d.get("reference", ""), session, d.get("items"))
        return Response({"payment": str(p.id), "created": created, "payment_status": o.payment_status}, status=201 if created else 200)

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        m, o, d = get_membership(request), self.get_object(), request.data
        if not m.has_perm("orders.refund"):
            raise PermissionDenied("refund permission required")
        rf = services.refund(o, request.user, d["amount"], d["method"], d.get("reason", ""), d["operation_id"])
        audit(request, m.organization, "order.refund", o, amount=str(rf.amount))
        return Response({"refund": str(rf.id)}, status=201)

    @action(detail=True, methods=["post"], url_path="move-table")
    def move_table(self, request, pk=None):
        m = get_membership(request)
        t = get_object_or_404(Table, pk=request.data["table"], organization=m.organization)
        services.move_table(self.get_object(), t, request.user); return Response({"ok": True})

    @action(detail=True, methods=["post"])
    def merge(self, request, pk=None):
        m = get_membership(request)
        if not m.has_perm("tables.merge"):
            raise PermissionDenied()
        src = get_object_or_404(Order, pk=request.data["source"], organization=m.organization)
        services.merge_orders(self.get_object(), src, request.user); return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="split-preview")
    def split_preview(self, request, pk=None):
        shares = services.split_preview(self.get_object(), request.data["groups"])
        return Response({"shares": [str(x) for x in shares]})

    @action(detail=True, methods=["get"])
    def receipt(self, request, pk=None):
        o = self.get_object()
        return Response({"number": o.number, "branch": o.branch.name, "date": o.created_at, "items": OrderItemSerializer(o.items.all(), many=True).data,
                         "subtotal": o.subtotal, "discount": o.discount_total, "tax": o.tax_total, "total": o.total,
                         "payments": [{"method": p.method, "amount": p.amount} for p in o.payments.all()]})


r.register("orders", OrderViewSet, basename="order")


class TicketSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    order_number = serializers.CharField(source="order.number", read_only=True)
    table = serializers.CharField(source="order.table.label", read_only=True, default=None)

    def get_items(self, t):
        return [{"id": str(i.id), "name": i.order_item.name, "quantity": i.order_item.quantity, "note": i.order_item.note,
                 "status": i.status} for i in t.items.select_related("order_item")]

    class Meta:
        model = KitchenTicket
        fields = ["id", "order", "order_number", "table", "station", "status", "priority", "created_at", "started_at",
                  "ready_at", "served_at", "items", "sequence"]


class TicketViewSet(TenantViewSet):
    queryset = KitchenTicket.objects.all(); serializer_class = TicketSerializer; permission_module = "kitchen"
    branch_field = "branch"; http_method_names = ["get", "post", "head", "options"]
    permission_verbs = {"advance": "manage"}

    def get_queryset(self):
        qs = super().get_queryset().select_related("order", "order__table").order_by("created_at")
        if self.request.query_params.get("station"):
            qs = qs.filter(station=self.request.query_params["station"])
        if self.request.query_params.get("active") == "true":
            qs = qs.exclude(status="served")
        return qs

    @action(detail=True, methods=["post"])
    def advance(self, request, pk=None):
        t = services.advance_ticket(self.get_object(), request.data.get("to"), request.user)
        return Response(TicketSerializer(t).data)

    @action(detail=False, methods=["get"])
    def performance(self, request):
        from django.db.models import Avg, F, ExpressionWrapper, DurationField, Count
        qs = self.get_queryset().filter(ready_at__isnull=False)
        agg = qs.aggregate(n=Count("id"), avg=Avg(ExpressionWrapper(F("ready_at") - F("created_at"), output_field=DurationField())))
        return Response({"tickets": agg["n"], "avg_prep_seconds": agg["avg"].total_seconds() if agg["avg"] else None})


r.register("kitchen-tickets", TicketViewSet, basename="ticket")


class SessionViewSet(TenantViewSet):
    queryset = CashSession.objects.all(); permission_module = "cash"; branch_field = "branch"
    serializer_class = type("S", (serializers.ModelSerializer,), {"Meta": type("Meta", (), {
        "model": CashSession, "fields": "__all__", "read_only_fields": ["expected_cash", "actual_cash", "status", "approved_by", "closed_at", "opened_by", "organization"]})})
    http_method_names = ["get", "post", "head", "options"]
    permission_verbs = {"close": "manage", "movement": "manage"}

    def create(self, request):
        m = get_membership(request)
        branch = get_object_or_404(Branch, pk=request.data["branch"], organization=m.organization)
        term = get_object_or_404(Terminal, pk=request.data["terminal"], branch=branch) if request.data.get("terminal") else None
        s = services.open_session(m.organization, branch, request.user, term, request.data["opening_cash"])
        return Response(self.get_serializer(s).data, status=201)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        m = get_membership(request)
        s = services.close_session(self.get_object(), request.user, request.data["actual_cash"], can_approve=m.has_perm("cash.approve_variance"))
        return Response(self.get_serializer(s).data)

    @action(detail=True, methods=["post"])
    def movement(self, request, pk=None):
        s = self.get_object()
        if s.status != "open":
            raise ValidationError("session is closed")
        CashMovement.objects.create(session=s, kind=request.data["kind"], amount=request.data["amount"], reason=request.data.get("reason", ""))
        return Response({"ok": True}, status=201)


r.register("cash-sessions", SessionViewSet, basename="cashsession")


class DeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = Delivery; fields = "__all__"; read_only_fields = ["organization", "status", "driver", "delivered_at", "fee"]


class DeliveryViewSet(TenantViewSet):
    queryset = Delivery.objects.all(); serializer_class = DeliverySerializer; permission_module = "delivery"; branch_field = "branch"
    permission_verbs = {"assign": "manage", "progress": "manage"}

    def perform_create(self, s):
        m = get_membership(self.request)
        zone = s.validated_data.get("zone")
        fee = zone.fee if zone else Decimal("0")
        if zone and s.validated_data["order"].subtotal < zone.min_order:
            raise ValidationError("order below zone minimum")
        s.save(organization=m.organization, fee=fee)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        m = get_membership(request)
        drv = get_object_or_404(Employee, pk=request.data["driver"], organization=m.organization)
        return Response(DeliverySerializer(services.assign_driver(self.get_object(), drv)).data)

    @action(detail=True, methods=["post"])
    def progress(self, request, pk=None):
        return Response(DeliverySerializer(services.finish_delivery(self.get_object(), request.data["to"], request.data.get("reason", ""))).data)

    @action(detail=False, methods=["get"], url_path="driver-performance")
    def driver_performance(self, request):
        from django.db.models import Count, Q
        rows = self.get_queryset().values("driver__name").annotate(total=Count("id"), delivered=Count("id", filter=Q(status="delivered")),
                                                                  failed=Count("id", filter=Q(status="failed")))
        return Response(list(rows))


r.register("deliveries", DeliveryViewSet, basename="delivery")
from rest_framework.decorators import api_view
from django.urls import path


@api_view(["POST"])
def clock_in_out(request):
    m = get_membership(request)
    emp = get_object_or_404(Employee, pk=request.data["employee"], organization=m.organization)
    if emp.user_id != request.user.id and not m.has_perm("employees.manage"):
        raise PermissionDenied("you can only clock yourself in or out")
    rec = services.clock(emp, request.data["direction"])
    return Response({"id": str(rec.id), "clock_in": rec.clock_in, "clock_out": rec.clock_out}, status=201)


@api_view(["GET"])
def employee_activity(request):
    from django.db.models import Count, Sum
    m = get_membership(request)
    if not m.has_perm("reports.view"):
        raise PermissionDenied()
    rows = Order.objects.filter(organization=m.organization).exclude(status__in=["draft", "cancelled"]).values("created_by__username").annotate(orders=Count("id"), sales=Sum("total"))
    return Response(list(rows))


urlpatterns = r.urls + [path("attendance/clock/", clock_in_out), path("reports/employee-activity/", employee_activity)]
