"""Webhook events (spec A6, A7; task 2.5): what a verified Stripe event changes."""
from decimal import Decimal

import pytest
import stripe

from apps.cart.models import Cart
from apps.catalog.models import Product
from apps.inventory.services import InsufficientStock, available_quantity, reserve_for_order
from apps.orders import lifecycle
from apps.orders.models import OrderItem
from apps.payments.models import Payment, WebhookEvent
from apps.payments.webhooks import handle_event

pytestmark = pytest.mark.django_db


@pytest.fixture
def perfume(catalogue):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=5)
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def candle(catalogue):
    Product.objects.filter(sku="MN-AH-C").update(stock_quantity=5)
    return Product.objects.get(sku="MN-AH-C")


@pytest.fixture
def order(make_order, perfume, candle):
    """2 perfumes and 1 candle, with an open payment of 615.00 RON."""
    order = make_order()
    for product, quantity in ((perfume, 2), (candle, 1)):
        OrderItem.objects.create(
            order=order, product=product, product_name=product.name, sku=product.sku,
            unit_price=product.price, quantity=quantity, line_total=product.price * quantity,
        )
    reserve_for_order(order)
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    return order


def make_event(kind="succeeded", event_id="evt_1", intent_id="pi_1", amount=61500, currency="ron"):
    return stripe.Event.construct_from(
        {
            "id": event_id,
            "object": "event",
            "type": f"payment_intent.{kind}",
            "created": 1796300000,
            "data": {
                "object": {
                    "id": intent_id,
                    "object": "payment_intent",
                    "amount_received": amount,
                    "currency": currency,
                }
            },
        },
        "sk_test_invented",
    )


def stock(*products):
    return [Product.objects.get(pk=product.pk).stock_quantity for product in products]


def fill_bag(user, *lines):
    cart, _ = Cart.objects.get_or_create(user=user)
    for product, quantity in lines:
        cart.items.create(product=product, quantity=quantity)
    return cart


def test_success_marks_the_order_paid_and_lowers_the_stock_of_every_product(order, perfume, candle):
    assert handle_event(make_event()) is True

    order.refresh_from_db()
    payment = order.payments.get()
    assert (order.status, order.payment_status) == ("paid", "paid")
    assert payment.status == Payment.Status.SUCCEEDED
    assert payment.paid_at == order.paid_at
    assert stock(perfume, candle) == [3, 4]
    assert [available_quantity(perfume), available_quantity(candle)] == [3, 4]
    assert WebhookEvent.objects.get().processed_at is not None


def test_repeated_event_changes_nothing(order, perfume, candle):
    handle_event(make_event())

    assert handle_event(make_event()) is False
    assert stock(perfume, candle) == [3, 4]
    assert WebhookEvent.objects.count() == 1


def test_second_event_for_the_same_payment_changes_nothing(order, perfume, candle):
    handle_event(make_event())

    assert handle_event(make_event(event_id="evt_2")) is False
    assert stock(perfume, candle) == [3, 4]


def test_bought_units_leave_the_bag_and_later_additions_stay(order, perfume, candle, catalogue):
    other = Product.objects.exclude(pk__in=[perfume.pk, candle.pk]).first()
    cart = fill_bag(order.user, (perfume, 3), (candle, 1), (other, 1))

    handle_event(make_event())

    assert dict(cart.items.values_list("product_id", "quantity")) == {perfume.pk: 1, other.pk: 1}


def test_repeated_event_does_not_touch_a_new_bag(order, perfume):
    handle_event(make_event())
    cart = fill_bag(order.user, (perfume, 1))

    handle_event(make_event())
    handle_event(make_event(event_id="evt_2"))

    assert cart.items.get().quantity == 1


def test_declined_card_leaves_the_order_unpaid(order, perfume, candle):
    cart = fill_bag(order.user, (perfume, 2))

    assert handle_event(make_event("payment_failed")) is True

    order.refresh_from_db()
    assert (order.status, order.payment_status) == ("new", "unpaid")
    assert order.payments.get().status == Payment.Status.FAILED
    assert stock(perfume, candle) == [5, 5]
    assert available_quantity(perfume) == 3
    assert cart.items.get().quantity == 2


def test_success_after_a_declined_card(order, perfume, candle):
    handle_event(make_event("payment_failed"))

    handle_event(make_event(event_id="evt_2"))

    order.refresh_from_db()
    assert order.status == "paid"
    assert order.payments.get().status == Payment.Status.SUCCEEDED
    assert stock(perfume, candle) == [3, 4]


def test_declined_event_arriving_after_the_success_is_ignored(order):
    handle_event(make_event())

    assert handle_event(make_event("payment_failed", event_id="evt_2")) is False
    assert order.payments.get().status == Payment.Status.SUCCEEDED


@pytest.mark.parametrize("wrong", [{"amount": 100}, {"currency": "eur"}])
def test_wrong_amount_or_currency_is_not_accepted(order, perfume, candle, wrong):
    assert handle_event(make_event(**wrong)) is False

    order.refresh_from_db()
    assert order.status == "new"
    assert order.payments.get().status == Payment.Status.PENDING
    assert stock(perfume, candle) == [5, 5]


def test_unknown_payment_is_ignored(order):
    assert handle_event(make_event(intent_id="pi_other")) is False

    order.refresh_from_db()
    assert order.status == "new"


def test_other_event_types_are_ignored_and_not_stored(order):
    assert handle_event(make_event("created")) is False
    assert not WebhookEvent.objects.exists()


def test_event_that_fails_is_rolled_back_and_can_be_sent_again(order, perfume, candle):
    lifecycle.payment_session_expired(order)
    Product.objects.filter(pk=perfume.pk).update(stock_quantity=1)

    with pytest.raises(InsufficientStock):
        handle_event(make_event())
    assert not WebhookEvent.objects.exists()
    assert order.payments.get().status == Payment.Status.PENDING
    assert stock(perfume, candle) == [1, 5]

    Product.objects.filter(pk=perfume.pk).update(stock_quantity=2)
    assert handle_event(make_event()) is True
    assert stock(perfume, candle) == [0, 4]


def test_paid_amount_is_the_order_total(order):
    assert order.payments.get().amount == order.total == Decimal("615.00")
