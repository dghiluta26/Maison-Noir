"""Root URL configuration for Maison Noir."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.catalog.urls")),
    path("api/auth/", include("apps.users.urls")),
    path("api/", include("apps.users.address_urls")),
    path("api/", include("apps.delivery.urls")),
    path("api/", include("apps.cart.urls")),
    path("api/", include("apps.orders.urls")),
    path("api/", include("apps.payments.urls")),
    path("api/", include("apps.reviews.urls")),
    path("api/", include("apps.wishlist.urls")),
    path("api/", include("apps.recommendations.urls")),
    # Admin-only API (role "admin"); customers get 403.
    path("api/admin/", include("apps.catalog.admin_urls")),
    path("api/admin/", include("apps.orders.admin_urls")),
    path("api/admin/", include("apps.reviews.admin_urls")),
    path("api/admin/", include("apps.discounts.admin_urls")),
]

if settings.DEBUG:
    # Serve uploaded product images during local development only.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
