import hashlib, json
from .models import Category, MenuItem, BranchMenuItem, ModifierGroup


def snapshot(org, branch):
    overrides = {o.item_id: o for o in BranchMenuItem.objects.filter(branch=branch)}
    items = []
    for i in MenuItem.objects.filter(organization=org, active=True).prefetch_related("variants", "modifier_groups__modifiers"):
        o = overrides.get(i.id)
        items.append({"id": str(i.id), "name": i.name, "sku": i.sku, "category": str(i.category_id), "image": i.image,
                      "price": str(o.price if o and o.price is not None else i.base_price),
                      "available": i.available and (o.available if o else True), "schedule": i.schedule,
                      "variants": [{"id": str(v.id), "name": v.name, "price_delta": str(v.price_delta)} for v in i.variants.all()],
                      "modifier_groups": [{"id": str(g.id), "name": g.name, "min": g.min_select, "max": g.max_select,
                                           "modifiers": [{"id": str(m.id), "name": m.name, "price_delta": str(m.price_delta)} for m in g.modifiers.all()]}
                                          for g in i.modifier_groups.all()]})
    cats = [{"id": str(c.id), "name": c.name, "parent": str(c.parent_id) if c.parent_id else None, "sort": c.sort_order}
            for c in Category.objects.filter(organization=org, active=True)]
    data = {"branch": {"id": str(branch.id), "name": branch.name, "tax_rate": str(branch.tax_rate), "currency": branch.currency},
            "categories": cats, "items": items}
    data["version"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
    return data
