from rest_framework.routers import SimpleRouter

from .admin_views import AdminCategoryViewSet, AdminCollectionViewSet, AdminCustomerViewSet, AdminProductViewSet

app_name = "catalog-admin"

router = SimpleRouter()
router.register("products", AdminProductViewSet, basename="admin-product")
router.register("categories", AdminCategoryViewSet, basename="admin-category")
router.register("collections", AdminCollectionViewSet, basename="admin-collection")
router.register("customers", AdminCustomerViewSet, basename="admin-customer")

urlpatterns = router.urls
