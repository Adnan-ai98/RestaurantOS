from rest_framework import serializers


class TenantSerializer(serializers.ModelSerializer):
    """Restricts every related-object field to the caller's organization, so a client cannot
    attach rows belonging to another tenant by guessing UUIDs."""
    read_only_fields_extra = ("organization",)

    def get_fields(self):
        fields = super().get_fields()
        req = self.context.get("request")
        if req is not None and getattr(req, "user", None) and req.user.is_authenticated:
            from .api import get_membership
            m = get_membership(req)
            for f in fields.values():
                targets = [f] + ([f.child_relation] if hasattr(f, "child_relation") else [])
                for t in targets:
                    qs = getattr(t, "queryset", None)
                    if qs is not None and any(x.name == "organization" for x in qs.model._meta.fields):
                        t.queryset = qs.filter(organization=m.organization)
        return fields

    class Meta:
        exclude = ("organization",)
