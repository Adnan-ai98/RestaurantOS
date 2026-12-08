from django.urls import path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register("roles", views.RoleViewSet, basename="role")
router.register("users", views.UserViewSet, basename="user")
router.register("audit-logs", views.AuditViewSet, basename="auditlog")
urlpatterns = [
    path("auth/setup-status/", views.setup_status), path("auth/setup/", views.first_run_setup),
    path("auth/login/", views.login), path("auth/logout/", views.logout),
    path("auth/change-password/", views.change_password),
] + router.urls
