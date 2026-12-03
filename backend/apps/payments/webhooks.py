"""
Stripe webhook events (P2 spec A6, A7; P3 plan 2.5): the only place where an order becomes Paid.

    payment_intent.succeeded        Payment succeeded, order Paid, stock lowered, bag updated
    payment_intent.payment_failed   Payment failed; the order stays New and the customer can retry

The caller must have verified Stripe's signature. Each event runs in one transaction
together with its WebhookEvent row, so a repeated event changes nothing and an event
that fails is not stored and can be sent again by Stripe.
"""
import logging
from datetime import datetime, timezone as dt_timezone

from django.db import transaction
from django.utils import timezone

from apps.cart.models import Cart
from apps.orders import lifecycle
from apps.orders.models import Order

from .models import Payment, WebhookEvent

logger = logging.getLogger(__name__)


def handle_event(event):
    """Processes one verified event. Returns False when there was nothing to do."""
    handler = HANDLERS.get(event.type)
    if handler is None:
        return False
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


def _locked_payment(intent):
    """(order, payment) of the intent, locked in the same sequence as everywhere else; None when unknown."""
    found = Payment.objects.filter(stripe_payment_intent_id=intent.id).first()
    if found is None:
        logger.warning("Stripe event for an unknown PaymentIntent %s.", intent.id)
        return None
    order = Order.objects.select_for_update().get(pk=found.order_id)
    return order, Payment.objects.select_for_update().get(pk=found.pk)


def _matches(intent, payment):
    """The paid amount and currency must be the ones the server asked for."""
    return intent.amount_received == int(payment.amount * 100) and intent.currency == payment.currency.lower()


def _payment_succeeded(event):
    intent = event.data.object
    locked = _locked_payment(intent)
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
    if lifecycle.mark_paid(order, paid_at=paid_at):
        _remove_from_bag(order)
    return True


def _payment_failed(event):
    locked = _locked_payment(event.data.object)
    if locked is None:
        return False
    _, payment = locked
    # An event that arrives late must not change a payment that has succeeded or was closed.
    if payment.status != Payment.Status.PENDING:
        return False
    payment.status = Payment.Status.FAILED
    payment.save(update_fields=["status", "updated_at"])
    return True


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
}
