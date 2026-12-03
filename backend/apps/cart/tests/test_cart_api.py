"""Cart API (spec A3) — contract: docs/api/cart.md."""
import uuid
from decimal import Decimal

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.cart.models import CartItem
from apps.catalog.models import Product
from apps.inventory.services import reserve_for_order
from apps.orders import lifecycle
from apps.orders.models import OrderItem
from apps.users.models import User

pytestmark = pytest.mark.django_db

QUOTE = "/api/cart/quote/"
CART = "/api/cart/"
ITEMS = "/api/cart/items/"
MERGE = "/api/cart/merge/"


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    """The quote rate limit is counted in the cache; start every test from zero."""
    cache.clear()


@pytest.fixture
def radu(db):
    return User.objects.create_user(email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M")


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


def product(sku, stock=None, **changes):
    """A seeded product, optionally with its stock (or other fields) changed first."""
    if stock is not None:
        changes["stock_quantity"] = stock
    if changes:
        Product.objects.filter(sku=sku).update(**changes)
    return Product.objects.get(sku=sku)


def item(prod, quantity):
    return {"product_id": prod.pk, "quantity": quantity}


def line_for(body, prod):
    return next(line for line in body["items"] if line["product"]["id"] == prod.pk)


# --- Guest quote ----------------------------------------------------------------


def test_quote_prices_come_from_the_database(catalogue):
    perfume = product("MN-AH-P", stock=10)
    candle = product("MN-AH-C", stock=10)
    sent = [{**item(perfume, 2), "unit_price": "1.00"}, item(candle, 1)]  # client price is ignored

    response = client_for().post(QUOTE, {"items": sent}, format="json")

    assert response.status_code == 200
    body = response.json()
    expected = perfume.price * 2 + candle.price
    assert Decimal(body["subtotal"]) == expected
    assert body["item_count"] == 3
    assert body["currency"] == "RON"
    assert body["can_checkout"] is True
    perfume_line = line_for(body, perfume)
    assert perfume_line["unit_price"] == f"{perfume.price:.2f}"
    assert Decimal(perfume_line["line_total"]) == perfume.price * 2
    assert perfume_line["id"] is None


def test_quote_flags_quantity_above_stock(catalogue):
    perfume = product("MN-AH-P", stock=2)

    body = client_for().post(QUOTE, {"items": [item(perfume, 3)]}, format="json").json()

    line = line_for(body, perfume)
    assert line["status"] == "insufficient_stock"
    assert line["available"] == 2
    assert body["can_checkout"] is False


def test_quote_leaves_out_unknown_and_inactive_products(catalogue):
    perfume = product("MN-AH-P", stock=5)
    hidden = product("MN-AH-C", is_active=False)

    body = client_for().post(
        QUOTE, {"items": [item(perfume, 1), item(hidden, 1), {"product_id": 999999, "quantity": 1}]}, format="json"
    ).json()

    assert [line["product"]["id"] for line in body["items"]] == [perfume.pk]
    assert body["unavailable_product_ids"] == sorted([hidden.pk, 999999])


def test_quote_keeps_the_order_of_the_guest_cart(catalogue):
    perfume = product("MN-AH-P", stock=5)
    candle = product("MN-AH-C", stock=5)

    body = client_for().post(QUOTE, {"items": [item(candle, 1), item(perfume, 1)]}, format="json").json()

    assert [line["product"]["id"] for line in body["items"]] == [candle.pk, perfume.pk]


def test_quote_adds_up_repeated_products(catalogue):
    perfume = product("MN-AH-P", stock=5)

    body = client_for().post(QUOTE, {"items": [item(perfume, 1), item(perfume, 2)]}, format="json").json()

    assert line_for(body, perfume)["quantity"] == 3


def test_quote_counts_stock_reserved_by_other_checkouts(catalogue, make_order):
    perfume = product("MN-AH-P", stock=3)
    order = make_order()
    OrderItem.objects.create(
        order=order, product=perfume, product_name=perfume.name, sku=perfume.sku,
        unit_price=perfume.price, quantity=2, line_total=perfume.price * 2,
    )
    reserve_for_order(order)

    body = client_for().post(QUOTE, {"items": [item(perfume, 2)]}, format="json").json()

    line = line_for(body, perfume)
    assert line["available"] == 1
    assert line["status"] == "insufficient_stock"


@pytest.mark.parametrize("quantity", [0, -1, 100])
def test_quote_rejects_invalid_quantities(catalogue, quantity):
    perfume = product("MN-AH-P")

    response = client_for().post(QUOTE, {"items": [item(perfume, quantity)]}, format="json")

    assert response.status_code == 400


def test_quote_rejects_too_many_lines(catalogue):
    items = [{"product_id": n, "quantity": 1} for n in range(1, 52)]

    assert client_for().post(QUOTE, {"items": items}, format="json").status_code == 400


# --- Customer cart: access ------------------------------------------------------


def test_visitor_gets_401_on_customer_routes():
    visitor = client_for()

    assert visitor.get(CART).status_code == 401
    assert visitor.post(ITEMS, {"product_id": 1, "quantity": 1}, format="json").status_code == 401
    assert visitor.patch(f"{ITEMS}1/", {"quantity": 1}, format="json").status_code == 401
    assert visitor.delete(f"{ITEMS}1/").status_code == 401
    assert visitor.post(MERGE, {"merge_id": str(uuid.uuid4()), "items": []}, format="json").status_code == 401


def test_new_customer_has_an_empty_cart(customer):
    body = client_for(customer).get(CART).json()

    assert body["items"] == []
    assert body["subtotal"] == "0.00"
    assert body["can_checkout"] is False


# --- Customer cart: items -------------------------------------------------------


def test_adding_the_same_product_adds_to_the_line(customer, catalogue):
    perfume = product("MN-AH-P", stock=5)
    client = client_for(customer)

    first = client.post(ITEMS, item(perfume, 1), format="json")
    second = client.post(ITEMS, item(perfume, 2), format="json")

    assert first.status_code == 201
    assert second.status_code == 201
    body = second.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["quantity"] == 3
    assert body["items"][0]["id"] == CartItem.objects.get().pk


def test_adding_more_than_the_stock_is_rejected(customer, catalogue):
    perfume = product("MN-AH-P", stock=2)
    client = client_for(customer)
    client.post(ITEMS, item(perfume, 2), format="json")

    response = client.post(ITEMS, item(perfume, 1), format="json")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "insufficient_stock"
    assert body["items"][0] == {
        "product_id": perfume.pk, "sku": perfume.sku, "name": perfume.name, "requested": 3, "available": 2,
    }
    assert CartItem.objects.get().quantity == 2


def test_adding_an_inactive_product_is_rejected(customer, catalogue):
    hidden = product("MN-AH-P", stock=5, is_active=False)

    response = client_for(customer).post(ITEMS, item(hidden, 1), format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "product_unavailable"
    assert not CartItem.objects.exists()


def test_set_quantity_and_remove_a_line(customer, catalogue):
    perfume = product("MN-AH-P", stock=5)
    client = client_for(customer)
    line_id = client.post(ITEMS, item(perfume, 1), format="json").json()["items"][0]["id"]

    updated = client.patch(f"{ITEMS}{line_id}/", {"quantity": 4}, format="json")
    too_many = client.patch(f"{ITEMS}{line_id}/", {"quantity": 6}, format="json")
    removed = client.delete(f"{ITEMS}{line_id}/")

    assert updated.status_code == 200
    assert updated.json()["items"][0]["quantity"] == 4
    assert too_many.status_code == 409
    assert removed.status_code == 200
    assert removed.json()["items"] == []


def test_customer_cannot_change_another_customers_line(customer, radu, catalogue):
    perfume = product("MN-AH-P", stock=5)
    line_id = client_for(customer).post(ITEMS, item(perfume, 1), format="json").json()["items"][0]["id"]
    intruder = client_for(radu)

    assert intruder.patch(f"{ITEMS}{line_id}/", {"quantity": 2}, format="json").status_code == 404
    assert intruder.delete(f"{ITEMS}{line_id}/").status_code == 404
    assert intruder.get(CART).json()["items"] == []
    assert CartItem.objects.get(pk=line_id).quantity == 1


def test_cart_is_saved_between_sessions(customer, catalogue):
    perfume = product("MN-AH-P", stock=5)
    client_for(customer).post(ITEMS, item(perfume, 2), format="json")

    body = client_for(customer).get(CART).json()  # new token, as after logging in again

    assert line_for(body, perfume)["quantity"] == 2


def reserve(order, prod, quantity):
    OrderItem.objects.create(
        order=order, product=prod, product_name=prod.name, sku=prod.sku,
        unit_price=prod.price, quantity=quantity, line_total=prod.price * quantity,
    )
    reserve_for_order(order)
    return order


def test_own_unpaid_order_does_not_block_the_bag(customer, catalogue, make_order):
    perfume = product("MN-AH-P", stock=2)
    client = client_for(customer)
    client.post(ITEMS, item(perfume, 2), format="json")
    reserve(make_order(), perfume, 2)

    body = client.get(CART).json()

    line = line_for(body, perfume)
    assert (line["available"], line["status"]) == (2, "ok")
    assert client.patch(f"{ITEMS}{line['id']}/", {"quantity": 1}, format="json").status_code == 200
    assert client.post(ITEMS, item(perfume, 1), format="json").status_code == 201
    assert client.post(ITEMS, item(perfume, 1), format="json").status_code == 409


def test_merge_counts_own_unpaid_order_as_available(customer, catalogue, make_order):
    perfume = product("MN-AH-P", stock=2)
    reserve(make_order(), perfume, 2)

    body = merge(client_for(customer), [item(perfume, 2)]).json()

    assert body["merge"]["adjustments"] == []
    assert line_for(body, perfume)["quantity"] == 2


def test_another_customers_unpaid_order_still_blocks_the_bag(customer, radu, catalogue, make_order):
    perfume = product("MN-AH-P", stock=3)
    reserve(make_order(user=radu), perfume, 2)
    reserve(make_order(), perfume, 1)
    client = client_for(customer)

    assert client.post(ITEMS, item(perfume, 2), format="json").status_code == 409
    assert client.post(ITEMS, item(perfume, 1), format="json").status_code == 201


def test_units_of_an_own_paid_order_are_not_available(customer, catalogue, make_order):
    perfume = product("MN-AH-P", stock=2)
    lifecycle.mark_paid(reserve(make_order(), perfume, 2))

    assert client_for(customer).post(ITEMS, item(perfume, 1), format="json").status_code == 409


def test_deactivated_product_stays_visible_but_blocks_checkout(customer, catalogue):
    perfume = product("MN-AH-P", stock=5)
    candle = product("MN-AH-C", stock=5)
    client = client_for(customer)
    client.post(ITEMS, item(perfume, 1), format="json")
    client.post(ITEMS, item(candle, 1), format="json")
    product("MN-AH-P", is_active=False)

    body = client.get(CART).json()

    assert line_for(body, perfume)["status"] == "unavailable"
    assert Decimal(body["subtotal"]) == candle.price
    assert body["item_count"] == 1
    assert body["can_checkout"] is False


# --- Merge at login ---------------------------------------------------------------


def merge(client, items, merge_id=None):
    return client.post(MERGE, {"merge_id": str(merge_id or uuid.uuid4()), "items": items}, format="json")


def test_merge_adds_guest_lines_to_the_saved_cart(customer, catalogue):
    perfume = product("MN-AH-P", stock=10)
    candle = product("MN-AH-C", stock=10)
    client = client_for(customer)
    client.post(ITEMS, item(perfume, 1), format="json")

    response = merge(client, [item(perfume, 2), item(candle, 1)])

    assert response.status_code == 200
    body = response.json()
    assert line_for(body, perfume)["quantity"] == 3
    assert line_for(body, candle)["quantity"] == 1
    assert body["merge"] == {"already_merged": False, "adjustments": []}


def test_merge_caps_quantities_at_the_stock_and_reports_it(customer, catalogue):
    perfume = product("MN-AH-P", stock=3)
    client = client_for(customer)
    client.post(ITEMS, item(perfume, 2), format="json")

    body = merge(client, [item(perfume, 4), {"product_id": 999999, "quantity": 1}]).json()

    assert line_for(body, perfume)["quantity"] == 3
    assert body["merge"]["adjustments"] == [
        {"product_id": perfume.pk, "name": perfume.name, "code": "insufficient_stock", "requested": 4, "added": 1, "available": 3},
        {"product_id": 999999, "name": None, "code": "product_unavailable", "requested": 1, "added": 0, "available": 0},
    ]


def test_retried_merge_is_not_added_twice(customer, catalogue):
    perfume = product("MN-AH-P", stock=10)
    client = client_for(customer)
    merge_id = uuid.uuid4()

    merge(client, [item(perfume, 2)], merge_id)
    retry = merge(client, [item(perfume, 2)], merge_id).json()

    assert line_for(retry, perfume)["quantity"] == 2
    assert retry["merge"]["already_merged"] is True


def test_merge_only_changes_the_logged_in_customers_cart(customer, radu, catalogue):
    perfume = product("MN-AH-P", stock=10)
    client_for(radu).post(ITEMS, item(perfume, 1), format="json")

    merge(client_for(customer), [item(perfume, 2)])

    assert line_for(client_for(radu).get(CART).json(), perfume)["quantity"] == 1
    assert line_for(client_for(customer).get(CART).json(), perfume)["quantity"] == 2


def test_merge_rejects_a_missing_merge_id(customer, catalogue):
    response = client_for(customer).post(MERGE, {"items": []}, format="json")

    assert response.status_code == 400
    assert "merge_id" in response.json()
