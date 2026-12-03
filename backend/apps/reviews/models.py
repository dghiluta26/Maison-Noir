"""
Product reviews (P2 logical model: REVIEWS; spec B3).

One review per customer and product, written only by a verified buyer (apps.reviews.services).
Administrators can hide a review; a hidden one is not shown and does not count in the average.
"""
from django.conf import settings
from django.core.validators import MaxLengthValidator, MaxValueValidator, MinValueValidator
from django.db import models

from apps.catalog.models import Product

MAX_COMMENT_LENGTH = 2000


class Review(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, validators=[MaxLengthValidator(MAX_COMMENT_LENGTH)])
    is_hidden = models.BooleanField(default=False, help_text="Hidden reviews are not shown and do not count.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reviews"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="review_one_per_customer_and_product"),
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"),
        ]

    def __str__(self):
        return f"{self.rating}/5 for product {self.product_id} by user {self.user_id}"
