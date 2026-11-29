"""
Order lifecycle: the only place where an order's status changes (spec A7, A9; P3 plan 2.2).

    status:          new ──► paid ──► shipped ──► delivered
                      │        │
                      └────────┴──► cancelled
    payment_status:  unpaid ─► paid ─► refund_pending ─► refunded
                                         └─(refund failed)─► paid

Rules
- new -> paid only through `mark_paid`, called by the verified payment webhook (2.5);
  an administrator can never set Paid by hand (it is not in `allowed_transitions`).
- paid -> shipped -> delivered by an administrator (3.3) or the shipping job (B6);
  shipping is blocked while a refund is pending.
- Cancelling an unpaid order releases its stock reservation; physical stock is untouched.
- Cancelling a paid order is a refund: the order stays Paid with payment_status
  refund_pending until the refund is confirmed; only then it becomes Cancelled and its
  stock is restored, exactly once. A failed refund returns it to a shippable Paid order.
- Shipped and delivered orders cannot be cancelled in this project.

Every function locks the order row (SELECT ... FOR UPDATE) and is idempotent: repeating
a call that already took effect returns False and changes nothing.

No function here talks to Stripe. Calls that need the provider are split so no lock is
held during a network request (see `cancel_order` and docs/p3/order-lifecycle.md):
  unpaid:  expire the Stripe session (adapter, 2.6a) -> cancel_unpaid_order
  paid:    request_refund -> refund via Stripe (adapter, 2.6a) -> confirm_refund / refund_failed
"""
from django.db import transaction
from django.utils import timezone

from apps.inventory import services as inventory

from .models import Order

Status = Order.Status
PaymentStatus = Order.PaymentStatus


class InvalidTransition(Exception):
    """The requested change is not allowed from the order's current state."""

    code = "invalid_transition"

    def __init__(self, order, action, reason=None):
        self.order_number = order.number
        self.current_status = order.status
        self.current_payment_status = order.payment_status
        self.action = action
        self.allowed = allowed_transitions(order)
        message = reason or f"Order {order.number} is {order.get_status_display()}; cannot {action}."
        super().__init__(message)

    def as_dict(self):
        return {
            "code": self.code,
            "detail": str(self),
            "status": self.current_status,
            "payment_status": self.current_payment_status,
            "allowed_transitions": self.allowed,
        }


class PaymentForCancelledOrder(Exception):
    """A payment was confirmed for an order that had already been cancelled: refund it."""

    code = "payment_for_cancelled_order"


def _lock(order):
    return Order.objects.select_for_update().get(pk=order.pk)


def allowed_transitions(order):
    """Statuses an administrator may move this order to right now (for the admin UI, 3.3)."""
    if order.status == Status.NEW:
        return [Status.CANCELLED]
    if order.status == Status.PAID:
        if order.payment_status == PaymentStatus.REFUND_PENDING:
            return []  # wait for the refund outcome
        return [Status.SHIPPED, Status.CANCELLED]
    if order.status == Status.SHIPPED:
        return [Status.DELIVERED]
    return []  # delivered, cancelled: final


# --- Payment ------------------------------------------------------------------


@transaction.atomic
def mark_paid(order, paid_at=None):
    """
    Called by the verified payment webhook only (2.5). Marks the order Paid and
    consumes its stock (exactly once) in the same transaction.

    Returns True if the order became Paid, False if it was already paid (repeated event).
    Raises inventory.InsufficientStock if a late payment can no longer be fulfilled, and
    PaymentForCancelledOrder if the order was cancelled first: the caller must refund.
    """
    order = _lock(order)
    if order.status in (Status.PAID, Status.SHIPPED, Status.DELIVERED):
        return False
    if order.status == Status.CANCELLED:
        raise PaymentForCancelledOrder(f"Order {order.number} was cancelled before the payment was confirmed.")

    inventory.consume_for_order(order)
    order.status = Status.PAID
    order.payment_status = PaymentStatus.PAID
    order.paid_at = paid_at or timezone.now()
    order.save(update_fields=["status", "payment_status", "paid_at", "updated_at"])
    return True


@transaction.atomic
def payment_session_expired(order):
    """
    Verified provider signal that the payment session can no longer be paid (2.5).
    Releases the reservation; the order stays New, so the customer can try again.
    Returns the number of reservations released.
    """
    order = _lock(order)
    if order.status != Status.NEW:
        return 0
    return inventory.release_for_order(order)


# --- Fulfilment ---------------------------------------------------------------


@transaction.atomic
def mark_shipped(order, shipped_at=None):
    """Paid -> Shipped (admin or the B6 shipping job). Returns False if already shipped or delivered."""
    order = _lock(order)
    if order.status in (Status.SHIPPED, Status.DELIVERED):
        return False
    if order.status != Status.PAID:
        raise InvalidTransition(order, "ship it")
    if order.payment_status != PaymentStatus.PAID:
        raise InvalidTransition(order, "ship it", f"Order {order.number} has a refund pending and cannot be shipped.")
    order.status = Status.SHIPPED
    order.shipped_at = shipped_at or timezone.now()
    order.save(update_fields=["status", "shipped_at", "updated_at"])
    return True


@transaction.atomic
def mark_delivered(order, delivered_at=None):
    """Shipped -> Delivered (admin). Returns False if already delivered."""
    order = _lock(order)
    if order.status == Status.DELIVERED:
        return False
    if order.status != Status.SHIPPED:
        raise InvalidTransition(order, "mark it delivered")
    order.status = Status.DELIVERED
    order.delivered_at = delivered_at or timezone.now()
    order.save(update_fields=["status", "delivered_at", "updated_at"])
    return True


# --- Cancellation -------------------------------------------------------------


@transaction.atomic
def cancel_unpaid_order(order):
    """
    New -> Cancelled. Releases the stock reservation (physical stock never changed).

    Call it only after the open Stripe session was expired (adapter, 2.6a), so a payment
    can no longer arrive; if one still does, mark_paid raises PaymentForCancelledOrder.
    Returns False if the order was already cancelled.
    """
    order = _lock(order)
    if order.status == Status.CANCELLED:
        return False
    if order.status != Status.NEW:
        raise InvalidTransition(order, "cancel it as unpaid")
    inventory.release_for_order(order)
    order.status = Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.save(update_fields=["status", "cancelled_at", "updated_at"])
    return True


@transaction.atomic
def request_refund(order):
    """
    Starts cancelling a Paid order: payment_status -> refund_pending (blocks shipping).
    The order stays Paid until the refund is confirmed. Returns False if a refund is
    already pending or the order is already refunded.
    """
    order = _lock(order)
    if order.payment_status in (PaymentStatus.REFUND_PENDING, PaymentStatus.REFUNDED):
        return False
    if order.status != Status.PAID:
        raise InvalidTransition(order, "cancel it with a refund")
    order.payment_status = PaymentStatus.REFUND_PENDING
    order.save(update_fields=["payment_status", "updated_at"])
    return True


@transaction.atomic
def confirm_refund(order):
    """
    Refund confirmed by the provider: Paid -> Cancelled, payment_status refunded, and the
    consumed stock goes back exactly once. Returns False if it was already confirmed.
    """
    order = _lock(order)
    if order.payment_status == PaymentStatus.REFUNDED:
        return False
    if order.payment_status != PaymentStatus.REFUND_PENDING:
        raise InvalidTransition(order, "confirm a refund", f"Order {order.number} has no refund pending.")
    inventory.restore_for_order(order)
    order.status = Status.CANCELLED
    order.payment_status = PaymentStatus.REFUNDED
    order.cancelled_at = timezone.now()
    order.save(update_fields=["status", "payment_status", "cancelled_at", "updated_at"])
    return True


@transaction.atomic
def refund_failed(order):
    """
    The refund failed: the order is a normal Paid order again (shippable); stock unchanged.
    Returns False if no refund was pending.
    """
    order = _lock(order)
    if order.payment_status != PaymentStatus.REFUND_PENDING:
        return False
    order.payment_status = PaymentStatus.PAID
    order.save(update_fields=["payment_status", "updated_at"])
    return True


def cancel_order(order):
    """
    Entry point for "cancel this order" (admin API 3.3), returning what happened:

    - "cancelled":       a New order was cancelled and its reservation released;
    - "refund_pending":  a Paid order now waits for its refund (2.6 sends it to Stripe);
    - "unchanged":       already cancelled, or a refund is already in progress.

    For a New order the Stripe session must be expired before this is called (2.6).
    Raises InvalidTransition for shipped or delivered orders.
    """
    order.refresh_from_db()
    if order.status == Status.CANCELLED:
        return "unchanged"
    if order.status == Status.NEW:
        return "cancelled" if cancel_unpaid_order(order) else "unchanged"
    if order.status == Status.PAID:
        return "refund_pending" if request_refund(order) else "unchanged"
    raise InvalidTransition(order, "cancel it")
