"""
Delivery methods (ER: DELIVERY_METHODS, spec A5: at least two, with different costs).

Costs live in the database, never in the frontend. The agreed P3 rules:
- Standard: 25.00 RON, 3–5 business days, free when the merchandise subtotal
  after discount is at least 750.00 RON;
- Express: 45.00 RON, 1–2 business days, never free.
Both rows are created by migration 0002, so every database has them.
"""
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class DeliveryMethod(models.Model):
    code = models.SlugField(max_length=30, unique=True, help_text='Stable identifier, e.g. "standard".')
    name = models.CharField(max_length=100)
    cost = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)], help_text="RON")
    estimated_days_min = models.PositiveSmallIntegerField(help_text="Business days")
    estimated_days_max = models.PositiveSmallIntegerField(help_text="Business days")
    free_shipping_threshold = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Free when the merchandise subtotal after discount reaches this amount (RON). Empty = never free.",
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "delivery_methods"
        ordering = ["sort_order", "id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(cost__gte=0), name="delivery_cost_non_negative"),
            models.CheckConstraint(
                condition=models.Q(estimated_days_max__gte=models.F("estimated_days_min")),
                name="delivery_estimate_range_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(free_shipping_threshold__isnull=True)
                | models.Q(free_shipping_threshold__gte=0),
                name="delivery_threshold_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.cost} RON)"

    def cost_for(self, merchandise_subtotal: Decimal) -> Decimal:
        """Delivery cost for a merchandise subtotal that already includes any discount."""
        if self.free_shipping_threshold is not None and merchandise_subtotal >= self.free_shipping_threshold:
            return Decimal("0.00")
        return self.cost
