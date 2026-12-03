"""Payments API (spec A6): access and responses. The payment rules are in test_services.py."""
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.inventory.services import InsufficientStock, Shortage
from apps.orders.models import Order
from apps.payments import services

pytestmark = pytest.mark.django_db

URL = "/api/payments/intent/"


@pytest.fixture
def client(customer):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(customer).access_token}")
    return client


@pytest.fixture
def start(monkeypatch):
    """Replaces the service: records the calls, returns a secret or raises `error`."""

    class Start:
        calls: list
        error = None

        def __call__(self, user, order_number):
            self.calls.append((user, order_number))
            if self.error:
                raise self.error
            return "cs_fake_secret"

    fake = Start()
    fake.calls = []
    monkeypatch.setattr(services, "start_payment", fake)
    return fake


def test_login_is_required(db, start):
    response = APIClient().post(URL, {"order_number": "MN-1"}, format="json")

    assert response.status_code == 401
    assert start.calls == []


def test_returns_only_the_client_secret(client, customer, start):
    response = client.post(URL, {"order_number": "MN-1", "amount": "1.00"}, format="json")

    assert response.status_code == 200
    assert response.json() == {"client_secret": "cs_fake_secret"}
    assert start.calls == [(customer, "MN-1")]


@pytest.mark.parametrize("body", [{}, {"order_number": ""}, {"order_number": None}, {"order_number": "X" * 21}])
def test_invalid_order_number_is_a_field_error(client, start, body):
    response = client.post(URL, body, format="json")

    assert response.status_code == 400
    assert "order_number" in response.json()
    assert start.calls == []


def test_get_is_not_allowed(client):
    assert client.get(URL).status_code == 405


def test_unknown_order_is_not_found(client, start):
    start.error = Order.DoesNotExist()

    assert client.post(URL, {"order_number": "MN-1"}, format="json").status_code == 404


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (services.OrderNotPayable(Order(number="MN-1")), 409, "order_not_payable"),
        (services.PaymentProcessing(Order(number="MN-1")), 409, "payment_processing"),
        (services.PaymentUnavailable(), 503, "payment_unavailable"),
    ],
)
def test_service_errors(client, start, error, status, code):
    start.error = error

    response = client.post(URL, {"order_number": "MN-1"}, format="json")

    assert response.status_code == status
    assert response.json() == {"code": code, "detail": str(error)}


def test_missing_stock_lists_the_products(client, start):
    start.error = InsufficientStock([Shortage(1, "MN-AH-P", "After Hours", 2, 1)])

    response = client.post(URL, {"order_number": "MN-1"}, format="json")

    assert response.status_code == 409
    data = response.json()
    assert data["code"] == "insufficient_stock"
    assert data["items"][0]["available"] == 1


def test_without_a_stripe_key_the_answer_hides_the_configuration(client, make_order):
    """The real service: the test settings have no Stripe key."""
    response = client.post(URL, {"order_number": make_order().number}, format="json")

    assert response.status_code == 503
    assert response.json()["code"] == "payments_not_configured"
    assert "STRIPE" not in response.content.decode()
