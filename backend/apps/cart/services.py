"""
Cart service (spec A3; P3 plan 1.5): guest quotes and the customer's saved cart.

Prices, totals and availability are always calculated here from the database;
the browser only sends product ids and quantities. Adding to the cart never
reserves stock: availability is checked against

    available = physical stock - active reservations   (apps.inventory)

and the real reservation happens at checkout (2.3/2.4). Units held by the customer's
own unpaid orders still count as available to them: the bag is kept until payment,
so those are usually the same units, and they are released when another order is paid.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Sum

from apps.catalog.models import Product
from apps.inventory.models import StockReservation
from apps.inventory.services import available_quantities, reserved_quantities
from apps.orders.models import Order

from .models import Cart, CartItem

# Upper limits that keep a single request small and a line realistic.
MAX_LINE_QUANTITY = 99
MAX_LINES = 50

CENT = Decimal("0.01")


class LineStatus:
    OK = "ok"
    INSUFFICIENT_STOCK = "insufficient_stock"  # quantity above the available stock
    UNAVAILABLE = "unavailable"  # product deactivated after it was added


# --- Errors -------------------------------------------------------------------


class ProductUnavailable(Exception):
    """The product does not exist or is not sold any more."""

    code = "product_unavailable"

    def __init__(self, product_id):
        self.product_id = product_id
        super().__init__("This product is not available.")


class QuantityExceedsStock(Exception):
    """The requested quantity is above what can be bought now."""

    code = "insufficient_stock"

    def __init__(self, product, requested, available):
        self.product = product
        self.requested = requested
        self.available = available
        super().__init__(f"Only {available} of {product.name} available (requested {requested}).")

    def as_dict(self):
        return {
            "product_id": self.product.pk,
            "sku": self.product.sku,
            "name": self.product.name,
            "requested": self.requested,
            "available": self.available,
        }


class LineQuantityTooHigh(Exception):
    """A single line would go above MAX_LINE_QUANTITY."""

    def __init__(self):
        super().__init__(f"You can add at most {MAX_LINE_QUANTITY} of one product.")


# --- Priced cart ----------------------------------------------------------------


@dataclass
class CartLine:
    product: Product
    quantity: int
    available: int
    item_id: int | None = None  # CartItem id; None in a guest quote

    @property
    def unit_price(self):
        return self.product.price

    @property
    def line_total(self):
        return (self.product.price * self.quantity).quantize(CENT)

    @property
    def status(self):
        if not self.product.is_active:
            return LineStatus.UNAVAILABLE
        if self.quantity > self.available:
            return LineStatus.INSUFFICIENT_STOCK
        return LineStatus.OK


@dataclass
class PricedCart:
    lines: list[CartLine]
    # Guest quote only: ids that are unknown or no longer sold.
    unavailable_product_ids: list[int] = field(default_factory=list)

    @property
    def subtotal(self):
        """Merchandise total of the lines that can still be bought (before delivery)."""
        total = sum((line.line_total for line in self.lines if line.status != LineStatus.UNAVAILABLE), Decimal("0"))
        return total.quantize(CENT)

    @property
    def item_count(self):
        return sum(line.quantity for line in self.lines if line.status != LineStatus.UNAVAILABLE)

    @property
    def can_checkout(self):
        return bool(self.lines) and all(line.status == LineStatus.OK for line in self.lines)


@dataclass
class MergeAdjustment:
    """A guest line that could not be merged in full."""

    product_id: int
    name: str | None
    code: str  # ProductUnavailable.code or QuantityExceedsStock.code
    requested: int
    added: int
    available: int

    def as_dict(self):
        return {
            "product_id": self.product_id,
            "name": self.name,
            "code": self.code,
            "requested": self.requested,
            "added": self.added,
            "available": self.available,
        }


# --- Helpers --------------------------------------------------------------------


def normalise_items(items):
    """[{product_id, quantity}, ...] -> {product_id: quantity}, adding up repeated products."""
    lines = {}
    for item in items:
        lines[item["product_id"]] = lines.get(item["product_id"], 0) + item["quantity"]
    return lines


def _products(product_ids):
    return Product.objects.filter(pk__in=product_ids).with_relations().order_by("pk")


def _locked_cart(user):
    """The customer's cart, created when missing and locked until the transaction ends."""
    try:
        with transaction.atomic():
            Cart.objects.get_or_create(user=user)
    except IntegrityError:
        pass  # created at the same moment by a parallel request
    return Cart.objects.select_for_update().get(user=user)


def available_to(user, product_ids):
    """{product_id: units this customer can buy} = physical stock minus what others have reserved."""
    product_ids = list(product_ids)
    own = dict(
        StockReservation.objects.filter(
            product_id__in=product_ids,
            status=StockReservation.Status.ACTIVE,
            order__user=user,
            order__status=Order.Status.NEW,
        )
        .values_list("product_id")
        .annotate(total=Sum("quantity"))
    )
    reserved = reserved_quantities(product_ids)
    stock = dict(Product.objects.filter(pk__in=product_ids).values_list("pk", "stock_quantity"))
    return {pk: max(0, units - reserved.get(pk, 0) + own.get(pk, 0)) for pk, units in stock.items()}


def _check_quantity(user, product, quantity):
    if quantity > MAX_LINE_QUANTITY:
        raise LineQuantityTooHigh()
    available = available_to(user, [product.pk]).get(product.pk, 0)
    if quantity > available:
        raise QuantityExceedsStock(product, quantity, available)


def _active_product(product_id):
    product = Product.objects.filter(pk=product_id, is_active=True).first()
    if product is None:
        raise ProductUnavailable(product_id)
    return product


# --- Guest quote ----------------------------------------------------------------


def quote(items):
    """
    Prices a guest cart. Unknown and inactive products are left out and listed in
    `unavailable_product_ids`; quantities above the stock are kept but flagged.
    """
    wanted = normalise_items(items)
    position = {product_id: index for index, product_id in enumerate(wanted)}
    # Same order as the guest cart in the browser.
    products = sorted((p for p in _products(wanted) if p.is_active), key=lambda p: position[p.pk])
    available = available_quantities([p.pk for p in products])
    lines = [CartLine(product=p, quantity=wanted[p.pk], available=available.get(p.pk, 0)) for p in products]
    found = {p.pk for p in products}
    return PricedCart(lines=lines, unavailable_product_ids=sorted(set(wanted) - found))


# --- Customer cart --------------------------------------------------------------


def get_cart(user):
    """The customer's saved cart, priced now. A customer without a cart gets an empty one."""
    items = list(
        CartItem.objects.filter(cart__user=user)
        .select_related("product__category", "product__collection")
        .prefetch_related("product__images")
    )
    available = available_to(user, [item.product_id for item in items])
    lines = [
        CartLine(product=item.product, quantity=item.quantity, available=available.get(item.product_id, 0), item_id=item.pk)
        for item in items
    ]
    return PricedCart(lines=lines)


@transaction.atomic
def add_item(user, product_id, quantity):
    """Adds `quantity` units (on top of what is already in the cart)."""
    product = _active_product(product_id)
    cart = _locked_cart(user)
    item = cart.items.filter(product=product).first()
    new_quantity = quantity + (item.quantity if item else 0)
    _check_quantity(user, product, new_quantity)
    if item:
        item.quantity = new_quantity
        item.save(update_fields=["quantity", "updated_at"])
    else:
        cart.items.create(product=product, quantity=new_quantity)


@transaction.atomic
def set_quantity(user, item_id, quantity):
    """Sets the quantity of one of the customer's lines. Raises CartItem.DoesNotExist for another customer's line."""
    cart = _locked_cart(user)
    item = cart.items.select_related("product").get(pk=item_id)
    if not item.product.is_active:
        raise ProductUnavailable(item.product_id)
    _check_quantity(user, item.product, quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])


@transaction.atomic
def remove_item(user, item_id):
    """Removes one of the customer's lines. Raises CartItem.DoesNotExist for another customer's line."""
    cart = _locked_cart(user)
    cart.items.get(pk=item_id).delete()


@transaction.atomic
def merge_guest_cart(user, merge_id, items):
    """
    Moves a guest cart into the customer's cart at login, in one transaction.

    Quantities are added to existing lines, but never above the available stock
    or MAX_LINE_QUANTITY; every line that could not be merged in full is reported.
    Returns (already_merged, adjustments). A retried request with the same
    merge_id changes nothing and returns already_merged=True.
    """
    cart = _locked_cart(user)
    if cart.last_merge_id == merge_id:
        return True, []

    wanted = normalise_items(items)
    products = {p.pk: p for p in _products(wanted) if p.is_active}
    available = available_to(user, products)
    existing = {item.product_id: item for item in cart.items.all()}
    adjustments = []

    for product_id, requested in wanted.items():
        product = products.get(product_id)
        if product is None:
            adjustments.append(MergeAdjustment(product_id, None, ProductUnavailable.code, requested, 0, 0))
            continue

        item = existing.get(product_id)
        current = item.quantity if item else 0
        limit = min(available.get(product_id, 0), MAX_LINE_QUANTITY)
        added = max(0, min(requested, limit - current))
        if added < requested:
            adjustments.append(
                MergeAdjustment(product_id, product.name, QuantityExceedsStock.code, requested, added, available.get(product_id, 0))
            )
        if added == 0:
            continue
        if item:
            item.quantity = current + added
            item.save(update_fields=["quantity", "updated_at"])
        else:
            cart.items.create(product=product, quantity=added)

    cart.last_merge_id = merge_id
    cart.save(update_fields=["last_merge_id", "updated_at"])
    return False, adjustments
