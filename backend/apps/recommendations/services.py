"""
Similar products (spec B2), computed from the catalogue. Nothing is selected by hand
or stored: the result follows the products, their collections, categories, prices and stock.
"""
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.db.models.functions import Abs

from apps.catalog.models import Product
from apps.inventory.services import with_available_units
from apps.reviews.services import with_ratings

MAX_RECOMMENDATIONS = 4


def similar_products(product):
    """
    At most MAX_RECOMMENDATIONS products that can be bought now: those of the same
    collection first, then those of the same category. Within each group the closest
    price comes first; equal prices keep the catalogue order.
    """
    candidates = (
        Product.objects.active()
        .filter(Q(collection=product.collection_id) | Q(category=product.category_id))
        .exclude(pk=product.pk)
    )
    return (
        with_ratings(with_available_units(candidates))
        .filter(available_units__gt=0)
        .annotate(
            group=Case(
                When(collection=product.collection_id, then=Value(0)), default=Value(1), output_field=IntegerField()
            ),
            price_difference=Abs(F("price") - Value(product.price)),
        )
        .with_relations()
        .order_by("group", "price_difference", "pk")[:MAX_RECOMMENDATIONS]
    )
