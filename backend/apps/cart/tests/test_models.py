"""Cart schema rules (task 1.4)."""
import pytest
from django.db import IntegrityError

from apps.cart.models import Cart, CartItem
from apps.catalog.models import Product

pytestmark = pytest.mark.django_db


def test_one_cart_per_customer(customer):
    Cart.objects.create(user=customer)

    with pytest.raises(IntegrityError):
        Cart.objects.create(user=customer)


def test_one_line_per_product(customer, catalogue):
    cart = Cart.objects.create(user=customer)
    product = Product.objects.get(sku="MN-AH-P")
    CartItem.objects.create(cart=cart, product=product, quantity=1)

    with pytest.raises(IntegrityError):
        CartItem.objects.create(cart=cart, product=product, quantity=2)


def test_quantity_must_be_positive(customer, catalogue):
    cart = Cart.objects.create(user=customer)

    with pytest.raises(IntegrityError):
        CartItem.objects.create(cart=cart, product=Product.objects.get(sku="MN-AH-P"), quantity=0)


def test_deleting_the_customer_deletes_the_cart(customer, catalogue):
    cart = Cart.objects.create(user=customer)
    CartItem.objects.create(cart=cart, product=Product.objects.get(sku="MN-AH-P"), quantity=1)

    customer.delete()

    assert not Cart.objects.exists()
    assert not CartItem.objects.exists()
