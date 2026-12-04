from django.urls import path

from .views import WishlistItemView, WishlistMoveView, WishlistView

app_name = "wishlist"

urlpatterns = [
    path("wishlist/", WishlistView.as_view(), name="wishlist"),
    path("wishlist/<int:item_id>/", WishlistItemView.as_view(), name="item"),
    path("wishlist/<int:item_id>/move-to-cart/", WishlistMoveView.as_view(), name="move-to-cart"),
]
