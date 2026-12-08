"""Order workflow services. All status changes go through transition(); payments are idempotent on
operation_id; totals are always recomputed on the server from snapshot prices."""
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.menu.models import MenuItem, Variant, Modifier, effective_price, validate_modifier_selection
from apps.inventory import services as stock
from apps.finance import services as fin
from .models import (Order, OrderItem, OrderEvent, Payment, Refund, KitchenTicket, KitchenTicketItem,
                     ORDER_TRANSITIONS, CashSession, Delivery)

C = Decimal("0.01")


def m(v):
    return Decimal(str(v)).quantize(C, rounding=ROUND_HALF_UP)


def log(order, kind, user=None, **detail):
    OrderEvent.objects.create(order=order, kind=kind, user=user, detail=detail)


def recalc(order):
    sub = sum((i.unit_price * i.quantity for i in order.items.exclude(status="cancelled")), Decimal("0"))
    order.subtotal = m(sub)
    taxable = max(order.subtotal - order.discount_total + order.service_charge, Decimal("0"))
    order.taxable_total = m(taxable)
    order.tax_total = m(taxable * order.branch.tax_rate)
    order.total = order.taxable_total + order.tax_total
    order.save()


@transaction.atomic
def create_order(org, branch, user, order_type, items, table=None, customer=None, notes="", order_id=None, discount=0):
    """items: [{menu_item, variant?, modifiers?[], quantity, note?}] — prices come from the server, never the client."""
    if table:
        if table.branch_id != branch.id:
            raise ValidationError("table belongs to another branch")
        if Order.objects.filter(table=table).exclude(status__in=["completed", "cancelled"]).exists():
            raise ValidationError("table already has an active order")
    kwargs = {"id": order_id} if order_id else {}
    if order_id and Order.objects.filter(pk=order_id).exists():
        return Order.objects.get(pk=order_id)  # idempotent for offline retries
    order = Order.objects.create(organization=org, branch=branch, order_type=order_type, table=table, customer=customer,
                                 notes=notes, created_by=user, service_charge=m(branch.service_charge_rate * 0), **kwargs)
    order.number = f"{branch.code}-{timezone.now():%y%m%d}-{Order.objects.filter(branch=branch).count():04d}"
    order.discount_total = m(discount)
    for it in items:
        add_item(order, **it)
    recalc(order)
    if table:
        table.status = "occupied"; table.save(update_fields=["status"])
    log(order, "created", user)
    return order


def add_item(order, menu_item, quantity, variant=None, modifiers=(), note=""):
    if order.status not in ("draft", "open"):
        raise ValidationError("items can only be added before the order is sent to the kitchen")
    if menu_item.organization_id != order.organization_id or not menu_item.active or not menu_item.available:
        raise ValidationError(f"{menu_item.name} is not available")
    override = menu_item.branch_overrides.filter(branch=order.branch).first()
    if override and not override.available:
        raise ValidationError(f"{menu_item.name} is not available at this branch")
    try:
        validate_modifier_selection(menu_item, list(modifiers))
    except Exception as exc:
        raise ValidationError(str(exc))
    price = effective_price(menu_item, order.branch, variant, modifiers)
    oi = OrderItem.objects.create(organization=order.organization, order=order, menu_item=menu_item, variant=variant,
                                  name=menu_item.name, unit_price=price, quantity=quantity, note=note)
    oi.modifiers.set(modifiers)
    return oi


@transaction.atomic
def transition(order, new_status, user=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if new_status not in ORDER_TRANSITIONS[order.status]:
        raise ValidationError(f"illegal transition {order.status} -> {new_status}")
    if new_status == "open" and not order.items.exists():
        raise ValidationError("cannot open an empty order")
    if new_status == "cancelled" and order.paid > 0:
        raise ValidationError("refund payments before cancelling")
    if new_status == "completed" and order.payment_status != "paid":
        raise ValidationError("order must be fully paid before completion")
    if new_status == "sent_to_kitchen":
        stock.reserve_for_order(order)
        create_tickets(order)
    if new_status == "cancelled":
        stock.release_order(order)
        order.tickets.update(status="served")
        if order.table_id:
            order.table.status = "cleaning"; order.table.save(update_fields=["status"])
    if new_status == "completed" and order.table_id:
        order.table.status = "cleaning"; order.table.save(update_fields=["status"])
    if new_status == "served" and order.table_id and order.payment_status != "paid":
        order.table.status = "waiting_payment"; order.table.save(update_fields=["status"])
    old, order.status = order.status, new_status
    order.save(update_fields=["status", "updated_at"])
    log(order, "status", user, **{"from": old, "to": new_status})
    broadcast(order, "order.status")
    return order


def create_tickets(order):
    by_station = {}
    for it in order.items.exclude(status="cancelled").select_related("menu_item"):
        by_station.setdefault(it.menu_item.station_id, []).append(it)
    for station_id, items in by_station.items():
        t = KitchenTicket.objects.create(organization=order.organization, branch=order.branch, order=order, station_id=station_id,
                                         sequence=KitchenTicket.objects.filter(branch=order.branch).count() + 1)
        KitchenTicketItem.objects.bulk_create([KitchenTicketItem(ticket=t, order_item=i) for i in items])
        broadcast(order, "ticket.created", ticket=str(t.id))


@transaction.atomic
def advance_ticket(ticket, new_status, user=None):
    flow = {"pending": "preparing", "preparing": "ready", "ready": "served"}
    ticket = KitchenTicket.objects.select_for_update().get(pk=ticket.pk)
    if flow.get(ticket.status) != new_status:
        raise ValidationError(f"illegal ticket transition {ticket.status} -> {new_status}")
    now = timezone.now()
    ticket.status = new_status
    setattr(ticket, {"preparing": "started_at", "ready": "ready_at", "served": "served_at"}[new_status], now)
    ticket.save()
    ticket.items.update(status=new_status)
    ticket_items = [ti.order_item for ti in ticket.items.select_related("order_item__menu_item")]
    OrderItem.objects.filter(pk__in=[i.pk for i in ticket_items]).update(status=new_status)
    order = ticket.order
    if new_status == "ready":
        for oi in ticket_items:
            stock.consume_for_order_item(order, oi)
            cost = sum((q * (avg_cost(order.branch, ing)) for ing, q in stock.item_requirements(oi).items()), Decimal("0"))
            fin.post_cogs(order.organization, order.branch, oi.id, cost, now.date())
    # roll the order status up from its tickets
    statuses = set(order.tickets.values_list("status", flat=True))
    target = "served" if statuses == {"served"} else "ready" if statuses <= {"ready", "served"} else \
        "preparing" if statuses & {"preparing", "ready", "served"} else None
    if target and target != order.status and target in ORDER_TRANSITIONS.get(order.status, set()):
        transition(order, target, user)
    elif target == "ready" and order.status == "sent_to_kitchen":
        transition(order, "preparing", user); transition(order, "ready", user)
    broadcast(order, "ticket.status", ticket=str(ticket.id), status=new_status)
    return ticket


def avg_cost(branch, ingredient):
    from apps.inventory.models import StockMovement
    from django.db.models import Sum, F
    r = StockMovement.objects.filter(branch=branch, ingredient=ingredient, kind="receipt").aggregate(q=Sum("quantity"), v=Sum(F("quantity") * F("unit_cost")))
    return (r["v"] / r["q"]) if r["q"] else Decimal("0")


@transaction.atomic
def pay(order, user, method, amount, operation_id, reference="", cash_session=None, item_ids=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    existing = Payment.objects.filter(operation_id=operation_id).first()
    if existing:
        return existing, False
    if order.status in ("draft", "cancelled"):
        raise ValidationError("order cannot accept payments in this status")
    amount = m(amount)
    if amount <= 0 or order.paid + amount > order.total:
        raise ValidationError("invalid payment amount")
    if method == "card" and not reference:
        raise ValidationError("card payments require the terminal/provider reference")
    p = Payment.objects.create(organization=order.organization, order=order, method=method, amount=amount,
                               reference=reference, operation_id=operation_id, created_by=user, cash_session=cash_session)
    if item_ids:  # item-level allocation for split bills
        items = list(order.items.filter(pk__in=item_ids, paid_by__isnull=True))
        if len(items) != len(set(map(str, item_ids))):
            raise ValidationError("some items are already paid or do not belong to this order")
        OrderItem.objects.filter(pk__in=[i.pk for i in items]).update(paid_by=p)
    log(order, "payment", user, amount=str(amount), method=method)
    if order.payment_status == "paid":
        fin.post_sale(order)
        award_loyalty(order)
    return p, True


def award_loyalty(order, points_per_unit=1):
    """1 point per whole currency unit of the order total, awarded once when the order becomes fully paid."""
    if order.customer_id and not order.events.filter(kind="loyalty").exists():
        from .models import Customer
        c = Customer.objects.select_for_update().get(pk=order.customer_id)
        c.loyalty_points += int(order.total) * points_per_unit
        c.save(update_fields=["loyalty_points"])
        log(order, "loyalty", None, points=int(order.total) * points_per_unit)


def split_preview(order, groups):
    """groups: list of lists of item ids. Returns the amount each group owes (tax/discount shared proportionally;
    the last group absorbs rounding so the shares always add up to the order total)."""
    ids = [str(i.id) for i in order.items.exclude(status="cancelled")]
    flat = sorted(str(x) for g in groups for x in g)
    if flat != sorted(ids):
        raise ValidationError("each item must be assigned to exactly one split")
    by_id = {str(i.id): i for i in order.items.all()}
    shares, running = [], Decimal("0.00")
    for n, g in enumerate(groups):
        if n == len(groups) - 1:
            shares.append(order.total - running)
        else:
            sub = sum((by_id[str(x)].unit_price * by_id[str(x)].quantity for x in g), Decimal("0"))
            share = m(order.total * sub / order.subtotal) if order.subtotal else Decimal("0.00")
            shares.append(share); running += share
    return shares


@transaction.atomic
def clock(employee, direction):
    from .models import Attendance
    open_rec = Attendance.objects.filter(employee=employee, clock_out__isnull=True).first()
    if direction == "in":
        if open_rec:
            raise ValidationError("already clocked in")
        return Attendance.objects.create(organization=employee.organization, branch=employee.branch, employee=employee, clock_in=timezone.now())
    if not open_rec:
        raise ValidationError("not clocked in")
    open_rec.clock_out = timezone.now(); open_rec.save(); return open_rec


@transaction.atomic
def refund(order, user, amount, method, reason, operation_id):
    order = Order.objects.select_for_update().get(pk=order.pk)
    ex = Refund.objects.filter(operation_id=operation_id).first()
    if ex:
        return ex
    amount = m(amount)
    if amount <= 0 or amount > order.paid:
        raise ValidationError("invalid refund amount")
    r = Refund.objects.create(organization=order.organization, order=order, amount=amount, method=method,
                              reason=reason, operation_id=operation_id, created_by=user)
    Payment.objects.create(organization=order.organization, order=order, method=method, amount=-amount,
                           operation_id=f"refund:{operation_id}", reference=reason, created_by=user)
    fin.post_refund(r)
    log(order, "refund", user, amount=str(amount))
    return r


@transaction.atomic
def move_table(order, new_table, user):
    if new_table.branch_id != order.branch_id:
        raise ValidationError("table in another branch")
    if Order.objects.filter(table=new_table).exclude(status__in=["completed", "cancelled"]).exists():
        raise ValidationError("target table is occupied")
    old = order.table
    order.table = new_table; order.save(update_fields=["table"])
    new_table.status = "occupied"; new_table.save(update_fields=["status"])
    if old:
        old.status = "cleaning"; old.save(update_fields=["status"])
    log(order, "table_transfer", user, to=str(new_table.id))
    return order


@transaction.atomic
def merge_orders(target, source, user):
    if target.branch_id != source.branch_id or target.pk == source.pk:
        raise ValidationError("orders cannot be merged")
    if any(o.status not in ("draft", "open") or o.payments.exists() for o in (target, source)):
        raise ValidationError("only unsent, unpaid orders can be merged")
    source.items.update(order=target)
    recalc(target)
    source.status = "cancelled"; source.save(update_fields=["status"])
    if source.table_id:
        source.table.status = "available"; source.table.save(update_fields=["status"])
    log(target, "merged", user, source=str(source.id))
    return target


def open_session(org, branch, user, terminal, opening_cash):
    if CashSession.objects.filter(terminal=terminal, status="open").exists():
        raise ValidationError("a session is already open on this terminal")
    return CashSession.objects.create(organization=org, branch=branch, terminal=terminal, opened_by=user,
                                      opening_cash=m(opening_cash))


@transaction.atomic
def close_session(session, user, actual_cash, variance_limit=Decimal("5.00"), can_approve=False):
    session = CashSession.objects.select_for_update().get(pk=session.pk)
    if session.status != "open":
        raise ValidationError("session already closed; closed sessions cannot be altered")
    from django.db.models import Sum
    cash_sales = session.payments.filter(method="cash").aggregate(s=Sum("amount"))["s"] or Decimal("0")
    moves = Decimal("0")
    for mv in session.movements.all():
        moves += mv.amount if mv.kind == "in" else -mv.amount
    session.expected_cash = session.opening_cash + cash_sales + moves
    session.actual_cash = m(actual_cash)
    if abs(session.actual_cash - session.expected_cash) > variance_limit and not can_approve:
        raise ValidationError("variance exceeds limit; manager approval required")
    session.status, session.closed_at = "closed", timezone.now()
    if can_approve:
        session.approved_by = user
    session.save()
    fin.post_cash_variance(session)
    return session


@transaction.atomic
def assign_driver(delivery, driver):
    if not driver.is_driver or not driver.driver_available or driver.branch_id != delivery.branch_id:
        raise ValidationError("driver unavailable")
    delivery.driver, delivery.status = driver, "assigned"; delivery.save()
    driver.driver_available = False; driver.save(update_fields=["driver_available"])
    return delivery


@transaction.atomic
def finish_delivery(delivery, outcome, reason=""):
    allowed = {"assigned": {"out_for_delivery", "cancelled"}, "out_for_delivery": {"delivered", "failed"},
               "pending": {"cancelled"}}
    if outcome not in allowed.get(delivery.status, set()):
        raise ValidationError("illegal delivery transition")
    delivery.status = outcome
    if outcome == "delivered":
        delivery.delivered_at = timezone.now()
    if outcome == "failed":
        delivery.failure_reason = reason
    delivery.save()
    if outcome in ("delivered", "failed", "cancelled") and delivery.driver_id:
        delivery.driver.driver_available = True; delivery.driver.save(update_fields=["driver_available"])
    return delivery


def broadcast(order, event, **extra):
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        layer = get_channel_layer()
        if layer:
            async_to_sync(layer.group_send)(f"kitchen_{order.branch_id}", {"type": "kitchen.event", "event": event,
                                            "order": str(order.id), "status": order.status, **extra})
    except Exception:  # live updates are best-effort; clients re-sync from the REST API on reconnect
        pass
