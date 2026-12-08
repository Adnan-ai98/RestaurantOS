from django.urls import include, path
from apps.common.views import health

urlpatterns = [
    path("api/health/", health),
    path("api/v1/", include("apps.identity.urls")),
    path("api/v1/", include("apps.tenancy.urls")),
    path("api/v1/", include("apps.menu.urls")),
    path("api/v1/", include("apps.inventory.urls")),
    path("api/v1/", include("apps.sales.urls")),
    path("api/v1/", include("apps.finance.urls")),
    path("api/v1/", include("apps.syncapp.urls")),
]
