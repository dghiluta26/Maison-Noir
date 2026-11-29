"""Stock reservation schema rules (task 1.4)."""
from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.utils import timezone

from apps.catalog.models import Product
from apps.inventory.models import StockReservation

pytestmark = pytest.mark.django_db


def reserve(order, product, quantity=1, **overrides):
    data = {"order": order, "product": product, "quantity": quantity, "expires_at": timezone.now() + timedelta(minutes=30)}
    data.update(overrides)
    return StockReservation.objects.create(**data)


def test_new_reservation_is_active(make_order, catalogue):
    reservation = reserve(make_order(), Product.objects.get(sku="MN-AH-P"), quantity=2)

    assert reservation.status == StockReservation.Status.ACTIVE


def test_one_reservation_per_order_and_product(make_order, catalogue):
    order = make_order()
    product = Product.objects.get(sku="MN-AH-P")
    reserve(order, product)

    with pytest.raises(IntegrityError):
        reserve(order, product)


def test_reserved_quantity_must_be_positive(make_order, catalogue):
    with pytest.raises(IntegrityError):
        reserve(make_order(), Product.objects.get(sku="MN-AH-P"), quantity=0)


def test_reserved_product_cannot_be_deleted(make_order, catalogue):
    product = Product.objects.get(sku="MN-AH-P")
    reserve(make_order(), product)

    with pytest.raises(ProtectedError):
        product.delete()
