from rest_framework.routers import DefaultRouter
from apps.common.factory import make_viewset
from .models import Category, KitchenStation, MenuItem, Variant, ModifierGroup, Modifier, BranchMenuItem

r = DefaultRouter()
r.register("categories", make_viewset(Category, "menu"), basename="category")
r.register("kitchen-stations", make_viewset(KitchenStation, "settings", "branch"), basename="station")
r.register("menu-items", make_viewset(MenuItem, "menu", search=("name", "sku")), basename="menuitem")
r.register("variants", make_viewset(Variant, "menu"), basename="variant")
r.register("modifier-groups", make_viewset(ModifierGroup, "menu"), basename="modgroup")
r.register("modifiers", make_viewset(Modifier, "menu"), basename="modifier")
r.register("branch-menu", make_viewset(BranchMenuItem, "menu", "branch"), basename="branchmenu")
urlpatterns = r.urls
