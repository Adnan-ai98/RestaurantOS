"""Inventory services: single entry points for every stock change. All run in transactions and are
idempotent via StockMovement.idempotency_key."""
from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from rest_framework.exceptions import ValidationError

from .models import StockMovement, Ingredient, PurchaseOrder, PurchaseOrderItem, GoodsReceipt, WasteRecord, StockTransfer

Q = Decimal("0.0001")


def _q(v):
    return Decimal(str(v)).quantize(Q)


def _sum(branch, ingredient, kinds):
    return StockMovement.objects.filter(branch=branch, ingredient=ingredient, kind__in=kinds).aggregate(
        s=Sum("quantity"))["s"] or Decimal("0")


def on_hand(branch, ingredient):
    return _sum(branch, ingredient, ["receipt", "adjustment", "consume", "waste", "transfer_out", "transfer_in", "reversal"])


def reserved(branch, ingredient):
    return _sum(branch, ingredient, ["reserve", "release"])


def available(branch, ingredient):
    return on_hand(branch, ingredient) - reserved(branch, ingredient)


def record(org, branch, ingredient, kind, quantity, source_type, source_id, key, unit_cost=0, **extra):
    mv, created = StockMovement.objects.get_or_create(
        idempotency_key=key,
        defaults=dict(organization=org, branch=branch, ingredient=ingredient, kind=kind, quantity=_q(quantity),
                      unit_cost=_q(unit_cost), source_type=source_type, source_id=str(source_id), **extra))
    return mv


@transaction.atomic
def reserve_for_order(order):
    """Reserve recipe ingredients when an order is sent to the kitchen."""
    for ing, qty in order_requirements(order).items():
        Ingredient.objects.select_for_update().get(pk=ing.pk)  # serialize concurrent reservations
        if available(order.branch, ing) < qty:
            raise ValidationError(f"insufficient stock for {ing.name}")
        record(order.organization, order.branch, ing, "reserve", qty, "order", order.id, f"reserve:{order.id}:{ing.id}")


@transaction.atomic
def consume_for_order_item(order, item):
    """Consumption happens when the kitchen marks the item ready."""
    for ing, qty in item_requirements(item).items():
        key = f"consume:{item.id}:{ing.id}"
        record(order.organization, order.branch, ing, "release", -qty, "order_item", item.id, f"release:{item.id}:{ing.id}")
        record(order.organization, order.branch, ing, "consume", -qty, "order_item", item.id, key)


def item_requirements(item):
    out = {}
    recipe = getattr(item.menu_item, "recipe", None)
    if not recipe:
        return out
    for line in recipe.lines.select_related("ingredient", "unit", "ingredient__unit"):
        base = line.quantity * line.unit.to_base / line.ingredient.unit.to_base / recipe.yield_portions
        out[line.ingredient] = out.get(line.ingredient, Decimal("0")) + _q(base * item.quantity)
    return out


def order_requirements(order):
    out = {}
    for it in order.items.select_related("menu_item"):
        for ing, q in item_requirements(it).items():
            out[ing] = out.get(ing, Decimal("0")) + q
    return out


@transaction.atomic
def release_order(order):
    for ing, qty in order_requirements(order).items():
        key = f"release-order:{order.id}:{ing.id}"
        if reserved(order.branch, ing) >= qty:
            record(order.organization, order.branch, ing, "release", -qty, "order", order.id, key)


@transaction.atomic
def waste(org, branch, ingredient, quantity, reason, user):
    if not reason:
        raise ValidationError("reason required")
    w = WasteRecord.objects.create(organization=org, branch=branch, ingredient=ingredient, quantity=_q(quantity),
                                   reason=reason, created_by=user)
    if on_hand(branch, ingredient) < _q(quantity):
        raise ValidationError("waste exceeds on-hand stock")
    record(org, branch, ingredient, "waste", -_q(quantity), "waste_record", w.id, f"waste:{w.id}")
    return w


@transaction.atomic
def transfer(org, src, dst, ingredient, quantity, user=None):
    if src.pk == dst.pk:
        raise ValidationError("same branch")
    if on_hand(src, ingredient) < _q(quantity):
        raise ValidationError("insufficient stock to transfer")
    t = StockTransfer.objects.create(organization=org, from_branch=src, to_branch=dst, ingredient=ingredient, quantity=_q(quantity))
    record(org, src, ingredient, "transfer_out", -_q(quantity), "stock_transfer", t.id, f"xout:{t.id}")
    record(org, dst, ingredient, "transfer_in", _q(quantity), "stock_transfer", t.id, f"xin:{t.id}")
    return t


@transaction.atomic
def approve_po(po, user):
    if po.status not in ("draft", "submitted"):
        raise ValidationError("invalid status")
    if po.created_by_id == user.id:
        raise ValidationError("separation of duties: the creator cannot approve their own purchase order")
    po.status, po.approved_by = "approved", user
    po.save()
    return po


@transaction.atomic
def receive_goods(po, lines, user):
    """lines: [(po_item, quantity, batch_code, expires_on)]; supports partial receipts. Posts accounting."""
    from apps.finance.services import post_goods_receipt
    if po.status not in ("approved", "partially_received"):
        raise ValidationError("purchase order is not approved")
    gr = GoodsReceipt.objects.create(organization=po.organization, purchase_order=po, received_by=user)
    total = Decimal("0")
    for item, q, batch, exp in lines:
        item = PurchaseOrderItem.objects.select_for_update().get(pk=item.pk)
        q = _q(q)
        if q <= 0 or item.received_quantity + q > item.quantity:
            raise ValidationError(f"invalid quantity for {item.ingredient.name}")
        item.received_quantity += q; item.save()
        record(po.organization, po.branch, item.ingredient, "receipt", q, "goods_receipt", gr.id,
               f"grn:{gr.id}:{item.id}", item.unit_cost, batch_code=batch or "", expires_on=exp)
        total += q * item.unit_cost
    gr.total_cost = total.quantize(Decimal("0.01")); gr.save()
    done = all(i.received_quantity >= i.quantity for i in po.items.all())
    po.status = "received" if done else "partially_received"; po.save()
    post_goods_receipt(gr)
    return gr
