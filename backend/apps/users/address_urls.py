from rest_framework.routers import SimpleRouter

from .address_views import AddressViewSet

app_name = "addresses"

router = SimpleRouter()
router.register("addresses", AddressViewSet, basename="address")

urlpatterns = router.urls
