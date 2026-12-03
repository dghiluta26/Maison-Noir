"""Refunds of late payments and of paid orders (spec A6, A7). Nothing reaches the network."""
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
from apps.payments.refunds import RefundNotPossible, RefundUnavailable, refund_order
from apps.payments.stripe_client import PaymentsNotConfigured
from apps.payments.webhooks import handle_event

from .test_webhooks import candle, make_event, order, perfume, stock  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db


class FakeStripe:
    """Behaves like client.v1.refunds: `status` of new refunds, or `error` raised when creating one."""

    def __init__(self):
        self.calls = []
        self.refunds = {}
        self.status = "succeeded"
        self.error = None
        self.answer_lost = False
        self.in_transaction = None
        self.v1 = SimpleNamespace(refunds=self)

    def add(self, intent_id, status, amount=61500):
        refund = SimpleNamespace(
            id=f"re_{len(self.refunds) + 1}", status=status, amount=amount, payment_intent=intent_id
        )
        self.refunds[refund.id] = refund
        return refund

    def create(self, params, options):
        self.calls.append((params, options))
        self.in_transaction = connection.in_atomic_block
        if self.error:
            raise self.error
        refund = self.add(params["payment_intent"], self.status)
        if self.answer_lost:
            raise stripe.APIConnectionError("answer lost")
        return refund

    def retrieve(self, refund_id):
        return self.refunds[refund_id]

    def list(self, params):
        return SimpleNamespace(
            data=[refund for refund in self.refunds.values() if refund.payment_intent == params["payment_intent"]]
        )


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
    assert fake_stripe.calls == [({"payment_intent": "pi_1"}, {"idempotency_key": f"refund-{payment.pk}-1"})]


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
    fake_stripe.add("pi_1", "succeeded")
    handle_event(make_event())

    assert late_order.payments.get().refund_status == "succeeded"
    assert fake_stripe.calls == []


def test_other_refused_request_is_an_error(late_order, fake_stripe):
    fake_stripe.error = stripe.InvalidRequestError("wrong", None, code="resource_missing")
    with pytest.raises(stripe.InvalidRequestError):
        handle_event(make_event())

    assert late_order.payments.get().refund_status == "pending"


@pytest.mark.django_db(transaction=True)
def test_stripe_is_called_outside_the_transaction(late_order, fake_stripe):
    handle_event(make_event())

    assert fake_stripe.in_transaction is False


@pytest.fixture
def refundable(order):  # noqa: F811
    """A paid order whose refund was requested."""
    handle_event(make_event())
    lifecycle.request_refund(order)
    return order


def test_paid_order_is_refunded_in_full(refundable, perfume, candle, fake_stripe):  # noqa: F811
    assert refund_order(refundable) == "succeeded"

    payment = refundable.payments.get()
    assert (payment.status, payment.refund_status, payment.stripe_refund_id) == ("succeeded", "succeeded", "re_1")
    assert payment.refunded_at is not None
    # The order and the stock belong to the lifecycle.
    refundable.refresh_from_db()
    assert (refundable.status, refundable.payment_status) == ("paid", "refund_pending")
    assert stock(perfume, candle) == [3, 4]

    assert lifecycle.confirm_refund(refundable) is True
    assert stock(perfume, candle) == [5, 5]


def test_repeated_refund_is_sent_once(refundable, fake_stripe):
    assert refund_order(refundable) == refund_order(refundable) == "succeeded"
    lifecycle.confirm_refund(refundable)
    assert refund_order(refundable) == "succeeded"
    assert len(fake_stripe.calls) == 1


def test_pending_refund_is_asked_again(refundable, fake_stripe):
    fake_stripe.status = "pending"
    assert refund_order(refundable) == "pending"

    fake_stripe.refunds["re_1"].status = "succeeded"
    assert refund_order(refundable) == "succeeded"
    assert len(fake_stripe.calls) == 1


def test_pending_refund_that_fails_is_not_replaced_silently(refundable, fake_stripe):
    fake_stripe.status = "pending"
    refund_order(refundable)

    fake_stripe.refunds["re_1"].status = "failed"
    assert refund_order(refundable) == "failed"
    assert len(fake_stripe.calls) == 1


def test_failed_refund_can_be_requested_again(refundable, fake_stripe):
    fake_stripe.status = "failed"
    assert refund_order(refundable) == "failed"
    lifecycle.refund_failed(refundable)
    with pytest.raises(RefundNotPossible):
        refund_order(refundable)

    fake_stripe.status = "succeeded"
    lifecycle.request_refund(refundable)
    assert refund_order(refundable) == "succeeded"
    keys = [options["idempotency_key"] for _, options in fake_stripe.calls]
    assert len(set(keys)) == 2
    assert refundable.payments.get().stripe_refund_id == "re_2"


def test_refund_whose_answer_was_lost_is_found_again(refundable, fake_stripe):
    fake_stripe.answer_lost = True
    with pytest.raises(RefundUnavailable):
        refund_order(refundable)
    assert refundable.payments.get().refund_status == "pending"

    assert refund_order(refundable) == "succeeded"
    assert len(fake_stripe.calls) == 1


def test_refund_refused_by_stripe_has_failed(refundable, fake_stripe):
    fake_stripe.error = stripe.InvalidRequestError("balance too low", None, code="balance_insufficient")

    assert refund_order(refundable) == "failed"
    payment = refundable.payments.get()
    assert (payment.refund_status, payment.stripe_refund_id) == ("failed", None)


def test_only_the_payment_that_paid_the_order_is_refunded(order, fake_stripe):  # noqa: F811
    handle_event(make_event())
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_2")
    second = make_event(event_id="evt_2", intent_id="pi_2")
    second["created"] = 1796300060
    handle_event(second)
    lifecycle.request_refund(order)

    assert refund_order(order) == "succeeded"
    assert [params["payment_intent"] for params, _ in fake_stripe.calls] == ["pi_2", "pi_1"]


def test_order_that_is_not_waiting_for_a_refund_is_refused(order, fake_stripe):  # noqa: F811
    with pytest.raises(RefundNotPossible):
        refund_order(order)
    handle_event(make_event())
    with pytest.raises(RefundNotPossible):
        refund_order(order)
    assert fake_stripe.calls == []


def test_without_a_key_nothing_is_changed(refundable, monkeypatch):
    def no_key():
        raise PaymentsNotConfigured("no key")

    monkeypatch.setattr(refunds, "get_client", no_key)
    with pytest.raises(PaymentsNotConfigured):
        refund_order(refundable)
    assert refundable.payments.get().refund_status == "none"


@pytest.mark.django_db(transaction=True)
def test_refund_is_sent_outside_the_transaction(refundable, fake_stripe):
    refund_order(refundable)

    assert fake_stripe.in_transaction is False
