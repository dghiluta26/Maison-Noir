"""
Refunds at Stripe (P2 spec A6, A7; P3 plan 2.6a). A refund always returns the full payment.

    refund_order(order)      a paid order is being cancelled (called by the cancellation, 2.6)
    refund_payment(payment)  a late payment that cannot be fulfilled (called by the webhook, 2.5)

Neither changes the order or the stock. The refund is first saved as pending, then sent
while no database lock is held, then its answer is saved. Repeating a call is safe: a
refund known to Stripe is found again, and the idempotency key covers parallel calls.
"""
import logging

import stripe
from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order

from .models import Payment
from .stripe_client import get_client

logger = logging.getLogger(__name__)

RefundStatus = Payment.RefundStatus

# Stripe statuses of a refund that did not return the money.
UNSUCCESSFUL = {"failed", "canceled"}


class RefundNotPossible(Exception):
    """The order is not waiting for a refund, or it has no payment to return."""

    code = "refund_not_possible"

    def __init__(self, order):
        super().__init__(f"Order {order.number} cannot be refunded.")


class RefundUnavailable(Exception):
    """Stripe gave no clear answer: the refund stays pending and the call can be repeated."""

    code = "refund_unavailable"

    def __init__(self):
        super().__init__("The refund could not be confirmed. Please try again.")


def refund_order(order):
    """
    Refunds the payment of a paid order and returns Payment.RefundStatus SUCCEEDED, PENDING
    or FAILED. Call it after lifecycle.request_refund, outside any transaction; then call
    lifecycle.confirm_refund for SUCCEEDED or lifecycle.refund_failed for FAILED.

    Repeating it asks Stripe again about a pending refund and starts a new one after a
    failed refund. Raises RefundNotPossible, RefundUnavailable or PaymentsNotConfigured.
    """
    client = get_client()
    payment = _prepare(order)
    try:
        return _send(client, payment)
    except stripe.InvalidRequestError:
        # Stripe refused the request, so no refund was made.
        logger.exception("Stripe refused the refund of order %s.", order.number)
        return save_result(payment, None, "failed")
    except stripe.StripeError as error:
        raise RefundUnavailable() from error


def refund_payment(payment):
    """
    Sends the refund of a payment that is saved as "refund pending", or asks Stripe about it
    when it was already sent. Raises StripeError when Stripe gives no answer.
    """
    if payment.refund_status == RefundStatus.PENDING:
        _send(get_client(), payment)


@transaction.atomic
def _prepare(order):
    """The payment that made the order Paid, saved as refund pending unless already refunded."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.payment_status not in (Order.PaymentStatus.REFUND_PENDING, Order.PaymentStatus.REFUNDED):
        raise RefundNotPossible(order)
    # An order can have a second successful payment; that one is refunded by the webhook.
    payment = (
        order.payments.select_for_update()
        .filter(status=Payment.Status.SUCCEEDED, paid_at=order.paid_at, stripe_payment_intent_id__isnull=False)
        .order_by("id")
        .first()
    )
    if payment is None:
        raise RefundNotPossible(order)
    if order.payment_status == Order.PaymentStatus.REFUND_PENDING and payment.refund_status in (
        RefundStatus.NONE,
        RefundStatus.FAILED,
    ):
        payment.refund_status = RefundStatus.PENDING
        payment.stripe_refund_id = None
        payment.save(update_fields=["refund_status", "stripe_refund_id", "updated_at"])
    return payment


def _send(client, payment):
    if payment.refund_status != RefundStatus.PENDING:
        return payment.refund_status
    if payment.stripe_refund_id:
        refund = client.v1.refunds.retrieve(payment.stripe_refund_id)
        return save_result(payment, refund.id, refund.status)

    intent_id = payment.stripe_payment_intent_id
    earlier = client.v1.refunds.list(params={"payment_intent": intent_id, "limit": 100}).data
    unsuccessful = [refund for refund in earlier if refund.status in UNSUCCESSFUL]
    for refund in earlier:
        # Sent before, but its answer was lost; or made by hand in the Stripe dashboard.
        if refund not in unsuccessful and refund.amount == int(payment.amount * 100):
            return save_result(payment, refund.id, refund.status)

    refund = client.v1.refunds.create(
        params={"payment_intent": intent_id},
        # The same key for parallel calls, and a new one after a refund that failed.
        options={"idempotency_key": f"refund-{payment.pk}-{len(unsuccessful) + 1}"},
    )
    return save_result(payment, refund.id, refund.status)


@transaction.atomic
def save_result(payment, refund_id, stripe_status):
    """Saves Stripe's answer and returns the payment's refund status."""
    current = Payment.objects.select_for_update().get(pk=payment.pk)
    if current.refund_status != RefundStatus.PENDING:
        return current.refund_status
    if refund_id:
        current.stripe_refund_id = refund_id
    if stripe_status == "succeeded":
        current.refund_status = RefundStatus.SUCCEEDED
        current.refunded_at = timezone.now()
    elif stripe_status in UNSUCCESSFUL:
        current.refund_status = RefundStatus.FAILED
        logger.error("The refund of payment %s failed at Stripe.", current.pk)
    current.save(update_fields=["stripe_refund_id", "refund_status", "refunded_at", "updated_at"])
    return current.refund_status
