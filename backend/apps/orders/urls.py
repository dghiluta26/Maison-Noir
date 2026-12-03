from django.urls import path

from .views import OrderCancelView, OrderDetailView, OrderListView, OrderQuoteView

app_name = "orders"

urlpatterns = [
    path("orders/", OrderListView.as_view(), name="orders"),
    path("orders/quote/", OrderQuoteView.as_view(), name="quote"),
    path("orders/<str:number>/", OrderDetailView.as_view(), name="order"),
    path("orders/<str:number>/cancel/", OrderCancelView.as_view(), name="cancel"),
]
