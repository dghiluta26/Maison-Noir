"""
Discount codes (spec B5).

A DiscountUse is one use of a code by one order. It is held (active) from the moment the
order is created, becomes used when the payment is confirmed, and is released when the
unpaid order is cancelled or its time passes. There is no counter that could drift: the
uses of a code are counted from these rows (see services).
"""
from decimal import ROUND_HALF_UP, Decimal

from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


def normalize_code(text):
    """`noir 10` and `NOIR10` are the same code."""
    return "".join(str(text).split()).upper()


class DiscountCode(models.Model):
    class Type(models.TextChoices):
        PERCENTAGE = "percentage", "Percentage"
        FIXED = "fixed", "Fixed amount (RON)"

    # Saved in its normalized form (checked by the constraint below).
    code = models.CharField(
        max_length=30,
        unique=True,
        validators=[RegexValidator(r"^[A-Z0-9_-]{3,30}\Z", "Use 3 to 30 letters, digits, hyphens or underscores.")],
        error_messages={"unique": "This code already exists."},
    )
    type = models.CharField(max_length=20, choices=Type.choices)
    value = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    expires_at = models.DateTimeField()
    max_uses = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "discount_codes"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(code__regex=r"^[A-Z0-9_-]{3,30}$"), name="discount_code_normalized"),
            models.CheckConstraint(condition=Q(value__gt=0), name="discount_value_positive"),
            models.CheckConstraint(
                condition=~Q(type="percentage") | Q(value__lte=100), name="discount_percentage_at_most_100"
            ),
            models.CheckConstraint(condition=Q(type__in=["percentage", "fixed"]), name="discount_type_valid"),
            models.CheckConstraint(condition=Q(max_uses__gte=1), name="discount_max_uses_positive"),
        ]

    def __str__(self):
        return self.code

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()

    def amount_for(self, subtotal):
        """Discount in RON, rounded to bani and never above the subtotal."""
        amount = self.value
        if self.type == self.Type.PERCENTAGE:
            amount = (subtotal * self.value / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return min(amount, subtotal)


class DiscountUse(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Held for an unpaid order"
        USED = "used", "Used"
        RELEASED = "released", "Released"

    discount_code = models.ForeignKey(DiscountCode, on_delete=models.PROTECT, related_name="uses")
    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="discount_use")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "discount_uses"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["discount_code", "status"], name="discount_use_code_status_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["active", "used", "released"]), name="discount_use_status_valid"
            ),
        ]

    def __str__(self):
        return f"{self.discount_code_id} for order {self.order_id} ({self.status})"
