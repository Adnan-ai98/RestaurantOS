"""Order state machine. Order status and payment status are separate; status can only
change through validated transitions."""
from __future__ import annotations
from decimal import Decimal
from typing import Dict, List, Set

from .money import money

ORDER_TRANSITIONS: Dict[str, Set[str]] = {
    "draft": {"open", "cancelled"},
    "open": {"sent_to_kitchen", "cancelled"},
    "sent_to_kitchen": {"preparing", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"served"},
    "served": {"completed"},
    "completed": set(),
    "cancelled": set(),
}


class OrderError(Exception):
    pass


class Order:
    def __init__(self, order_id, order_type, items, tax_rate="0", discount="0", service_charge="0"):
        if order_type not in {"dine_in", "takeaway", "delivery", "counter"}:
            raise OrderError("invalid order type")
        self.id = order_id
        self.order_type = order_type
        self.status = "draft"
        self.items = list(items)  # (name, unit_price, quantity)
        self.tax_rate = Decimal(str(tax_rate))
        self.discount = money(discount)
        self.service_charge = money(service_charge)
        self.payments: Dict[str, Decimal] = {}  # operation_id -> amount (negative = refund)
        self.events: List[tuple] = []

    # ---- totals ----
    @property
    def subtotal(self):
        return money(sum((Decimal(str(p)) * Decimal(str(q)) for _, p, q in self.items), Decimal("0")))

    @property
    def taxable(self):
        return max(self.subtotal - self.discount + self.service_charge, Decimal("0.00"))

    @property
    def tax(self):
        return money(self.taxable * self.tax_rate)

    @property
    def total(self):
        return self.taxable + self.tax

    # ---- state ----
    def transition(self, new_status):
        if new_status not in ORDER_TRANSITIONS[self.status]:
            raise OrderError(f"illegal transition {self.status} -> {new_status}")
        if new_status == "cancelled" and self.paid > 0:
            raise OrderError("refund payments before cancelling")
        if new_status == "completed" and self.payment_status != "paid":
            raise OrderError("order must be fully paid before completion")
        if new_status in {"open"} and not self.items:
            raise OrderError("cannot open an empty order")
        self.events.append((self.status, new_status))
        self.status = new_status

    @property
    def paid(self):
        return sum(self.payments.values(), Decimal("0.00"))

    @property
    def payment_status(self):
        paid = self.paid
        if paid <= 0 and not any(v > 0 for v in self.payments.values()):
            return "unpaid"
        if paid <= 0:
            return "refunded"
        if paid < self.total:
            return "partially_refunded" if any(v < 0 for v in self.payments.values()) else "partially_paid"
        return "paid"

    def pay(self, operation_id, amount):
        """Idempotent on operation_id: replays are ignored, never double-counted."""
        amount = money(amount)
        if operation_id in self.payments:
            return False
        if self.status in {"draft", "cancelled"}:
            raise OrderError("cannot pay an order in this status")
        if amount <= 0:
            raise OrderError("payment must be positive")
        if self.paid + amount > self.total:
            raise OrderError("payment exceeds balance")
        self.payments[operation_id] = amount
        return True

    def refund(self, operation_id, amount):
        amount = money(amount)
        if operation_id in self.payments:
            return False
        if amount <= 0 or amount > self.paid:
            raise OrderError("invalid refund amount")
        self.payments[operation_id] = -amount
        return True

    def split_by_items(self, groups):
        """Split into per-group totals; every item index must appear exactly once."""
        flat = sorted(i for g in groups for i in g)
        if flat != list(range(len(self.items))):
            raise OrderError("each item must be assigned to exactly one split")
        shares = []
        for g in groups:
            sub = money(sum((Decimal(str(self.items[i][1])) * Decimal(str(self.items[i][2])) for i in g), Decimal("0")))
            shares.append(sub)
        # distribute discount/service/tax proportionally; last share absorbs rounding
        totals, running = [], Decimal("0.00")
        for idx, sub in enumerate(shares):
            if idx == len(shares) - 1:
                totals.append(self.total - running)
            else:
                share = money(self.total * sub / self.subtotal) if self.subtotal else Decimal("0.00")
                totals.append(share)
                running += share
        return totals
