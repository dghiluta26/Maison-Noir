"""
Review rules (spec B3; P3 plan 4.4).

Only a verified buyer can review: the customer has a Paid, Shipped or Delivered order with
the product, and its payment was not refunded (also not being refunded). The purchase is
checked when the review is written; a later refund does not remove the review.
"""
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce

from apps.orders.models import Order, OrderItem

from .models import Review


class NotVerifiedBuyer(Exception):
    code = "not_verified_buyer"

    def __init__(self):
        super().__init__("Only customers who bought this product can review it.")


class AlreadyReviewed(Exception):
    code = "already_reviewed"

    def __init__(self):
        super().__init__("You have already reviewed this product.")


def is_verified_buyer(user, product):
    return OrderItem.objects.filter(
        product=product,
        order__user=user,
        order__status__in=[Order.Status.PAID, Order.Status.SHIPPED, Order.Status.DELIVERED],
        order__payment_status=Order.PaymentStatus.PAID,
    ).exists()


def create_review(user, product, rating, comment=""):
    """Raises AlreadyReviewed or NotVerifiedBuyer."""
    if Review.objects.filter(user=user, product=product).exists():
        raise AlreadyReviewed()
    if not is_verified_buyer(user, product):
        raise NotVerifiedBuyer()
    try:
        with transaction.atomic():
            return Review.objects.create(user=user, product=product, rating=rating, comment=comment)
    except IntegrityError:
        # Sent twice at the same moment: the database keeps only the first one.
        if not Review.objects.filter(user=user, product=product).exists():
            raise
        raise AlreadyReviewed() from None


def visible_reviews(product):
    return Review.objects.filter(product=product, is_hidden=False).select_related("user")


def with_ratings(products):
    """Adds `rating_average` (None without reviews) and `review_count` to a Product queryset; hidden reviews excluded."""
    visible = Review.objects.filter(product=OuterRef("pk"), is_hidden=False).order_by().values("product")
    return products.annotate(
        rating_average=Subquery(visible.annotate(value=Avg("rating")).values("value")),
        review_count=Coalesce(
            Subquery(visible.annotate(value=Count("id")).values("value"), output_field=IntegerField()), 0
        ),
    )
