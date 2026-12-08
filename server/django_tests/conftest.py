import os
os.environ.setdefault("DB_ENGINE", "sqlite"); os.environ.setdefault("DJANGO_DEBUG", "1")
import pytest
from decimal import Decimal
from rest_framework.test import APIClient


def make_org(name, username):
    from apps.tenancy.models import Organization, Branch
    from apps.identity.models import User, Role, Membership, ROLE_DEFAULTS
    from apps.finance.services import seed_chart_of_accounts
    org = Organization.objects.create(name=name)
    br = Branch.objects.create(organization=org, name=f"{name} Main", code="MAIN", tax_rate=Decimal("0.10"))
    roles = {k: Role.objects.create(organization=org, key=k, name=k, permissions=p, system=True) for k, p in ROLE_DEFAULTS.items()}
    u = User.objects.create_user(username, password="Str0ng-Passw0rd!")
    Membership.objects.create(user=u, organization=org, role=roles["owner"], all_branches=True)
    seed_chart_of_accounts(org)
    return org, br, u, roles


def client_for(user):
    from rest_framework.authtoken.models import Token
    c = APIClient(); c.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=user)[0].key}")
    return c


@pytest.fixture
def world(db):
    from apps.menu.models import Category, MenuItem, KitchenStation
    from apps.inventory.models import Unit, Ingredient, Recipe, RecipeIngredient
    from apps.tenancy.models import DiningArea, Table
    org, br, user, roles = make_org("Alpha", "owner_a")
    cat = Category.objects.create(organization=org, name="Mains")
    st = KitchenStation.objects.create(organization=org, branch=br, name="Grill")
    item = MenuItem.objects.create(organization=org, category=cat, station=st, name="Burger", sku="B1", base_price=Decimal("10.00"))
    g = Unit.objects.create(organization=org, code="g", family="mass", to_base=1)
    beef = Ingredient.objects.create(organization=org, name="Beef", unit=g)
    rec = Recipe.objects.create(organization=org, menu_item=item)
    RecipeIngredient.objects.create(organization=org, recipe=rec, ingredient=beef, quantity=Decimal("150"), unit=g)
    area = DiningArea.objects.create(organization=org, branch=br, name="Hall")
    table = Table.objects.create(organization=org, branch=br, area=area, label="T1")
    return dict(org=org, branch=br, user=user, roles=roles, cat=cat, item=item, beef=beef, table=table, station=st)
