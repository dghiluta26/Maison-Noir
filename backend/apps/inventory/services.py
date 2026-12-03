"""
Inventory service: stock reservations and the single place where physical
stock changes because of an order (spec A7; P3 plan 2.1).

    available stock = product.stock_quantity - SUM(active reservations)

Every function runs in one transaction and locks the affected product rows with
SELECT ... FOR UPDATE, always in ascending product id order, so concurrent
checkouts are serialised per product and cannot deadlock each other. Two
customers can therefore never both reserve or buy the last unit.

Lifecycle of an order's reservations:

    reserve_for_order   -> active      (checkout starts, before the Stripe PaymentIntent)
    consume_for_order   -> consumed    (verified payment: physical stock decreases once)
    release_for_order   -> released    (payment closed / unpaid order cancelled: no stock change)
    restore_for_order   -> restored    (refund confirmed for a paid order: stock returns once)

All four are idempotent: calling them again (e.g. a repeated Stripe webhook)
changes nothing. Do not call them while waiting on a network request: they hold
row locks until the transaction ends.
"""
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from apps.catalog.models import Product
from apps.orders.models import Order

from .models import StockReservation

Status = StockReservation.Status


def reservation_minutes():
    """How long a reservation is held. Keep it at least as long as the Stripe PaymentIntent can be paid."""
    return getattr(settings, "STOCK_RESERVATION_MINUTES", 60)


# --- Errors -------------------------------------------------------------------


@dataclass(frozen=True)
class Shortage:
    product_id: int
    sku: str
    name: str
    requested: int
    available: int

    def as_dict(self):
        return {
            "product_id": self.product_id,
            "sku": self.sku,
            "name": self.name,
            "requested": self.requested,
            "available": self.available,
        }


class InsufficientStock(Exception):
    """Not enough available stock for one or more lines. `shortages` lists each one."""

    code = "insufficient_stock"

    def __init__(self, shortages):
        self.shortages = list(shortages)
        names = ", ".join(f"{s.name} (requested {s.requested}, available {s.available})" for s in self.shortages)
        super().__init__(f"Not enough stock: {names}")


class StockUpdateBelowReserved(Exception):
    """An administrator tried to set physical stock below what is currently reserved."""

    code = "stock_below_reserved"


# --- Queries ------------------------------------------------------------------


def reserved_quantities(product_ids, exclude_order=None):
    """{product_id: units held by active reservations} for the given products."""
    reservations = StockReservation.objects.filter(product_id__in=product_ids, status=Status.ACTIVE)
    if exclude_order is not None:
        reservations = reservations.exclude(order=exclude_order)
    rows = reservations.values("product_id").annotate(total=Sum("quantity"))
    return {row["product_id"]: row["total"] for row in rows}


def available_quantities(product_ids):
    """{product_id: available units} = physical stock minus active reservations (never negative)."""
    product_ids = list(product_ids)
    reserved = reserved_quantities(product_ids)
    stock = dict(Product.objects.filter(pk__in=product_ids).values_list("pk", "stock_quantity"))
    return {pk: max(0, quantity - reserved.get(pk, 0)) for pk, quantity in stock.items()}


def available_quantity(product):
    return available_quantities([product.pk]).get(product.pk, 0)


def with_available_units(products):
    """Adds `available_units` to a Product queryset: the same value as available_quantities, usable in filters."""
    reserved = (
        StockReservation.objects.filter(product=OuterRef("pk"), status=Status.ACTIVE)
        .order_by()
        .values("product")
        .annotate(total=Sum("quantity"))
        .values("total")
    )
    return products.annotate(available_units=Greatest(F("stock_quantity") - Coalesce(Subquery(reserved), 0), 0))


# --- Internal helpers ---------------------------------------------------------


def _lock_products(product_ids):
    """Locks the product rows in a stable order; returns {id: product}."""
    products = Product.objects.select_for_update().filter(pk__in=product_ids).order_by("pk")
    return {product.pk: product for product in products}


def _lock_order(order):
    return Order.objects.select_for_update().get(pk=order.pk)


def _order_lines(order):
    """{product_id: quantity} from the order's items."""
    return dict(order.items.values_list("product_id", "quantity"))


def _shortages(lines, products, reserved_by_others):
    shortages = []
    for product_id, requested in lines.items():
        product = products[product_id]
        available = max(0, product.stock_quantity - reserved_by_others.get(product_id, 0))
        if requested > available:
            shortages.append(Shortage(product_id, product.sku, product.name, requested, available))
    return shortages


# --- Lifecycle ----------------------------------------------------------------


@transaction.atomic
def reserve_for_order(order, minutes=None):
    """
    Reserves every line of `order` (all or nothing) and returns its active reservations.

    Raises InsufficientStock if any line exceeds the available stock; then nothing is
    reserved. Calling it again for an order that already holds active reservations
    just extends their expiry. A previously released order can be reserved again.
    """
    order = _lock_order(order)
    lines = _order_lines(order)
    if not lines:
        raise ValueError(f"Order {order.number} has no items to reserve.")
    expires_at = timezone.now() + timedelta(minutes=minutes or reservation_minutes())

    existing = {r.product_id: r for r in order.reservations.all()}
    if existing and all(r.status == Status.ACTIVE for r in existing.values()) and set(existing) == set(lines):
        order.reservations.update(expires_at=expires_at)
        return list(order.reservations.all())
    if any(r.status in (Status.CONSUMED, Status.RESTORED) for r in existing.values()):
        raise ValueError(f"Order {order.number} was already paid; its stock cannot be reserved again.")

    products = _lock_products(lines)
    shortages = _shortages(lines, products, reserved_quantities(lines, exclude_order=order))
    if shortages:
        raise InsufficientStock(shortages)

    reservations = []
    for product_id, quantity in lines.items():
        reservation, _ = StockReservation.objects.update_or_create(
            order=order,
            product_id=product_id,
            defaults={"quantity": quantity, "status": Status.ACTIVE, "expires_at": expires_at},
        )
        reservations.append(reservation)
    return reservations


@transaction.atomic
def consume_for_order(order):
    """
    Payment confirmed: decreases physical stock exactly once and marks the
    reservations consumed. Returns True if stock changed, False if it had already
    been consumed (repeated webhook).

    A late payment whose reservations were already released is still fulfilled when
    the stock is available; otherwise InsufficientStock is raised and nothing changes,
    so the caller can refund the payment (P3 plan: reconcile, never oversell).
    """
    order = _lock_order(order)
    reservations = list(order.reservations.select_for_update())
    if reservations and all(r.status in (Status.CONSUMED, Status.RESTORED) for r in reservations):
        return False

    lines = _order_lines(order)
    products = _lock_products(lines)
    held = {r.product_id: r for r in reservations if r.status == Status.ACTIVE}

    # Lines without an active reservation must fit in what other orders have not reserved.
    unreserved = {pid: qty for pid, qty in lines.items() if pid not in held or held[pid].quantity != qty}
    if unreserved:
        shortages = _shortages(unreserved, products, reserved_quantities(unreserved, exclude_order=order))
        if shortages:
            raise InsufficientStock(shortages)

    now = timezone.now()
    for product_id, quantity in lines.items():
        Product.objects.filter(pk=product_id).update(stock_quantity=F("stock_quantity") - quantity)
        StockReservation.objects.update_or_create(
            order=order,
            product_id=product_id,
            defaults={"quantity": quantity, "status": Status.CONSUMED, "expires_at": now},
        )
    return True


@transaction.atomic
def release_for_order(order):
    """
    Unpaid order: frees its active reservations without touching physical stock.
    Returns the number of reservations released (0 if there was nothing to release).
    """
    _lock_order(order)
    return StockReservation.objects.filter(order=order, status=Status.ACTIVE).update(
        status=Status.RELEASED, updated_at=timezone.now()
    )


@transaction.atomic
def restore_for_order(order):
    """
    Refund confirmed for a paid order: returns the consumed stock exactly once.
    Returns True if stock changed, False if it had already been restored or never consumed.
    """
    order = _lock_order(order)
    consumed = list(order.reservations.select_for_update().filter(status=Status.CONSUMED))
    if not consumed:
        return False
    _lock_products([r.product_id for r in consumed])
    for reservation in consumed:
        Product.objects.filter(pk=reservation.product_id).update(
            stock_quantity=F("stock_quantity") + reservation.quantity
        )
        reservation.status = Status.RESTORED
        reservation.save(update_fields=["status", "updated_at"])
    return True


# --- Admin stock edits ----------------------------------------------------------


@transaction.atomic
def set_stock(product, new_quantity):
    """
    Sets a product's physical stock (admin edit, task 3.2), refusing values below the
    units currently held by active reservations, which belong to customers in checkout.
    """
    if new_quantity < 0:
        raise ValueError("Stock cannot be negative.")
    product = _lock_products([product.pk])[product.pk]
    reserved = reserved_quantities([product.pk]).get(product.pk, 0)
    if new_quantity < reserved:
        raise StockUpdateBelowReserved(
            f"{reserved} unit(s) of {product.name} are reserved by customers in checkout; "
            f"stock cannot be set below {reserved}."
        )
    product.stock_quantity = new_quantity
    product.save(update_fields=["stock_quantity", "updated_at"])
    return product
