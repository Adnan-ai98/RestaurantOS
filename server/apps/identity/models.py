import uuid
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

PERMISSION_MODULES = ["dashboard", "pos", "orders", "tables", "kitchen", "menu", "recipes", "inventory",
                      "purchasing", "customers", "delivery", "employees", "cash", "payments", "expenses",
                      "accounting", "reports", "settings", "users"]
ALL_PERMS = [f"{m}.{v}" for m in PERMISSION_MODULES for v in ("view", "manage")] + \
            ["orders.refund", "orders.discount", "orders.cancel", "purchasing.approve", "expenses.approve",
             "cash.approve_variance", "accounting.reverse", "accounting.close_period", "tables.merge"]

ROLE_DEFAULTS = {
    "owner": ALL_PERMS,
    "admin": [p for p in ALL_PERMS if p != "accounting.close_period"],
    "branch_manager": [p for p in ALL_PERMS if p.split(".")[0] not in {"users", "accounting"} and p != "settings.manage"],
    "cashier": ["pos.view", "pos.manage", "orders.view", "orders.manage", "payments.view", "payments.manage",
                "cash.view", "cash.manage", "customers.view", "customers.manage", "tables.view", "menu.view"],
    "waiter": ["pos.view", "pos.manage", "orders.view", "orders.manage", "tables.view", "tables.manage", "menu.view",
               "customers.view"],
    "chef": ["kitchen.view", "kitchen.manage", "orders.view", "menu.view", "recipes.view", "inventory.view"],
    "inventory_manager": ["inventory.view", "inventory.manage", "purchasing.view", "purchasing.manage", "recipes.view",
                          "recipes.manage", "menu.view"],
    "accountant": ["accounting.view", "accounting.manage", "accounting.reverse", "accounting.close_period",
                   "reports.view", "expenses.view", "expenses.manage", "expenses.approve", "purchasing.view",
                   "dashboard.view"],
    "delivery_manager": ["delivery.view", "delivery.manage", "orders.view", "customers.view", "employees.view"],
    "delivery_driver": ["delivery.view", "orders.view"],
}


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(blank=True)
    must_change_password = models.BooleanField(default=False)
    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    objects = UserManager()


class Role(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.CASCADE, related_name="roles")
    key = models.CharField(max_length=40)
    name = models.CharField(max_length=80)
    permissions = models.JSONField(default=list)
    system = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["organization", "key"], name="uniq_role_key_per_org")]

    def __str__(self):
        return self.name


class Membership(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    organization = models.ForeignKey("tenancy.Organization", on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey(Role, on_delete=models.PROTECT)
    all_branches = models.BooleanField(default=False)
    branches = models.ManyToManyField("tenancy.Branch", blank=True)
    active = models.BooleanField(default=True)
    pin_hash = models.CharField(max_length=128, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "organization"], name="uniq_membership")]

    def has_perm(self, code: str) -> bool:
        return self.active and code in set(self.role.permissions)


class AuditLog(models.Model):
    id = models.BigAutoField(primary_key=True)
    organization = models.ForeignKey("tenancy.Organization", null=True, on_delete=models.SET_NULL, related_name="+")
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=80, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["organization", "-at"])]

    def save(self, *a, **k):
        if self.pk:
            raise PermissionError("audit logs are append-only")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise PermissionError("audit logs cannot be deleted")


def audit(request_or_user, org, action, obj=None, **detail):
    user = getattr(request_or_user, "user", request_or_user)
    ip = getattr(getattr(request_or_user, "META", {}), "get", lambda *_: None)("REMOTE_ADDR")
    AuditLog.objects.create(organization=org, user=user if getattr(user, "pk", None) else None, action=action,
                            object_type=type(obj).__name__ if obj is not None else "",
                            object_id=str(getattr(obj, "pk", "")) if obj is not None else "", detail=detail, ip=ip)
