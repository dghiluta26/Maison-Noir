"""Serializers for saved delivery addresses (contract: docs/api/addresses-delivery.md)."""
import re

from rest_framework import serializers

from .models import Address

PHONE_PATTERN = re.compile(r"^\+?[0-9 ]{9,19}$")


class AddressSerializer(serializers.ModelSerializer):
    """
    `is_default` is read-only: the first address becomes the default automatically,
    and `POST /addresses/{id}/default/` (or `make_default: true` on create)
    changes it, so a customer can never end up with zero or two defaults.
    """

    make_default = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta:
        model = Address
        fields = [
            "id",
            "label",
            "full_name",
            "phone",
            "street",
            "street_line2",
            "city",
            "county",
            "postal_code",
            "country",
            "is_default",
            "make_default",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "country", "is_default", "created_at", "updated_at"]

    def validate_phone(self, value):
        phone = value.strip()
        if not PHONE_PATTERN.match(phone):
            raise serializers.ValidationError("Enter a valid phone number, e.g. +40 712 345 678.")
        return phone

    def validate_postal_code(self, value):
        code = value.strip()
        if not re.fullmatch(r"[0-9]{6}", code):
            raise serializers.ValidationError("A Romanian postal code has exactly 6 digits.")
        return code

    def validate(self, attrs):
        # Trim text fields so "  Craiova " and "Craiova" are the same address.
        for field in ("label", "full_name", "street", "street_line2", "city", "county"):
            if field in attrs:
                attrs[field] = attrs[field].strip()
        for field in ("full_name", "street", "city", "county"):
            if field in attrs and not attrs[field]:
                raise serializers.ValidationError({field: ["This field may not be blank."]})
        return attrs
