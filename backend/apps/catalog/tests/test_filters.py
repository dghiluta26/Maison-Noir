"""Catalogue filters and sorting (spec B1; task 4.1)."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.inventory import services as inventory
from apps.orders import lifecycle
from apps.orders.models import OrderItem
from apps.users.models import User

pytestmark = pytest.mark.django_db

URL = "/api/products/"


@pytest.fixture(autouse=True)
def _catalogue(catalogue):
    """The seeded catalogue (32 products)."""


def fetch(**params):
    response = APIClient().get(URL, params)
    assert response.status_code == 200, response.json()
    return response.json()


def fetch_all(**params):
    results, page = [], 1
    while True:
        data = fetch(page=page, **params)
        results += data["results"]
        if not data["next"]:
            assert len(results) == data["count"]
            return results
        page += 1


def skus(**params):
    return [product["sku"] for product in fetch_all(**params)]


def expected(**filters):
    return set(Product.objects.filter(**filters).values_list("sku", flat=True))


@pytest.fixture
def reserve(make_order):
    def factory(sku, quantity):
        product = Product.objects.get(sku=sku)
        order = make_order()
        OrderItem.objects.create(
            order=order, product=product, product_name=product.name, sku=sku,
            unit_price=product.price, quantity=quantity, line_total=product.price * quantity,
        )
        inventory.reserve_for_order(order)
        return order

    return factory


# --- Price ----------------------------------------------------------------------


def test_price_range_includes_its_limits():
    price = Product.objects.get(sku="MN-AH-P").price

    assert "MN-AH-P" in skus(min_price=price, max_price=price)
    assert set(skus(min_price=price)) == expected(price__gte=price)
    assert set(skus(max_price=price)) == expected(price__lte=price)
    assert "MN-AH-P" not in skus(min_price=price + Decimal("0.01"))
    assert "MN-AH-P" not in skus(max_price=price - Decimal("0.01"))


@pytest.mark.parametrize("name", ["min_price", "max_price"])
@pytest.mark.parametrize("value", ["abc", "-1", "NaN", "Infinity", "1,5", "1.234", "99999999999", "1 OR 1=1"])
def test_invalid_price_is_400(name, value):
    response = APIClient().get(URL, {name: value})

    assert response.status_code == 400
    assert list(response.json()) == [name]


def test_minimum_above_maximum_is_400():
    response = APIClient().get(URL, {"min_price": "500", "max_price": "100"})

    assert response.status_code == 400
    assert "max_price" in response.json()


# --- Availability -----------------------------------------------------------------


def test_availability():
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=0)

    assert set(skus(availability="out_of_stock")) == expected(stock_quantity=0)
    assert set(skus(availability="in_stock")) == expected(stock_quantity__gt=0)


def test_reserved_units_are_not_available(reserve):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=2)
    order = reserve("MN-AH-P", 2)

    assert "MN-AH-P" in skus(availability="out_of_stock")
    assert "MN-AH-P" not in skus(availability="in_stock")

    lifecycle.payment_session_expired(order)
    assert "MN-AH-P" in skus(availability="in_stock")


def test_several_reservations_are_added_up(reserve):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=3)
    reserve("MN-AH-P", 1)
    reserve("MN-AH-P", 1)
    assert "MN-AH-P" in skus(availability="in_stock")

    reserve("MN-AH-P", 1)
    assert "MN-AH-P" in skus(availability="out_of_stock")
    assert len(skus(availability="out_of_stock")) == len(set(skus(availability="out_of_stock")))


def test_paid_units_are_counted_once(reserve):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=2)
    lifecycle.mark_paid(reserve("MN-AH-P", 1))

    product = next(product for product in fetch_all() if product["sku"] == "MN-AH-P")
    assert product["stock_quantity"] == 1


def test_cards_and_product_page_agree_with_the_filter(reserve):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=2)
    reserve("MN-AH-P", 2)

    for product in fetch_all(availability="out_of_stock"):
        assert (product["in_stock"], product["stock_quantity"]) == (False, 0)
    assert all(product["in_stock"] and product["stock_quantity"] > 0 for product in fetch_all(availability="in_stock"))
    detail = APIClient().get(f"{URL}{Product.objects.get(sku='MN-AH-P').slug}/").json()
    assert (detail["in_stock"], detail["stock_quantity"]) == (False, 0)


def test_available_units_match_the_inventory_service(reserve):
    reserve("MN-AH-P", 2)
    reserve("MN-AH-C", 1)

    units = dict(inventory.with_available_units(Product.objects.all()).values_list("pk", "available_units"))

    assert units == inventory.available_quantities(units)


def test_administrators_still_see_the_physical_stock(reserve):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=2)
    reserve("MN-AH-P", 2)
    client = APIClient()
    client.force_authenticate(
        User.objects.create_superuser(email="admin@example.com", password="x", first_name="A", last_name="M")
    )

    product = client.get("/api/admin/products/", {"search": "MN-AH-P"}).json()["results"][0]

    assert (product["stock_quantity"], product["in_stock"]) == (2, True)


@pytest.mark.parametrize("value", ["yes", "true", "IN_STOCK"])
def test_unknown_availability_is_400(value):
    response = APIClient().get(URL, {"availability": value})

    assert (response.status_code, list(response.json())) == (400, ["availability"])


# --- Sorting ----------------------------------------------------------------------


@pytest.mark.parametrize("ordering, reverse", [("price", False), ("-price", True)])
def test_sorting_by_price(ordering, reverse):
    prices = [Decimal(product["price"]) for product in fetch_all(ordering=ordering)]

    assert len(prices) == 32
    assert prices == sorted(prices, reverse=reverse)


def test_sorting_by_date_added():
    oldest, newest = "MN-AH-C", "MN-AH-P"
    Product.objects.filter(sku=newest).update(created_at=timezone.now() + timedelta(days=1))
    Product.objects.filter(sku=oldest).update(created_at=timezone.now() - timedelta(days=1))

    by_newest, by_oldest = skus(ordering="-created_at"), skus(ordering="created_at")

    assert (by_newest[0], by_newest[-1]) == (newest, oldest)
    assert by_oldest == by_newest[::-1]


@pytest.mark.parametrize("ordering", ["price", "-price", "created_at", "-created_at"])
def test_equal_values_never_repeat_or_lose_a_product_between_pages(ordering):
    Product.objects.update(price=Decimal("100.00"), created_at=timezone.now())

    result = skus(ordering=ordering, page_size=5)

    assert len(result) == 32
    assert len(set(result)) == 32


def test_default_order_is_unchanged():
    assert skus() == list(Product.objects.order_by("id").values_list("sku", flat=True))


@pytest.mark.parametrize("value", ["name", "stock_quantity", "category__name", "price,id", "--price", "?"])
def test_other_orderings_are_400(value):
    response = APIClient().get(URL, {"ordering": value})

    assert (response.status_code, list(response.json())) == (400, ["ordering"])


# --- Combinations ------------------------------------------------------------------


def test_all_filters_together():
    target = Product.objects.get(sku="MN-AH-P")

    params = {
        "search": "after hours", "category": target.category.slug, "collection": target.collection.slug,
        "min_price": target.price, "max_price": target.price, "availability": "in_stock", "ordering": "-price",
    }

    assert skus(**params) == ["MN-AH-P"]
    assert skus(**{**params, "availability": "out_of_stock"}) == []
    assert skus(**{**params, "max_price": target.price + 1, "min_price": target.price + 1}) == []


def test_category_price_and_sorting():
    category = Product.objects.get(sku="MN-AH-C").category
    result = fetch_all(category=category.slug, min_price="100", max_price="400", ordering="price")

    assert {product["sku"] for product in result} == expected(category=category, price__gte=100, price__lte=400)
    prices = [Decimal(product["price"]) for product in result]
    assert prices == sorted(prices)


def test_filters_never_show_inactive_products():
    Product.objects.filter(sku="MN-AH-P").update(is_active=False)

    for params in ({}, {"availability": "in_stock"}, {"availability": "out_of_stock"}, {"ordering": "price"}):
        assert "MN-AH-P" not in skus(**params)


def test_page_links_keep_the_filters():
    link = fetch(min_price="1", ordering="price", availability="in_stock", page_size=2)["next"]

    for part in ("min_price=1", "ordering=price", "availability=in_stock", "page=2"):
        assert part in link


def test_empty_values_are_no_filter():
    assert fetch(min_price="", max_price="", availability="", ordering="", category="")["count"] == 32


def test_several_errors_are_reported_together():
    response = APIClient().get(URL, {"min_price": "x", "availability": "x", "ordering": "x"})

    assert set(response.json()) == {"min_price", "availability", "ordering"}


def test_filters_do_not_apply_to_the_product_page():
    slug = Product.objects.get(sku="MN-AH-P").slug

    assert APIClient().get(f"{URL}{slug}/", {"min_price": "x"}).status_code == 200


def test_number_of_queries_stays_constant(reserve, django_assert_max_num_queries):
    reserve("MN-AH-P", 1)

    with django_assert_max_num_queries(3):  # the count, the page and its images
        fetch(availability="in_stock", min_price="1", ordering="price")
