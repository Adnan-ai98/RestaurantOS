import uuid
from django.db import models
from django.db.models import Q

Q4 = dict(max_digits=14, decimal_places=4)
M = dict(max_digits=14, decimal_places=2)


class Unit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    code = models.CharField(max_length=10)
    family = models.CharField(max_length=10, choices=[("mass", "mass"), ("volume", "volume"), ("count", "count")])
    to_base = models.DecimalField(max_digits=14, decimal_places=6, default=1)  # factor to g / ml / each

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_unit_code")]


class Ingredient(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=150)
    sku = models.CharField(max_length=40, blank=True)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    min_stock = models.DecimalField(**Q4, default=0)
    track_batches = models.BooleanField(default=False)
    active = models.BooleanField(default=True)


class Recipe(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    menu_item = models.OneToOneField("menu.MenuItem", on_delete=models.CASCADE, related_name="recipe")
    yield_portions = models.DecimalField(max_digits=8, decimal_places=2, default=1)


class RecipeIngredient(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="lines")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT)
    quantity = models.DecimalField(**Q4)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT)
    substitute_for = models.ForeignKey(Ingredient, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.CheckConstraint(check=Q(quantity__gt=0), name="recipe_qty_positive")]


class StockMovement(models.Model):
    """Append-only ledger. Rows are never updated or deleted; corrections are new rows."""
    KINDS = ["receipt", "adjustment", "reserve", "release", "consume", "waste", "transfer_out", "transfer_in", "reversal"]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=20, choices=[(k, k) for k in KINDS])
    quantity = models.DecimalField(**Q4)          # signed; reserve(+)/release(-) affect reserved only
    unit_cost = models.DecimalField(**Q4, default=0)
    source_type = models.CharField(max_length=40)
    source_id = models.CharField(max_length=64)
    idempotency_key = models.CharField(max_length=160, unique=True)
    batch_code = models.CharField(max_length=40, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["branch", "ingredient"])]
        constraints = [models.CheckConstraint(check=~Q(source_type="") & ~Q(source_id=""), name="movement_has_source")]

    def save(self, *a, **k):
        if not self._state.adding:
            raise PermissionError("stock movements are immutable")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise PermissionError("stock movements cannot be deleted")


class WasteRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT)
    quantity = models.DecimalField(**Q4)
    reason = models.CharField(max_length=200)
    created_by = models.ForeignKey("identity.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)


class StockTransfer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    from_branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    to_branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT)
    quantity = models.DecimalField(**Q4)
    created_at = models.DateTimeField(auto_now_add=True)


class Supplier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=200)
    contact_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    active = models.BooleanField(default=True)


class PurchaseOrder(models.Model):
    STATUS = [("draft", "draft"), ("submitted", "submitted"), ("approved", "approved"),
              ("partially_received", "partially_received"), ("received", "received"), ("cancelled", "cancelled")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(max_length=20, choices=STATUS, default="draft")
    created_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey("identity.User", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)


class PurchaseOrderItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT)
    quantity = models.DecimalField(**Q4)
    unit_cost = models.DecimalField(**Q4)
    received_quantity = models.DecimalField(**Q4, default=0)


class GoodsReceipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    received_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    total_cost = models.DecimalField(**M, default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class SupplierPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(**M)
    method = models.CharField(max_length=20, default="cash")
    reference = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
