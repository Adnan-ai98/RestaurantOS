"""Explicit DEMO data loader (never runs automatically).

    python manage.py seed_demo                 # adds demo data to your existing organization (or creates 'Demo Bistro')
    python manage.py seed_demo --password X    # password for the demo staff accounts (default: random, printed once)

Everything goes through the same services the API uses, so the ledger, stock movements, kitchen tickets and loyalty
points in the demo data are real, balanced records, not hand-inserted numbers."""
import random
import secrets
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.finance import services as fin
from apps.finance.models import Account, ExpenseCategory, Expense, FiscalPeriod, JournalEntry
from apps.identity.models import Membership, Role, User, ROLE_DEFAULTS
from apps.inventory import services as stock
from apps.inventory.models import (Ingredient, PurchaseOrder, PurchaseOrderItem, Recipe, RecipeIngredient, Supplier, Unit)
from apps.menu.models import Category, KitchenStation, MenuItem, Modifier, ModifierGroup, Variant
from apps.sales import services as sales
from apps.sales.models import Customer, CustomerAddress, Delivery, DeliveryZone, Employee, Order
from apps.tenancy.models import Branch, DiningArea, Organization, Table, Terminal

D = Decimal


class Command(BaseCommand):
    help = "Load demo restaurant data (menu, stock, staff, tables, customers, a week of sales)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=None, help="Password for demo staff accounts (default: random)")
        parser.add_argument("--days", type=int, default=7, help="Days of sales history to generate")
        parser.add_argument("--if-empty", action="store_true", help="Do nothing (exit 0) if an organization already exists; used by the Docker entrypoint")

    @transaction.atomic
    def handle(self, *args, **opt):
        if opt["if_empty"] and Organization.objects.exists():
            self.stdout.write("Database already has an organization; skipping demo data.")
            return
        rng = random.Random(42)
        password = opt["password"] or secrets.token_urlsafe(9) + "-9a"
        org = Organization.objects.order_by("created_at").first()
        created_org = False
        if org is None:
            org = Organization.objects.create(name="Demo Bistro", currency="USD"); created_org = True
        if Category.objects.filter(organization=org, name="Burgers").exists():
            raise CommandError("Demo data already present in this organization (a 'Burgers' category exists). Nothing changed.")

        # ---- roles, branches ------------------------------------------------------------------------------------
        roles = {}
        for key, perms in ROLE_DEFAULTS.items():
            roles[key], _ = Role.objects.get_or_create(organization=org, key=key, defaults={"name": key.replace("_", " ").title(), "permissions": perms, "system": True})
        fin.seed_chart_of_accounts(org)
        branch = Branch.objects.filter(organization=org).order_by("created_at").first() or Branch.objects.create(organization=org, name="Main Branch", code="MAIN")
        branch.tax_rate = D("0.10"); branch.save(update_fields=["tax_rate"])
        branch2, _ = Branch.objects.get_or_create(organization=org, code="DOWN", defaults={"name": "Downtown", "tax_rate": D("0.10")})

        # ---- users ----------------------------------------------------------------------------------------------
        owner_m = Membership.objects.filter(organization=org, role=roles["owner"]).first()
        if owner_m is None:
            u = User.objects.create_user("demo_owner", password=password)
            owner_m = Membership.objects.create(user=u, organization=org, role=roles["owner"], all_branches=True)
        owner = owner_m.user
        accounts = [("owner", owner.username, "(your existing password)" if not created_org else password)]
        staff = {}
        for key, uname in [("branch_manager", "demo_manager"), ("cashier", "demo_cashier"), ("waiter", "demo_waiter"), ("chef", "demo_chef"),
                           ("inventory_manager", "demo_inventory"), ("accountant", "demo_accountant"), ("delivery_manager", "demo_dispatch"), ("delivery_driver", "demo_driver")]:
            u = User.objects.filter(username=uname).first() or User.objects.create_user(uname, password=password)
            if not Membership.objects.filter(user=u, organization=org).exists():
                m = Membership.objects.create(user=u, organization=org, role=roles[key], all_branches=(key in ("branch_manager", "accountant", "inventory_manager")))
                if not m.all_branches:
                    m.branches.set([branch, branch2])
            staff[key] = u; accounts.append((key, uname, password))
        manager = staff["branch_manager"]

        # ---- floor ----------------------------------------------------------------------------------------------
        hall = DiningArea.objects.create(organization=org, branch=branch, name="Main hall")
        terrace = DiningArea.objects.create(organization=org, branch=branch, name="Terrace")
        tables = [Table.objects.create(organization=org, branch=branch, area=hall if i <= 6 else terrace, label=f"T{i}", capacity=2 if i % 3 == 0 else 4, pos_x=(i - 1) % 3 * 140, pos_y=(i - 1) // 3 * 120) for i in range(1, 9)]
        hall2 = DiningArea.objects.create(organization=org, branch=branch2, name="Dining room")
        for i in range(1, 5):
            Table.objects.create(organization=org, branch=branch2, area=hall2, label=f"D{i}", capacity=4)

        # ---- kitchen stations, menu -----------------------------------------------------------------------------
        grill = KitchenStation.objects.create(organization=org, branch=branch, name="Grill")
        cold = KitchenStation.objects.create(organization=org, branch=branch, name="Cold & Dessert")
        bar = KitchenStation.objects.create(organization=org, branch=branch, name="Bar")
        cats = {n: Category.objects.create(organization=org, name=n, sort_order=i) for i, n in enumerate(["Burgers", "Pizza", "Sides", "Drinks", "Desserts"])}

        g = Unit.objects.create(organization=org, code="g", family="mass", to_base=1)
        kg = Unit.objects.create(organization=org, code="kg", family="mass", to_base=1000)
        ml = Unit.objects.create(organization=org, code="ml", family="volume", to_base=1)
        each = Unit.objects.create(organization=org, code="each", family="count", to_base=1)
        ing = {n: Ingredient.objects.create(organization=org, name=n, unit=u, min_stock=ms, track_batches=(n == "Milk"))
               for n, u, ms in [("Beef patty", each, 20), ("Burger bun", each, 20), ("Cheddar", g, 500), ("Chicken breast", g, 2000), ("Pizza dough", g, 3000),
                                ("Tomato sauce", ml, 2000), ("Mozzarella", g, 2000), ("Potatoes", g, 5000), ("Coffee beans", g, 500), ("Milk", ml, 3000), ("Chocolate", g, 500), ("Lettuce", g, 500)]}

        addons = ModifierGroup.objects.create(organization=org, name="Add-ons", min_select=0, max_select=3)
        for n, pr in [("Extra cheese", "1.00"), ("Bacon", "1.50"), ("Avocado", "1.75")]:
            Modifier.objects.create(organization=org, group=addons, name=n, price_delta=D(pr))
        spice = ModifierGroup.objects.create(organization=org, name="Spice level", min_select=1, max_select=1)
        for n in ["Mild", "Medium", "Hot"]:
            Modifier.objects.create(organization=org, group=spice, name=n, price_delta=0)

        def item(cat, name, sku, price, station, recipe=None, variants=(), groups=(), desc=""):
            mi = MenuItem.objects.create(organization=org, category=cats[cat], station=station, name=name, sku=sku, base_price=D(price), description=desc)
            for vn, vd in variants:
                Variant.objects.create(organization=org, item=mi, name=vn, price_delta=D(vd))
            for gr in groups:
                gr.items.add(mi)
            if recipe:
                r = Recipe.objects.create(organization=org, menu_item=mi)
                for iname, q, unit in recipe:
                    RecipeIngredient.objects.create(organization=org, recipe=r, ingredient=ing[iname], quantity=D(q), unit=unit)
            return mi

        items = [
            item("Burgers", "Classic Burger", "BRG001", "9.50", grill, [("Beef patty", 1, each), ("Burger bun", 1, each), ("Lettuce", 20, g)], groups=[addons], desc="Beef patty, lettuce, house sauce"),
            item("Burgers", "Cheese Burger", "BRG002", "10.50", grill, [("Beef patty", 1, each), ("Burger bun", 1, each), ("Cheddar", 30, g)], groups=[addons]),
            item("Burgers", "Chicken Burger", "BRG003", "10.00", grill, [("Chicken breast", 150, g), ("Burger bun", 1, each)], groups=[addons, spice]),
            item("Pizza", "Margherita", "PZA001", "11.00", grill, [("Pizza dough", 250, g), ("Tomato sauce", 80, ml), ("Mozzarella", 120, g)], variants=[("Regular", "0"), ("Large", "4.00")]),
            item("Pizza", "Chicken Pizza", "PZA002", "13.00", grill, [("Pizza dough", 250, g), ("Tomato sauce", 80, ml), ("Mozzarella", 100, g), ("Chicken breast", 80, g)], variants=[("Regular", "0"), ("Large", "4.00")]),
            item("Sides", "French Fries", "SDE001", "4.00", grill, [("Potatoes", 250, g)], variants=[("Regular", "0"), ("Large", "1.50")]),
            item("Sides", "Garden Salad", "SDE002", "6.00", cold, [("Lettuce", 100, g)]),
            item("Drinks", "Cappuccino", "DRK001", "3.50", bar, [("Coffee beans", 18, g), ("Milk", 150, ml)], variants=[("Small", "0"), ("Large", "1.00")]),
            item("Drinks", "Latte", "DRK002", "3.80", bar, [("Coffee beans", 18, g), ("Milk", 200, ml)], variants=[("Small", "0"), ("Large", "1.00")]),
            item("Drinks", "Soft Drink", "DRK003", "2.50", bar),
            item("Drinks", "Fresh Lemonade", "DRK004", "3.00", bar),
            item("Desserts", "Chocolate Brownie", "DST001", "5.00", cold, [("Chocolate", 60, g)]),
            item("Desserts", "Ice Cream Cup", "DST002", "4.00", cold),
        ]

        # ---- suppliers, purchasing (approved by a different user than the creator), stock -------------------------
        meat = Supplier.objects.create(organization=org, name="Fresh Meats Co.", contact_name="Imran", phone="+92 300 1112233")
        dry = Supplier.objects.create(organization=org, name="Daily Dry Goods", contact_name="Sara", phone="+92 300 4445566")
        today = date.today()
        plan = {meat: [("Beef patty", 400, "0.9000"), ("Chicken breast", 40000, "0.0090")],
                dry: [("Burger bun", 500, "0.2500"), ("Cheddar", 8000, "0.0120"), ("Pizza dough", 60000, "0.0020"), ("Tomato sauce", 30000, "0.0010"),
                      ("Mozzarella", 30000, "0.0100"), ("Potatoes", 80000, "0.0008"), ("Coffee beans", 8000, "0.0250"), ("Milk", 60000, "0.0012"),
                      ("Chocolate", 6000, "0.0100"), ("Lettuce", 8000, "0.0040")]}
        for br in (branch, branch2):
            scale = 1 if br == branch else D("0.25")
            for sup, lines in plan.items():
                po = PurchaseOrder.objects.create(organization=org, branch=br, supplier=sup, created_by=manager)
                recv = []
                for name, qty, cost in lines:
                    pi = PurchaseOrderItem.objects.create(organization=org, purchase_order=po, ingredient=ing[name], quantity=(D(qty) * scale).quantize(D("1")), unit_cost=D(cost))
                    recv.append((pi, pi.quantity, "LOT-" + today.strftime("%y%m%d"), today + timedelta(days=5) if name == "Milk" else None))
                stock.approve_po(po, owner)
                stock.receive_goods(po, recv, staff["inventory_manager"])
        # one open (not yet received) purchase order to show the approval flow
        open_po = PurchaseOrder.objects.create(organization=org, branch=branch, supplier=dry, created_by=manager, status="submitted")
        PurchaseOrderItem.objects.create(organization=org, purchase_order=open_po, ingredient=ing["Coffee beans"], quantity=D("5000"), unit_cost=D("0.0250"))

        # ---- customers, delivery, staff records, expenses ---------------------------------------------------------
        customers = []
        for n, ph, addr in [("Ayesha Khan", "+92 301 1000001", "12 Garden Town"), ("Bilal Ahmed", "+92 301 1000002", "45 Model Colony"),
                            ("Sana Malik", "+92 301 1000003", "7 Canal View"), ("Omar Farooq", "+92 301 1000004", "88 Civil Lines"), ("Hina Raza", "+92 301 1000005", "3 Park Road")]:
            c = Customer.objects.create(organization=org, name=n, phone=ph, notes="Demo customer")
            CustomerAddress.objects.create(organization=org, customer=c, label="Home", line=addr); customers.append(c)
        zone = DeliveryZone.objects.create(organization=org, branch=branch, name="Nearby (0-3 km)", fee=D("2.00"), min_order=D("10.00"), eta_minutes=30)
        DeliveryZone.objects.create(organization=org, branch=branch, name="City (3-8 km)", fee=D("4.00"), min_order=D("15.00"), eta_minutes=50)
        Employee.objects.create(organization=org, branch=branch, user=staff["waiter"], name="Demo Waiter", position="Waiter")
        Employee.objects.create(organization=org, branch=branch, user=staff["chef"], name="Demo Chef", position="Head chef")
        driver = Employee.objects.create(organization=org, branch=branch, user=staff["delivery_driver"], name="Demo Driver", position="Driver", is_driver=True)
        Employee.objects.create(organization=org, branch=branch, name="Second Driver", position="Driver", is_driver=True)

        rent = ExpenseCategory.objects.create(organization=org, name="Rent", account=Account.objects.get(organization=org, code="5100"))
        util = ExpenseCategory.objects.create(organization=org, name="Utilities", account=Account.objects.get(organization=org, code="5100"))
        for cat_, amt, desc, ago in [(rent, "1200.00", "Monthly rent", 5), (util, "180.00", "Electricity", 3), (util, "65.00", "Gas", 2)]:
            e = Expense.objects.create(organization=org, branch=branch, category=cat_, amount=D(amt), method="cash", description=desc, date=today - timedelta(days=ago), created_by=manager, status="approved", approved_by=owner)
            fin.post_expense(e)
        Expense.objects.create(organization=org, branch=branch, category=util, amount=D("40.00"), method="cash", description="Water (awaiting approval)", date=today, created_by=manager)
        FiscalPeriod.objects.get_or_create(organization=org, start=date(today.year, 1, 1), end=date(today.year, 12, 31))

        # terminal with a device secret (printed once; paste into Settings > Terminal)
        secret = secrets.token_urlsafe(32)
        terminal = Terminal.objects.create(organization=org, branch=branch, name="Demo POS 1", device_secret_hash=make_password(secret))

        # ---- a week of real sales through the real services ---------------------------------------------------------
        cashier = staff["cashier"]
        orders_made = 0

        def lines_for(mi, qty=1):
            variants = list(mi.variants.all())
            groups = list(mi.modifier_groups.all())
            mods = [grp.modifiers.first() for grp in groups if grp.min_select > 0]
            if groups and rng.random() < 0.3 and not mods:
                mods = [groups[0].modifiers.first()]
            return dict(menu_item=mi, quantity=qty, variant=rng.choice(variants) if variants else None, modifiers=mods, note="")

        def run(order, pay_method="cash"):
            for to in ("open", "sent_to_kitchen"):
                sales.transition(order, to, cashier)
            for t in list(order.tickets.all()):
                for to in ("preparing", "ready", "served"):
                    sales.advance_ticket(t, to, cashier)
            order.refresh_from_db()
            return order

        for back in range(opt["days"], 0, -1):
            day = timezone.now() - timedelta(days=back)
            for _ in range(rng.randint(5, 9) if back > 1 else rng.randint(7, 11)):
                br = branch if rng.random() < 0.8 else branch2
                lines = [lines_for(rng.choice(items), rng.randint(1, 2)) for _ in range(rng.randint(1, 3))]
                o = sales.create_order(org, br, cashier, rng.choice(["takeaway", "counter", "counter"]), lines, customer=rng.choice(customers + [None, None]))
                Order.objects.filter(pk=o.pk).update(created_at=day.replace(hour=rng.randint(11, 21), minute=rng.randint(0, 59)))
                o.refresh_from_db(); o.created_at = Order.objects.get(pk=o.pk).created_at
                run(o)
                o = Order.objects.get(pk=o.pk)
                if rng.random() < 0.35:   # split cash + card
                    half = (o.total / 2).quantize(D("0.01"))
                    sales.pay(o, cashier, "cash", half, f"demo-{o.id}-1")
                    sales.pay(o, cashier, "card", o.total - half, f"demo-{o.id}-2", reference=f"AUTH{rng.randint(100000, 999999)}")
                else:
                    sales.pay(o, cashier, rng.choice(["cash", "cash", "card"]), o.total, f"demo-{o.id}-1", reference="AUTH" + str(rng.randint(100000, 999999)))
                sales.transition(o, "completed", cashier)
                # put the COGS entries on the order's day so dashboard ranges line up
                ids = [str(i) for i in o.items.values_list("id", flat=True)]
                JournalEntry.objects.filter(source_type="order_item", source_id__in=ids).update(date=o.created_at.date())
                orders_made += 1
        # a refunded order
        victim = Order.objects.filter(organization=org, status="completed").order_by("created_at").first()
        if victim:
            sales.refund(victim, owner, D("3.00"), "cash", "Customer complaint (demo)", f"demo-refund-{victim.id}")

        # ---- live orders so Kitchen / Tables / Delivery screens are not empty -------------------------------------
        lv = sales.create_order(org, branch, staff["waiter"], "dine_in", [lines_for(items[0], 2), lines_for(items[5])], table=tables[0], notes="Birthday table")
        for to in ("open", "sent_to_kitchen"):
            sales.transition(lv, to, staff["waiter"])
        lv2 = sales.create_order(org, branch, staff["waiter"], "dine_in", [lines_for(items[3]), lines_for(items[7], 2)], table=tables[1])
        for to in ("open", "sent_to_kitchen"):
            sales.transition(lv2, to, staff["waiter"])
        for t in lv2.tickets.all():
            sales.advance_ticket(t, "preparing", staff["chef"])
        lv3 = sales.create_order(org, branch, staff["waiter"], "dine_in", [lines_for(items[1]), lines_for(items[9])], table=tables[2])
        run(lv3)    # served and unpaid -> table shows 'waiting for payment'
        lv4 = sales.create_order(org, branch, cashier, "delivery", [lines_for(items[4], 1), lines_for(items[5], 1)], customer=customers[0])
        for to in ("open", "sent_to_kitchen"):
            sales.transition(lv4, to, cashier)
        Delivery.objects.create(organization=org, branch=branch, order=lv4, zone=zone, address=customers[0].addresses.first().line, fee=zone.fee, cash_on_delivery=True)
        held = sales.create_order(org, branch, cashier, "counter", [lines_for(items[11])], notes="Customer will come back")
        Order.objects.filter(pk=held.pk).update(held=True)
        Table.objects.filter(pk=tables[3].pk).update(status="reserved")
        Table.objects.filter(pk=tables[4].pk).update(status="cleaning")

        out = self.stdout.write
        out(self.style.SUCCESS(f"\nDemo data loaded into '{org.name}': {orders_made} historical orders, 4 live orders, {len(items)} menu items, {len(ing)} ingredients."))
        out("\nDemo staff logins (username / password):")
        for role, uname, pw in accounts:
            out(f"  {role:18} {uname:18} {pw}")
        out(f"\nDemo terminal (Settings > Terminal): terminal id = {terminal.id}\n  device secret = {secret}   (shown once)")
        out("Tip: sign in as demo_waiter, demo_chef or demo_cashier in a private browser window to see each role's view.\n")
