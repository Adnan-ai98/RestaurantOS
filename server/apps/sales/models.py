import uuid
from decimal import Decimal
from django.db import models
from django.db.models import Q

M = dict(max_digits=12, decimal_places=2)

ORDER_TRANSITIONS = {
    "draft": {"open", "cancelled"}, "open": {"sent_to_kitchen", "cancelled"},
    "sent_to_kitchen": {"preparing", "cancelled"}, "preparing": {"ready", "cancelled"},
    "ready": {"served"}, "served": {"completed"}, "completed": set(), "cancelled": set(),
}


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    loyalty_points = models.PositiveIntegerField(default=0)
    balance = models.DecimalField(**M, default=0)


class CustomerAddress(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=40, default="Home")
    line = models.CharField(max_length=300)


class Order(models.Model):
    TYPES = [(t, t) for t in ("dine_in", "takeaway", "delivery", "counter")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # client may supply for offline orders
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="orders")
    number = models.CharField(max_length=30, blank=True)
    order_type = models.CharField(max_length=10, choices=TYPES)
    status = models.CharField(max_length=20, default="draft")
    table = models.ForeignKey("tenancy.Table", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    notes = models.CharField(max_length=300, blank=True)
    held = models.BooleanField(default=False)
    discount_total = models.DecimalField(**M, default=0)
    service_charge = models.DecimalField(**M, default=0)
    subtotal = models.DecimalField(**M, default=0)
    taxable_total = models.DecimalField(**M, default=0)
    tax_total = models.DecimalField(**M, default=0)
    total = models.DecimalField(**M, default=0)
    created_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["organization", "branch", "-created_at"])]
        constraints = [
            # one active (non-final) order per table
            models.UniqueConstraint(fields=["table"], condition=~Q(status__in=["completed", "cancelled"]) & Q(table__isnull=False),
                                    name="one_active_order_per_table"),
            models.CheckConstraint(check=Q(total__gte=0), name="order_total_nonneg")]

    @property
    def paid(self):
        return sum((p.amount for p in self.payments.all()), Decimal("0.00"))

    @property
    def payment_status(self):
        paid, positive = self.paid, any(p.amount > 0 for p in self.payments.all())
        if not positive:
            return "unpaid"
        if paid <= 0:
            return "refunded"
        if paid < self.total:
            return "partially_refunded" if any(p.amount < 0 for p in self.payments.all()) else "partially_paid"
        return "paid"


class OrderItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    menu_item = models.ForeignKey("menu.MenuItem", on_delete=models.PROTECT)
    variant = models.ForeignKey("menu.Variant", null=True, blank=True, on_delete=models.PROTECT)
    modifiers = models.ManyToManyField("menu.Modifier", blank=True)
    name = models.CharField(max_length=150)           # snapshot at time of order
    unit_price = models.DecimalField(**M)              # snapshot (branch price + variant + modifiers)
    quantity = models.PositiveSmallIntegerField()
    note = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=12, default="pending")  # pending|preparing|ready|served|cancelled
    paid_by = models.ForeignKey("Payment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.CheckConstraint(check=Q(quantity__gt=0), name="orderitem_qty_positive")]


class OrderEvent(models.Model):
    id = models.BigAutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=40)
    detail = models.JSONField(default=dict)
    user = models.ForeignKey("identity.User", null=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(auto_now_add=True)


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=20)
    amount = models.DecimalField(**M)
    reference = models.CharField(max_length=80, blank=True)
    operation_id = models.CharField(max_length=80, unique=True)   # idempotency
    cash_session = models.ForeignKey("sales.CashSession", null=True, blank=True, on_delete=models.PROTECT, related_name="payments")
    created_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *a, **k):
        if not self._state.adding:
            raise PermissionError("payments are append-only; refund instead")
        super().save(*a, **k)


class Refund(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(**M)
    method = models.CharField(max_length=20)
    reason = models.CharField(max_length=200)
    operation_id = models.CharField(max_length=80, unique=True)
    created_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class KitchenTicket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="tickets")
    station = models.ForeignKey("menu.KitchenStation", null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=12, default="pending")  # pending|preparing|ready|served
    priority = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    served_at = models.DateTimeField(null=True, blank=True)
    sequence = models.PositiveBigIntegerField(default=0)


class KitchenTicketItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(KitchenTicket, on_delete=models.CASCADE, related_name="items")
    order_item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name="ticket_items")
    status = models.CharField(max_length=12, default="pending")


class CashSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    terminal = models.ForeignKey("tenancy.Terminal", null=True, on_delete=models.PROTECT, related_name="+")
    opened_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    opening_cash = models.DecimalField(**M)
    expected_cash = models.DecimalField(**M, default=0)
    actual_cash = models.DecimalField(**M, default=0)
    status = models.CharField(max_length=10, default="open")
    approved_by = models.ForeignKey("identity.User", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["terminal"], condition=Q(status="open"), name="one_open_session_per_terminal")]


class CashMovement(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(CashSession, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=10, choices=[("in", "in"), ("out", "out"), ("expense", "expense")])
    amount = models.DecimalField(**M)
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)


class DeliveryZone(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=100)
    fee = models.DecimalField(**M, default=0)
    min_order = models.DecimalField(**M, default=0)
    eta_minutes = models.PositiveSmallIntegerField(default=30)


class Employee(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    user = models.OneToOneField("identity.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="employee")
    name = models.CharField(max_length=150)
    position = models.CharField(max_length=60, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    is_driver = models.BooleanField(default=False)
    driver_available = models.BooleanField(default=True)
    active = models.BooleanField(default=True)


class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="shifts")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()


class Attendance(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance")
    clock_in = models.DateTimeField()
    clock_out = models.DateTimeField(null=True, blank=True)


class Delivery(models.Model):
    STATUS = [(s, s) for s in ("pending", "assigned", "out_for_delivery", "delivered", "failed", "cancelled")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="delivery")
    zone = models.ForeignKey(DeliveryZone, null=True, on_delete=models.SET_NULL)
    driver = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="deliveries")
    address = models.CharField(max_length=300)
    fee = models.DecimalField(**M, default=0)
    status = models.CharField(max_length=20, choices=STATUS, default="pending")
    cash_on_delivery = models.BooleanField(default=False)
    eta = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.CharField(max_length=200, blank=True)
