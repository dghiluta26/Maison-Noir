"""Order history API (spec A8): own orders only, newest first, from snapshots."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem
from apps.users.models import User

pytestmark = pytest.mark.django_db

ORDERS = "/api/orders/"


@pytest.fixture
def client(customer):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(customer).access_token}")
    return client


def add_line(order, sku="MN-AH-P"):
    product = Product.objects.get(sku=sku)
    return OrderItem.objects.create(
        order=order,
        product=product,
        product_name=product.name,
        sku=product.sku,
        unit_price=Decimal("590.00"),
        quantity=1,
        line_total=Decimal("590.00"),
    )


def test_login_is_required(db):
    assert APIClient().get(ORDERS).status_code == 401


def test_new_customer_has_no_orders(client):
    response = client.get(ORDERS)

    assert response.status_code == 200
    assert response.json() == []


def test_own_orders_newest_first(client, make_order):
    older = make_order()
    newer = make_order()
    Order.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(days=1))

    numbers = [order["number"] for order in client.get(ORDERS).json()]

    assert numbers == [newer.number, older.number]


def test_other_customers_orders_are_hidden(client, make_order):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )
    make_order(user=other)

    assert client.get(ORDERS).json() == []


def test_later_catalogue_changes_do_not_change_the_order(client, make_order, catalogue):
    line = add_line(make_order())
    Product.objects.filter(pk=line.product_id).update(name="Renamed", price=Decimal("1.00"), is_active=False)

    order = client.get(ORDERS).json()[0]

    assert order["total"] == "615.00"
    item = order["items"][0]
    assert item["product_name"] == line.product_name
    assert item["unit_price"] == "590.00"
    assert item["product_slug"] is None


def test_query_count_does_not_grow_with_orders(client, make_order, catalogue, django_assert_max_num_queries):
    for _ in range(5):
        order = make_order()
        add_line(order)
        add_line(order, "MN-AH-C")

    with django_assert_max_num_queries(10):
        response = client.get(ORDERS)

    assert len(response.json()) == 5


def test_own_order_detail(client, make_order, catalogue):
    order = make_order()
    add_line(order)

    response = client.get(f"/api/orders/{order.number}/")

    assert response.status_code == 200
    data = response.json()
    assert (data["number"], data["status"], data["payment_status"]) == (order.number, "new", "unpaid")
    assert len(data["items"]) == 1


def test_another_customers_order_and_an_unknown_one_are_not_found(client, make_order):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )

    assert client.get(f"/api/orders/{make_order(user=other).number}/").status_code == 404
    assert client.get("/api/orders/MN-UNKNOWN/").status_code == 404


def test_order_detail_requires_login(make_order):
    assert APIClient().get(f"/api/orders/{make_order().number}/").status_code == 401
