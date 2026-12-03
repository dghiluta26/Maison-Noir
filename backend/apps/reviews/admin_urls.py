from rest_framework.routers import SimpleRouter

from .admin_views import AdminReviewViewSet

app_name = "reviews-admin"

router = SimpleRouter()
router.register("reviews", AdminReviewViewSet, basename="admin-review")

urlpatterns = router.urls
