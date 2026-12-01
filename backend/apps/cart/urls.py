from django.urls import path

from .views import CartItemDetailView, CartItemListView, CartMergeView, CartQuoteView, CartView

app_name = "cart"

urlpatterns = [
    path("cart/", CartView.as_view(), name="cart"),
    path("cart/quote/", CartQuoteView.as_view(), name="quote"),
    path("cart/items/", CartItemListView.as_view(), name="items"),
    path("cart/items/<int:item_id>/", CartItemDetailView.as_view(), name="item-detail"),
    path("cart/merge/", CartMergeView.as_view(), name="merge"),
]
