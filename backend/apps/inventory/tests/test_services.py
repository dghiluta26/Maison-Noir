"""Stock reservation service (spec A7; P3 plan 2.1)."""
import threading
from decimal import Decimal

import pytest
from django.db import connection

from apps.catalog.models import Product
from apps.inventory import services
from apps.inventory.models import StockReservation
from apps.orders.models import OrderItem

Status = StockReservation.Status


def order_with(make_order, lines):
    """Order with {sku: quantity} lines (prices and totals consistent)."""
    order = make_order(subtotal=Decimal("0.00"), delivery_cost=Decimal("0.00"), total=Decimal("0.00"))
    for sku, quantity in lines.items():
        product = Product.objects.get(sku=sku)
        OrderItem.objects.create(
            order=order, product=product, product_name=product.name, sku=sku,
            unit_price=product.price, quantity=quantity, line_total=product.price * quantity,
        )
    return order


def stock(sku):
    return Product.objects.get(sku=sku).stock_quantity


def set_physical_stock(sku, quantity):
    Product.objects.filter(sku=sku).update(stock_quantity=quantity)


pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _catalogue(catalogue):
    """Every test here uses the seeded catalogue (MN-AH-P has stock 8)."""


# --- Availability ---------------------------------------------------------


def test_available_is_stock_minus_active_reservations(make_order):
    order = order_with(make_order, {"MN-AH-P": 3})
    services.reserve_for_order(order)
    product = Product.objects.get(sku="MN-AH-P")

    assert product.stock_quantity == 8  # physical stock unchanged by a reservation
    assert services.available_quantity(product) == 5


def test_released_and_consumed_reservations_do_not_count(make_order):
    released = order_with(make_order, {"MN-AH-P": 2})
    services.reserve_for_order(released)
    services.release_for_order(released)
    paid = order_with(make_order, {"MN-AH-P": 1})
    services.reserve_for_order(paid)
    services.consume_for_order(paid)

    assert services.available_quantity(Product.objects.get(sku="MN-AH-P")) == 7


# --- Reserve --------------------------------------------------------------


def test_reserve_creates_active_reservations_for_every_line(make_order):
    order = order_with(make_order, {"MN-AH-P": 2, "MN-GH-P": 1})

    reservations = services.reserve_for_order(order, minutes=30)

    assert {(r.product.sku, r.quantity, r.status) for r in reservations} == {
        ("MN-AH-P", 2, Status.ACTIVE), ("MN-GH-P", 1, Status.ACTIVE)
    }


def test_reserve_is_all_or_nothing(make_order):
    set_physical_stock("MN-GH-P", 1)
    order = order_with(make_order, {"MN-AH-P": 2, "MN-GH-P": 3})

    with pytest.raises(services.InsufficientStock) as error:
        services.reserve_for_order(order)

    assert [s.as_dict() for s in error.value.shortages] == [
        {"product_id": Product.objects.get(sku="MN-GH-P").pk, "sku": "MN-GH-P",
         "name": "Golden Hour - Eau de Parfum", "requested": 3, "available": 1}
    ]
    assert not StockReservation.objects.exists()


def test_reserve_respects_other_customers_reservations(make_order):
    first = order_with(make_order, {"MN-AH-P": 6})
    services.reserve_for_order(first)
    second = order_with(make_order, {"MN-AH-P": 3})

    with pytest.raises(services.InsufficientStock):
        services.reserve_for_order(second)


def test_reserve_twice_does_not_double_reserve(make_order):
    order = order_with(make_order, {"MN-AH-P": 5})
    services.reserve_for_order(order)

    services.reserve_for_order(order)

    assert StockReservation.objects.filter(order=order, status=Status.ACTIVE).count() == 1
    assert services.available_quantity(Product.objects.get(sku="MN-AH-P")) == 3


def test_released_order_can_be_reserved_again(make_order):
    order = order_with(make_order, {"MN-AH-P": 2})
    services.reserve_for_order(order)
    services.release_for_order(order)

    services.reserve_for_order(order)

    assert StockReservation.objects.get(order=order).status == Status.ACTIVE


def test_order_without_items_cannot_be_reserved(make_order):
    with pytest.raises(ValueError):
        services.reserve_for_order(order_with(make_order, {}))


# --- Consume --------------------------------------------------------------


def test_consume_decreases_stock_once(make_order):
    order = order_with(make_order, {"MN-AH-P": 3})
    services.reserve_for_order(order)

    assert services.consume_for_order(order) is True
    assert services.consume_for_order(order) is False  # repeated webhook

    assert stock("MN-AH-P") == 5
    assert StockReservation.objects.get(order=order).status == Status.CONSUMED


def test_late_payment_after_release_is_fulfilled_when_stock_allows(make_order):
    order = order_with(make_order, {"MN-AH-P": 2})
    services.reserve_for_order(order)
    services.release_for_order(order)

    assert services.consume_for_order(order) is True
    assert stock("MN-AH-P") == 6


def test_late_payment_without_stock_raises_and_changes_nothing(make_order):
    late = order_with(make_order, {"MN-AH-P": 2})
    services.reserve_for_order(late)
    services.release_for_order(late)
    other = order_with(make_order, {"MN-AH-P": 8})
    services.reserve_for_order(other)  # someone else now holds every unit

    with pytest.raises(services.InsufficientStock):
        services.consume_for_order(late)

    assert stock("MN-AH-P") == 8
    assert StockReservation.objects.get(order=late).status == Status.RELEASED


# --- Release and restore ----------------------------------------------------


def test_release_never_changes_physical_stock(make_order):
    order = order_with(make_order, {"MN-AH-P": 4})
    services.reserve_for_order(order)

    assert services.release_for_order(order) == 1
    assert services.release_for_order(order) == 0  # idempotent

    assert stock("MN-AH-P") == 8


def test_release_does_not_undo_a_consumed_order(make_order):
    order = order_with(make_order, {"MN-AH-P": 1})
    services.reserve_for_order(order)
    services.consume_for_order(order)

    assert services.release_for_order(order) == 0
    assert StockReservation.objects.get(order=order).status == Status.CONSUMED


def test_restore_returns_stock_exactly_once(make_order):
    order = order_with(make_order, {"MN-AH-P": 3})
    services.reserve_for_order(order)
    services.consume_for_order(order)

    assert services.restore_for_order(order) is True
    assert services.restore_for_order(order) is False

    assert stock("MN-AH-P") == 8
    assert StockReservation.objects.get(order=order).status == Status.RESTORED


def test_restore_does_nothing_for_an_unpaid_order(make_order):
    order = order_with(make_order, {"MN-AH-P": 3})
    services.reserve_for_order(order)

    assert services.restore_for_order(order) is False
    assert stock("MN-AH-P") == 8


def test_paid_order_cannot_be_reserved_again(make_order):
    order = order_with(make_order, {"MN-AH-P": 1})
    services.reserve_for_order(order)
    services.consume_for_order(order)

    with pytest.raises(ValueError):
        services.reserve_for_order(order)


# --- Admin stock edits ------------------------------------------------------


def test_admin_cannot_set_stock_below_reserved_units(make_order):
    services.reserve_for_order(order_with(make_order, {"MN-AH-P": 5}))
    product = Product.objects.get(sku="MN-AH-P")

    with pytest.raises(services.StockUpdateBelowReserved):
        services.set_stock(product, 4)

    services.set_stock(product, 5)
    assert stock("MN-AH-P") == 5


def test_stock_can_never_go_negative(make_order):
    with pytest.raises(ValueError):
        services.set_stock(Product.objects.get(sku="MN-AH-P"), -1)


# --- Concurrency: real separate PostgreSQL connections ----------------------


def _race(make_order, sku, attempts, quantity, action):
    """Runs `action(order)` for `attempts` orders at the same moment, one thread/connection each."""
    orders = [order_with(make_order, {sku: quantity}) for _ in range(attempts)]
    barrier = threading.Barrier(attempts)
    outcomes = []

    def run(order):
        try:
            barrier.wait()
            action(order)
            outcomes.append("ok")
        except services.InsufficientStock:
            outcomes.append("insufficient")
        finally:
            connection.close()  # each thread used its own database connection

    threads = [threading.Thread(target=run, args=(order,)) for order in orders]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outcomes


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_only_one_customer_can_reserve_the_last_unit(make_order, catalogue):
    set_physical_stock("MN-AH-P", 1)

    outcomes = _race(make_order, "MN-AH-P", attempts=5, quantity=1, action=services.reserve_for_order)

    assert sorted(outcomes) == ["insufficient"] * 4 + ["ok"]
    assert StockReservation.objects.filter(status=Status.ACTIVE).count() == 1
    assert stock("MN-AH-P") == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_late_payments_never_oversell(make_order, catalogue):
    """Payments for released orders race for the last unit: only one is fulfilled."""
    set_physical_stock("MN-AH-P", 1)

    def pay_late(order):
        StockReservation.objects.filter(order=order).delete()  # as if released long ago
        services.consume_for_order(order)

    outcomes = _race(make_order, "MN-AH-P", attempts=4, quantity=1, action=pay_late)

    assert sorted(outcomes) == ["insufficient"] * 3 + ["ok"]
    assert stock("MN-AH-P") == 0
