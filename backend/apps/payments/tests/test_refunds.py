"""Late payments (spec A6): the order is cancelled and the money is returned. Stripe is never called."""
from types import SimpleNamespace

import pytest
import stripe
from django.db import connection

from apps.cart.models import Cart
from apps.catalog.models import Product
from apps.inventory.services import available_quantity
from apps.orders import lifecycle
from apps.payments import refunds
from apps.payments.models import Payment, WebhookEvent
from apps.payments.webhooks import handle_event

from .test_webhooks import candle, make_event, order, perfume, stock  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db


class FakeStripe:
    """Records refund requests and answers with `status`, or raises `error`."""

    def __init__(self):
        self.calls = []
        self.status = "succeeded"
        self.error = None
        self.in_transaction = None
        self.v1 = SimpleNamespace(refunds=self)

    def create(self, params, options):
        self.calls.append((params, options))
        self.in_transaction = connection.in_atomic_block
        if self.error:
            raise self.error
        return SimpleNamespace(id="re_1", status=self.status)


@pytest.fixture(autouse=True)
def fake_stripe(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(refunds, "get_client", lambda: fake)
    return fake


@pytest.fixture
def late_order(order, perfume):  # noqa: F811
    """The reservation was released and another customer bought the last perfumes."""
    lifecycle.payment_session_expired(order)
    Product.objects.filter(pk=perfume.pk).update(stock_quantity=1)
    return order


def test_late_payment_without_stock_is_cancelled_and_refunded(late_order, perfume, candle, fake_stripe):  # noqa: F811
    cart = Cart.objects.create(user=late_order.user)
    cart.items.create(product=perfume, quantity=2)

    assert handle_event(make_event()) is True

    late_order.refresh_from_db()
    payment = late_order.payments.get()
    assert late_order.status == "cancelled"
    assert late_order.paid_at is None
    assert (payment.status, payment.refund_status) == ("succeeded", "succeeded")
    assert payment.stripe_refund_id == "re_1"
    assert payment.refunded_at is not None
    assert stock(perfume, candle) == [1, 5]
    assert available_quantity(candle) == 5
    assert cart.items.get().quantity == 2
    assert fake_stripe.calls == [({"payment_intent": "pi_1"}, {"idempotency_key": f"refund-{payment.pk}"})]


def test_late_payment_with_stock_is_accepted(order, perfume, candle, fake_stripe):  # noqa: F811
    lifecycle.payment_session_expired(order)

    handle_event(make_event())

    order.refresh_from_db()
    assert order.status == "paid"
    assert stock(perfume, candle) == [3, 4]
    assert fake_stripe.calls == []


def test_payment_of_a_cancelled_order_is_refunded(order, perfume, candle, fake_stripe):  # noqa: F811
    lifecycle.cancel_unpaid_order(order)

    handle_event(make_event())

    order.refresh_from_db()
    assert order.status == "cancelled"
    assert order.payments.get().refund_status == "succeeded"
    assert stock(perfume, candle) == [5, 5]


def test_second_payment_of_a_paid_order_is_refunded(order, perfume, candle, fake_stripe):  # noqa: F811
    handle_event(make_event())
    second = Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_2")

    handle_event(make_event(event_id="evt_2", intent_id="pi_2"))

    order.refresh_from_db()
    second.refresh_from_db()
    assert (order.status, order.payment_status) == ("paid", "paid")
    assert second.refund_status == "succeeded"
    assert order.payments.get(stripe_payment_intent_id="pi_1").refund_status == "none"
    assert stock(perfume, candle) == [3, 4]
    assert fake_stripe.calls[0][0] == {"payment_intent": "pi_2"}


def test_repeated_event_does_not_refund_twice(late_order, fake_stripe):
    handle_event(make_event())

    assert handle_event(make_event()) is False
    handle_event(make_event(event_id="evt_2"))
    assert len(fake_stripe.calls) == 1


def test_refund_without_an_answer_is_sent_again_with_the_repeated_event(late_order, fake_stripe):
    fake_stripe.error = stripe.APIConnectionError("no connection")
    with pytest.raises(stripe.APIConnectionError):
        handle_event(make_event())

    late_order.refresh_from_db()
    assert late_order.status == "cancelled"
    assert late_order.payments.get().refund_status == "pending"
    assert WebhookEvent.objects.count() == 1

    fake_stripe.error = None
    handle_event(make_event())
    assert late_order.payments.get().refund_status == "succeeded"
    assert fake_stripe.calls[0] == fake_stripe.calls[1]


def test_refund_that_stripe_is_still_processing_is_not_sent_again(late_order, fake_stripe):
    fake_stripe.status = "pending"
    handle_event(make_event())
    handle_event(make_event())

    payment = late_order.payments.get()
    assert (payment.refund_status, payment.stripe_refund_id) == ("pending", "re_1")
    assert payment.refunded_at is None
    assert len(fake_stripe.calls) == 1


@pytest.mark.parametrize("status", ["failed", "canceled"])
def test_failed_refund_is_saved(late_order, fake_stripe, status):
    fake_stripe.status = status
    handle_event(make_event())

    assert late_order.payments.get().refund_status == "failed"


def test_refund_already_made_in_the_dashboard(late_order, fake_stripe):
    fake_stripe.error = stripe.InvalidRequestError("already refunded", None, code="charge_already_refunded")
    handle_event(make_event())

    assert late_order.payments.get().refund_status == "succeeded"


def test_other_refused_request_is_an_error(late_order, fake_stripe):
    fake_stripe.error = stripe.InvalidRequestError("wrong", None, code="resource_missing")
    with pytest.raises(stripe.InvalidRequestError):
        handle_event(make_event())

    assert late_order.payments.get().refund_status == "pending"


@pytest.mark.django_db(transaction=True)
def test_stripe_is_called_outside_the_transaction(late_order, fake_stripe):
    handle_event(make_event())

    assert fake_stripe.in_transaction is False
