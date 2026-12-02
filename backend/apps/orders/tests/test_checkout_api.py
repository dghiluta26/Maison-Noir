"""Checkout API (spec A5): access, response shapes and error statuses. Rules: test_checkout.py."""
from decimal import Decimal

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.cart.models import Cart
from apps.catalog.models import Product
from apps.delivery.models import DeliveryMethod
from apps.orders.models import Order
from apps.users.models import Address, User

pytestmark = pytest.mark.django_db

ORDERS = "/api/orders/"
QUOTE = "/api/orders/quote/"


@pytest.fixture
def client(customer):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(customer).access_token}")
    return client


@pytest.fixture
def perfume(catalogue):
    Product.objects.filter(sku="MN-AH-P").update(price=Decimal("300.00"), stock_quantity=5)
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def cart(customer, perfume):
    cart = Cart.objects.create(user=customer)
    cart.items.create(product=perfume, quantity=2)
    return cart


def make_address(user):
    return Address.objects.create(
        user=user,
        full_name="Ana Pop",
        phone="+40712345678",
        street="Str. Unirii 10",
        city="Craiova",
        county="Dolj",
        postal_code="200585",
        is_default=True,
    )


@pytest.fixture
def body(customer):
    method = DeliveryMethod.objects.get(code="standard")
    return {"address_id": make_address(customer).pk, "delivery_method_id": method.pk}


@pytest.mark.parametrize("url", [ORDERS, QUOTE])
def test_login_is_required(db, url):
    assert APIClient().post(url, {}, format="json").status_code == 401


def test_quote(client, cart, body):
    response = client.post(QUOTE, {"delivery_method_id": body["delivery_method_id"]}, format="json")

    assert response.status_code == 200
    data = response.json()
    assert data["subtotal"] == "600.00"
    assert data["discount_total"] == "0.00"
    assert data["delivery_cost"] == "25.00"
    assert data["total"] == "625.00"
    assert data["currency"] == "RON"
    assert data["item_count"] == 2
    assert data["delivery_method"]["code"] == "standard"
    assert data["items"][0]["line_total"] == "600.00"
    assert not Order.objects.exists()


def test_create_order_ignores_client_prices_and_state(client, cart, body):
    sent = {**body, "total": "1.00", "subtotal": "1.00", "delivery_cost": "0.00", "status": "paid", "payment_status": "paid"}

    response = client.post(ORDERS, sent, format="json")

    assert response.status_code == 201
    data = response.json()
    assert data["number"].startswith("MN-")
    assert (data["status"], data["payment_status"]) == ("new", "unpaid")
    assert data["total"] == "625.00"
    assert data["shipping_city"] == "Craiova"
    assert data["items"][0]["sku"] == "MN-AH-P"
    assert data["items"][0]["quantity"] == 2


def test_repeated_create_returns_the_same_order(client, cart, body):
    first = client.post(ORDERS, body, format="json")
    second = client.post(ORDERS, body, format="json")

    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["number"] == second.json()["number"]
    assert Order.objects.count() == 1


@pytest.mark.parametrize("field", ["address_id", "delivery_method_id"])
@pytest.mark.parametrize("value", [None, "abc", 0, 999999])
def test_invalid_choice_is_a_field_error(client, cart, body, field, value):
    response = client.post(ORDERS, {**body, field: value}, format="json")

    assert response.status_code == 400
    assert field in response.json()
    assert not Order.objects.exists()


def test_another_customers_address_is_a_field_error(client, cart, body):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )

    response = client.post(ORDERS, {**body, "address_id": make_address(other).pk}, format="json")

    assert response.status_code == 400
    assert "address_id" in response.json()


@pytest.mark.parametrize("url", [ORDERS, QUOTE])
def test_empty_cart_is_a_conflict(client, body, url):
    response = client.post(url, body, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "empty_cart"


@pytest.mark.parametrize("url", [ORDERS, QUOTE])
def test_short_stock_is_a_conflict_listing_the_lines(client, cart, body, url):
    cart.items.update(quantity=6)

    response = client.post(url, body, format="json")

    assert response.status_code == 409
    data = response.json()
    assert data["code"] == "cart_not_ready"
    assert data["items"][0]["requested"] == 6
    assert data["items"][0]["available"] == 5
    assert cart.items.get().quantity == 6
