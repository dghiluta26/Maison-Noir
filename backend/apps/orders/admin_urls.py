from django.urls import path
from rest_framework.routers import SimpleRouter

from .admin_views import AdminOrderViewSet
from .statistics_views import AdminDashboardView

app_name = "orders-admin"

router = SimpleRouter()
router.register("orders", AdminOrderViewSet, basename="admin-order")

urlpatterns = [
    path("dashboard/", AdminDashboardView.as_view(), name="dashboard"),
    *router.urls,
]
