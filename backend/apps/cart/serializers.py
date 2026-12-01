"""
Cart API serializers. Requests carry only product ids and quantities; every
price and total in a response is calculated by apps.cart.services.
"""
from rest_framework import serializers

from apps.catalog.serializers import ProductSummarySerializer

from .services import MAX_LINE_QUANTITY, MAX_LINES


class CartItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_LINE_QUANTITY)


class QuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_LINE_QUANTITY)


class GuestCartSerializer(serializers.Serializer):
    """Body of POST /cart/quote/."""

    items = CartItemInputSerializer(many=True, allow_empty=True, max_length=MAX_LINES)


class MergeSerializer(GuestCartSerializer):
    """Body of POST /cart/merge/: the guest cart plus the id that makes a retry safe."""

    merge_id = serializers.UUIDField()


def cart_data(priced_cart, request, include_unavailable_ids=False):
    """JSON body for a PricedCart (same shape for guest quotes and customer carts)."""
    context = {"request": request}
    data = {
        "items": [
            {
                "id": line.item_id,
                "product": ProductSummarySerializer(line.product, context=context).data,
                "quantity": line.quantity,
                "unit_price": f"{line.unit_price:.2f}",
                "line_total": f"{line.line_total:.2f}",
                "available": line.available,
                "status": line.status,
            }
            for line in priced_cart.lines
        ],
        "item_count": priced_cart.item_count,
        "subtotal": f"{priced_cart.subtotal:.2f}",
        "currency": "RON",
        "can_checkout": priced_cart.can_checkout,
    }
    if include_unavailable_ids:
        data["unavailable_product_ids"] = priced_cart.unavailable_product_ids
    return data
