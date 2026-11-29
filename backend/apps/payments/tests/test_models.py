"""Payment and webhook schema rules (task 1.4)."""
from decimal import Decimal

import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError

from apps.payments.models import Payment, WebhookEvent

pytestmark = pytest.mark.django_db


def test_new_payment_defaults(make_order):
    payment = Payment.objects.create(order=make_order(), amount=Decimal("615.00"))

    assert payment.status == Payment.Status.PENDING
    assert payment.refund_status == Payment.RefundStatus.NONE
    assert payment.provider == "stripe"
    assert payment.currency == "RON"


def test_amount_must_be_positive(make_order):
    with pytest.raises(IntegrityError):
        Payment.objects.create(order=make_order(), amount=Decimal("0.00"))


def test_only_one_pending_payment_per_order(make_order):
    order = make_order()
    Payment.objects.create(order=order, amount=Decimal("615.00"))

    with pytest.raises(IntegrityError):
        Payment.objects.create(order=order, amount=Decimal("615.00"))


def test_a_new_attempt_is_allowed_after_a_failed_one(make_order):
    order = make_order()
    Payment.objects.create(order=order, amount=Decimal("615.00"), status=Payment.Status.FAILED)

    Payment.objects.create(order=order, amount=Decimal("615.00"))

    assert order.payments.count() == 2


@pytest.mark.parametrize(
    "field", ["stripe_checkout_session_id", "stripe_payment_intent_id", "stripe_refund_id"]
)
def test_stripe_ids_are_unique(make_order, field):
    extra = {"status": Payment.Status.SUCCEEDED, "refund_status": Payment.RefundStatus.SUCCEEDED} if field == "stripe_refund_id" else {}
    Payment.objects.create(order=make_order(), amount=Decimal("615.00"), **{field: "id_123"}, **extra)

    with pytest.raises(IntegrityError):
        Payment.objects.create(order=make_order(), amount=Decimal("615.00"), **{field: "id_123"}, **extra)


def test_only_a_successful_payment_can_be_refunded(make_order):
    with pytest.raises(IntegrityError):
        Payment.objects.create(
            order=make_order(), amount=Decimal("615.00"), status=Payment.Status.FAILED,
            refund_status=Payment.RefundStatus.PENDING,
        )


def test_order_with_payments_cannot_be_deleted(make_order):
    order = make_order()
    Payment.objects.create(order=order, amount=Decimal("615.00"))

    with pytest.raises(ProtectedError):
        order.delete()


def test_each_stripe_event_is_stored_once():
    WebhookEvent.objects.create(stripe_event_id="evt_123", event_type="checkout.session.completed")

    with pytest.raises(IntegrityError):
        WebhookEvent.objects.create(stripe_event_id="evt_123", event_type="checkout.session.completed")
