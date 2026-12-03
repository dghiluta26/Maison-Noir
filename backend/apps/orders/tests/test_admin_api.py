"""Admin order API (spec A9, A10; task 3.3). Nothing reaches the network."""
from datetime import timedelta

import pytest
import stripe
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.orders import lifecycle
from apps.orders.models import Order
from apps.payments import refunds
from apps.payments.stripe_client import PaymentsNotConfigured
from apps.payments.tests.test_refund_events import refund_event
from apps.payments.tests.test_webhooks import candle, order, perfume, stock  # noqa: F401 (fixtures)
from apps.payments.webhooks import handle_event
from apps.users.models import User

from .test_cancellation import fake_intents, fake_refunds, paid_order  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db

ORDERS = "/api/admin/orders/"


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def admin(db):
    return client_for(
        User.objects.create_superuser(
            email="admin@example.com", password="Parfum-de-nuit-26", first_name="Admin", last_name="Maison"
        )
    )


def detail_url(order):  # noqa: F811
    return f"{ORDERS}{order.number}/"


def set_status(client, order, status, **extra):  # noqa: F811
    return client.post(f"{detail_url(order)}status/", {"status": status, **extra}, format="json")


def states(order):  # noqa: F811
    order.refresh_from_db()
    return order.status, order.payment_status


# --- Access ---------------------------------------------------------------------


@pytest.mark.parametrize("role, expected", [("visitor", 401), ("customer", 403), ("staff customer", 403)])
def test_only_administrators_have_access(order, role, expected):  # noqa: F811
    if role == "staff customer":  # the role decides, not is_staff
        User.objects.filter(pk=order.user_id).update(is_staff=True)
    client = client_for(None if role == "visitor" else order.user)

    assert client.get(ORDERS).status_code == expected
    assert client.get(detail_url(order)).status_code == expected
    assert set_status(client, order, "cancelled").status_code == expected
    assert states(order) == ("new", "unpaid")


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_orders_cannot_be_edited_or_deleted(admin, order, method):  # noqa: F811
    response = getattr(admin, method)(detail_url(order), {"total": "1.00", "status": "paid"}, format="json")

    assert response.status_code == 405
    assert Order.objects.get(pk=order.pk).total == order.total


def test_orders_cannot_be_created(admin):
    assert admin.post(ORDERS, {}, format="json").status_code == 405


# --- List -----------------------------------------------------------------------


def test_list_shows_every_customers_orders_newest_first(admin, order, make_order):  # noqa: F811
    other = User.objects.create_user(email="ion@example.com", password="Parfum-de-nuit-26")
    newer = make_order(user=other, customer_email=other.email)
    Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=1))

    data = admin.get(ORDERS).json()

    assert data["count"] == 2
    assert [row["number"] for row in data["results"]] == [newer.number, order.number]
    row = data["results"][1]
    assert (row["item_count"], row["total"], row["allowed_transitions"]) == (3, "615.00", ["cancelled"])
    assert row["customer_email"] == order.customer_email
    assert data["results"][0]["item_count"] == 0


def test_list_is_paginated(admin, make_order):
    for _ in range(3):
        make_order()

    data = admin.get(ORDERS, {"page_size": 2}).json()

    assert (data["count"], len(data["results"])) == (3, 2)
    assert data["next"] is not None
    assert len(admin.get(ORDERS, {"page_size": 2, "page": 2}).json()["results"]) == 1


def test_list_is_filtered_by_status(admin, paid_order, make_order):  # noqa: F811
    new = make_order()

    def numbers(**params):
        return [row["number"] for row in admin.get(ORDERS, params).json()["results"]]

    assert numbers(status="new") == [new.number]
    assert numbers(status="paid") == [paid_order.number]
    assert numbers(payment_status="unpaid") == [new.number]
    assert numbers(status="paid", payment_status="refund_pending") == []
    assert len(numbers()) == 2


@pytest.mark.parametrize("params", [{"status": "lost"}, {"payment_status": "maybe"}])
def test_unknown_filter_value_is_refused(admin, params):
    response = admin.get(ORDERS, params)

    assert response.status_code == 400
    assert set(response.json()) == set(params)


def test_list_is_searched_by_number_email_and_name(admin, order, make_order):  # noqa: F811
    make_order(customer_email="other@example.com", shipping_full_name="Ion Ionescu")

    for text in (order.number, order.customer_email, "ana pop"):
        assert [row["number"] for row in admin.get(ORDERS, {"search": text}).json()["results"]] == [order.number]


def test_list_queries_do_not_grow_with_the_orders(admin, make_order, django_assert_num_queries):
    for _ in range(4):
        make_order()

    with django_assert_num_queries(3):  # the administrator, the count and the page
        admin.get(ORDERS)


# --- Detail ---------------------------------------------------------------------


def test_detail_shows_totals_items_payments_and_actions(admin, paid_order):  # noqa: F811
    data = admin.get(detail_url(paid_order)).json()

    assert (data["status"], data["payment_status"]) == ("paid", "paid")
    assert (data["subtotal"], data["delivery_cost"], data["total"]) == ("590.00", "25.00", "615.00")
    assert [item["quantity"] for item in data["items"]] == [2, 1]
    assert data["customer"]["email"] == paid_order.user.email
    assert data["paid_at"] is not None and data["cancelled_at"] is None
    assert data["allowed_transitions"] == ["shipped", "cancelled"]
    assert data["can_retry_refund"] is False
    (payment,) = data["payments"]
    assert (payment["status"], payment["refund_status"], payment["amount"]) == ("succeeded", "none", "615.00")


def test_responses_contain_no_secrets(admin, paid_order):  # noqa: F811
    body = admin.get(detail_url(paid_order)).content.decode()

    assert "client_secret" not in body
    assert "password" not in body


def test_unknown_order_is_404(admin):
    assert admin.get(f"{ORDERS}MN-000000-ABCDEF/").status_code == 404
    assert admin.post(f"{ORDERS}MN-000000-ABCDEF/status/", {"status": "shipped"}).status_code == 404


# --- Shipping and delivery --------------------------------------------------------


def test_paid_order_is_shipped_and_delivered(admin, paid_order):  # noqa: F811
    response = set_status(admin, paid_order, "shipped")
    assert response.status_code == 200
    assert response.json()["outcome"] == "shipped"
    assert response.json()["order"]["allowed_transitions"] == ["delivered"]
    assert set_status(admin, paid_order, "shipped").json()["outcome"] == "unchanged"

    assert set_status(admin, paid_order, "delivered").json()["order"]["allowed_transitions"] == []
    assert set_status(admin, paid_order, "delivered").json()["outcome"] == "unchanged"

    assert states(paid_order) == ("delivered", "paid")
    assert paid_order.shipped_at is not None and paid_order.delivered_at is not None


@pytest.mark.parametrize("status", ["paid", "new"])
def test_paid_and_new_are_never_set_by_hand(admin, order, status):  # noqa: F811
    response = set_status(admin, order, status)

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"
    assert response.json()["allowed_transitions"] == ["cancelled"]
    assert states(order) == ("new", "unpaid")


@pytest.mark.parametrize("status", ["shipped", "delivered"])
def test_unpaid_order_is_not_shipped_or_delivered(admin, order, status):  # noqa: F811
    assert set_status(admin, order, status).status_code == 409
    assert states(order) == ("new", "unpaid")


def test_paid_order_is_not_delivered_before_shipping(admin, paid_order):  # noqa: F811
    assert set_status(admin, paid_order, "delivered").status_code == 409


def test_delivered_order_does_not_go_back(admin, paid_order):  # noqa: F811
    lifecycle.mark_shipped(paid_order)
    lifecycle.mark_delivered(paid_order)

    for status in ("new", "paid", "shipped", "cancelled"):
        assert set_status(admin, paid_order, status).status_code == 409
    assert states(paid_order) == ("delivered", "paid")


@pytest.mark.parametrize("body", [{}, {"status": ""}, {"status": "lost"}, {"status": None}])
def test_invalid_status_is_400(admin, order, body):  # noqa: F811
    response = admin.post(f"{detail_url(order)}status/", body, format="json")

    assert response.status_code == 400
    assert "status" in response.json()


def test_other_fields_in_the_status_request_change_nothing(admin, paid_order):  # noqa: F811
    set_status(admin, paid_order, "shipped", total="1.00", payment_status="refunded", customer_email="x@example.com")

    paid_order.refresh_from_db()
    assert (str(paid_order.total), paid_order.payment_status) == ("615.00", "paid")
    assert paid_order.customer_email == paid_order.user.email


# --- Cancellation and refunds -------------------------------------------------------


def test_unpaid_order_is_cancelled(admin, order, perfume, candle):  # noqa: F811
    data = set_status(admin, order, "cancelled").json()

    assert (data["outcome"], data["order"]["status"]) == ("cancelled", "cancelled")
    assert data["order"]["payments"][0]["status"] == "cancelled"
    assert stock(perfume, candle) == [5, 5]
    assert set_status(admin, order, "cancelled").json()["outcome"] == "unchanged"


def test_paid_order_is_refunded_once(admin, paid_order, perfume, candle, fake_refunds):  # noqa: F811
    data = set_status(admin, paid_order, "cancelled").json()

    assert data["outcome"] == "refunded"
    assert (data["order"]["status"], data["order"]["payment_status"]) == ("cancelled", "refunded")
    assert data["order"]["payments"][0]["refund_status"] == "succeeded"
    assert set_status(admin, paid_order, "cancelled").json()["outcome"] == "unchanged"
    assert stock(perfume, candle) == [5, 5]
    assert len(fake_refunds.calls) == 1


def test_pending_refund_can_only_be_retried(admin, paid_order, fake_refunds):  # noqa: F811
    fake_refunds.status = "pending"

    data = set_status(admin, paid_order, "cancelled").json()
    assert data["outcome"] == "refund_pending"
    assert data["order"]["allowed_transitions"] == []
    assert data["order"]["can_retry_refund"] is True
    assert set_status(admin, paid_order, "shipped").status_code == 409

    assert set_status(admin, paid_order, "cancelled").json()["outcome"] == "refund_pending"
    handle_event(refund_event())
    data = admin.get(detail_url(paid_order)).json()
    assert (data["status"], data["can_retry_refund"]) == ("cancelled", False)
    assert len(fake_refunds.calls) == 1


def test_failed_refund_is_an_error_and_can_be_retried(admin, paid_order, fake_refunds):  # noqa: F811
    fake_refunds.status = "failed"

    response = set_status(admin, paid_order, "cancelled")
    assert (response.status_code, response.json()["code"]) == (409, "refund_failed")
    assert states(paid_order) == ("paid", "paid")

    fake_refunds.status = "succeeded"
    assert set_status(admin, paid_order, "cancelled").json()["outcome"] == "refunded"


def test_unreachable_stripe_is_503_and_can_be_retried(admin, paid_order, fake_refunds):  # noqa: F811
    fake_refunds.error = stripe.APIConnectionError("no connection")

    response = set_status(admin, paid_order, "cancelled")
    assert (response.status_code, response.json()["code"]) == (503, "refund_unavailable")
    assert admin.get(detail_url(paid_order)).json()["can_retry_refund"] is True

    fake_refunds.error = None
    assert set_status(admin, paid_order, "cancelled").json()["outcome"] == "refunded"


def test_unreachable_stripe_keeps_an_unpaid_order(admin, order, fake_intents):  # noqa: F811
    fake_intents.retrieve_error = stripe.APIConnectionError("no connection")

    response = set_status(admin, order, "cancelled")

    assert (response.status_code, response.json()["code"]) == (503, "payment_unavailable")
    assert states(order) == ("new", "unpaid")


def test_order_the_customer_has_just_paid_is_not_cancelled(admin, order, fake_intents):  # noqa: F811
    fake_intents.intents["pi_1"].status = "succeeded"

    response = set_status(admin, order, "cancelled")

    assert (response.status_code, response.json()["code"]) == (409, "payment_processing")
    assert states(order) == ("new", "unpaid")


def test_paid_order_without_a_payment_is_409(admin, order):  # noqa: F811
    order.payments.all().delete()
    lifecycle.mark_paid(order)

    response = set_status(admin, order, "cancelled")

    assert (response.status_code, response.json()["code"]) == (409, "refund_not_possible")


def test_missing_stripe_key_is_503(admin, paid_order, monkeypatch):  # noqa: F811
    def not_configured():
        raise PaymentsNotConfigured("internal text")

    monkeypatch.setattr(refunds, "get_client", not_configured)

    response = set_status(admin, paid_order, "cancelled")

    assert (response.status_code, response.json()["code"]) == (503, "payments_not_configured")
    assert "internal text" not in response.json()["detail"]
    assert states(paid_order) == ("paid", "paid")
