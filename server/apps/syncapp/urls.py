"""Terminal sync endpoint. A terminal authenticates as a staff user and presents its registered terminal id;
events are applied in order, idempotently, in one transaction per event."""
from django.db import transaction, IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.urls import path
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.common.api import get_membership
from apps.menu.models import MenuItem, Variant, Modifier, Category
from apps.sales import services as sales
from apps.sales.models import Order, Customer
from apps.tenancy.models import Terminal, Table
from .models import OutboxEvent, SyncCursor

SCHEMA_VERSION = 1


def apply_event(m, terminal, ev):
    t, p = ev["type"], ev["payload"]
    if t == "order.created":
        items = []
        for raw in p["items"]:
            mi = get_object_or_404(MenuItem, pk=raw["menu_item"], organization=m.organization)
            var = get_object_or_404(Variant, pk=raw["variant"], item=mi) if raw.get("variant") else None
            mods = list(Modifier.objects.filter(pk__in=raw.get("modifiers", []), organization=m.organization))
            items.append(dict(menu_item=mi, quantity=int(raw["quantity"]), variant=var, modifiers=mods, note=raw.get("note", "")))
        table = Table.objects.filter(pk=p.get("table"), branch=terminal.branch).first() if p.get("table") else None
        order = sales.create_order(m.organization, terminal.branch, m._user, p.get("order_type", "counter"), items, table,
                                   None, p.get("notes", ""), p["order_id"])
        # The server re-prices from its own catalog. If the price differs from what the terminal charged, report it.
        if p.get("client_total") is not None and str(order.total) != str(p["client_total"]):
            return "conflict", f"price changed: terminal {p['client_total']} vs server {order.total}"
    elif t == "order.transition":
        sales.transition(get_object_or_404(Order, pk=p["order_id"], organization=m.organization), p["to"], m._user)
    elif t == "payment.recorded":
        o = get_object_or_404(Order, pk=p["order_id"], organization=m.organization)
        sales.pay(o, m._user, p["method"], p["amount"], p["operation_id"], p.get("reference", ""))
    elif t == "refund.recorded":
        o = get_object_or_404(Order, pk=p["order_id"], organization=m.organization)
        if not m.has_perm("orders.refund"):
            raise PermissionDenied("terminal user lacks refund permission")  # permission changes honoured at sync time
        sales.refund(o, m._user, p["amount"], p["method"], p.get("reason", ""), p["operation_id"])
    else:
        raise ValidationError(f"unknown event type {t}")
    return "applied", ""


@api_view(["POST"])
def ingest(request):
    m = get_membership(request)
    if not m:
        raise PermissionDenied()
    m._user = request.user
    terminal = get_object_or_404(Terminal, pk=request.data["terminal"], organization=m.organization, active=True)
    from django.contrib.auth.hashers import check_password
    secret = request.headers.get("X-Device-Secret", "")
    if not terminal.device_secret_hash or not check_password(secret, terminal.device_secret_hash):
        raise PermissionDenied("invalid device secret; re-register this terminal")
    results = []
    for ev in request.data.get("events", []):
        if ev.get("schema_version") != SCHEMA_VERSION:
            results.append({"event_id": ev.get("event_id"), "status": "rejected", "detail": "unsupported schema_version"}); continue
        try:
            with transaction.atomic():
                if OutboxEvent.objects.filter(pk=ev["event_id"]).exists():
                    results.append({"event_id": ev["event_id"], "status": "duplicate_acked"}); continue
                cur, _ = SyncCursor.objects.select_for_update().get_or_create(terminal=terminal)
                if ev["seq"] <= cur.last_seq:
                    results.append({"event_id": ev["event_id"], "status": "rejected", "detail": f"stale seq (cursor {cur.last_seq})"}); continue
                status, detail = apply_event(m, terminal, ev)
                OutboxEvent.objects.create(event_id=ev["event_id"], organization=m.organization, terminal=terminal, seq=ev["seq"],
                                           type=ev["type"], schema_version=ev["schema_version"], payload=ev["payload"], status=status, detail=detail)
                cur.last_seq = ev["seq"]; cur.save()
                results.append({"event_id": ev["event_id"], "status": status, "detail": detail})
        except (ValidationError, PermissionDenied) as exc:
            # Business rejection: recorded outside the failed transaction so the terminal can show a conflict and stop retrying.
            OutboxEvent.objects.update_or_create(event_id=ev["event_id"], defaults=dict(
                organization=m.organization, terminal=terminal, seq=ev["seq"], type=ev["type"], schema_version=ev["schema_version"],
                payload=ev["payload"], status="rejected", detail=str(getattr(exc, "detail", exc))[:300]))
            results.append({"event_id": ev["event_id"], "status": "rejected", "detail": str(getattr(exc, "detail", exc))[:300]})
        except IntegrityError:
            results.append({"event_id": ev["event_id"], "status": "duplicate_acked"})
    Terminal.objects.filter(pk=terminal.pk).update(last_seen=timezone.now())
    return Response({"results": results})


@api_view(["GET"])
def bootstrap(request):
    """Menu/config snapshot a terminal caches locally for offline use. `version` lets the client detect changes."""
    from apps.menu.serializers_snapshot import snapshot
    m = get_membership(request)
    terminal = get_object_or_404(Terminal, pk=request.query_params["terminal"], organization=m.organization)
    return Response(snapshot(m.organization, terminal.branch))


@api_view(["GET"])
def sync_status(request):
    m = get_membership(request)
    qs = OutboxEvent.objects.filter(organization=m.organization)
    return Response({"applied": qs.filter(status="applied").count(), "conflicts": list(qs.filter(status__in=["conflict", "rejected"]).values("event_id", "type", "status", "detail", "received_at")[:100])})


urlpatterns = [path("sync/events/", ingest), path("sync/bootstrap/", bootstrap), path("sync/status/", sync_status)]
