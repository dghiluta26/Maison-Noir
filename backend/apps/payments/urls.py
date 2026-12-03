from django.urls import path

from .views import PaymentIntentView, StripeWebhookView

app_name = "payments"

urlpatterns = [
    path("payments/intent/", PaymentIntentView.as_view(), name="intent"),
    path("payments/webhook/", StripeWebhookView.as_view(), name="webhook"),
]
