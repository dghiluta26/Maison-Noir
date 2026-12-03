"""
Stock reservations (spec A7; P3 plan 2.1).

When checkout starts, the ordered quantity is reserved so two customers cannot
buy the last unit at the same time:

    available stock = product.stock_quantity - sum(active reservations)

- active:   held while the order's Stripe PaymentIntent can still be paid;
- consumed: payment confirmed; physical stock was decreased exactly once;
- released: payment closed or the unpaid order was cancelled; nothing was decreased;
- restored: a consumed reservation whose stock was put back after a refund (exactly once).

Adding to the cart reserves nothing. The reservation service (locking, consume,
release) is task 2.1 (Denis).
"""
from django.db import models

from apps.catalog.models import Product
from apps.orders.models import Order


class StockReservation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CONSUMED = "consumed", "Consumed"
        RELEASED = "released", "Released"
        RESTORED = "restored", "Restored"  # consumed, then returned to stock after a refund

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="reservations")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="reservations")
    quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "stock_reservations"
        ordering = ["id"]
        indexes = [
            # "Active reservations of this product" is the hot query when computing availability.
            models.Index(fields=["product", "status"], name="reservation_product_status_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="reservation_one_per_order_product"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="reservation_quantity_positive"),
        ]

    def __str__(self):
        return f"{self.quantity} × {self.product_id} for {self.order_id} ({self.status})"
