"""Checkout service (spec A5): totals, snapshots, repeated requests and refusals."""
from decimal import Decimal

import pytest

from apps.cart.models import Cart, CartItem
from apps.catalog.models import Product
from apps.delivery.models import DeliveryMethod
from apps.inventory.models import StockReservation
from apps.inventory.services import reserve_for_order
from apps.orders import checkout, lifecycle
from apps.orders.models import Order
from apps.users.models import Address, User

pytestmark = pytest.mark.django_db


@pytest.fixture
def perfume(catalogue):
    Product.objects.filter(sku="MN-AH-P").update(price=Decimal("300.00"), stock_quantity=10)
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def candle(catalogue):
    Product.objects.filter(sku="MN-AH-C").update(price=Decimal("149.99"), stock_quantity=10)
    return Product.objects.get(sku="MN-AH-C")


@pytest.fixture
def standard(db):
    return DeliveryMethod.objects.get(code="standard")


@pytest.fixture
def express(db):
    return DeliveryMethod.objects.get(code="express")


def make_address(user, **changes):
    data = {
        "full_name": "Ana Pop",
        "phone": "+40 712 345 678",
        "street": "Str. Unirii 10",
        "street_line2": "Bl. A, ap. 3",
        "city": "Craiova",
        "county": "Dolj",
        "postal_code": "200585",
        "is_default": True,
    }
    return Address.objects.create(user=user, **{**data, **changes})


@pytest.fixture
def address(customer):
    return make_address(customer)


def fill_cart(user, *lines):
    cart, _ = Cart.objects.get_or_create(user=user)
    cart.items.all().delete()
    for product, quantity in lines:
        cart.items.create(product=product, quantity=quantity)


def set_price(product, price):
    Product.objects.filter(pk=product.pk).update(price=Decimal(price))


@pytest.mark.parametrize(
    ("price", "code", "delivery", "total"),
    [
        ("749.99", "standard", "25.00", "774.99"),
        ("750.00", "standard", "0.00", "750.00"),
        ("750.01", "standard", "0.00", "750.01"),
        ("749.99", "express", "45.00", "794.99"),
        ("750.00", "express", "45.00", "795.00"),
    ],
)
def test_quote_delivery_cost_and_threshold(customer, perfume, price, code, delivery, total):
    set_price(perfume, price)
    fill_cart(customer, (perfume, 1))

    quote = checkout.quote(customer, DeliveryMethod.objects.get(code=code).pk)

    assert quote.subtotal == Decimal(price)
    assert quote.delivery_cost == Decimal(delivery)
    assert quote.total == Decimal(total)
    assert not Order.objects.exists()


def test_order_is_new_unpaid_with_snapshots(customer, perfume, candle, address, standard):
    fill_cart(customer, (perfume, 2), (candle, 1))

    order, created = checkout.create_order(customer, address.pk, standard.pk)

    assert created is True
    order.refresh_from_db()
    assert (order.status, order.payment_status, order.paid_at) == ("new", "unpaid", None)
    assert order.user == customer
    assert order.customer_email == customer.email
    assert order.delivery_method_name == "Standard delivery"
    for field in checkout.ADDRESS_FIELDS:
        assert getattr(order, f"shipping_{field}") == getattr(address, field)
    assert order.subtotal == Decimal("749.99")
    assert order.discount_total == Decimal("0.00")
    assert order.delivery_cost == Decimal("25.00")
    assert order.total == Decimal("774.99")
    lines = {item.sku: item for item in order.items.all()}
    assert set(lines) == {"MN-AH-P", "MN-AH-C"}
    assert lines["MN-AH-P"].product_name == perfume.name
    assert lines["MN-AH-P"].quantity == 2
    assert lines["MN-AH-P"].line_total == Decimal("600.00")


def test_order_keeps_cart_and_stock(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 2))

    checkout.create_order(customer, address.pk, standard.pk)

    assert CartItem.objects.get(cart__user=customer).quantity == 2
    assert Product.objects.get(pk=perfume.pk).stock_quantity == 10
    assert not StockReservation.objects.exists()


def test_snapshots_survive_later_changes(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 1))
    order, _ = checkout.create_order(customer, address.pk, standard.pk)

    Product.objects.filter(pk=perfume.pk).update(price=Decimal("999.00"), name="Renamed")
    address.delete()

    order.refresh_from_db()
    item = order.items.get()
    assert order.shipping_street == "Str. Unirii 10"
    assert (item.product_name, item.unit_price) == (perfume.name, Decimal("300.00"))


def test_repeated_request_returns_the_same_order(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 1))
    first, _ = checkout.create_order(customer, address.pk, standard.pk)

    second, created = checkout.create_order(customer, address.pk, standard.pk)

    assert created is False
    assert second == first
    assert Order.objects.count() == 1


def test_retry_works_when_the_order_holds_the_last_units(customer, perfume, address, standard):
    Product.objects.filter(pk=perfume.pk).update(stock_quantity=1)
    fill_cart(customer, (perfume, 1))
    first, _ = checkout.create_order(customer, address.pk, standard.pk)
    reserve_for_order(first)

    second, created = checkout.create_order(customer, address.pk, standard.pk)

    assert (second, created) == (first, False)


def test_changed_bag_can_use_units_of_the_own_unpaid_order(customer, perfume, address, standard):
    Product.objects.filter(pk=perfume.pk).update(stock_quantity=2)
    fill_cart(customer, (perfume, 2))
    first, _ = checkout.create_order(customer, address.pk, standard.pk)
    reserve_for_order(first)
    fill_cart(customer, (perfume, 1))

    assert checkout.quote(customer, standard.pk).subtotal == Decimal("300.00")
    second, created = checkout.create_order(customer, address.pk, standard.pk)

    assert created is True
    assert second != first


@pytest.mark.parametrize("change", ["quantity", "price", "delivery", "address", "cancelled", "paid"])
def test_changed_checkout_creates_a_new_order(customer, perfume, address, standard, express, change):
    fill_cart(customer, (perfume, 1))
    first, _ = checkout.create_order(customer, address.pk, standard.pk)
    method, chosen = standard, address
    if change == "quantity":
        fill_cart(customer, (perfume, 2))
    elif change == "price":
        set_price(perfume, "310.00")
    elif change == "delivery":
        method = express
    elif change == "address":
        chosen = make_address(customer, street="Str. Noua 1", is_default=False)
    elif change == "cancelled":
        lifecycle.cancel_unpaid_order(first)
    else:
        reserve_for_order(first)
        lifecycle.mark_paid(first)

    second, created = checkout.create_order(customer, chosen.pk, method.pk)

    assert created is True
    assert second != first


@pytest.mark.parametrize("with_cart", [False, True])
def test_empty_cart_is_refused(customer, address, standard, with_cart):
    if with_cart:
        fill_cart(customer)

    with pytest.raises(checkout.EmptyCart):
        checkout.create_order(customer, address.pk, standard.pk)


def test_quantity_above_stock_is_refused(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 11))

    with pytest.raises(checkout.CartNotReady) as error:
        checkout.create_order(customer, address.pk, standard.pk)

    assert error.value.items() == [
        {
            "product_id": perfume.pk,
            "sku": perfume.sku,
            "name": perfume.name,
            "requested": 11,
            "available": 10,
            "status": "insufficient_stock",
        }
    ]
    assert not Order.objects.exists()
    assert CartItem.objects.get(cart__user=customer).quantity == 11


def test_units_reserved_by_another_order_are_not_available(customer, perfume, address, standard):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )
    fill_cart(other, (perfume, 10))
    order, _ = checkout.create_order(other, make_address(other).pk, standard.pk)
    reserve_for_order(order)
    fill_cart(customer, (perfume, 1))

    with pytest.raises(checkout.CartNotReady):
        checkout.create_order(customer, address.pk, standard.pk)


def test_inactive_product_is_refused(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 1))
    Product.objects.filter(pk=perfume.pk).update(is_active=False)

    with pytest.raises(checkout.CartNotReady) as error:
        checkout.create_order(customer, address.pk, standard.pk)

    assert error.value.items()[0]["status"] == "unavailable"
    assert error.value.items()[0]["available"] == 0


def test_another_customers_address_is_refused(customer, perfume, standard):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )
    fill_cart(customer, (perfume, 1))

    with pytest.raises(checkout.AddressNotFound):
        checkout.create_order(customer, make_address(other).pk, standard.pk)
    assert not Order.objects.exists()


def test_inactive_delivery_method_is_refused(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 1))
    standard.is_active = False
    standard.save()

    with pytest.raises(checkout.DeliveryMethodNotFound):
        checkout.create_order(customer, address.pk, standard.pk)


def test_zero_total_is_refused(customer, perfume, address, standard):
    fill_cart(customer, (perfume, 1))
    set_price(perfume, "0.00")
    DeliveryMethod.objects.filter(pk=standard.pk).update(cost=Decimal("0.00"))

    with pytest.raises(checkout.NothingToPay):
        checkout.create_order(customer, address.pk, standard.pk)
