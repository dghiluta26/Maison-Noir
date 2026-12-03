from django.urls import path

from .views import WishlistItemView, WishlistView

app_name = "wishlist"

urlpatterns = [
    path("wishlist/", WishlistView.as_view(), name="wishlist"),
    path("wishlist/<int:item_id>/", WishlistItemView.as_view(), name="item"),
]
