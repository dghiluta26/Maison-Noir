from rest_framework.routers import SimpleRouter

from .admin_views import AdminDiscountCodeViewSet

app_name = "discounts-admin"

router = SimpleRouter()
router.register("discount-codes", AdminDiscountCodeViewSet, basename="admin-discount-code")

urlpatterns = router.urls
