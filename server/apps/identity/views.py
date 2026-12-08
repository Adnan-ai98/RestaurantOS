import secrets
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from datetime import timedelta
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes, authentication_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, AnonRateThrottle
from rest_framework import viewsets
from rest_framework.decorators import action

from apps.common.api import HasModulePermission, TenantViewSet, get_membership
from apps.common.serializers import TenantSerializer
from apps.tenancy.models import Organization, Branch
from .models import User, Role, Membership, AuditLog, ROLE_DEFAULTS, audit


class LoginThrottle(AnonRateThrottle):
    scope = "login"


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def setup_status(request):
    return Response({"needs_setup": not Organization.objects.exists()})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
@transaction.atomic
def first_run_setup(request):
    """One-time owner creation. Refuses once any organization exists, so there are no default credentials."""
    if Organization.objects.select_for_update().exists():
        return Response({"detail": "already configured"}, status=status.HTTP_409_CONFLICT)
    d = request.data
    for k in ("organization", "username", "password", "branch_name"):
        if not d.get(k):
            raise ValidationError({k: "required"})
    validate_password(d["password"])
    org = Organization.objects.create(name=d["organization"], currency=d.get("currency", "USD"))
    branch = Branch.objects.create(organization=org, name=d["branch_name"], code=d.get("branch_code", "MAIN"))
    roles = {k: Role.objects.create(organization=org, key=k, name=k.replace("_", " ").title(),
                                    permissions=perms, system=True) for k, perms in ROLE_DEFAULTS.items()}
    user = User.objects.create_user(d["username"], d.get("email", ""), d["password"])
    m = Membership.objects.create(user=user, organization=org, role=roles["owner"], all_branches=True)
    from apps.finance.services import seed_chart_of_accounts
    seed_chart_of_accounts(org)
    audit(request, org, "setup.completed", m)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key}, status=201)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login(request):
    username, password = request.data.get("username", ""), request.data.get("password", "")
    user = User.objects.filter(username=username).first()
    if user and user.locked_until and user.locked_until > timezone.now():
        return Response({"detail": "account temporarily locked"}, status=423)
    auth = authenticate(request, username=username, password=password)
    if not auth:
        if user:
            user.failed_logins += 1
            if user.failed_logins >= 5:
                user.locked_until = timezone.now() + timedelta(minutes=15)
                user.failed_logins = 0
            user.save(update_fields=["failed_logins", "locked_until"])
        return Response({"detail": "invalid credentials"}, status=401)
    auth.failed_logins = 0
    auth.save(update_fields=["failed_logins"])
    m = Membership.objects.select_related("role", "organization").filter(user=auth, active=True).first()
    if not m:
        return Response({"detail": "no active membership"}, status=403)
    Token.objects.filter(user=auth).delete()  # single active token; rotate at login
    token = Token.objects.create(user=auth)
    audit(auth, m.organization, "login", auth)
    return Response({"token": token.key, "must_change_password": auth.must_change_password,
                     "user": {"id": str(auth.id), "username": auth.username},
                     "organization": {"id": str(m.organization_id), "name": m.organization.name},
                     "role": m.role.key, "permissions": m.role.permissions, "all_branches": m.all_branches,
                     "branches": [{"id": str(b.id), "name": b.name} for b in
                                  (Branch.objects.filter(organization=m.organization) if m.all_branches else m.branches.all())]})


@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=204)


@api_view(["POST"])
def change_password(request):
    u = request.user
    if not u.check_password(request.data.get("old_password", "")):
        raise ValidationError({"old_password": "incorrect"})
    validate_password(request.data.get("new_password", ""), u)
    u.set_password(request.data["new_password"]); u.must_change_password = False; u.save()
    Token.objects.filter(user=u).delete()
    audit(request, get_membership(request).organization, "password.changed", u)
    return Response({"detail": "password changed; sign in again"})


class RoleSerializer(TenantSerializer):
    class Meta(TenantSerializer.Meta):
        model = Role


class RoleViewSet(TenantViewSet):
    queryset = Role.objects.all(); serializer_class = RoleSerializer; permission_module = "users"

    def perform_destroy(self, instance):
        if instance.system:
            raise ValidationError("system roles cannot be deleted")
        instance.delete()


class MembershipSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    password = serializers.CharField(write_only=True, required=False)
    new_username = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = Membership
        fields = ["id", "username", "new_username", "password", "role", "all_branches", "branches", "active"]

    def validate_role(self, role):
        if role.organization_id != get_membership(self.context["request"]).organization_id:
            raise serializers.ValidationError("invalid role")
        return role


class UserViewSet(viewsets.ModelViewSet):
    """Staff accounts. Only owners may grant the owner role."""
    permission_classes = [HasModulePermission]; permission_module = "users"
    serializer_class = MembershipSerializer

    def get_queryset(self):
        return Membership.objects.filter(organization=get_membership(self.request).organization).select_related("user")

    @transaction.atomic
    def perform_create(self, s):
        me = get_membership(self.request); v = s.validated_data
        if v["role"].key == "owner" and me.role.key != "owner":
            raise ValidationError("only an owner can create owners")
        validate_password(v["password"])
        user = User.objects.create_user(v["new_username"], password=v["password"])
        branches = v.pop("branches", [])
        m = Membership.objects.create(user=user, organization=me.organization, role=v["role"],
                                      all_branches=v.get("all_branches", False))
        m.branches.set([b for b in branches if b.organization_id == me.organization_id])
        audit(self.request, me.organization, "user.created", m)

    def perform_update(self, s):
        me = get_membership(self.request)
        if s.validated_data.get("role") and s.validated_data["role"].key == "owner" and me.role.key != "owner":
            raise ValidationError("only an owner can grant owner")
        s.save(); audit(self.request, me.organization, "user.updated", s.instance)

    def perform_destroy(self, inst):
        inst.active = False; inst.save(); audit(self.request, inst.organization, "user.deactivated", inst)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        """On-premises reset: an authorised manager issues a one-time temporary password (shown once);
        the user must change it at next login. Owners can only be reset by owners."""
        me, target = get_membership(request), self.get_object()
        if target.role.key == "owner" and me.role.key != "owner":
            raise ValidationError("only an owner can reset an owner")
        temp = secrets.token_urlsafe(12)
        target.user.set_password(temp); target.user.must_change_password = True; target.user.save()
        Token.objects.filter(user=target.user).delete()
        audit(request, me.organization, "user.password_reset", target)
        return Response({"temporary_password": temp})


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog; fields = "__all__"


class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HasModulePermission]; permission_module = "settings"; serializer_class = AuditSerializer

    def get_queryset(self):
        return AuditLog.objects.filter(organization=get_membership(self.request).organization).order_by("-at")
