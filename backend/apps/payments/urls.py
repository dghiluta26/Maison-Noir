from django.urls import path

from .views import PaymentIntentView

app_name = "payments"

urlpatterns = [
    path("payments/intent/", PaymentIntentView.as_view(), name="intent"),
]
