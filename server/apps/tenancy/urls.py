from rest_framework.routers import DefaultRouter
from apps.common.factory import make_viewset
from .models import Branch, Terminal, DiningArea, Table, Reservation
from apps.common.api import TenantViewSet
from apps.common.serializers import TenantSerializer
from apps.identity.models import audit

router = DefaultRouter()


class BranchSerializer(TenantSerializer):
    class Meta(TenantSerializer.Meta):
        model = Branch


class BranchViewSet(TenantViewSet):
    queryset = Branch.objects.all(); serializer_class = BranchSerializer; permission_module = "settings"
    permission_verbs = {"list": "view", "retrieve": "view"}

    def get_queryset(self):
        from apps.common.api import get_membership
        m = get_membership(self.request)
        qs = Branch.objects.filter(organization=m.organization)
        return qs if m.all_branches else qs.filter(pk__in=m.branches.all())

    def perform_create(self, s):
        super().perform_create(s); audit(self.request, s.instance.organization, "branch.created", s.instance)


router.register("branches", BranchViewSet, basename="branch")
router.register("terminals", make_viewset(Terminal, "settings", "branch", extra_readonly=("device_secret_hash", "last_seen")), basename="terminal")
router.register("dining-areas", make_viewset(DiningArea, "tables", "branch"), basename="diningarea")
router.register("tables", make_viewset(Table, "tables", "branch", extra_readonly=("status", "merged_into")), basename="table")
class ReservationViewSet(make_viewset(Reservation, "tables", "branch")):
    def _validate(self, ser):
        from rest_framework.exceptions import ValidationError
        d = ser.validated_data
        if d["ends_at"] <= d["starts_at"]:
            raise ValidationError("reservation must end after it starts")
        if d["party_size"] > d["table"].capacity:
            raise ValidationError("party is larger than the table capacity")
        clash = Reservation.objects.filter(table=d["table"], starts_at__lt=d["ends_at"], ends_at__gt=d["starts_at"])
        if ser.instance:
            clash = clash.exclude(pk=ser.instance.pk)
        if clash.exists():
            raise ValidationError("table is already reserved for that time")

    def perform_create(self, ser):
        self._validate(ser); super().perform_create(ser)

    def perform_update(self, ser):
        self._validate(ser); super().perform_update(ser)


router.register("reservations", ReservationViewSet, basename="reservation")
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from django.contrib.auth.hashers import make_password
from django.urls import path
from django.shortcuts import get_object_or_404
import secrets
from apps.common.api import get_membership


@api_view(["POST"])
def register_terminal(request):
    """Creates a terminal and returns its device secret ONCE. Only a hash is stored; sync requires the secret."""
    m = get_membership(request)
    if not (m and m.has_perm("settings.manage")):
        raise PermissionDenied()
    branch = get_object_or_404(Branch, pk=request.data["branch"], organization=m.organization)
    secret = secrets.token_urlsafe(32)
    t = Terminal.objects.create(organization=m.organization, branch=branch, name=request.data.get("name", "Terminal"), device_secret_hash=make_password(secret))
    audit(request, m.organization, "terminal.registered", t)
    return Response({"terminal": str(t.id), "device_secret": secret}, status=201)


@api_view(["POST"])
def revoke_terminal(request, pk):
    m = get_membership(request)
    if not (m and m.has_perm("settings.manage")):
        raise PermissionDenied()
    t = get_object_or_404(Terminal, pk=pk, organization=m.organization)
    t.active = False; t.device_secret_hash = ""; t.save(); audit(request, m.organization, "terminal.revoked", t)
    return Response({"revoked": True})


urlpatterns = router.urls + [path("terminals/register/", register_terminal), path("terminals/<uuid:pk>/revoke/", revoke_terminal)]
