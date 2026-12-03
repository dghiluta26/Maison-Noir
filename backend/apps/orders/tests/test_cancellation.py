"""Cancelling an order together with its payment (spec A7, A9; task 2.6). Nothing reaches the network."""
from types import SimpleNamespace

import pytest
import stripe
from django.db import transaction
from django.utils import timezone

from apps.inventory.services import available_quantity
from apps.orders import cancellation, lifecycle
from apps.orders.cancellation import Outcome, cancel_order
from apps.payments import refunds, services
from apps.payments.models import Payment
from apps.payments.refunds import RefundNotPossible, RefundUnavailable
from apps.payments.services import PaymentProcessing, PaymentUnavailable
from apps.payments.stripe_client import PaymentsNotConfigured
from apps.payments.tests.test_refund_events import refund_event
from apps.payments.tests.test_refunds import FakeStripe
from apps.payments.tests.test_services import FakeIntents
from apps.payments.tests.test_webhooks import candle, make_event, order, perfume, stock  # noqa: F401 (fixtures)
from apps.payments.webhooks import handle_event

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake_refunds(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(refunds, "get_client", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
def fake_intents(monkeypatch):
    fake = FakeIntents()
    fake.intents["pi_1"] = SimpleNamespace(id="pi_1", client_secret="secret", status="requires_payment_method")
    client = SimpleNamespace(v1=SimpleNamespace(payment_intents=fake))
    monkeypatch.setattr(services, "get_client", lambda: client)
    return fake


@pytest.fixture
def paid_order(order):  # noqa: F811
    handle_event(make_event())
    order.refresh_from_db()
    return order


def states(order):  # noqa: F811
    order.refresh_from_db()
    return order.status, order.payment_status


def refund_status(order):  # noqa: F811
    return order.payments.get(stripe_payment_intent_id="pi_1").refund_status


# --- Unpaid orders --------------------------------------------------------------


def test_unpaid_order_is_closed_at_stripe_and_releases_its_reservation(order, perfume, candle, fake_intents):  # noqa: F811
    assert cancel_order(order) == Outcome.CANCELLED

    assert states(order) == ("cancelled", "unpaid")
    assert order.cancelled_at is not None
    assert fake_intents.intents["pi_1"].status == "canceled"
    assert order.payments.get().status == Payment.Status.CANCELLED
    assert stock(perfume, candle) == [5, 5]
    assert available_quantity(perfume) == 5


def test_repeated_unpaid_cancellation_changes_nothing(order, perfume, candle):  # noqa: F811
    cancel_order(order)
    states(order)
    cancelled_at = order.cancelled_at

    assert cancel_order(order) == Outcome.UNCHANGED
    assert states(order) == ("cancelled", "unpaid")
    assert order.cancelled_at == cancelled_at
    assert stock(perfume, candle) == [5, 5]


@pytest.mark.parametrize("intent_status", ["succeeded", "processing"])
def test_order_the_customer_has_just_paid_is_not_cancelled(order, perfume, candle, fake_intents, intent_status):  # noqa: F811
    fake_intents.intents["pi_1"].status = intent_status

    with pytest.raises(PaymentProcessing):
        cancel_order(order)

    assert states(order) == ("new", "unpaid")
    assert available_quantity(perfume) == 3  # still reserved

    # The webhook confirms the payment; cancelling again refunds it.
    handle_event(make_event())
    assert states(order) == ("paid", "paid")
    assert cancel_order(order) == Outcome.REFUNDED
    assert stock(perfume, candle) == [5, 5]


def test_unpaid_order_is_kept_when_stripe_does_not_answer(order, perfume, fake_intents):  # noqa: F811
    fake_intents.retrieve_error = stripe.APIConnectionError("no connection")

    with pytest.raises(PaymentUnavailable):
        cancel_order(order)

    assert states(order) == ("new", "unpaid")
    assert available_quantity(perfume) == 3

    fake_intents.retrieve_error = None
    assert cancel_order(order) == Outcome.CANCELLED


def test_order_paid_during_the_cancellation_is_not_cancelled_as_unpaid(order, monkeypatch, fake_refunds):  # noqa: F811
    monkeypatch.setattr(cancellation, "close_payments", lambda order: handle_event(make_event()))

    with pytest.raises(lifecycle.InvalidTransition):
        cancel_order(order)

    assert states(order) == ("paid", "paid")
    assert fake_refunds.calls == []


def test_payment_opened_during_the_cancellation_is_closed_too(order, monkeypatch, fake_intents):  # noqa: F811
    cancel_unpaid = lifecycle.cancel_unpaid_order

    def customer_opens_a_payment_first(order):
        services.start_payment(order.user, order.number)
        return cancel_unpaid(order)

    monkeypatch.setattr(lifecycle, "cancel_unpaid_order", customer_opens_a_payment_first)

    assert cancel_order(order) == Outcome.CANCELLED

    assert len(fake_intents.intents) == 2
    assert {intent.status for intent in fake_intents.intents.values()} == {"canceled"}
    assert set(order.payments.values_list("status", flat=True)) == {"cancelled"}
    assert not order.reservations.filter(status="active").exists()


def test_leftover_payment_stripe_cannot_close_does_not_undo_the_cancellation(order, fake_intents):  # noqa: F811
    lifecycle.cancel_unpaid_order(order)
    fake_intents.retrieve_error = stripe.APIConnectionError("no connection")

    assert cancel_order(order) == Outcome.UNCHANGED
    assert states(order) == ("cancelled", "unpaid")

    # The webhook refunds it if it is still paid.
    handle_event(make_event())
    assert states(order) == ("cancelled", "unpaid")
    assert refund_status(order) == "succeeded"


# --- Paid orders ----------------------------------------------------------------


def test_paid_order_is_refunded_and_its_stock_restored_once(paid_order, perfume, candle, fake_refunds):  # noqa: F811
    assert stock(perfume, candle) == [3, 4]

    assert cancel_order(paid_order) == Outcome.REFUNDED
    assert cancel_order(paid_order) == Outcome.UNCHANGED
    handle_event(refund_event())  # Stripe also reports the refund

    assert states(paid_order) == ("cancelled", "refunded")
    assert paid_order.cancelled_at is not None and paid_order.paid_at is not None
    payment = paid_order.payments.get()
    assert (payment.status, payment.refund_status) == ("succeeded", "succeeded")
    assert payment.refunded_at is not None
    assert stock(perfume, candle) == [5, 5]
    assert len(fake_refunds.calls) == 1


def test_pending_refund_blocks_shipping_until_the_webhook_confirms_it(paid_order, perfume, candle, fake_refunds):  # noqa: F811
    fake_refunds.status = "pending"

    assert cancel_order(paid_order) == Outcome.REFUND_PENDING

    assert states(paid_order) == ("paid", "refund_pending")
    assert stock(perfume, candle) == [3, 4]
    with pytest.raises(lifecycle.InvalidTransition):
        lifecycle.mark_shipped(paid_order)

    handle_event(refund_event())
    assert states(paid_order) == ("cancelled", "refunded")
    assert stock(perfume, candle) == [5, 5]


def test_repeating_a_pending_refund_asks_stripe_again(paid_order, perfume, candle, fake_refunds):  # noqa: F811
    fake_refunds.status = "pending"
    cancel_order(paid_order)

    assert cancel_order(paid_order) == Outcome.REFUND_PENDING
    fake_refunds.refunds["re_1"].status = "succeeded"
    assert cancel_order(paid_order) == Outcome.REFUNDED

    assert stock(perfume, candle) == [5, 5]
    assert len(fake_refunds.calls) == 1


def test_failed_refund_leaves_a_paid_order_that_can_be_retried(paid_order, perfume, candle, fake_refunds):  # noqa: F811
    fake_refunds.status = "failed"

    assert cancel_order(paid_order) == Outcome.REFUND_FAILED
    assert states(paid_order) == ("paid", "paid")
    assert paid_order.cancelled_at is None
    assert stock(perfume, candle) == [3, 4]

    fake_refunds.status = "succeeded"
    assert cancel_order(paid_order) == Outcome.REFUNDED
    assert states(paid_order) == ("cancelled", "refunded")
    assert stock(perfume, candle) == [5, 5]
    keys = [options["idempotency_key"] for _, options in fake_refunds.calls]
    assert len(set(keys)) == 2


def test_refund_with_a_lost_answer_stays_pending_and_is_found_again(paid_order, perfume, candle, fake_refunds):  # noqa: F811
    fake_refunds.answer_lost = True

    with pytest.raises(RefundUnavailable):
        cancel_order(paid_order)
    assert states(paid_order) == ("paid", "refund_pending")
    assert stock(perfume, candle) == [3, 4]

    assert cancel_order(paid_order) == Outcome.REFUNDED
    assert stock(perfume, candle) == [5, 5]
    assert len(fake_refunds.calls) == 1


def test_cancellation_interrupted_after_the_refund_is_finished_later(paid_order, perfume, candle, fake_refunds):  # noqa: F811
    """The server stopped after Stripe's answer was saved, before the order was updated."""
    lifecycle.request_refund(paid_order)
    refunds.refund_order(paid_order)
    assert states(paid_order) == ("paid", "refund_pending")

    assert cancel_order(paid_order) == Outcome.REFUNDED
    assert stock(perfume, candle) == [5, 5]
    assert len(fake_refunds.calls) == 1


def test_webhook_that_finishes_the_refund_first_is_not_repeated(paid_order, perfume, candle, monkeypatch):  # noqa: F811
    refund_order = refunds.refund_order

    def webhook_arrives_first(order):
        result = refund_order(order)
        lifecycle.confirm_refund(order)
        return result

    monkeypatch.setattr(refunds, "refund_order", webhook_arrives_first)

    assert cancel_order(paid_order) == Outcome.REFUNDED
    assert stock(perfume, candle) == [5, 5]


def test_old_failure_does_not_unblock_a_newer_refund(paid_order, monkeypatch):
    def newer_attempt_is_running(order):
        # This attempt failed, but another one was started before its result was applied.
        order.payments.update(refund_status="pending")
        return Payment.RefundStatus.FAILED

    monkeypatch.setattr(refunds, "refund_order", newer_attempt_is_running)

    assert cancel_order(paid_order) == Outcome.REFUND_PENDING
    assert states(paid_order) == ("paid", "refund_pending")


def test_paid_order_without_a_payment_is_not_left_blocked(order, perfume, fake_refunds):  # noqa: F811
    order.payments.all().delete()
    lifecycle.mark_paid(order, paid_at=timezone.now())

    with pytest.raises(RefundNotPossible):
        cancel_order(order)

    assert states(order) == ("paid", "paid")
    assert fake_refunds.calls == []


def test_missing_stripe_key_does_not_leave_a_paid_order_blocked(paid_order, monkeypatch):
    def not_configured():
        raise PaymentsNotConfigured("no key")

    monkeypatch.setattr(refunds, "get_client", not_configured)

    with pytest.raises(PaymentsNotConfigured):
        cancel_order(paid_order)
    assert states(paid_order) == ("paid", "paid")


def test_missing_stripe_key_keeps_a_refund_that_was_already_sent_pending(paid_order, fake_refunds, monkeypatch):
    fake_refunds.status = "pending"
    cancel_order(paid_order)

    def not_configured():
        raise PaymentsNotConfigured("no key")

    monkeypatch.setattr(refunds, "get_client", not_configured)

    with pytest.raises(PaymentsNotConfigured):
        cancel_order(paid_order)
    assert states(paid_order) == ("paid", "refund_pending")


@pytest.mark.parametrize("final_step", ["shipped", "delivered"])
def test_shipped_or_delivered_orders_cannot_be_cancelled(paid_order, perfume, candle, fake_refunds, final_step):  # noqa: F811
    lifecycle.mark_shipped(paid_order)
    if final_step == "delivered":
        lifecycle.mark_delivered(paid_order)

    with pytest.raises(lifecycle.InvalidTransition):
        cancel_order(paid_order)

    assert states(paid_order) == (final_step, "paid")
    assert fake_refunds.calls == []
    assert stock(perfume, candle) == [3, 4]


# --- Real transactions ----------------------------------------------------------


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_stripe_is_called_outside_any_transaction(paid_order, fake_refunds):
    assert cancel_order(paid_order) == Outcome.REFUNDED
    assert fake_refunds.in_transaction is False


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_call_inside_a_transaction_is_refused(paid_order, fake_refunds):
    with pytest.raises(RuntimeError), transaction.atomic():
        cancel_order(paid_order)

    assert states(paid_order) == ("paid", "paid")
    assert fake_refunds.calls == []


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_simultaneous_cancellations_restore_stock_once(paid_order, perfume, candle, fake_refunds, monkeypatch):  # noqa: F811
    import threading

    from django.db import connection

    # Like Stripe: parallel calls with the same key get the same refund.
    lock, by_key, create = threading.Lock(), {}, fake_refunds.create

    def create_once(params, options):
        with lock:
            key = options["idempotency_key"]
            if key not in by_key:
                by_key[key] = create(params, options)
            return by_key[key]

    monkeypatch.setattr(fake_refunds, "create", create_once)
    barrier = threading.Barrier(4)
    results = []

    def cancel():
        try:
            barrier.wait()
            results.append(cancel_order(paid_order))
        finally:
            connection.close()

    threads = [threading.Thread(target=cancel) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(results) == 4
    assert set(results) <= {Outcome.REFUNDED, Outcome.UNCHANGED}
    assert Outcome.REFUNDED in results
    assert states(paid_order) == ("cancelled", "refunded")
    assert stock(perfume, candle) == [5, 5]
    assert len(fake_refunds.calls) == 1
