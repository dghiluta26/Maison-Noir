"""Order lifecycle (spec A7, A9; P3 plan 2.2)."""
from decimal import Decimal

import pytest

from apps.catalog.models import Product
from apps.inventory import services as inventory
from apps.inventory.models import StockReservation
from apps.orders import lifecycle
from apps.orders.models import Order, OrderItem

Status = Order.Status
PaymentStatus = Order.PaymentStatus

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _catalogue(catalogue):
    """Seeded catalogue: MN-AH-P has stock 8."""


@pytest.fixture
def new_order(make_order):
    """A New order for 2 × MN-AH-P with an active stock reservation (checkout started)."""
    product = Product.objects.get(sku="MN-AH-P")
    order = make_order(subtotal=Decimal("1180.00"), delivery_cost=Decimal("0.00"), total=Decimal("1180.00"))
    OrderItem.objects.create(
        order=order, product=product, product_name=product.name, sku=product.sku,
        unit_price=product.price, quantity=2, line_total=product.price * 2,
    )
    inventory.reserve_for_order(order)
    return order


@pytest.fixture
def paid_order(new_order):
    lifecycle.mark_paid(new_order)
    new_order.refresh_from_db()
    return new_order


def stock():
    return Product.objects.get(sku="MN-AH-P").stock_quantity


def reservation_status(order):
    return StockReservation.objects.get(order=order).status


# --- Allowed transitions (admin UI) ----------------------------------------


def test_paid_is_never_offered_to_an_administrator():
    """Only the verified payment webhook can make an order Paid (spec A6)."""
    for status in Status:
        for payment_status in PaymentStatus:
            order = Order(status=status, payment_status=payment_status)
            assert Status.PAID not in lifecycle.allowed_transitions(order)


def test_new_order_can_only_be_cancelled(new_order):
    assert lifecycle.allowed_transitions(new_order) == [Status.CANCELLED]


@pytest.mark.parametrize(
    "status, payment_status, expected",
    [
        (Status.PAID, PaymentStatus.PAID, [Status.SHIPPED, Status.CANCELLED]),
        (Status.PAID, PaymentStatus.REFUND_PENDING, []),
        (Status.SHIPPED, PaymentStatus.PAID, [Status.DELIVERED]),
        (Status.DELIVERED, PaymentStatus.PAID, []),
        (Status.CANCELLED, PaymentStatus.REFUNDED, []),
        (Status.CANCELLED, PaymentStatus.UNPAID, []),
    ],
)
def test_allowed_transitions(status, payment_status, expected):
    assert lifecycle.allowed_transitions(Order(status=status, payment_status=payment_status)) == expected


# --- Paid ---------------------------------------------------------------------


def test_mark_paid_sets_paid_and_consumes_stock_once(new_order):
    assert lifecycle.mark_paid(new_order) is True
    assert lifecycle.mark_paid(new_order) is False  # repeated webhook

    new_order.refresh_from_db()
    assert (new_order.status, new_order.payment_status) == (Status.PAID, PaymentStatus.PAID)
    assert new_order.paid_at is not None
    assert stock() == 6
    assert reservation_status(new_order) == StockReservation.Status.CONSUMED


def test_payment_for_cancelled_order_must_be_refunded(new_order):
    lifecycle.cancel_unpaid_order(new_order)

    with pytest.raises(lifecycle.PaymentForCancelledOrder):
        lifecycle.mark_paid(new_order)

    new_order.refresh_from_db()
    assert new_order.status == Status.CANCELLED
    assert stock() == 8


def test_late_payment_without_stock_leaves_order_unpaid(new_order, make_order):
    lifecycle.payment_session_expired(new_order)
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=1)

    with pytest.raises(inventory.InsufficientStock):
        lifecycle.mark_paid(new_order)

    new_order.refresh_from_db()
    assert (new_order.status, new_order.payment_status) == (Status.NEW, PaymentStatus.UNPAID)
    assert stock() == 1


def test_session_expiry_releases_stock_but_keeps_order_new(new_order):
    assert lifecycle.payment_session_expired(new_order) == 1

    new_order.refresh_from_db()
    assert new_order.status == Status.NEW
    assert reservation_status(new_order) == StockReservation.Status.RELEASED
    assert stock() == 8


def test_session_expiry_after_payment_changes_nothing(paid_order):
    assert lifecycle.payment_session_expired(paid_order) == 0
    assert reservation_status(paid_order) == StockReservation.Status.CONSUMED


# --- Shipping and delivery ------------------------------------------------------


def test_ship_and_deliver(paid_order):
    assert lifecycle.mark_shipped(paid_order) is True
    assert lifecycle.mark_shipped(paid_order) is False  # no duplicate shipping
    assert lifecycle.mark_delivered(paid_order) is True
    assert lifecycle.mark_delivered(paid_order) is False

    paid_order.refresh_from_db()
    assert paid_order.status == Status.DELIVERED
    assert paid_order.shipped_at is not None and paid_order.delivered_at is not None


def test_unpaid_order_cannot_be_shipped(new_order):
    with pytest.raises(lifecycle.InvalidTransition) as error:
        lifecycle.mark_shipped(new_order)

    assert error.value.as_dict()["allowed_transitions"] == [Status.CANCELLED]


def test_order_cannot_be_delivered_before_shipping(paid_order):
    with pytest.raises(lifecycle.InvalidTransition):
        lifecycle.mark_delivered(paid_order)


def test_pending_refund_blocks_shipping(paid_order):
    lifecycle.request_refund(paid_order)

    with pytest.raises(lifecycle.InvalidTransition):
        lifecycle.mark_shipped(paid_order)


def test_cancelled_order_cannot_be_shipped(new_order):
    lifecycle.cancel_unpaid_order(new_order)

    with pytest.raises(lifecycle.InvalidTransition):
        lifecycle.mark_shipped(new_order)


# --- Cancelling an unpaid order -------------------------------------------------


def test_cancel_unpaid_releases_reservation_only(new_order):
    assert lifecycle.cancel_order(new_order) == "cancelled"
    assert lifecycle.cancel_order(new_order) == "unchanged"

    new_order.refresh_from_db()
    assert (new_order.status, new_order.payment_status) == (Status.CANCELLED, PaymentStatus.UNPAID)
    assert new_order.cancelled_at is not None
    assert reservation_status(new_order) == StockReservation.Status.RELEASED
    assert stock() == 8  # never decremented, never restored


# --- Cancelling a paid order (refund) --------------------------------------------


def test_cancel_paid_waits_for_refund(paid_order):
    assert lifecycle.cancel_order(paid_order) == "refund_pending"
    assert lifecycle.cancel_order(paid_order) == "unchanged"

    paid_order.refresh_from_db()
    assert (paid_order.status, paid_order.payment_status) == (Status.PAID, PaymentStatus.REFUND_PENDING)
    assert stock() == 6  # stock only returns once the refund is confirmed


def test_confirmed_refund_cancels_and_restores_stock_once(paid_order):
    lifecycle.request_refund(paid_order)

    assert lifecycle.confirm_refund(paid_order) is True
    assert lifecycle.confirm_refund(paid_order) is False  # repeated provider event

    paid_order.refresh_from_db()
    assert (paid_order.status, paid_order.payment_status) == (Status.CANCELLED, PaymentStatus.REFUNDED)
    assert stock() == 8
    assert reservation_status(paid_order) == StockReservation.Status.RESTORED


def test_failed_refund_keeps_a_shippable_paid_order(paid_order):
    lifecycle.request_refund(paid_order)

    assert lifecycle.refund_failed(paid_order) is True

    paid_order.refresh_from_db()
    assert (paid_order.status, paid_order.payment_status) == (Status.PAID, PaymentStatus.PAID)
    assert stock() == 6
    assert lifecycle.mark_shipped(paid_order) is True


def test_refund_cannot_be_confirmed_without_request(paid_order):
    with pytest.raises(lifecycle.InvalidTransition):
        lifecycle.confirm_refund(paid_order)


@pytest.mark.parametrize("final_step", ["shipped", "delivered"])
def test_shipped_or_delivered_orders_cannot_be_cancelled(paid_order, final_step):
    lifecycle.mark_shipped(paid_order)
    if final_step == "delivered":
        lifecycle.mark_delivered(paid_order)

    with pytest.raises(lifecycle.InvalidTransition):
        lifecycle.cancel_order(paid_order)

    assert stock() == 6


# --- Concurrency: duplicate webhooks at the same moment -------------------------


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_simultaneous_duplicate_payment_events_consume_stock_once(new_order):
    import threading

    from django.db import connection

    barrier = threading.Barrier(4)
    results = []

    def deliver_webhook():
        try:
            barrier.wait()
            results.append(lifecycle.mark_paid(Order.objects.get(pk=new_order.pk)))
        finally:
            connection.close()

    threads = [threading.Thread(target=deliver_webhook) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == [False, False, False, True]
    assert stock() == 6
