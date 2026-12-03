"""Closing the payments of an order before it is cancelled (task 2.6a). Nothing reaches the network."""
import pytest
import stripe

from apps.inventory.services import available_quantity
from apps.orders import lifecycle
from apps.payments import services
from apps.payments.models import Payment
from apps.payments.stripe_client import PaymentsNotConfigured

from .test_services import active_reservations, fake, new_order, pay, perfume  # noqa: F401 (fixtures)

pytestmark = pytest.mark.django_db


def test_open_payment_is_cancelled_and_the_order_can_be_cancelled(fake, new_order, perfume):  # noqa: F811
    order = new_order()
    pay(order)

    services.close_payments(order)

    assert fake.intents["pi_fake_1"].status == "canceled"
    assert order.payments.get().status == Payment.Status.CANCELLED
    assert available_quantity(perfume) == 2
    order.refresh_from_db()
    assert order.status == "new"

    assert lifecycle.cancel_unpaid_order(order) is True
    with pytest.raises(services.OrderNotPayable):
        pay(order)


def test_payment_with_a_declined_card_is_closed(fake, new_order):  # noqa: F811
    order = new_order()
    pay(order)
    order.payments.update(status=Payment.Status.FAILED)

    services.close_payments(order)

    assert fake.intents["pi_fake_1"].status == "canceled"
    assert order.payments.get().status == Payment.Status.CANCELLED


def test_interrupted_payment_without_an_intent_is_closed(fake, new_order):  # noqa: F811
    order = new_order()
    Payment.objects.create(order=order, amount=order.total)

    services.close_payments(order)

    assert order.payments.get().status == Payment.Status.FAILED


def test_repeated_call_changes_nothing(fake, new_order):  # noqa: F811
    order = new_order()
    pay(order)

    services.close_payments(order)
    services.close_payments(order)

    assert order.payments.get().status == Payment.Status.CANCELLED


@pytest.mark.parametrize("status", ["succeeded", "processing"])
def test_paid_payment_is_reported_and_kept(fake, new_order, status):  # noqa: F811
    order = new_order()
    pay(order)
    fake.intents["pi_fake_1"].status = status

    with pytest.raises(services.PaymentProcessing):
        services.close_payments(order)

    assert order.payments.get().status == Payment.Status.PENDING
    assert active_reservations(order) == 1


def test_payment_made_at_the_same_moment_is_reported_and_kept(fake, new_order):  # noqa: F811
    order = new_order()
    pay(order)
    fake.paid_before_cancel = True

    with pytest.raises(services.PaymentProcessing):
        services.close_payments(order)

    assert active_reservations(order) == 1


def test_unreachable_stripe_changes_nothing(fake, new_order):  # noqa: F811
    order = new_order()
    pay(order)
    fake.retrieve_error = stripe.APIConnectionError("no connection")

    with pytest.raises(services.PaymentUnavailable):
        services.close_payments(order)

    assert order.payments.get().status == Payment.Status.PENDING
    assert active_reservations(order) == 1


def test_other_orders_are_untouched(fake, new_order):  # noqa: F811
    order = new_order()
    other = new_order()
    Payment.objects.create(order=other, amount=other.total, stripe_payment_intent_id="pi_other")

    services.close_payments(order)

    assert other.payments.get().status == Payment.Status.PENDING


def test_order_without_payments_needs_no_stripe_key(new_order, settings):  # noqa: F811
    settings.STRIPE_SECRET_KEY = ""
    order = new_order()

    services.close_payments(order)

    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    with pytest.raises(PaymentsNotConfigured):
        services.close_payments(order)
