"""Small helpers to declare tenant-safe serializers/viewsets compactly."""
from .api import TenantViewSet
from .serializers import TenantSerializer


def make_viewset(model, module, branch_field=None, search=(), verbs=None, extra_readonly=(), name=None):
    ser_meta = type("Meta", (TenantSerializer.Meta,), {"model": model, "read_only_fields": tuple(extra_readonly)})
    ser = type(f"{model.__name__}Serializer", (TenantSerializer,), {"Meta": ser_meta})
    attrs = {"queryset": model.objects.all(), "serializer_class": ser, "permission_module": module,
             "branch_field": branch_field, "search_fields": tuple(search)}
    if verbs:
        attrs["permission_verbs"] = verbs
    return type(name or f"{model.__name__}ViewSet", (TenantViewSet,), attrs)
