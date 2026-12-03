"""Refund events (task 2.6a): the final result of a refund that was pending. Nothing reaches the network."""
import pytest
import stripe

from apps.orders import lifecycle
from apps.payments.models import Payment, WebhookEvent
from apps.payments.refunds import refund_order
from apps.payments.webhooks import handle_event

from .test_refunds import fake_stripe, late_order, refundable  # noqa: F401 (fixtures)
from .test_webhooks import candle, make_event, order, perfume, stock  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db


def refund_event(status="succeeded", kind="updated", event_id="evt_r1", refund_id="re_1", intent_id="pi_1", amount=61500):
    return stripe.Event.construct_from(
        {
            "id": event_id,
            "object": "event",
            "type": f"refund.{kind}",
            "created": 1796300100,
            "data": {
                "object": {
                    "id": refund_id,
                    "object": "refund",
                    "status": status,
                    "payment_intent": intent_id,
                    "amount": amount,
                }
            },
        },
        "sk_test_invented",
    )


@pytest.fixture
def waiting(refundable, fake_stripe):  # noqa: F811
    """A paid order whose refund Stripe is still processing."""
    fake_stripe.status = "pending"
    refund_order(refundable)
    return refundable


def states(order):  # noqa: F811
    order.refresh_from_db()
    return order.status, order.payment_status, order.payments.get().refund_status


def test_confirmed_refund_cancels_the_order_and_restores_stock(waiting, perfume, candle):  # noqa: F811
    assert states(waiting) == ("paid", "refund_pending", "pending")

    assert handle_event(refund_event()) is True

    assert states(waiting) == ("cancelled", "refunded", "succeeded")
    assert waiting.payments.get().refunded_at is not None
    assert stock(perfume, candle) == [5, 5]


def test_failed_refund_makes_the_order_shippable_again(waiting, perfume, candle):  # noqa: F811
    assert handle_event(refund_event("failed", "failed")) is True

    assert states(waiting) == ("paid", "paid", "failed")
    assert stock(perfume, candle) == [3, 4]
    assert lifecycle.mark_shipped(waiting) is True


def test_repeated_events_restore_stock_once(waiting, perfume, candle):  # noqa: F811
    handle_event(refund_event())

    assert handle_event(refund_event()) is False
    assert handle_event(refund_event(event_id="evt_r2")) is False
    assert lifecycle.confirm_refund(waiting) is False
    assert stock(perfume, candle) == [5, 5]
    assert WebhookEvent.objects.filter(event_type="refund.updated").count() == 2


def test_refund_still_pending_changes_nothing(waiting):
    assert handle_event(refund_event("pending")) is False
    assert states(waiting) == ("paid", "refund_pending", "pending")


def test_event_completes_a_cancellation_that_was_interrupted(refundable, perfume, candle):  # noqa: F811
    """The refund succeeded, but the server stopped before confirming it on the order."""
    refund_order(refundable)

    assert handle_event(refund_event()) is True
    assert states(refundable) == ("cancelled", "refunded", "succeeded")
    assert stock(perfume, candle) == [5, 5]


def test_event_that_arrives_before_the_answer_was_saved(waiting):
    Payment.objects.update(stripe_refund_id=None)

    assert handle_event(refund_event()) is True
    assert states(waiting) == ("cancelled", "refunded", "succeeded")
    assert waiting.payments.get().stripe_refund_id == "re_1"


def test_event_of_an_earlier_failed_refund_is_ignored_while_a_new_one_starts(waiting):
    Payment.objects.update(stripe_refund_id=None)

    assert handle_event(refund_event("failed", "failed")) is False
    assert states(waiting) == ("paid", "refund_pending", "pending")


@pytest.mark.parametrize("other", [{"refund_id": "re_other"}, {"intent_id": "pi_other"}, {"intent_id": None}])
def test_other_refunds_are_ignored(waiting, other):
    Payment.objects.create(order=waiting, amount=1, status="failed")

    assert handle_event(refund_event(**other)) is False
    waiting.refresh_from_db()
    assert (waiting.status, waiting.payment_status) == ("paid", "refund_pending")


def test_partial_refund_made_in_the_dashboard_is_ignored(waiting):
    Payment.objects.update(stripe_refund_id=None)

    assert handle_event(refund_event(amount=100)) is False
    assert states(waiting) == ("paid", "refund_pending", "pending")


def test_refund_nobody_asked_for_does_not_change_the_order(order):  # noqa: F811
    handle_event(make_event())

    assert handle_event(refund_event()) is False
    assert states(order) == ("paid", "paid", "none")


def test_refund_of_a_late_payment_is_completed(late_order, fake_stripe):  # noqa: F811
    fake_stripe.status = "pending"
    handle_event(make_event())

    assert handle_event(refund_event()) is True
    assert states(late_order) == ("cancelled", "unpaid", "succeeded")


def test_refund_of_a_second_payment_does_not_cancel_the_order(order, fake_stripe):  # noqa: F811
    handle_event(make_event())
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_2")
    second = make_event(event_id="evt_2", intent_id="pi_2")
    second["created"] = 1796300060
    fake_stripe.status = "pending"
    handle_event(second)
    lifecycle.request_refund(order)

    assert handle_event(refund_event(intent_id="pi_2")) is True
    order.refresh_from_db()
    assert (order.status, order.payment_status) == ("paid", "refund_pending")


def test_refund_that_fails_after_it_was_confirmed_is_not_undone(waiting, perfume, candle):  # noqa: F811
    handle_event(refund_event())

    assert handle_event(refund_event("failed", "failed", event_id="evt_r2")) is False
    assert states(waiting) == ("cancelled", "refunded", "succeeded")
    assert stock(perfume, candle) == [5, 5]
