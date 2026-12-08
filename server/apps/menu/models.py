import uuid
from decimal import Decimal
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, F

M = dict(max_digits=12, decimal_places=2)


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    name = models.CharField(max_length=100)
    sort_order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)


class KitchenStation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.CASCADE, related_name="stations")
    name = models.CharField(max_length=80)
    printer_name = models.CharField(max_length=120, blank=True)


class MenuItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    station = models.ForeignKey(KitchenStation, null=True, blank=True, on_delete=models.SET_NULL, related_name="items")
    name = models.CharField(max_length=150)
    sku = models.CharField(max_length=40)
    description = models.TextField(blank=True)
    image = models.CharField(max_length=500, blank=True)
    base_price = models.DecimalField(validators=[MinValueValidator(Decimal("0"))], **M)
    available = models.BooleanField(default=True)
    schedule = models.JSONField(default=dict, blank=True)  # {"days":[0-6],"from":"07:00","to":"11:00"}
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "sku"], name="uniq_sku_per_org"),
                       models.CheckConstraint(check=Q(base_price__gte=0), name="menu_price_nonneg")]


class Variant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name="variants")
    name = models.CharField(max_length=60)  # e.g. Large
    price_delta = models.DecimalField(**M, default=0)


class ModifierGroup(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=80)
    min_select = models.PositiveSmallIntegerField(default=0)  # >0 means mandatory
    max_select = models.PositiveSmallIntegerField(default=1)
    items = models.ManyToManyField(MenuItem, blank=True, related_name="modifier_groups")

    class Meta:
        constraints = [models.CheckConstraint(check=Q(max_select__gte=F("min_select")), name="modgroup_min_le_max")]


class Modifier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    group = models.ForeignKey(ModifierGroup, on_delete=models.CASCADE, related_name="modifiers")
    name = models.CharField(max_length=80)
    price_delta = models.DecimalField(**M, default=0)


class BranchMenuItem(models.Model):
    """Branch-specific availability and price override."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.CASCADE, related_name="menu_overrides")
    item = models.ForeignKey(MenuItem, on_delete=models.CASCADE, related_name="branch_overrides")
    price = models.DecimalField(**M, null=True, blank=True)
    available = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["branch", "item"], name="uniq_branch_item")]


def effective_price(item, branch, variant=None, modifiers=()):
    ov = BranchMenuItem.objects.filter(branch=branch, item=item).first()
    price = ov.price if ov and ov.price is not None else item.base_price
    if variant:
        price += variant.price_delta
    for m in modifiers:
        price += m.price_delta
    return price


def validate_modifier_selection(item, selected):
    """Enforce mandatory/min/max rules per modifier group."""
    from django.core.exceptions import ValidationError
    by_group = {}
    for m in selected:
        by_group.setdefault(m.group_id, []).append(m)
    for g in item.modifier_groups.all():
        n = len(by_group.get(g.id, []))
        if n < g.min_select or n > g.max_select:
            raise ValidationError(f"{g.name}: choose between {g.min_select} and {g.max_select}")
    allowed = {g.id for g in item.modifier_groups.all()}
    if any(gid not in allowed for gid in by_group):
        raise ValidationError("modifier does not belong to this item")
