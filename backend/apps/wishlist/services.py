"""Wishlist service (spec B7). Every function acts only on the given customer's items."""
from django.db import transaction
from django.db.models import Prefetch

from apps.cart.services import ProductUnavailable, add_item
from apps.catalog.models import Product
from apps.inventory.services import with_available_units
from apps.reviews.services import with_ratings

from .models import WishlistItem


def wishlist_items(user):
    """The customer's favourites, newest first, with products as in the catalogue. Products no longer sold stay saved."""
    products = with_ratings(with_available_units(Product.objects.with_relations()))
    return WishlistItem.objects.filter(user=user).prefetch_related(Prefetch("product", queryset=products))


def add_product(user, product_id):
    """Returns (item id, created). A product that is already saved is not added twice."""
    if not Product.objects.active().filter(pk=product_id).exists():
        raise ProductUnavailable(product_id)
    item, created = WishlistItem.objects.get_or_create(user=user, product_id=product_id)
    return item.pk, created


def remove_item(user, item_id):
    """Raises WishlistItem.DoesNotExist for another customer's item."""
    WishlistItem.objects.get(user=user, pk=item_id).delete()


@transaction.atomic
def move_to_cart(user, item_id):
    """
    Adds one unit to the customer's cart, then removes the favourite. When the cart
    refuses it (sold out, no longer sold), its error is raised and the favourite stays.
    The lock makes a repeated request find no favourite, so the unit is added once.
    """
    item = WishlistItem.objects.select_for_update().get(user=user, pk=item_id)
    add_item(user, item.product_id, 1)
    item.delete()
