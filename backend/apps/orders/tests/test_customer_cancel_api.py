"""Customers cancel their own orders until shipping, with a refund if paid. Nothing reaches the network."""
import pytest
import stripe
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.orders import lifecycle
from apps.payments import refunds
from apps.payments.stripe_client import PaymentsNotConfigured
from apps.payments.tests.test_refund_events import refund_event
from apps.payments.tests.test_webhooks import candle, order, perfume, stock  # noqa: F401 (fixtures)
from apps.payments.webhooks import handle_event
from apps.users.models import User

from .test_cancellation import fake_intents, fake_refunds, paid_order, states  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def client(customer):
    return client_for(customer)


def cancel(client, order):  # noqa: F811
    return client.post(f"/api/orders/{order.number}/cancel/")


def can_cancel(client, order):  # noqa: F811
    return client.get(f"/api/orders/{order.number}/").json()["can_cancel"]


def test_login_is_required(order):  # noqa: F811
    assert cancel(client_for(), order).status_code == 401
    assert states(order) == ("new", "unpaid")


def test_another_customers_order_is_not_found(paid_order, fake_refunds):  # noqa: F811
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )

    assert cancel(client_for(other), paid_order).status_code == 404
    assert states(paid_order) == ("paid", "paid")
    assert fake_refunds.calls == []


def test_unknown_order_is_not_found(client):
    assert client.post("/api/orders/MN-UNKNOWN/cancel/").status_code == 404


def test_get_is_not_allowed(client, order):  # noqa: F811
    assert client.get(f"/api/orders/{order.number}/cancel/").status_code == 405


def test_unpaid_order_is_cancelled_without_a_refund(client, order, perfume, candle, fake_refunds):  # noqa: F811
    assert can_cancel(client, order) is True

    response = cancel(client, order)

    assert response.status_code == 200
    data = response.json()
    assert data["outcome"] == "cancelled"
    assert (data["order"]["status"], data["order"]["refunds"], data["order"]["can_cancel"]) == ("cancelled", [], False)
    assert stock(perfume, candle) == [5, 5]
    assert fake_refunds.calls == []


def test_paid_order_is_refunded_and_its_stock_restored(client, paid_order, perfume, candle, fake_refunds):  # noqa: F811
    assert can_cancel(client, paid_order) is True
    assert stock(perfume, candle) == [3, 4]

    data = cancel(client, paid_order).json()

    assert data["outcome"] == "refunded"
    assert (data["order"]["status"], data["order"]["payment_status"]) == ("cancelled", "refunded")
    assert data["order"]["refunds"][0]["status"] == "succeeded"
    assert stock(perfume, candle) == [5, 5]
    assert "re_1" not in str(data) and "pi_1" not in str(data)


def test_repeated_request_refunds_once(client, paid_order, perfume, candle, fake_refunds):  # noqa: F811
    cancel(client, paid_order)

    response = cancel(client, paid_order)

    assert (response.status_code, response.json()["outcome"]) == (200, "unchanged")
    assert len(fake_refunds.calls) == 1
    assert stock(perfume, candle) == [5, 5]


def test_pending_refund_is_finished_by_the_webhook(client, paid_order, perfume, candle, fake_refunds):  # noqa: F811
    fake_refunds.status = "pending"

    data = cancel(client, paid_order).json()

    assert data["outcome"] == "refund_pending"
    assert (data["order"]["payment_status"], data["order"]["can_cancel"]) == ("refund_pending", False)

    handle_event(refund_event())
    assert states(paid_order) == ("cancelled", "refunded")
    assert stock(perfume, candle) == [5, 5]


@pytest.mark.parametrize("delivered", [False, True])
def test_shipped_or_delivered_order_is_refused(client, paid_order, fake_refunds, delivered):  # noqa: F811
    lifecycle.mark_shipped(paid_order, timezone.now())
    if delivered:
        lifecycle.mark_delivered(paid_order, timezone.now())
    assert can_cancel(client, paid_order) is False

    response = cancel(client, paid_order)

    assert (response.status_code, response.json()["code"]) == (409, "invalid_transition")
    assert states(paid_order) == ("delivered" if delivered else "shipped", "paid")
    assert fake_refunds.calls == []


def test_failed_refund_keeps_the_order(client, paid_order, perfume, candle, fake_refunds):  # noqa: F811
    fake_refunds.status = "failed"

    response = cancel(client, paid_order)

    assert (response.status_code, response.json()["code"]) == (409, "refund_failed")
    assert states(paid_order) == ("paid", "paid")
    assert stock(perfume, candle) == [3, 4]


def test_payment_made_a_moment_ago_is_reported(client, order, fake_intents):  # noqa: F811
    fake_intents.intents["pi_1"].status = "succeeded"

    response = cancel(client, order)

    assert (response.status_code, response.json()["code"]) == (409, "payment_processing")
    assert states(order) == ("new", "unpaid")


def test_unreachable_stripe_is_503_and_can_be_repeated(client, paid_order, fake_refunds):  # noqa: F811
    fake_refunds.error = stripe.APIConnectionError("no connection")
    response = cancel(client, paid_order)
    assert (response.status_code, response.json()["code"]) == (503, "refund_unavailable")

    fake_refunds.error = None
    assert cancel(client, paid_order).json()["outcome"] == "refunded"


def test_unreachable_stripe_keeps_an_unpaid_order(client, order, fake_intents):  # noqa: F811
    fake_intents.retrieve_error = stripe.APIConnectionError("no connection")

    assert cancel(client, order).status_code == 503
    assert states(order) == ("new", "unpaid")


def test_missing_stripe_key_is_503_without_technical_details(client, paid_order, monkeypatch):  # noqa: F811
    def no_key():
        raise PaymentsNotConfigured("STRIPE_SECRET_KEY must be a Stripe test key.")

    monkeypatch.setattr(refunds, "get_client", no_key)

    response = cancel(client, paid_order)

    assert response.status_code == 503
    assert "STRIPE" not in response.json()["detail"]
    assert states(paid_order) == ("paid", "paid")
