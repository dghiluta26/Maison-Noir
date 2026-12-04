"""
Order API serializers. Requests carry only the ids of the chosen address and
delivery method and the text of a discount code; every amount in a response is calculated by apps.orders.checkout.
"""
from rest_framework import serializers

from apps.cart.serializers import cart_data
from apps.cart.services import PricedCart
from apps.catalog.serializers import ProductSummarySerializer
from apps.delivery.serializers import DeliveryMethodSerializer
from apps.payments.models import Payment

from . import lifecycle
from .models import Order, OrderItem


class QuoteInputSerializer(serializers.Serializer):
    """Body of POST /orders/quote/."""

    delivery_method_id = serializers.IntegerField(min_value=1)
    # Optional; empty or null is the same as no code.
    discount_code = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=50)

    def validate_discount_code(self, value):
        return value or ""


class OrderInputSerializer(QuoteInputSerializer):
    """Body of POST /orders/."""

    address_id = serializers.IntegerField(min_value=1)


class OrderItemSerializer(serializers.ModelSerializer):
    """Name, SKU and prices are the snapshots; only the link and image come from the current product."""

    product_slug = serializers.SerializerMethodField()
    primary_image = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ["id", "product_name", "sku", "unit_price", "quantity", "line_total", "product_slug", "primary_image"]

    def get_product_slug(self, item):
        """Null when the product is no longer sold (its page does not exist)."""
        return item.product.slug if item.product.is_active else None

    def get_primary_image(self, item):
        return ProductSummarySerializer(item.product, context=self.context).data["primary_image"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    # The saved text; empty when no code was used.
    discount_code = serializers.CharField(source="discount_code_text", read_only=True)

    class Meta:
        model = Order
        fields = [
            "number",
            "status",
            "payment_status",
            "customer_email",
            "delivery_method_name",
            "shipping_full_name",
            "shipping_phone",
            "shipping_street",
            "shipping_street_line2",
            "shipping_city",
            "shipping_county",
            "shipping_postal_code",
            "shipping_country",
            "items",
            "subtotal",
            "discount_code",
            "discount_total",
            "delivery_cost",
            "total",
            "currency",
            "created_at",
        ]
        read_only_fields = fields


class OrderRefundSerializer(serializers.ModelSerializer):
    """Refund of one payment, without Stripe's ids."""

    status = serializers.CharField(source="refund_status", read_only=True)

    class Meta:
        model = Payment
        fields = ["id", "amount", "currency", "status", "paid_at", "refunded_at"]
        read_only_fields = fields


class CustomerOrderSerializer(OrderSerializer):
    """The customer's own order, with the dates of its timeline and its refunds."""

    refunds = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()

    class Meta(OrderSerializer.Meta):
        fields = [
            *OrderSerializer.Meta.fields,
            "paid_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "refunds",
            "can_cancel",
        ]
        read_only_fields = fields

    def get_can_cancel(self, order):
        """Until the order is shipped; a paid order is then refunded in full."""
        return Order.Status.CANCELLED in lifecycle.allowed_transitions(order)

    def get_refunds(self, order):
        # Read from the payments: a late payment is refunded while its order stays unpaid.
        # Filtered here, because the payments are already loaded for the whole list.
        payments = [
            payment for payment in order.payments.all() if payment.refund_status != Payment.RefundStatus.NONE
        ]
        return OrderRefundSerializer(payments, many=True).data


def quote_data(quote, request):
    """JSON body for a CheckoutQuote; `items` has the same shape as in the cart API."""
    cart = cart_data(PricedCart(lines=quote.lines), request)
    return {
        "items": cart["items"],
        "item_count": cart["item_count"],
        "delivery_method": DeliveryMethodSerializer(quote.delivery_method).data,
        "discount_code": quote.discount_code.code if quote.discount_code else "",
        "subtotal": f"{quote.subtotal:.2f}",
        "discount_total": f"{quote.discount_total:.2f}",
        "delivery_cost": f"{quote.delivery_cost:.2f}",
        "total": f"{quote.total:.2f}",
        "currency": "RON",
    }
