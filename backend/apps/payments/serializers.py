from rest_framework import serializers


class PaymentIntentInputSerializer(serializers.Serializer):
    """Body of POST /payments/intent/. The amount always comes from the order in the database."""

    order_number = serializers.CharField(max_length=20)
