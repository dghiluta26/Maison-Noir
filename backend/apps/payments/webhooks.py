"""
Stripe webhook events (P2 spec A6, A7; P3 plan 2.5): the only place where an order becomes Paid.

    payment_intent.succeeded         Payment succeeded, order Paid, stock lowered, bag updated
    payment_intent.payment_failed    Payment failed; the order stays New and the customer can retry
    refund.updated, refund.failed    final result of a refund that Stripe first reported as pending

A late payment that cannot be fulfilled (no stock left, or the order was cancelled or
already paid) is refunded in full; an unpaid order without stock is also cancelled.

The caller must have verified Stripe's signature. Each event runs in one transaction
together with its WebhookEvent row, so a repeated event changes nothing and an event
that fails is not stored and can be sent again by Stripe. A refund is sent after that
transaction; if Stripe does not answer, the repeated event sends it again.
"""
import logging
from datetime import datetime, timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from apps.cart.models import Cart
from apps.inventory.services import InsufficientStock
from apps.orders import lifecycle
from apps.orders.models import Order

from . import refunds
from .models import Payment, WebhookEvent

logger = logging.getLogger(__name__)


def handle_event(event):
    """Processes one verified event. Returns False when there was nothing to do."""
    handler = HANDLERS.get(event.type)
    if handler is None:
        return False
    changed = _process_once(event, handler)
    # Outside the transaction, and also for a repeated event: its refund may not have been sent.
    _send_pending_refund(event)
    return changed


def _process_once(event, handler):
    with transaction.atomic():
        # A parallel delivery of the same event waits here for the first one to finish.
        record, created = WebhookEvent.objects.get_or_create(
            stripe_event_id=event.id, defaults={"event_type": event.type}
        )
        if not created:
            return False
        changed = handler(event)
        record.processed_at = timezone.now()
        record.save(update_fields=["processed_at"])
    return changed


def _send_pending_refund(event):
    payment = Payment.objects.filter(
        stripe_payment_intent_id=event.data.object.id, refund_status=Payment.RefundStatus.PENDING
    ).first()
    if payment is not None:
        refunds.refund_payment(payment)


def _locked_payment(intent_id):
    """(order, payment) of the intent, locked in the same sequence as everywhere else; None when unknown."""
    # An empty id must not match payments that have no intent.
    found = Payment.objects.filter(stripe_payment_intent_id=intent_id).first() if intent_id else None
    if found is None:
        logger.warning("Stripe event for an unknown PaymentIntent %s.", intent_id)
        return None
    order = Order.objects.select_for_update().get(pk=found.order_id)
    return order, Payment.objects.select_for_update().get(pk=found.pk)


def _matches(intent, payment):
    """The paid amount and currency must be the ones the server asked for."""
    return intent.amount_received == int(payment.amount * 100) and intent.currency == payment.currency.lower()


def _payment_succeeded(event):
    intent = event.data.object
    locked = _locked_payment(intent.id)
    if locked is None:
        return False
    order, payment = locked
    if payment.status == Payment.Status.SUCCEEDED:
        return False
    if not _matches(intent, payment):
        logger.error("PaymentIntent %s does not match the payment of order %s.", intent.id, order.number)
        return False

    paid_at = datetime.fromtimestamp(event.created, tz=dt_timezone.utc)
    payment.status = Payment.Status.SUCCEEDED
    payment.paid_at = paid_at
    payment.save(update_fields=["status", "paid_at", "updated_at"])
    if _fulfil(order, paid_at):
        _remove_from_bag(order)
    else:
        logger.warning("Order %s cannot use this payment, so it is refunded.", order.number)
        payment.refund_status = Payment.RefundStatus.PENDING
        payment.save(update_fields=["refund_status", "updated_at"])
    return True


def _fulfil(order, paid_at):
    """Marks the order Paid. False when the money must be returned."""
    try:
        return lifecycle.mark_paid(order, paid_at=paid_at)
    except InsufficientStock:
        lifecycle.cancel_unpaid_order(order)
        return False
    except lifecycle.PaymentForCancelledOrder:
        return False


def _payment_failed(event):
    locked = _locked_payment(event.data.object.id)
    if locked is None:
        return False
    _, payment = locked
    # An event that arrives late must not change a payment that has succeeded or was closed.
    if payment.status != Payment.Status.PENDING:
        return False
    payment.status = Payment.Status.FAILED
    payment.save(update_fields=["status", "updated_at"])
    return True


def _refund_changed(event):
    refund = event.data.object
    locked = _locked_payment(refund.payment_intent)
    if locked is None:
        return False
    order, payment = locked
    if not _is_refund_of(refund, payment):
        return False
    if payment.refund_status == Payment.RefundStatus.SUCCEEDED and refund.status in refunds.UNSUCCESSFUL:
        logger.error("Stripe could not complete the refund of order %s after confirming it.", order.number)
        return False

    result = refunds.save_result(payment, refund.id, refund.status)
    # The refund of a late or second payment does not change the order.
    if order.payment_status != Order.PaymentStatus.REFUND_PENDING or payment.paid_at != order.paid_at:
        return result != payment.refund_status
    if result == Payment.RefundStatus.SUCCEEDED:
        return lifecycle.confirm_refund(order)
    if result == Payment.RefundStatus.FAILED:
        return lifecycle.refund_failed(order)
    return False


def _is_refund_of(refund, payment):
    """Only the refund this server asked for counts, not an earlier or a partial one."""
    if payment.stripe_refund_id:
        return payment.stripe_refund_id == refund.id
    # The event can arrive before the answer to the refund request was saved.
    return (
        payment.refund_status == Payment.RefundStatus.PENDING
        and refund.status not in refunds.UNSUCCESSFUL
        and refund.amount == int(payment.amount * 100)
    )


def _remove_from_bag(order):
    """Removes the purchased units; anything the customer added meanwhile stays in the bag."""
    cart = Cart.objects.select_for_update().filter(user=order.user_id).first()
    if cart is None:
        return
    bought = dict(order.items.values_list("product_id", "quantity"))
    for item in cart.items.filter(product_id__in=bought):
        item.quantity -= bought[item.product_id]
        if item.quantity > 0:
            item.save(update_fields=["quantity", "updated_at"])
        else:
            item.delete()


HANDLERS = {
    "payment_intent.succeeded": _payment_succeeded,
    "payment_intent.payment_failed": _payment_failed,
    "refund.updated": _refund_changed,
    "refund.failed": _refund_changed,
}
