"""
Payments (ER: PAYMENTS, WEBHOOK_EVENTS; spec A6).

One Payment row per Stripe Checkout attempt for an order. The order only
becomes Paid when a verified Stripe webhook confirms it (task 2.5, Alexia);
the browser redirect never changes payment state. Refunds are tracked
separately from the payment outcome (tasks 2.6/2.6a).

WebhookEvent stores every processed Stripe event id once, so a repeated or
retried webhook can never mark an order Paid twice or lower stock twice.
"""
from django.db import models

from apps.orders.models import Order


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"  # session created, customer has not paid yet
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        EXPIRED = "expired", "Expired"  # Checkout session expired or was expired by us
        CANCELLED = "cancelled", "Cancelled"

    class RefundStatus(models.TextChoices):
        NONE = "none", "None"
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=20, default="stripe", editable=False)
    stripe_checkout_session_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    stripe_payment_intent_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="RON", editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    refund_status = models.CharField(max_length=20, choices=RefundStatus.choices, default=RefundStatus.NONE)
    stripe_refund_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="payment_amount_positive"),
            models.CheckConstraint(condition=models.Q(currency="RON"), name="payment_currency_ron"),
            # At most one open (pending) payment attempt per order.
            models.UniqueConstraint(
                fields=["order"], condition=models.Q(status="pending"), name="payment_one_pending_per_order"
            ),
            # Only a successful payment can be refunded.
            models.CheckConstraint(
                condition=models.Q(refund_status="none") | models.Q(status="succeeded"),
                name="payment_refund_only_if_succeeded",
            ),
        ]

    def __str__(self):
        return f"{self.provider} {self.amount} {self.currency} ({self.status})"


class WebhookEvent(models.Model):
    """Stand-alone log of Stripe events that were processed (idempotency)."""

    stripe_event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=100)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "webhook_events"
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.event_type} {self.stripe_event_id}"
