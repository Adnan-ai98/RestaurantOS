import uuid
from django.db import models
from django.db.models import Q, F

M = dict(max_digits=14, decimal_places=2)


class Account(models.Model):
    TYPES = [(t, t) for t in ("asset", "liability", "equity", "revenue", "expense")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    code = models.CharField(max_length=10)
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=10, choices=TYPES)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_account_code")]


class FiscalPeriod(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    start = models.DateField()
    end = models.DateField()
    closed = models.BooleanField(default=False)


class JournalEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", null=True, on_delete=models.PROTECT, related_name="+")
    date = models.DateField()
    memo = models.CharField(max_length=300, blank=True)
    source_type = models.CharField(max_length=40)
    source_id = models.CharField(max_length=64)
    idempotency_key = models.CharField(max_length=160, unique=True)
    reversal_of = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by")
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *a, **k):
        if not self._state.adding:
            raise PermissionError("posted journal entries are immutable")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise PermissionError("posted journal entries cannot be deleted; post a reversal")


class JournalLine(models.Model):
    id = models.BigAutoField(primary_key=True)
    entry = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="lines")
    debit = models.DecimalField(**M, default=0)
    credit = models.DecimalField(**M, default=0)

    class Meta:
        constraints = [models.CheckConstraint(
            check=(Q(debit__gt=0, credit=0) | Q(credit__gt=0, debit=0)), name="line_one_sided_positive")]

    def save(self, *a, **k):
        if not self._state.adding:
            raise PermissionError("journal lines are immutable")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise PermissionError("journal lines cannot be deleted")


class ExpenseCategory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=100)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)


class Expense(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT, related_name="+")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT)
    amount = models.DecimalField(**M)
    method = models.CharField(max_length=20, default="cash")
    description = models.CharField(max_length=300, blank=True)
    date = models.DateField()
    status = models.CharField(max_length=12, default="pending",
                              choices=[("pending", "pending"), ("approved", "approved"), ("rejected", "rejected")])
    created_by = models.ForeignKey("identity.User", on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey("identity.User", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    attachment = models.CharField(max_length=500, blank=True)
