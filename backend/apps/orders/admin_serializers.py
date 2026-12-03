"""Serializers of the admin order API (spec A9). Orders are read-only: only the status action changes them."""
from rest_framework import serializers

from apps.payments.models import Payment
from apps.users.models import User

from . import lifecycle
from .models import Order
from .serializers import OrderSerializer


class AdminOrderFilterSerializer(serializers.Serializer):
    """Query parameters of the list; an unknown value is refused instead of silently ignored."""

    status = serializers.ChoiceField(choices=Order.Status.choices, required=False)
    payment_status = serializers.ChoiceField(choices=Order.PaymentStatus.choices, required=False)


class OrderStatusInputSerializer(serializers.Serializer):
    """Body of the status action. Any other field in the body is ignored."""

    status = serializers.ChoiceField(choices=Order.Status.choices)


class AdminOrderListSerializer(serializers.ModelSerializer):
    item_count = serializers.IntegerField(read_only=True)
    allowed_transitions = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "number",
            "status",
            "payment_status",
            "customer_email",
            "shipping_full_name",
            "item_count",
            "total",
            "currency",
            "created_at",
            "allowed_transitions",
        ]
        read_only_fields = fields

    def get_allowed_transitions(self, order):
        return lifecycle.allowed_transitions(order)


class AdminOrderCustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name"]
        read_only_fields = fields


class AdminOrderPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "amount",
            "currency",
            "status",
            "refund_status",
            "stripe_payment_intent_id",
            "stripe_refund_id",
            "created_at",
            "paid_at",
            "refunded_at",
        ]
        read_only_fields = fields


class AdminOrderSerializer(OrderSerializer):
    customer = AdminOrderCustomerSerializer(source="user", read_only=True)
    payments = AdminOrderPaymentSerializer(many=True, read_only=True)
    allowed_transitions = serializers.SerializerMethodField()
    can_retry_refund = serializers.SerializerMethodField()

    class Meta(OrderSerializer.Meta):
        fields = [
            *OrderSerializer.Meta.fields,
            "updated_at",
            "paid_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "customer",
            "payments",
            "allowed_transitions",
            "can_retry_refund",
        ]
        read_only_fields = fields

    def get_allowed_transitions(self, order):
        return lifecycle.allowed_transitions(order)

    def get_can_retry_refund(self, order):
        """A pending refund may be sent or checked again by repeating the cancellation."""
        return order.payment_status == Order.PaymentStatus.REFUND_PENDING
