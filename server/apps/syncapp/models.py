import uuid
from django.db import models


class SyncCursor(models.Model):
    terminal = models.OneToOneField("tenancy.Terminal", on_delete=models.CASCADE, related_name="cursor")
    last_seq = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class OutboxEvent(models.Model):
    """Server-side record of every terminal event ever received (the processed-events ledger)."""
    event_id = models.UUIDField(primary_key=True)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    terminal = models.ForeignKey("tenancy.Terminal", on_delete=models.PROTECT, related_name="events")
    seq = models.PositiveBigIntegerField()
    type = models.CharField(max_length=40)
    schema_version = models.PositiveSmallIntegerField()
    payload = models.JSONField()
    status = models.CharField(max_length=12, default="applied")  # applied|conflict|rejected
    detail = models.CharField(max_length=300, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["terminal", "seq"], name="uniq_terminal_seq")]


class IdempotencyKey(models.Model):
    key = models.CharField(max_length=160, primary_key=True)
    response = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
