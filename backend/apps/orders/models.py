"""
Orders (ER: ORDERS, ORDER_ITEMS; spec A5, A7, A8, A9).

An order is an immutable record of a purchase: the delivery address, delivery
method, customer email, product names, SKUs and unit prices are copied
(snapshots) when the order is created, so later edits to addresses or products
never change a past order. All money is Decimal RON with 2 decimals.

Status (fulfilment):  New -> Paid -> Shipped -> Delivered;  New or Paid -> Cancelled.
Payment status is tracked separately (unpaid / paid / refund pending / refunded).
Only the verified Stripe webhook may set Paid. Transition logic: task 2.2 (Denis);
order creation: task 2.3 (Alexia).
"""
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Product
from apps.delivery.models import DeliveryMethod


def generate_order_number():
    """Human-friendly, non-guessable order number, e.g. MN-261129-4F2A9C (unique in the database)."""
    return f"MN-{timezone.localdate():%y%m%d}-{secrets.token_hex(3).upper()}"


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        PAID = "paid", "Paid"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        REFUND_PENDING = "refund_pending", "Refund pending"
        REFUNDED = "refunded", "Refunded"

    number = models.CharField(max_length=20, unique=True, default=generate_order_number, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)

    # Snapshots taken at checkout
    customer_email = models.EmailField()
    delivery_method = models.ForeignKey(DeliveryMethod, on_delete=models.PROTECT, related_name="orders")
    delivery_method_name = models.CharField(max_length=100)
    shipping_full_name = models.CharField(max_length=150)
    shipping_phone = models.CharField(max_length=20)
    shipping_street = models.CharField(max_length=200)
    shipping_street_line2 = models.CharField(max_length=200, blank=True)
    shipping_city = models.CharField(max_length=100)
    shipping_county = models.CharField(max_length=100)
    shipping_postal_code = models.CharField(max_length=6)
    shipping_country = models.CharField(max_length=2, default="RO")
    # Discount code (B5): the text is the snapshot shown on the order.
    discount_code = models.ForeignKey(
        "discounts.DiscountCode", on_delete=models.PROTECT, null=True, blank=True, related_name="orders"
    )
    discount_code_text = models.CharField(max_length=30, blank=True)

    # Money (RON). total = subtotal - discount_total + delivery_cost
    currency = models.CharField(max_length=3, default="RON", editable=False)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount_total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_cost = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "orders"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="order_user_created_idx"),
            models.Index(fields=["status", "-created_at"], name="order_status_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(subtotal__gte=0), name="order_subtotal_non_negative"),
            models.CheckConstraint(condition=models.Q(discount_total__gte=0), name="order_discount_non_negative"),
            models.CheckConstraint(
                condition=models.Q(discount_total__lte=models.F("subtotal")), name="order_discount_within_subtotal"
            ),
            models.CheckConstraint(condition=models.Q(delivery_cost__gte=0), name="order_delivery_non_negative"),
            models.CheckConstraint(
                condition=models.Q(
                    total=models.F("subtotal") - models.F("discount_total") + models.F("delivery_cost")
                ),
                name="order_total_matches_parts",
            ),
            models.CheckConstraint(condition=models.Q(currency="RON"), name="order_currency_ron"),
            # Paid-type payment states only on orders that were paid (or are being refunded after payment).
            models.CheckConstraint(
                condition=~models.Q(status="new", payment_status__in=["paid", "refund_pending", "refunded"]),
                name="order_new_is_unpaid",
            ),
        ]

    def __str__(self):
        return self.number


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    # PROTECT: a product that was ever ordered can be deactivated, never deleted.
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="order_items")
    product_name = models.CharField(max_length=200)
    sku = models.CharField(max_length=20)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "order_items"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="order_item_one_line_per_product"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="order_item_quantity_positive"),
            models.CheckConstraint(condition=models.Q(unit_price__gte=0), name="order_item_price_non_negative"),
            models.CheckConstraint(
                condition=models.Q(line_total=models.F("unit_price") * models.F("quantity")),
                name="order_item_line_total_matches",
            ),
        ]

    def __str__(self):
        return f"{self.quantity} × {self.sku} ({self.order_id})"
