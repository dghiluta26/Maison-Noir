"""
Payment service: opens a Stripe Checkout Session for an unpaid order (spec A6, A7; P3 plan 2.4).

    1. close payment attempts of the customer's other unpaid orders
    2. reserve the stock and save a pending Payment    (one short transaction)
    3. create the Checkout Session at Stripe           (no database lock is held)
    4. save the session id on the Payment              (one short transaction)

The browser gets only the session's client secret. Nothing here marks an order
Paid: only the signed webhook does (2.5).

A session can only be paid by a browser that received its client secret, and the
secret is returned only after step 4. A session whose id was never saved can
therefore never be paid, so its stock can be released safely.
"""
from datetime import timedelta

import stripe
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.inventory import services as inventory
from apps.orders import lifecycle
from apps.orders.models import Order

from .models import Payment
from .stripe_client import get_client

# Stripe accepts 30 minutes to 24 hours, counted from the creation of the session.
SESSION_MINUTES = 40
# An attempt still without a session after this time was interrupted; a new one starts.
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
    Returns the client secret of the order's open Checkout Session, creating it when needed.
    A repeated call returns the same session, so an order has one payable session at a time.

    Raises Order.DoesNotExist (also for another customer's order), OrderNotPayable,
    PaymentProcessing, PaymentUnavailable, PaymentsNotConfigured or inventory.InsufficientStock.
    """
    client = get_client()
    order = Order.objects.get(user=user, number=order_number)
    _check_payable(order)

    # First, so that stock held by an abandoned order is available again.
    _close_other_payments(client, order)
    payment = _reserve_and_prepare(order)
    secret = None
    if payment.stripe_checkout_session_id:
        secret = _open_session_secret(client, payment)
        if secret is None:
            payment = _reserve_and_prepare(order)
    if secret is None:
        secret = _create_session(client, payment)
    # Again, in case another tab started paying a different order at the same moment.
    _close_other_payments(client, order)
    return secret


def _check_payable(order):
    if order.status != Order.Status.NEW or order.payment_status != Order.PaymentStatus.UNPAID:
        raise OrderNotPayable(order)


def _lock_order(order):
    return Order.objects.select_for_update().get(pk=order.pk)


@transaction.atomic
def _reserve_and_prepare(order):
    """Reserves the stock and returns the order's pending payment, created when missing."""
    order = _lock_order(order)
    _check_payable(order)
    # Never shorter than the session, so stock is held for as long as it can be paid.
    inventory.reserve_for_order(order, minutes=max(inventory.reservation_minutes(), SESSION_MINUTES))

    payment = order.payments.filter(status=Payment.Status.PENDING).first()
    if payment and not payment.stripe_checkout_session_id and payment.created_at < timezone.now() - INTERRUPTED_AFTER:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "updated_at"])
        payment = None
    return payment or Payment.objects.create(order=order, amount=order.total)


def _open_session_secret(client, payment):
    """Client secret of the payment's session, or None when it expired (the payment is then closed)."""
    try:
        session = client.v1.checkout.sessions.retrieve(payment.stripe_checkout_session_id)
    except stripe.StripeError as error:
        raise PaymentUnavailable() from error
    if session.status == "complete":
        raise PaymentProcessing(payment.order)
    if session.status == "open":
        return session.client_secret
    _close_payment(payment, Payment.Status.EXPIRED)
    return None


def _create_session(client, payment):
    try:
        # A parallel request for the same payment gets the same session from Stripe.
        session = client.v1.checkout.sessions.create(
            params=session_params(payment),
            options={"idempotency_key": f"checkout-{payment.order.number}-{payment.pk}"},
        )
    except stripe.StripeError as error:
        _close_payment(payment, Payment.Status.FAILED, only_without_session=True)
        raise PaymentUnavailable() from error

    if not _save_session_id(payment, session.id):
        # The payment was closed meanwhile: this session must not stay open.
        _expire_session(client, session.id)
        raise PaymentUnavailable()
    return session.client_secret


def session_params(payment):
    """Request for Stripe. The amount is always the order's total from the database."""
    order = payment.order
    metadata = {"order_number": order.number, "payment_id": str(payment.pk)}
    return {
        "mode": "payment",
        "ui_mode": "elements",
        "allowed_payment_method_types": ["card"],
        "line_items": [
            {
                "quantity": 1,
                "price_data": {
                    "currency": "ron",
                    "unit_amount": int(payment.amount * 100),  # bani
                    "product_data": {"name": f"MAISON NOIR order {order.number}"},
                },
            }
        ],
        "customer_email": order.customer_email,
        "client_reference_id": order.number,
        "metadata": metadata,
        # Copied to the PaymentIntent, whose events confirm the payment (2.5).
        "payment_intent_data": {"metadata": metadata},
        "expires_at": int((payment.created_at + timedelta(minutes=SESSION_MINUTES)).timestamp()),
        "return_url": f"{settings.FRONTEND_URL}/checkout/confirmation/{order.number}",
    }


@transaction.atomic
def _save_session_id(payment, session_id):
    """False when the payment or its order was closed while Stripe was answering."""
    order = _lock_order(payment.order)
    current = Payment.objects.select_for_update().get(pk=payment.pk)
    if order.status != Order.Status.NEW or current.status != Payment.Status.PENDING:
        return False
    if current.stripe_checkout_session_id is None:
        current.stripe_checkout_session_id = session_id
        current.save(update_fields=["stripe_checkout_session_id", "updated_at"])
    return current.stripe_checkout_session_id == session_id


@transaction.atomic
def _close_payment(payment, status, only_without_session=False):
    """Closes a pending payment that can no longer be paid and releases the order's stock."""
    order = _lock_order(payment.order)
    current = Payment.objects.select_for_update().get(pk=payment.pk)
    if current.status != Payment.Status.PENDING:
        return
    if only_without_session and current.stripe_checkout_session_id:
        return  # a parallel request opened the session
    current.status = status
    current.save(update_fields=["status", "updated_at"])
    lifecycle.payment_session_expired(order)


def _expire_session(client, session_id):
    """Expires a session if it is still open; returns its final status."""
    try:
        session = client.v1.checkout.sessions.retrieve(session_id)
        if session.status == "open":
            try:
                session = client.v1.checkout.sessions.expire(session_id)
            except stripe.InvalidRequestError:
                # It was paid or expired a moment ago.
                session = client.v1.checkout.sessions.retrieve(session_id)
    except stripe.StripeError as error:
        raise PaymentUnavailable() from error
    return session.status


def _close_other_payments(client, order):
    """
    Only one order of a customer can be paid at a time: after changing the bag, the
    earlier order must not stay payable in another tab. It stays New and can be paid later.
    """
    others = Payment.objects.filter(
        order__user=order.user_id, order__status=Order.Status.NEW, status=Payment.Status.PENDING
    ).exclude(order=order.pk)
    for payment in others.select_related("order"):
        if not payment.stripe_checkout_session_id:
            _close_payment(payment, Payment.Status.FAILED, only_without_session=True)
        elif _expire_session(client, payment.stripe_checkout_session_id) == "expired":
            _close_payment(payment, Payment.Status.EXPIRED)
        # "complete": already paid, the webhook will confirm it.
