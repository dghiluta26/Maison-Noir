"""Order schema rules enforced by PostgreSQL (task 1.4)."""
import re
from decimal import Decimal

import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError

from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem

pytestmark = pytest.mark.django_db


def add_item(order, product, quantity=1, unit_price=None, **overrides):
    price = product.price if unit_price is None else unit_price
    data = {
        "order": order,
        "product": product,
        "product_name": product.name,
        "sku": product.sku,
        "unit_price": price,
        "quantity": quantity,
        "line_total": price * quantity,
    }
    data.update(overrides)
    return OrderItem.objects.create(**data)


def test_new_order_defaults(make_order):
    order = make_order()

    assert order.status == Order.Status.NEW
    assert order.payment_status == Order.PaymentStatus.UNPAID
    assert order.currency == "RON"
    assert re.fullmatch(r"MN-\d{6}-[0-9A-F]{6}", order.number)


def test_order_numbers_are_unique(make_order):
    first = make_order()

    with pytest.raises(IntegrityError):
        make_order(number=first.number)


def test_total_must_equal_subtotal_minus_discount_plus_delivery(make_order):
    # 800 - 60 + 25 = 765 is accepted
    make_order(subtotal=Decimal("800.00"), discount_total=Decimal("60.00"), delivery_cost=Decimal("25.00"), total=Decimal("765.00"))

    with pytest.raises(IntegrityError):
        make_order(subtotal=Decimal("800.00"), discount_total=Decimal("60.00"), delivery_cost=Decimal("25.00"), total=Decimal("1.00"))


@pytest.mark.parametrize(
    "fields",
    [
        {"subtotal": Decimal("-1.00"), "total": Decimal("24.00")},
        {"delivery_cost": Decimal("-1.00"), "total": Decimal("589.00")},
        {"discount_total": Decimal("-1.00"), "total": Decimal("616.00")},
        # discount larger than the merchandise subtotal
        {"discount_total": Decimal("600.00"), "total": Decimal("15.00")},
    ],
)
def test_money_rules(make_order, fields):
    with pytest.raises(IntegrityError):
        make_order(**fields)


def test_only_ron_is_accepted(make_order):
    with pytest.raises(IntegrityError):
        make_order(currency="EUR")


def test_new_order_cannot_be_marked_paid(make_order):
    with pytest.raises(IntegrityError):
        make_order(payment_status=Order.PaymentStatus.PAID)


def test_order_keeps_address_and_delivery_snapshot(make_order, customer):
    from apps.users.models import Address

    address = Address.objects.create(
        user=customer, full_name="Ana Pop", phone="+40712345678", street="Str. Unirii 10",
        city="Craiova", county="Dolj", postal_code="200585", is_default=True,
    )
    order = make_order()
    address.delete()

    order.refresh_from_db()
    assert order.shipping_city == "Craiova"
    assert order.delivery_method_name == "Standard delivery"


def test_order_item_snapshot_survives_product_changes(make_order, catalogue):
    product = Product.objects.get(sku="MN-AH-P")
    order = make_order()
    item = add_item(order, product)

    Product.objects.filter(pk=product.pk).update(price=Decimal("999.00"), name="Renamed")

    item.refresh_from_db()
    assert item.unit_price == Decimal("590.00")
    assert item.product_name == "After Hours - Eau de Parfum"


def test_line_total_must_match_price_times_quantity(make_order, catalogue):
    product = Product.objects.get(sku="MN-AH-P")

    with pytest.raises(IntegrityError):
        add_item(make_order(), product, quantity=2, line_total=Decimal("590.00"))


def test_one_line_per_product_per_order(make_order, catalogue):
    product = Product.objects.get(sku="MN-AH-P")
    order = make_order()
    add_item(order, product)

    with pytest.raises(IntegrityError):
        add_item(order, product)


def test_order_item_quantity_must_be_positive(make_order, catalogue):
    product = Product.objects.get(sku="MN-AH-P")

    with pytest.raises(IntegrityError):
        add_item(make_order(), product, quantity=0, line_total=Decimal("0.00"))


def test_ordered_product_cannot_be_deleted(make_order, catalogue):
    product = Product.objects.get(sku="MN-AH-P")
    add_item(make_order(), product)

    with pytest.raises(ProtectedError):
        product.delete()


def test_customer_with_orders_cannot_be_deleted(make_order, customer):
    make_order()

    with pytest.raises(ProtectedError):
        customer.delete()
