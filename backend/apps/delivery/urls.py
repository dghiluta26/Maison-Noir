from django.urls import path

from .views import DeliveryMethodListView

app_name = "delivery"

urlpatterns = [
    path("delivery-methods/", DeliveryMethodListView.as_view(), name="delivery-method-list"),
]
