"""
Cancelling an order together with its payment (spec A7, A9; P3 plan 2.6).

    unpaid:  close its payments at Stripe -> cancel_unpaid_order
    paid:    request_refund -> full refund at Stripe -> confirm_refund / refund_failed

The status and stock rules stay in `lifecycle`, the Stripe calls in `apps.payments`.
No database lock is held while Stripe answers, so call this outside any transaction.

Repeating a call is safe: it continues an interrupted cancellation and asks Stripe again
about a pending refund, but money and stock are returned only once.
"""
import logging
from enum import StrEnum

from django.db import transaction

from apps.payments import refunds
from apps.payments.models import Payment
from apps.payments.services import PaymentProcessing, PaymentUnavailable, close_payments
from apps.payments.stripe_client import PaymentsNotConfigured

from . import lifecycle
from .models import Order

logger = logging.getLogger(__name__)

PaymentStatus = Order.PaymentStatus
RefundStatus = Payment.RefundStatus


class Outcome(StrEnum):
    CANCELLED = "cancelled"  # an unpaid order was cancelled
    REFUNDED = "refunded"  # a paid order was refunded and cancelled
    REFUND_PENDING = "refund_pending"  # Stripe is still processing: its webhook finishes the cancellation
    REFUND_FAILED = "refund_failed"  # no money was returned: the order is Paid again
    UNCHANGED = "unchanged"  # it was already cancelled


def cancel_order(order):
    """
    Cancels the order, with a full refund if it was paid, and returns an Outcome.

    Raises lifecycle.InvalidTransition (shipped or delivered, or paid at this moment),
    PaymentProcessing (the customer has just paid: wait for the webhook, then try again),
    PaymentUnavailable or RefundUnavailable (no answer from Stripe: try again),
    refunds.RefundNotPossible (Paid without a payment) or PaymentsNotConfigured.
    """
    # durable: fails at once if the caller is inside a transaction.
    with transaction.atomic(durable=True):
        order = Order.objects.get(pk=order.pk)
    if order.status == Order.Status.CANCELLED:
        _close_leftover_payments(order)
        return Outcome.UNCHANGED
    if order.status == Order.Status.NEW:
        return _cancel_unpaid(order)
    return _cancel_paid(order)


def _cancel_unpaid(order):
    close_payments(order)
    cancelled = lifecycle.cancel_unpaid_order(order)
    # The customer may have opened a new payment just before the order was cancelled.
    _close_leftover_payments(order)
    return Outcome.CANCELLED if cancelled else Outcome.UNCHANGED


def _close_leftover_payments(order):
    """The order is already cancelled, so a failure is only logged: the webhook refunds a payment that succeeds."""
    try:
        close_payments(order)
    except (PaymentProcessing, PaymentUnavailable, PaymentsNotConfigured) as error:
        logger.warning("A payment of cancelled order %s is still open: %s", order.number, error)


def _cancel_paid(order):
    requested = lifecycle.request_refund(order)
    try:
        refunds.refund_order(order)
    except (refunds.RefundNotPossible, PaymentsNotConfigured):
        # Nothing was sent to Stripe, so the order must not stay blocked.
        _settle(order)
        raise
    changed = _settle(order)

    order.refresh_from_db()
    if order.payment_status == PaymentStatus.REFUNDED:
        return Outcome.REFUNDED if requested or changed else Outcome.UNCHANGED
    if order.payment_status == PaymentStatus.REFUND_PENDING:
        return Outcome.REFUND_PENDING
    return Outcome.REFUND_FAILED


@transaction.atomic
def _settle(order):
    """
    Applies the saved refund result to the order; True if the order changed.

    The result is read again under the order lock: the webhook, or a newer attempt, may
    have changed it meanwhile, and an old failure must not unblock a refund that is running.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.payment_status != PaymentStatus.REFUND_PENDING:
        return False
    # The payment that made the order Paid, as in refunds.refund_order.
    payment = (
        order.payments.select_for_update()
        .filter(status=Payment.Status.SUCCEEDED, paid_at=order.paid_at, stripe_payment_intent_id__isnull=False)
        .order_by("id")
        .first()
    )
    if payment is None or payment.refund_status in (RefundStatus.NONE, RefundStatus.FAILED):
        return lifecycle.refund_failed(order)
    if payment.refund_status == RefundStatus.SUCCEEDED:
        return lifecycle.confirm_refund(order)
    return False
