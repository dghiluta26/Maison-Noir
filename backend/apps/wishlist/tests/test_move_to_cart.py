"""POST /api/wishlist/{id}/move-to-cart/ (spec B7)."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connection

from apps.cart.models import Cart, CartItem
from apps.cart.services import MAX_LINE_QUANTITY, add_item
from apps.inventory.services import reserve_for_order
from apps.orders.models import OrderItem
from apps.users.models import User
from apps.wishlist import services
from apps.wishlist.models import WishlistItem

from .test_wishlist_api import client_for, product, saved_skus

pytestmark = pytest.mark.django_db


@pytest.fixture
def saved(customer, catalogue):
    """One favourite with 5 units in stock."""
    return WishlistItem.objects.create(user=customer, product=product("MN-AH-P", stock_quantity=5))


def move(user, item):
    return client_for(user).post(f"/api/wishlist/{item.pk}/move-to-cart/")


def quantities(user):
    return dict(CartItem.objects.filter(cart__user=user).values_list("product__sku", "quantity"))


def test_visitor_is_refused(saved):
    assert move(None, saved).status_code == 401
    assert WishlistItem.objects.filter(pk=saved.pk).exists()


def test_favourite_moves_to_the_cart(customer, saved):
    response = move(customer, saved)

    assert response.status_code == 200
    body = response.json()
    assert body["item_count"] == 1
    assert body["items"][0]["product"]["sku"] == "MN-AH-P"
    assert body["subtotal"] == f"{saved.product.price:.2f}"
    assert quantities(customer) == {"MN-AH-P": 1}
    assert saved_skus(customer) == []


def test_other_favourites_stay(customer, saved):
    WishlistItem.objects.create(user=customer, product=product("MN-AH-C"))

    move(customer, saved)

    assert saved_skus(customer) == ["MN-AH-C"]


def test_unit_is_added_to_the_existing_line(customer, saved):
    add_item(customer, saved.product_id, 2)

    move(customer, saved)

    assert quantities(customer) == {"MN-AH-P": 3}


def assert_refused(customer, saved, code, in_cart):
    response = move(customer, saved)

    assert response.status_code == 409
    assert response.json()["code"] == code
    assert quantities(customer) == in_cart
    assert saved_skus(customer) == ["MN-AH-P"]


def test_sold_out_product_stays_saved(customer, saved):
    product("MN-AH-P", stock_quantity=0)
    assert_refused(customer, saved, "insufficient_stock", {})


def test_product_no_longer_sold_stays_saved(customer, saved):
    product("MN-AH-P", is_active=False)
    assert_refused(customer, saved, "product_unavailable", {})


def test_cart_that_already_has_the_whole_stock(customer, saved):
    add_item(customer, saved.product_id, 5)
    assert_refused(customer, saved, "insufficient_stock", {"MN-AH-P": 5})


def test_units_reserved_by_another_customer(customer, saved, make_order):
    other = User.objects.create_user(email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M")
    order = make_order(user=other)
    OrderItem.objects.create(
        order=order, product=saved.product, product_name=saved.product.name, sku=saved.product.sku,
        unit_price=saved.product.price, quantity=5, line_total=saved.product.price * 5,
    )
    reserve_for_order(order)

    assert_refused(customer, saved, "insufficient_stock", {})


def test_line_at_its_maximum(customer, saved):
    product("MN-AH-P", stock_quantity=500)
    add_item(customer, saved.product_id, MAX_LINE_QUANTITY)

    response = move(customer, saved)

    assert response.status_code == 400
    assert saved_skus(customer) == ["MN-AH-P"]


def test_failure_after_adding_changes_nothing(customer, saved, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError

    monkeypatch.setattr(WishlistItem, "delete", broken)
    with pytest.raises(RuntimeError):
        services.move_to_cart(customer, saved.pk)

    assert quantities(customer) == {}
    assert saved_skus(customer) == ["MN-AH-P"]


def test_another_customers_favourite_is_404(customer, saved):
    other = User.objects.create_user(email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M")

    assert move(other, saved).status_code == 404
    assert quantities(other) == {}
    assert saved_skus(customer) == ["MN-AH-P"]


def test_repeated_request_adds_nothing(customer, saved):
    move(customer, saved)

    assert move(customer, saved).status_code == 404
    assert quantities(customer) == {"MN-AH-P": 1}


@pytest.mark.django_db(transaction=True)
def test_simultaneous_requests_add_one_unit(customer, saved):
    Cart.objects.create(user=customer)
    start = Barrier(2)

    def request(_):
        try:
            start.wait()
            return move(customer, saved).status_code
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(request, range(2)))

    assert results == [200, 404]
    assert quantities(customer) == {"MN-AH-P": 1}
