"""Inventory ledger: every change is an append-only movement with a source reference.
Distinguishes on-hand, reserved, and consumed quantities."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Tuple
import uuid

from .money import qty, to_decimal

# base-unit conversion factors (to grams / millilitres / each)
UNIT_FACTORS = {"g": "1", "kg": "1000", "ml": "1", "l": "1000", "each": "1", "dozen": "12"}
UNIT_FAMILY = {"g": "mass", "kg": "mass", "ml": "vol", "l": "vol", "each": "count", "dozen": "count"}


class InventoryError(Exception):
    pass


def convert(amount, from_unit, to_unit) -> Decimal:
    if UNIT_FAMILY.get(from_unit) != UNIT_FAMILY.get(to_unit) or from_unit not in UNIT_FACTORS:
        raise InventoryError(f"cannot convert {from_unit} to {to_unit}")
    return qty(to_decimal(amount) * Decimal(UNIT_FACTORS[from_unit]) / Decimal(UNIT_FACTORS[to_unit]))


@dataclass(frozen=True)
class Movement:
    id: str
    branch: str
    ingredient: str
    kind: str          # receipt|adjustment|reserve|release|consume|waste|transfer_out|transfer_in|reversal
    quantity: Decimal  # signed effect on on_hand (reserve/release affect reserved only)
    source_type: str
    source_id: str
    key: str
    unit_cost: Decimal = Decimal("0")


class StockLedger:
    def __init__(self, allow_negative=False):
        self.movements: List[Movement] = []
        self._keys: Dict[str, Movement] = {}
        self.allow_negative = allow_negative

    def _sum(self, branch, ingredient, kinds, field_sign=1):
        return sum((m.quantity for m in self.movements
                    if m.branch == branch and m.ingredient == ingredient and m.kind in kinds), Decimal("0"))

    def on_hand(self, branch, ingredient):
        return self._sum(branch, ingredient,
                         {"receipt", "adjustment", "consume", "waste", "transfer_out", "transfer_in", "reversal"})

    def reserved(self, branch, ingredient):
        return self._sum(branch, ingredient, {"reserve", "release"})  # reserve +, release -

    def available(self, branch, ingredient):
        return self.on_hand(branch, ingredient) - self.reserved(branch, ingredient)

    def _add(self, branch, ingredient, kind, quantity, source_type, source_id, key, unit_cost=0):
        if not source_type or not source_id:
            raise InventoryError("every stock movement needs a source reference")
        if key in self._keys:
            return self._keys[key]  # idempotent replay
        m = Movement(str(uuid.uuid4()), branch, ingredient, kind, qty(quantity), source_type, source_id,
                     key, to_decimal(unit_cost))
        self.movements.append(m)
        self._keys[key] = m
        return m

    def receive(self, branch, ingredient, quantity, source_id, unit_cost, key=None):
        if qty(quantity) <= 0:
            raise InventoryError("receipt quantity must be positive")
        return self._add(branch, ingredient, "receipt", quantity, "goods_receipt", source_id,
                         key or f"receipt:{source_id}:{ingredient}", unit_cost)

    def reserve(self, branch, ingredient, quantity, order_id):
        q = qty(quantity)
        key = f"reserve:{order_id}:{ingredient}"
        if key in self._keys:
            return self._keys[key]
        if not self.allow_negative and self.available(branch, ingredient) < q:
            raise InventoryError(f"insufficient available stock for {ingredient}")
        return self._add(branch, ingredient, "reserve", q, "order", order_id, key)

    def release(self, branch, ingredient, quantity, order_id):
        return self._add(branch, ingredient, "release", -qty(quantity), "order", order_id,
                         f"release:{order_id}:{ingredient}")

    def consume(self, branch, ingredient, quantity, order_id):
        """Consumption happens when the kitchen marks the item ready (defined rule);
        it converts the reservation into an on-hand decrease."""
        q = qty(quantity)
        key = f"consume:{order_id}:{ingredient}"
        if key in self._keys:
            return self._keys[key]
        if not self.allow_negative and self.on_hand(branch, ingredient) < q:
            raise InventoryError(f"insufficient on-hand stock for {ingredient}")
        reserved_key = f"reserve:{order_id}:{ingredient}"
        if reserved_key in self._keys and f"release:{order_id}:{ingredient}" not in self._keys:
            self.release(branch, ingredient, q, order_id)
        return self._add(branch, ingredient, "consume", -q, "order", order_id, key)

    def reverse_consumption(self, branch, ingredient, order_id):
        orig = self._keys.get(f"consume:{order_id}:{ingredient}")
        if not orig:
            raise InventoryError("no consumption to reverse")
        return self._add(branch, ingredient, "reversal", -orig.quantity, "order", order_id,
                         f"reverse-consume:{order_id}:{ingredient}")

    def record_waste(self, branch, ingredient, quantity, waste_id, reason):
        if not reason:
            raise InventoryError("waste requires a reason")
        return self._add(branch, ingredient, "waste", -qty(quantity), "waste_record", waste_id, f"waste:{waste_id}")

    def adjust(self, branch, ingredient, delta, adjustment_id):
        return self._add(branch, ingredient, "adjustment", delta, "adjustment", adjustment_id, f"adj:{adjustment_id}")

    def transfer(self, src, dst, ingredient, quantity, transfer_id):
        q = qty(quantity)
        if self.on_hand(src, ingredient) < q:
            raise InventoryError("insufficient stock to transfer")
        self._add(src, ingredient, "transfer_out", -q, "stock_transfer", transfer_id, f"xfer-out:{transfer_id}:{ingredient}")
        return self._add(dst, ingredient, "transfer_in", q, "stock_transfer", transfer_id, f"xfer-in:{transfer_id}:{ingredient}")

    def valuation(self, branch, ingredient) -> Decimal:
        """Weighted average cost over receipts applied to current on-hand."""
        rec = [m for m in self.movements if m.branch == branch and m.ingredient == ingredient and m.kind == "receipt"]
        total_q = sum((m.quantity for m in rec), Decimal("0"))
        if total_q == 0:
            return Decimal("0")
        avg = sum((m.quantity * m.unit_cost for m in rec), Decimal("0")) / total_q
        return (avg * self.on_hand(branch, ingredient)).quantize(Decimal("0.01"))
