from rest_framework import serializers

from apps.catalog.serializers import CatalogueProductSerializer

from .models import WishlistItem


class WishlistInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)


class WishlistItemSerializer(serializers.ModelSerializer):
    product = CatalogueProductSerializer(read_only=True)
    # False when the product is no longer sold: it has no product page.
    is_active = serializers.BooleanField(source="product.is_active", read_only=True)

    class Meta:
        model = WishlistItem
        fields = ["id", "product", "is_active", "created_at"]
