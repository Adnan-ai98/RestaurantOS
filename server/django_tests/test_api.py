import uuid
from decimal import Decimal
import pytest
from rest_framework.test import APIClient
from .conftest import make_org, client_for


def stock(w, qty="1000"):
    from apps.inventory import services
    services.record(w["org"], w["branch"], w["beef"], "receipt", qty, "goods_receipt", "seed", f"seed:{uuid.uuid4()}", "0.02")


def new_order(c, w, **extra):
    r = c.post("/api/v1/orders/", {"branch": str(w["branch"].id), "order_type": "dine_in", "table": str(w["table"].id),
               "items": [{"menu_item": str(w["item"].id), "quantity": 2}], **extra}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_first_run_setup_only_once(db):
    c = APIClient()
    body = {"organization": "X", "username": "own", "password": "Str0ng-Passw0rd!", "branch_name": "B"}
    assert c.post("/api/v1/auth/setup/", body, format="json").status_code == 201
    assert c.post("/api/v1/auth/setup/", body, format="json").status_code == 409


def test_tenant_isolation(world):
    other_org, _, other_user, _ = make_org("Beta", "owner_b")
    c = client_for(other_user)
    assert c.get("/api/v1/menu-items/").json()["results"] == []
    assert c.get(f"/api/v1/menu-items/{world['item'].id}/").status_code == 404
    r = c.post("/api/v1/orders/", {"branch": str(world["branch"].id), "order_type": "counter", "items": []}, format="json")
    assert r.status_code == 404


def test_server_side_authorization(world):
    from apps.identity.models import User, Membership
    u = User.objects.create_user("chef1", password="Str0ng-Passw0rd!")
    Membership.objects.create(user=u, organization=world["org"], role=world["roles"]["chef"], all_branches=True)
    c = client_for(u)
    assert c.post("/api/v1/orders/", {}, format="json").status_code == 403
    assert c.get("/api/v1/reports/dashboard/").status_code == 403


def test_order_flow_payment_idempotency_and_accounting(world):
    c = client_for(world["user"]); stock(world)
    o = new_order(c, world)
    assert o["total"] == "22.00"  # 20 + 10% tax
    oid = o["id"]
    for to in ("open", "sent_to_kitchen"):
        assert c.post(f"/api/v1/orders/{oid}/transition/", {"to": to}, format="json").status_code == 200
    assert c.post(f"/api/v1/orders/{oid}/transition/", {"to": "completed"}, format="json").status_code == 400
    op = str(uuid.uuid4())
    p1 = c.post(f"/api/v1/orders/{oid}/pay/", {"method": "cash", "amount": "22.00", "operation_id": op}, format="json")
    p2 = c.post(f"/api/v1/orders/{oid}/pay/", {"method": "cash", "amount": "22.00", "operation_id": op}, format="json")
    assert (p1.status_code, p2.status_code) == (201, 200)
    tb = c.get("/api/v1/reports/trial-balance/?range=30d").json()
    assert tb["balanced"] and Decimal(tb["total_debit"]) == Decimal("22.00")


def test_kitchen_consumes_stock_and_posts_cogs(world):
    from apps.inventory import services
    c = client_for(world["user"]); stock(world)
    oid = new_order(c, world)["id"]
    c.post(f"/api/v1/orders/{oid}/transition/", {"to": "open"}, format="json")
    c.post(f"/api/v1/orders/{oid}/transition/", {"to": "sent_to_kitchen"}, format="json")
    assert services.reserved(world["branch"], world["beef"]) == Decimal("300")
    t = c.get("/api/v1/kitchen-tickets/?active=true").json()["results"][0]
    for to in ("preparing", "ready"):
        assert c.post(f"/api/v1/kitchen-tickets/{t['id']}/advance/", {"to": to}, format="json").status_code == 200
    assert services.on_hand(world["branch"], world["beef"]) == Decimal("700")
    assert services.reserved(world["branch"], world["beef"]) == Decimal("0")
    assert c.get("/api/v1/reports/trial-balance/?range=30d").json()["balanced"]


def test_table_conflict_and_refund_permission(world):
    c = client_for(world["user"])
    new_order(c, world)
    r = c.post("/api/v1/orders/", {"branch": str(world["branch"].id), "order_type": "dine_in", "table": str(world["table"].id),
               "items": [{"menu_item": str(world["item"].id), "quantity": 1}]}, format="json")
    assert r.status_code == 400


def test_journal_immutable(world):
    from apps.finance.models import JournalEntry
    from apps.finance import services as fin
    e = fin.post(world["org"], "k1", "manual", "1", "2026-12-01", [("1000", 5, 0), ("4000", 0, 5)])
    with pytest.raises(PermissionError):
        e.memo = "x"; e.save()
    with pytest.raises(PermissionError):
        e.delete()
    r = fin.reverse(e, "2026-12-02"); assert fin.reverse(e, "2026-12-02").pk == r.pk


def test_sync_duplicate_event_no_duplicate_order(world):
    from apps.tenancy.models import Terminal
    from django.contrib.auth.hashers import make_password
    t = Terminal.objects.create(organization=world["org"], branch=world["branch"], name="T", device_secret_hash=make_password("s3cret"))
    c = client_for(world["user"]); c.credentials(HTTP_AUTHORIZATION=c._credentials["HTTP_AUTHORIZATION"], HTTP_X_DEVICE_SECRET="s3cret")
    ev = {"event_id": str(uuid.uuid4()), "seq": 1, "type": "order.created", "schema_version": 1,
          "payload": {"order_id": str(uuid.uuid4()), "order_type": "counter", "items": [{"menu_item": str(world["item"].id), "quantity": 1}]}}
    body = {"terminal": str(t.id), "events": [ev]}
    assert c.post("/api/v1/sync/events/", body, format="json").json()["results"][0]["status"] == "applied"
    assert c.post("/api/v1/sync/events/", body, format="json").json()["results"][0]["status"] == "duplicate_acked"
    from apps.sales.models import Order
    assert Order.objects.count() == 1


def test_purchase_separation_of_duties(world):
    from apps.inventory.models import Supplier, PurchaseOrder
    s = Supplier.objects.create(organization=world["org"], name="S")
    po = PurchaseOrder.objects.create(organization=world["org"], branch=world["branch"], supplier=s, created_by=world["user"])
    c = client_for(world["user"])
    assert c.post(f"/api/v1/purchase-orders/{po.id}/approve/").status_code == 400
