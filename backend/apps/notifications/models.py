"""
Emails about orders (spec B6).

A row is saved in the same transaction as the order's status change and sent later by the
worker, so a mail server that is down can never break a payment. An order has at most one
row of each type, so a repeated event never creates a second email.
"""
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Type(models.TextChoices):
        CONFIRMATION = "confirmation", "Order confirmation"
        SHIPPED = "shipped", "Order shipped"
        DELIVERED = "delivered", "Order delivered"
        REFUNDED = "refunded", "Order cancelled and refunded"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="notifications")
    type = models.CharField(max_length=20, choices=Type.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    last_error = models.CharField(max_length=200, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "next_attempt_at"], name="notification_due_idx")]
        constraints = [
            models.UniqueConstraint(fields=["order", "type"], name="notification_one_per_order_type"),
            models.CheckConstraint(
                condition=models.Q(type__in=["confirmation", "shipped", "delivered", "refunded"]),
                name="notification_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "sent", "failed"]), name="notification_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status="sent", sent_at__isnull=False)
                | (~models.Q(status="sent") & models.Q(sent_at__isnull=True)),
                name="notification_sent_has_date",
            ),
        ]

    def __str__(self):
        return f"{self.type} for order {self.order_id} ({self.status})"
