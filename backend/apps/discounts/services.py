"""
Discount rules (spec B5): checking a code and counting its uses.

    create_order  -> lock_codes, check, claim     one use is held for the new order
    start_payment -> hold_for_payment             the held time starts again
    mark_paid     -> use_for_order     -> used
    payment closed or order cancelled
                  -> release_for_order -> released
    order left unpaid for the reservation time, without an open payment
                  -> no longer counted, and released by release_expired

A use is taken only while the code's row is locked, so the last use is never given to two
customers. A refunded order keeps its use: every successful purchase counts once.

Lock order: the cart or the order first, then discount codes, sorted by id. No function
here locks a cart or an order.
"""
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Exists, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.inventory.services import reservation_minutes
from apps.payments.models import Payment

from .models import DiscountCode, DiscountUse, normalize_code

Status = DiscountUse.Status


class DiscountError(Exception):
    """The code cannot be used; `code` identifies the reason."""

    code = "discount_error"


class DiscountNotFound(DiscountError):
    """Unknown or deactivated: the customer is not told which."""

    code = "discount_not_found"

    def __init__(self):
        super().__init__("This discount code is not valid.")


class DiscountExpired(DiscountError):
    code = "discount_expired"

    def __init__(self):
        super().__init__("This discount code has expired.")


class DiscountUsedUp(DiscountError):
    code = "discount_used_up"

    def __init__(self):
        super().__init__("This discount code has reached its maximum number of uses.")


# --- Counting -------------------------------------------------------------------


def _open_payment():
    """The order of this use can still be paid at Stripe, so its use must stay held."""
    return Exists(
        Payment.objects.filter(
            Q(status=Payment.Status.PENDING)
            | Q(status=Payment.Status.FAILED, stripe_payment_intent_id__isnull=False),
            order=OuterRef("order"),
        )
    )


def _held_since():
    return timezone.now() - timedelta(minutes=reservation_minutes())


def counted_uses():
    """Uses that occupy a place: used, or held by an order that can still be paid in time."""
    return DiscountUse.objects.filter(
        Q(status=Status.USED) | Q(Q(updated_at__gt=_held_since()) | _open_payment(), status=Status.ACTIVE)
    )


def with_use_counts(codes):
    """Adds `used_count` (paid) and `held_count` (unpaid orders) to each code, in the same query."""

    def count(uses):
        rows = uses.filter(discount_code=OuterRef("pk")).order_by().values("discount_code").annotate(n=Count("pk"))
        return Coalesce(Subquery(rows.values("n"), output_field=IntegerField()), 0)

    uses = counted_uses()
    return codes.annotate(
        used_count=count(uses.filter(status=Status.USED)), held_count=count(uses.filter(status=Status.ACTIVE))
    )


# --- Checkout -------------------------------------------------------------------


def check(text, user):
    """
    The code the customer wrote, if it can be used now; changes nothing.
    A place held by the customer's own unpaid order is available to the same customer.
    """
    code = DiscountCode.objects.filter(code=normalize_code(text), is_active=True).first()
    if code is None:
        raise DiscountNotFound()
    if code.is_expired:
        raise DiscountExpired()
    others = counted_uses().filter(discount_code=code).exclude(order__user=user, status=Status.ACTIVE)
    if others.count() >= code.max_uses:
        raise DiscountUsedUp()
    return code


def lock_codes(user, text):
    """
    Before a checkout: locks the written code and the codes held by the customer's earlier
    unpaid orders, then frees the earlier uses whose order has no open payment.
    """
    held = DiscountUse.objects.filter(order__user=user, status=Status.ACTIVE)
    codes = DiscountCode.objects.filter(Q(code=normalize_code(text)) | Q(pk__in=held.values("discount_code")))
    list(codes.select_for_update(no_key=True).order_by("pk"))
    _release(DiscountUse.objects.filter(~_open_payment(), order__user=user, status=Status.ACTIVE))


def claim(order):
    """
    Holds one use of the order's code; call it after lock_codes and check, in the same transaction.

    When the last place is still held by the customer's earlier order, whose payment is open
    in another tab, this order gets it in hold_for_payment, after that payment was closed.
    """
    if order.discount_code_id is None:
        return
    if counted_uses().filter(order=order).exists():
        # Not written again: the payment webhook may have locked this use and be waiting for the cart.
        return
    status = Status.ACTIVE if _has_place(order.discount_code, order) else Status.RELEASED
    use, created = DiscountUse.objects.get_or_create(
        order=order, defaults={"discount_code_id": order.discount_code_id, "status": status}
    )
    if not created:
        # Never over a use that was paid meanwhile.
        DiscountUse.objects.filter(pk=use.pk).exclude(status=Status.USED).update(
            status=status, updated_at=timezone.now()
        )


@transaction.atomic
def hold_for_payment(order):
    """
    The order is about to be paid: keeps its use, or takes one again if it was released.
    Raises a DiscountError when that is not possible any more. A use that is still held
    keeps its price even if the code has expired or was deactivated meanwhile.
    """
    if order.discount_code_id is None:
        return
    code = DiscountCode.objects.select_for_update(no_key=True).get(pk=order.discount_code_id)
    if not counted_uses().filter(order=order).exists():
        if not code.is_active:
            raise DiscountNotFound()
        if code.is_expired:
            raise DiscountExpired()
        if not _has_place(code, order):
            raise DiscountUsedUp()
    DiscountUse.objects.update_or_create(order=order, defaults={"discount_code": code, "status": Status.ACTIVE})


def _has_place(code, order):
    return counted_uses().filter(discount_code=code).exclude(order=order).count() < code.max_uses


# --- After checkout -------------------------------------------------------------


def use_for_order(order):
    """
    Payment confirmed. The customer paid the discounted price, so the use counts even in the
    rare case of a late payment whose use had already been released.
    """
    DiscountUse.objects.filter(order=order).exclude(status=Status.USED).update(
        status=Status.USED, updated_at=timezone.now()
    )


def release_for_order(order):
    """The unpaid order was cancelled or its payment was closed."""
    return _release(DiscountUse.objects.filter(order=order, status=Status.ACTIVE))


def release_expired():
    """Frees the uses of orders left unpaid for too long. They already stopped counting."""
    return _release(DiscountUse.objects.filter(~_open_payment(), status=Status.ACTIVE, updated_at__lte=_held_since()))


def _release(uses):
    return uses.update(status=Status.RELEASED, updated_at=timezone.now())
