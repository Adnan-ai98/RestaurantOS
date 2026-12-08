"""End-to-end business workflows at API level (mirrors the 22 scenarios in the brief). Written, not yet executed."""
import uuid
from decimal import Decimal
import pytest
from rest_framework.test import APIClient
from .conftest import client_for, make_org
from .test_api import stock, new_order


def advance_to_ready(c, oid):
    for to in ("open", "sent_to_kitchen"):
        assert c.post(f"/api/v1/orders/{oid}/transition/", {"to": to}, format="json").status_code == 200
    for t in c.get("/api/v1/kitchen-tickets/?active=true").json()["results"]:
        for to in ("preparing", "ready"):
            assert c.post(f"/api/v1/kitchen-tickets/{t['id']}/advance/", {"to": to}, format="json").status_code == 200


def test_full_dine_in_cycle_split_payment_refund_and_reconciliation(world):
    c = client_for(world["user"]); stock(world)
    o = new_order(c, world); oid = o["id"]                               # dine-in order
    advance_to_ready(c, oid)                                             # kitchen ticket + completion, consumption
    tickets = c.get("/api/v1/kitchen-tickets/").json()["results"]; assert tickets and tickets[0]["status"] == "ready"
    c.post(f"/api/v1/orders/{oid}/transition/", {"to": "served"}, format="json")
    p1 = c.post(f"/api/v1/orders/{oid}/pay/", {"method": "cash", "amount": "10.00", "operation_id": str(uuid.uuid4())}, format="json")
    p2 = c.post(f"/api/v1/orders/{oid}/pay/", {"method": "card", "amount": "12.00", "reference": "AUTH123", "operation_id": str(uuid.uuid4())}, format="json")
    assert p1.status_code == 201 and p2.status_code == 201                # split payment
    assert c.post(f"/api/v1/orders/{oid}/transition/", {"to": "completed"}, format="json").status_code == 200
    assert c.get(f"/api/v1/orders/{oid}/receipt/").json()["total"] == "22.00"   # receipt data
    rf = c.post(f"/api/v1/orders/{oid}/refund/", {"amount": "5.00", "method": "cash", "reason": "cold", "operation_id": str(uuid.uuid4())}, format="json")
    assert rf.status_code == 201
    tb = c.get("/api/v1/reports/trial-balance/?range=30d").json()
    assert tb["balanced"]                                                # accounting reconciliation
    from apps.inventory import services
    assert services.on_hand(world["branch"], world["beef"]) == Decimal("700")  # ingredient consumption


def test_item_level_split_preview_sums_to_total(world):
    c = client_for(world["user"]); stock(world)
    o = c.post("/api/v1/orders/", {"branch": str(world["branch"].id), "order_type": "counter",
               "items": [{"menu_item": str(world["item"].id), "quantity": 1}, {"menu_item": str(world["item"].id), "quantity": 2, "note": "x"}]}, format="json").json()
    ids = [i["id"] for i in o["items"]]
    shares = c.post(f"/api/v1/orders/{o['id']}/split-preview/", {"groups": [[ids[0]], [ids[1]]]}, format="json").json()["shares"]
    assert sum(Decimal(x) for x in shares) == Decimal(o["total"])


def test_supplier_purchase_flow_and_payables(world):
    from apps.inventory.models import Supplier
    from apps.identity.models import User, Membership
    s = Supplier.objects.create(organization=world["org"], name="Meat Co")
    creator = User.objects.create_user("buyer", password="Str0ng-Passw0rd!")
    Membership.objects.create(user=creator, organization=world["org"], role=world["roles"]["inventory_manager"], all_branches=True)
    cc, owner = client_for(creator), client_for(world["user"])
    po = cc.post("/api/v1/purchase-orders/", {"branch": str(world["branch"].id), "supplier": str(s.id),
                 "items": [{"ingredient": str(world["beef"].id), "quantity": "5000", "unit_cost": "0.0100"}]}, format="json").json()
    assert owner.post(f"/api/v1/purchase-orders/{po['id']}/approve/").status_code == 200          # approval by someone else
    rec = cc.post(f"/api/v1/purchase-orders/{po['id']}/receive/", {"lines": [{"item": po["items"][0]["id"], "quantity": "2000"}]}, format="json")
    assert rec.status_code == 201                                                                  # partial receipt
    assert owner.get("/api/v1/reports/accounts-payable/").json()["accounts_payable"] == "20.00"
    pay = owner.post("/api/v1/supplier-payments/", {"supplier": str(s.id), "amount": "20.00", "method": "cash"}, format="json")
    assert pay.status_code == 201
    assert owner.get("/api/v1/reports/accounts-payable/").json()["accounts_payable"] == "0.00"


def test_expense_approval_and_posting(world):
    from apps.finance.models import ExpenseCategory, Account
    from apps.identity.models import User, Membership
    cat = ExpenseCategory.objects.create(organization=world["org"], name="Utilities", account=Account.objects.get(organization=world["org"], code="5100"))
    mgr = User.objects.create_user("mgr", password="Str0ng-Passw0rd!")
    Membership.objects.create(user=mgr, organization=world["org"], role=world["roles"]["accountant"], all_branches=True)
    cm, owner = client_for(mgr), client_for(world["user"])
    e = cm.post("/api/v1/expenses/", {"branch": str(world["branch"].id), "category": str(cat.id), "amount": "40.00", "date": "2026-12-01", "method": "cash"}, format="json").json()
    assert cm.post(f"/api/v1/expenses/{e['id']}/approve/", {}, format="json").status_code == 400      # cannot self-approve
    assert owner.post(f"/api/v1/expenses/{e['id']}/approve/", {}, format="json").status_code == 200
    assert owner.get("/api/v1/reports/profit-loss/?range=30d").json()["expenses"] == "40.00"


def test_delivery_assignment_flow(world):
    from apps.sales.models import Employee, DeliveryZone
    z = DeliveryZone.objects.create(organization=world["org"], branch=world["branch"], name="Z1", fee=Decimal("3.00"))
    drv = Employee.objects.create(organization=world["org"], branch=world["branch"], name="Sam", is_driver=True)
    c = client_for(world["user"])
    o = c.post("/api/v1/orders/", {"branch": str(world["branch"].id), "order_type": "delivery", "items": [{"menu_item": str(world["item"].id), "quantity": 1}]}, format="json").json()
    d = c.post("/api/v1/deliveries/", {"branch": str(world["branch"].id), "order": o["id"], "zone": str(z.id), "address": "1 Main St"}, format="json").json()
    assert c.post(f"/api/v1/deliveries/{d['id']}/assign/", {"driver": str(drv.id)}, format="json").json()["status"] == "assigned"
    for to in ("out_for_delivery", "delivered"):
        assert c.post(f"/api/v1/deliveries/{d['id']}/progress/", {"to": to}, format="json").status_code == 200
    drv.refresh_from_db(); assert drv.driver_available


def test_cash_session_variance_requires_approval(world):
    from apps.tenancy.models import Terminal
    from apps.identity.models import User, Membership
    t = Terminal.objects.create(organization=world["org"], branch=world["branch"], name="T")
    cashier = User.objects.create_user("cash1", password="Str0ng-Passw0rd!")
    Membership.objects.create(user=cashier, organization=world["org"], role=world["roles"]["cashier"], all_branches=True)
    cc = client_for(cashier)
    s = cc.post("/api/v1/cash-sessions/", {"branch": str(world["branch"].id), "terminal": str(t.id), "opening_cash": "100.00"}, format="json").json()
    assert cc.post(f"/api/v1/cash-sessions/{s['id']}/close/", {"actual_cash": "80.00"}, format="json").status_code == 400   # needs manager
    ok = client_for(world["user"]).post(f"/api/v1/cash-sessions/{s['id']}/close/", {"actual_cash": "80.00"}, format="json")
    assert ok.status_code == 200
    assert client_for(world["user"]).post(f"/api/v1/cash-sessions/{s['id']}/close/", {"actual_cash": "90.00"}, format="json").status_code == 400  # closed is final


def test_reservation_conflict_and_password_reset_and_terminal_secret(world):
    from apps.identity.models import User, Membership
    c = client_for(world["user"])
    body = {"branch": str(world["branch"].id), "table": str(world["table"].id), "guest_name": "A", "party_size": 2,
            "starts_at": "2026-12-10T18:00:00Z", "ends_at": "2026-12-10T20:00:00Z"}
    assert c.post("/api/v1/reservations/", body, format="json").status_code == 201
    assert c.post("/api/v1/reservations/", {**body, "starts_at": "2026-12-10T19:00:00Z", "ends_at": "2026-12-10T21:00:00Z"}, format="json").status_code == 400
    u = User.objects.create_user("w1", password="Str0ng-Passw0rd!")
    m = Membership.objects.create(user=u, organization=world["org"], role=world["roles"]["waiter"], all_branches=True)
    r = c.post(f"/api/v1/users/{m.id}/reset-password/", {}, format="json"); assert r.status_code == 200 and r.json()["temporary_password"]
    reg = c.post("/api/v1/terminals/register/", {"branch": str(world["branch"].id), "name": "T9"}, format="json").json()
    assert reg["device_secret"]
    bad = c.post("/api/v1/sync/events/", {"terminal": reg["terminal"], "events": []}, format="json")
    assert bad.status_code == 403                                                                  # missing device secret
    from django.core import management  # noqa: F401


def test_loyalty_points_awarded_once(world):
    from apps.sales.models import Customer
    cust = Customer.objects.create(organization=world["org"], name="Ann")
    c = client_for(world["user"]); stock(world)
    oid = new_order(c, world, customer=str(cust.id))["id"]
    c.post(f"/api/v1/orders/{oid}/transition/", {"to": "open"}, format="json")
    op = str(uuid.uuid4())
    c.post(f"/api/v1/orders/{oid}/pay/", {"method": "cash", "amount": "22.00", "operation_id": op}, format="json")
    c.post(f"/api/v1/orders/{oid}/pay/", {"method": "cash", "amount": "22.00", "operation_id": op}, format="json")
    cust.refresh_from_db(); assert cust.loyalty_points == 22
    assert c.get(f"/api/v1/customers/{cust.id}/history/").json()["orders"]
