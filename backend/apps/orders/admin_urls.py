from rest_framework.routers import SimpleRouter

from .admin_views import AdminOrderViewSet

app_name = "orders-admin"

router = SimpleRouter()
router.register("orders", AdminOrderViewSet, basename="admin-order")

urlpatterns = router.urls
