from rest_framework import serializers

from .models import DeliveryMethod


class DeliveryMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryMethod
        fields = [
            "id",
            "code",
            "name",
            "cost",
            "estimated_days_min",
            "estimated_days_max",
            "free_shipping_threshold",
        ]
