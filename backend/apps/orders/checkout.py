"""
Checkout service: server quote and order creation (spec A5; P3 plan 2.3).

Every amount is calculated here from the customer's saved cart, the current
product prices, the discount code and the delivery method; the browser only sends
the text of the code and the ids of the chosen address and delivery method.

A created order is New / Unpaid. The cart is kept (it is cleared only after a
confirmed payment, 2.5) and no stock is reserved here: the payment step calls
inventory.reserve_for_order before it opens the Stripe PaymentIntent (2.4).
One use of the discount code is held from this moment (B5).
"""
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from apps.cart.models import Cart
from apps.cart.services import CartLine, LineStatus, get_cart
from apps.delivery.models import DeliveryMethod
from apps.discounts import services as discounts
from apps.discounts.models import DiscountCode
from apps.users.models import Address

from .models import Order, OrderItem

# Address fields copied to the order as shipping_<field>.
ADDRESS_FIELDS = ["full_name", "phone", "street", "street_line2", "city", "county", "postal_code", "country"]


class CheckoutError(Exception):
    """Base class: the checkout cannot continue; `code` identifies the reason."""

    code = "checkout_error"


class EmptyCart(CheckoutError):
    code = "empty_cart"

    def __init__(self):
        super().__init__("Your bag is empty.")


class CartNotReady(CheckoutError):
    """Some lines are no longer sold or exceed the available stock."""

    code = "cart_not_ready"

    def __init__(self, lines):
        self.lines = list(lines)
        super().__init__("Some products in your bag are no longer available in the chosen quantity.")

    def items(self):
        return [
            {
                "product_id": line.product.pk,
                "sku": line.product.sku,
                "name": line.product.name,
                "requested": line.quantity,
                "available": 0 if line.status == LineStatus.UNAVAILABLE else line.available,
                "status": line.status,
            }
            for line in self.lines
        ]


class AddressNotFound(CheckoutError):
    """The address does not exist or belongs to another customer."""

    code = "address_not_found"

    def __init__(self):
        super().__init__("Please choose one of your saved addresses.")


class DeliveryMethodNotFound(CheckoutError):
    """The delivery method does not exist or is not offered any more."""

    code = "delivery_method_not_found"

    def __init__(self):
        super().__init__("Please choose an available delivery method.")


class NothingToPay(CheckoutError):
    """Stripe cannot charge zero and free orders are not supported."""

    code = "nothing_to_pay"

    def __init__(self):
        super().__init__("This order has no amount to pay.")


@dataclass(frozen=True)
class CheckoutQuote:
    lines: list[CartLine]
    delivery_method: DeliveryMethod
    discount_code: DiscountCode | None
    subtotal: Decimal
    discount_total: Decimal
    delivery_cost: Decimal

    @property
    def total(self):
        return self.subtotal - self.discount_total + self.delivery_cost


def quote(user, delivery_method_id, discount_code=""):
    """Totals of the customer's current cart with the chosen delivery method and discount code. Changes nothing."""
    priced = _quote(user, delivery_method_id, discount_code)
    _check_stock(priced.lines)
    return priced


@transaction.atomic
def create_order(user, address_id, delivery_method_id, discount_code=""):
    """
    Creates a New / Unpaid order from the customer's cart and returns (order, created).

    A repeated request (double click, retry, back from payment) returns the
    customer's latest unpaid order when nothing has changed since it was
    created. The cart row is locked, so parallel requests cannot both create one.
    """
    if not Cart.objects.select_for_update().filter(user=user).exists():
        raise EmptyCart()
    discounts.lock_codes(user, discount_code)
    priced = _quote(user, delivery_method_id, discount_code)
    address = Address.objects.filter(pk=address_id, user=user).first()
    if address is None:
        raise AddressNotFound()

    values = _order_values(user, address, priced)
    existing = _matching_order(user, values, priced.lines)
    if existing is not None:
        discounts.claim(existing)
        # Before the stock check: this order may itself hold the reserved units.
        return existing, False

    _check_stock(priced.lines)
    order = Order.objects.create(user=user, **values)
    OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            product=line.product,
            product_name=line.product.name,
            sku=line.product.sku,
            unit_price=line.unit_price,
            quantity=line.quantity,
            line_total=line.line_total,
        )
        for line in priced.lines
    )
    discounts.claim(order)
    return order, True


def _quote(user, delivery_method_id, discount_text):
    cart = get_cart(user)
    if not cart.lines:
        raise EmptyCart()
    unavailable = [line for line in cart.lines if line.status == LineStatus.UNAVAILABLE]
    if unavailable:
        raise CartNotReady(unavailable)
    method = DeliveryMethod.objects.filter(pk=delivery_method_id, is_active=True).first()
    if method is None:
        raise DeliveryMethodNotFound()

    code = discounts.check(discount_text, user) if discount_text else None
    discount_total = code.amount_for(cart.subtotal) if code else Decimal("0.00")
    priced = CheckoutQuote(
        lines=cart.lines,
        delivery_method=method,
        discount_code=code,
        subtotal=cart.subtotal,
        discount_total=discount_total,
        delivery_cost=method.cost_for(cart.subtotal - discount_total),
    )
    if priced.total <= 0:
        raise NothingToPay()
    return priced


def _check_stock(lines):
    short = [line for line in lines if line.status != LineStatus.OK]
    if short:
        raise CartNotReady(short)


def _order_values(user, address, priced):
    """The order's snapshot fields."""
    return {
        "customer_email": user.email,
        "delivery_method": priced.delivery_method,
        "delivery_method_name": priced.delivery_method.name,
        "discount_code": priced.discount_code,
        "discount_code_text": priced.discount_code.code if priced.discount_code else "",
        "subtotal": priced.subtotal,
        "discount_total": priced.discount_total,
        "delivery_cost": priced.delivery_cost,
        "total": priced.total,
        **{f"shipping_{field}": getattr(address, field) for field in ADDRESS_FIELDS},
    }


def _matching_order(user, values, lines):
    """The customer's latest order, if it is unpaid and has exactly these values and lines."""
    order = Order.objects.filter(user=user).first()
    if order is None or order.status != Order.Status.NEW or order.payment_status != Order.PaymentStatus.UNPAID:
        return None
    if any(getattr(order, field) != value for field, value in values.items()):
        return None
    wanted = {(line.product.pk, line.product.name, line.product.sku, line.unit_price, line.quantity) for line in lines}
    current = set(order.items.values_list("product_id", "product_name", "sku", "unit_price", "quantity"))
    return order if wanted == current else None
