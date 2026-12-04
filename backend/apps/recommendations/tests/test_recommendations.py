"""GET /api/products/{slug}/recommendations/ (spec B2)."""
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Category, Collection, Product
from apps.inventory.services import reserve_for_order
from apps.orders.models import OrderItem

pytestmark = pytest.mark.django_db


@pytest.fixture
def make_product(db):
    """Factory: make_product("name", collection="A", category="X", price=100)."""

    def factory(name, collection="A", category="X", price=100, stock_quantity=5, **changes):
        return Product.objects.create(
            sku=name.upper(),
            name=name,
            collection=Collection.objects.get_or_create(name=collection)[0],
            category=Category.objects.get_or_create(name=category)[0],
            price=Decimal(price),
            stock_quantity=stock_quantity,
            **changes,
        )

    return factory


@pytest.fixture
def current(make_product):
    return make_product("current")


def get(product):
    return APIClient().get(f"/api/products/{product.slug}/recommendations/")


def names(product):
    response = get(product)
    assert response.status_code == 200
    return [item["name"] for item in response.json()]


def test_same_collection_comes_before_same_category(current, make_product):
    make_product("category", collection="B")
    make_product("collection", category="Y")

    assert names(current) == ["collection", "category"]


def test_unrelated_products_are_left_out(current, make_product):
    make_product("unrelated", collection="B", category="Y")

    assert names(current) == []


def test_the_current_product_is_left_out(current, make_product):
    make_product("other")

    assert names(current) == ["other"]


def test_closest_price_comes_first_in_each_group(current, make_product):
    make_product("collection far", price=300)
    make_product("collection near", price=90)
    make_product("category far", collection="B", price=10)
    make_product("category near", collection="B", price=101)

    assert names(current) == ["collection near", "collection far", "category near", "category far"]


def test_equal_prices_keep_the_catalogue_order(current, make_product):
    # Both are 10 lei away.
    make_product("first", price=110)
    make_product("second", price=90)

    assert names(current) == ["first", "second"]
    assert names(current) == ["first", "second"]


def test_at_most_four_products(current, make_product):
    for number in range(6):
        make_product(f"product {number}", price=100 + number)

    assert names(current) == ["product 0", "product 1", "product 2", "product 3"]


def test_inactive_products_are_left_out(current, make_product):
    make_product("inactive", is_active=False)

    assert names(current) == []


def test_sold_out_products_are_left_out(current, make_product):
    make_product("sold out", stock_quantity=0)

    assert names(current) == []


def test_products_reserved_by_customers_are_left_out(current, make_product, make_order):
    reserved = make_product("reserved", stock_quantity=1)
    order = make_order()
    OrderItem.objects.create(
        order=order, product=reserved, product_name=reserved.name, sku=reserved.sku,
        unit_price=reserved.price, quantity=1, line_total=reserved.price,
    )
    reserve_for_order(order)

    assert names(current) == []


def test_recommendations_follow_the_data(current, make_product):
    other = make_product("other", collection="B", category="Y")
    assert names(current) == []

    other.collection = current.collection
    other.save()
    assert names(current) == ["other"]

    other.stock_quantity = 0
    other.save()
    assert names(current) == []


def test_sold_out_product_still_has_recommendations(current, make_product):
    make_product("other")
    Product.objects.filter(pk=current.pk).update(stock_quantity=0)

    assert names(current) == ["other"]


def test_products_look_as_in_the_catalogue(catalogue):
    product = Product.objects.get(sku="MN-AH-P")

    [first, *_] = get(product).json()

    listed = APIClient().get("/api/products/", {"search": first["sku"]}).json()["results"]
    assert first in listed


def test_every_product_of_the_shop_has_recommendations(catalogue):
    for product in Product.objects.filter(stock_quantity__gt=0):
        found = get(product).json()
        assert found, product.sku
        assert product.sku not in [item["sku"] for item in found]


def test_unknown_or_inactive_product_is_404(current):
    Product.objects.filter(pk=current.pk).update(is_active=False)

    assert get(current).status_code == 404
    assert APIClient().get("/api/products/unknown/recommendations/").status_code == 404


def test_expired_token_is_ignored(current):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer expired")

    assert client.get(f"/api/products/{current.slug}/recommendations/").status_code == 200


def test_number_of_queries_does_not_grow(catalogue, django_assert_num_queries):
    product = Product.objects.get(sku="MN-AH-P")

    with django_assert_num_queries(3):  # product, recommendations, images
        assert len(get(product).json()) > 1
