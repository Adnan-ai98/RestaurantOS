"""Tenant-safe base viewset: every queryset is filtered to the caller's organization and
(for branch-scoped models) to the branches the caller's membership may access. Authorization
is enforced here on the server; the UI hiding buttons is only cosmetic."""
from rest_framework import permissions, viewsets
from rest_framework.exceptions import PermissionDenied

ACTION_VERB = {"list": "view", "retrieve": "view", "create": "manage", "update": "manage",
               "partial_update": "manage", "destroy": "manage"}


def get_membership(request):
    if not (request.user and request.user.is_authenticated):
        return None
    if not hasattr(request, "_membership"):
        from apps.identity.models import Membership
        request._membership = (Membership.objects.select_related("role", "organization")
                               .filter(user=request.user, active=True).first())
    return request._membership


class HasModulePermission(permissions.BasePermission):
    def has_permission(self, request, view):
        m = get_membership(request)
        if not (request.user and request.user.is_authenticated and m):
            return False
        module = getattr(view, "permission_module", None)
        if module is None:
            return False
        verb = view.permission_verbs.get(view.action, ACTION_VERB.get(view.action, "manage")) \
            if hasattr(view, "permission_verbs") else ACTION_VERB.get(view.action, "manage")
        return m.has_perm(f"{module}.{verb}")


class TenantViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]
    permission_module = None
    branch_field = None          # e.g. "branch" for branch-scoped models
    search_fields = ()

    def get_queryset(self):
        m = get_membership(self.request)
        qs = self.queryset.model.objects.filter(organization=m.organization)
        if self.branch_field and not m.all_branches:
            qs = qs.filter(**{f"{self.branch_field}__in": m.branches.all()})
        q = self.request.query_params.get("search")
        if q and self.search_fields:
            from django.db.models import Q
            cond = Q()
            for f in self.search_fields:
                cond |= Q(**{f"{f}__icontains": q})
            qs = qs.filter(cond)
        branch = self.request.query_params.get("branch")
        if branch and self.branch_field:
            qs = qs.filter(**{self.branch_field: branch})
        return qs

    def perform_create(self, serializer):
        m = get_membership(self.request)
        extra = {"organization": m.organization}
        self._check_branch(serializer, m)
        serializer.save(**extra)

    def perform_update(self, serializer):
        self._check_branch(serializer, get_membership(self.request))
        serializer.save()

    def _check_branch(self, serializer, m):
        if self.branch_field and self.branch_field in serializer.validated_data:
            b = serializer.validated_data[self.branch_field]
            if b.organization_id != m.organization_id or (not m.all_branches and not m.branches.filter(pk=b.pk).exists()):
                raise PermissionDenied("branch not accessible")
