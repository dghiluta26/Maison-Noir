from django.utils import timezone
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import DiscountCode, normalize_code


class CodeField(serializers.CharField):
    def to_internal_value(self, data):
        return normalize_code(super().to_internal_value(data))


class AdminDiscountCodeSerializer(serializers.ModelSerializer):
    code = CodeField(
        max_length=30,
        validators=[
            *DiscountCode._meta.get_field("code").validators[:1],
            UniqueValidator(DiscountCode.objects.all(), message="This code already exists."),
        ],
    )
    used_count = serializers.IntegerField(read_only=True)  # paid orders
    held_count = serializers.IntegerField(read_only=True)  # unpaid orders that still hold a use
    remaining_uses = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()

    class Meta:
        model = DiscountCode
        fields = [
            "id",
            "code",
            "type",
            "value",
            "expires_at",
            "max_uses",
            "is_active",
            "used_count",
            "held_count",
            "remaining_uses",
            "state",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_remaining_uses(self, code):
        return max(code.max_uses - code.used_count - code.held_count, 0)

    def get_state(self, code):
        if not code.is_active:
            return "inactive"
        if code.is_expired:
            return "expired"
        return "active" if self.get_remaining_uses(code) else "used_up"

    def validate_code(self, value):
        if self.instance and value != self.instance.code:
            raise serializers.ValidationError("The code cannot be changed. Create a new one instead.")
        return value

    def validate_expires_at(self, value):
        unchanged = self.instance and value == self.instance.expires_at
        if not unchanged and value <= timezone.now():
            raise serializers.ValidationError("Choose a date in the future.")
        return value

    def validate_max_uses(self, value):
        if self.instance and value < self.instance.used_count + self.instance.held_count:
            raise serializers.ValidationError("This is below the number of uses already taken.")
        return value

    def validate(self, attrs):
        def chosen(name):
            return attrs[name] if name in attrs else getattr(self.instance, name, None)

        if chosen("type") == DiscountCode.Type.PERCENTAGE and chosen("value") > 100:
            raise serializers.ValidationError({"value": ["A percentage is at most 100."]})
        return attrs


class AdminDiscountFilterSerializer(serializers.Serializer):
    """Query parameters of the list; an unknown value is refused instead of silently ignored."""

    is_active = serializers.ChoiceField(choices=["true", "false"], required=False)
    type = serializers.ChoiceField(choices=DiscountCode.Type.choices, required=False)
