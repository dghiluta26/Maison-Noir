"""
Payment service: opens a Stripe PaymentIntent for an unpaid order (P2 spec A6, A7; P3 plan 2.4).

    1. close payment attempts of the customer's other unpaid orders
    2. reserve the stock and save a pending Payment    (one short transaction)
    3. create the PaymentIntent at Stripe              (no database lock is held)
    4. save the intent id on the Payment               (one short transaction)

The browser gets only the intent's client secret. Nothing here marks an order
Paid: only the signed webhook does (2.5).

An intent can only be paid by a browser that received its client secret, and the
secret is returned only after step 4. An intent whose id was never saved can
therefore never be paid, so its stock can be released safely.

A declined card does not close the intent: the customer retries with the same
one, also after the webhook marked the Payment failed. An order never has two
payable intents.

Stripe does not expire an unpaid intent, so close_overdue_payments cancels it after
the reservation time. The stock is released only once the intent cannot be paid.
"""
from dataclasses import dataclass
from datetime import timedelta

import stripe
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.discounts import services as discounts
from apps.inventory import services as inventory
from apps.inventory.models import StockReservation
from apps.orders import lifecycle
from apps.orders.models import Order

from .models import Payment
from .stripe_client import get_client

# Stripe statuses in which the customer can still pay.
OPEN_STATUSES = {"requires_payment_method", "requires_confirmation", "requires_action"}
CANCELED = "canceled"
# An attempt still without an intent after this time was interrupted; a new one starts.
INTERRUPTED_AFTER = timedelta(minutes=5)


class OrderNotPayable(Exception):
    """The order is already paid or was cancelled."""

    code = "order_not_payable"

    def __init__(self, order):
        super().__init__(f"Order {order.number} can no longer be paid.")


class PaymentProcessing(Exception):
    """The customer has already paid; the confirmation from Stripe is on its way."""

    code = "payment_processing"

    def __init__(self, order):
        super().__init__(f"The payment for order {order.number} is being confirmed.")


class PaymentUnavailable(Exception):
    """Stripe could not be used right now; the customer may try again."""

    code = "payment_unavailable"

    def __init__(self):
        super().__init__("The payment could not be started. Please try again.")


def start_payment(user, order_number):
    """
    Returns the client secret of the order's PaymentIntent, creating it when needed.
    A repeated call returns the same intent, so an order has one payable intent at a time.

    Raises Order.DoesNotExist (also for another customer's order), OrderNotPayable,
    PaymentProcessing, PaymentUnavailable, PaymentsNotConfigured, inventory.InsufficientStock
    or discounts.DiscountError.
    """
    client = get_client()
    order = Order.objects.get(user=user, number=order_number)
    _check_payable(order)

    # First, so that stock held by an abandoned order is available again.
    _close_other_payments(client, order)
    payment = _reserve_and_prepare(order)
    secret = None
    if payment.stripe_payment_intent_id:
        secret = _open_intent_secret(client, payment)
        if secret is None:
            payment = _reserve_and_prepare(order)
    if secret is None:
        secret = _create_intent(client, payment)
    # Again, in case another tab started paying a different order at the same moment.
    _close_other_payments(client, order)
    return secret


def _check_payable(order):
    if order.status != Order.Status.NEW or order.payment_status != Order.PaymentStatus.UNPAID:
        raise OrderNotPayable(order)


def _lock_order(order):
    return Order.objects.select_for_update().get(pk=order.pk)


def _still_payable():
    """Payments that may have a payable intent: pending ones, and failed ones after a declined card."""
    return Q(status=Payment.Status.PENDING) | Q(status=Payment.Status.FAILED, stripe_payment_intent_id__isnull=False)


@transaction.atomic
def _reserve_and_prepare(order):
    """Reserves the stock, keeps the discount use and returns the order's pending payment: the open one, or a new one."""
    order = _lock_order(order)
    _check_payable(order)
    inventory.reserve_for_order(order)
    discounts.hold_for_payment(order)

    payment = order.payments.select_for_update().filter(_still_payable()).first()
    if payment is None:
        return Payment.objects.create(order=order, amount=order.total)
    if not payment.stripe_payment_intent_id and payment.created_at < timezone.now() - INTERRUPTED_AFTER:
        _set_status(payment, Payment.Status.FAILED)
        return Payment.objects.create(order=order, amount=order.total)
    if payment.status == Payment.Status.FAILED:
        _set_status(payment, Payment.Status.PENDING)
    return payment


def _set_status(payment, status):
    payment.status = status
    payment.save(update_fields=["status", "updated_at"])


def _open_intent_secret(client, payment):
    """Client secret of the payment's intent, or None when it was cancelled (the payment is then closed)."""
    try:
        intent = client.v1.payment_intents.retrieve(payment.stripe_payment_intent_id)
    except stripe.StripeError as error:
        raise PaymentUnavailable() from error
    if intent.status in OPEN_STATUSES:
        return intent.client_secret
    if intent.status == CANCELED:
        _close_payment(payment, Payment.Status.CANCELLED)
        return None
    # "processing" or "succeeded": the webhook will confirm it.
    raise PaymentProcessing(payment.order)


def _create_intent(client, payment):
    try:
        # A parallel request for the same payment gets the same intent from Stripe.
        intent = client.v1.payment_intents.create(
            params=intent_params(payment),
            options={"idempotency_key": f"intent-{payment.order.number}-{payment.pk}"},
        )
    except stripe.StripeError as error:
        _close_payment(payment, Payment.Status.FAILED, only_without_intent=True)
        raise PaymentUnavailable() from error

    if not _save_intent_id(payment, intent.id):
        # The payment was closed meanwhile: this intent must not stay payable.
        _cancel_intent(client, intent.id)
        raise PaymentUnavailable()
    return intent.client_secret


def intent_params(payment):
    """Request for Stripe. The amount is always the order's total from the database."""
    order = payment.order
    return {
        "amount": int(payment.amount * 100),  # bani
        "currency": "ron",
        "allowed_payment_method_types": ["card"],
        "description": f"MAISON NOIR order {order.number}",
        "metadata": {"order_id": str(order.pk), "order_number": order.number, "payment_id": str(payment.pk)},
    }


@transaction.atomic
def _save_intent_id(payment, intent_id):
    """False when the payment or its order was closed while Stripe was answering."""
    order = _lock_order(payment.order)
    current = Payment.objects.select_for_update().get(pk=payment.pk)
    if order.status != Order.Status.NEW or current.status != Payment.Status.PENDING:
        return False
    if current.stripe_payment_intent_id is None:
        current.stripe_payment_intent_id = intent_id
        current.save(update_fields=["stripe_payment_intent_id", "updated_at"])
    return current.stripe_payment_intent_id == intent_id


@transaction.atomic
def _close_payment(payment, status, only_without_intent=False):
    """Closes a payment that can no longer be paid and releases the order's stock."""
    order = _lock_order(payment.order)
    current = Payment.objects.select_for_update().filter(_still_payable(), pk=payment.pk).first()
    if current is None:
        return
    if only_without_intent and current.stripe_payment_intent_id:
        return  # a parallel request opened the intent
    _set_status(current, status)
    lifecycle.payment_session_expired(order)


def _cancel_intent(client, intent_id):
    """Cancels an intent if it can still be paid; returns its final status."""
    try:
        intent = client.v1.payment_intents.retrieve(intent_id)
        if intent.status in OPEN_STATUSES:
            try:
                intent = client.v1.payment_intents.cancel(intent_id)
            except stripe.InvalidRequestError:
                # It was paid or cancelled a moment ago.
                intent = client.v1.payment_intents.retrieve(intent_id)
    except stripe.StripeError as error:
        raise PaymentUnavailable() from error
    return intent.status


def _close_other_payments(client, order):
    """
    Only one order of a customer can be paid at a time: after changing the bag, the
    earlier order must not stay payable in another tab. It stays New and can be paid later.
    """
    others = Payment.objects.filter(
        _still_payable(), order__user=order.user_id, order__status=Order.Status.NEW
    ).exclude(order=order.pk)
    for payment in others.select_related("order"):
        _close_unless_paid(client, payment)


def _close_unless_paid(client, payment):
    """False when the payment was already paid (or is processing): the webhook will confirm it."""
    if not payment.stripe_payment_intent_id:
        _close_payment(payment, Payment.Status.FAILED, only_without_intent=True)
        return True
    if _cancel_intent(client, payment.stripe_payment_intent_id) != CANCELED:
        return False
    _close_payment(payment, Payment.Status.CANCELLED)
    return True


def close_payments(order):
    """
    Closes every open payment of an unpaid order at Stripe and releases its stock. Call it
    before lifecycle.cancel_unpaid_order, outside any transaction. Repeating it is safe.

    Raises PaymentProcessing when the customer has already paid (the order must not be
    cancelled: the webhook confirms it), PaymentUnavailable when Stripe gives no answer, or
    PaymentsNotConfigured. A payment that still succeeds after the order was cancelled is
    refunded by the webhook.
    """
    payments = list(Payment.objects.filter(_still_payable(), order=order).select_related("order"))
    if not payments:
        return
    client = get_client()
    for payment in payments:
        if not _close_unless_paid(client, payment):
            raise PaymentProcessing(order)


@dataclass
class OverdueResult:
    closed: int = 0
    paid: int = 0
    failed: int = 0


def close_overdue_payments():
    """
    Closes the payments of unpaid orders whose reservation time has passed and releases
    their stock and discount uses. The orders stay New, so their customers can pay later if stock is left.
    Run regularly by the close_overdue_payments command.
    """
    client = get_client()
    overdue_orders = StockReservation.objects.filter(
        status=StockReservation.Status.ACTIVE, expires_at__lte=timezone.now()
    ).values("order")
    payments = Payment.objects.filter(_still_payable(), order__status=Order.Status.NEW, order__in=overdue_orders)
    result = OverdueResult()
    for payment in payments.select_related("order"):
        try:
            if _close_unless_paid(client, payment):
                result.closed += 1
            else:
                result.paid += 1
        except PaymentUnavailable:
            # Stripe gave no answer: the stock stays reserved until the next run.
            result.failed += 1
    discounts.release_expired()
    return result
