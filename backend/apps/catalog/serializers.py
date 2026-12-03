"""
Catalogue API serializers.

Field names match the storefront types in frontend/src/types/catalog.ts
(snake_case, exactly as DRF serializes them). Prices are serialized as
decimal strings, e.g. "590.00", to avoid float rounding.
"""
from rest_framework import serializers

from .models import Category, Collection, Product, ProductImage


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class CategoryListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description"]


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Collection
        fields = ["id", "name", "slug"]


class CollectionListSerializer(serializers.ModelSerializer):
    # Absolute URL, or null when the collection has no picture.
    image = serializers.ImageField(read_only=True)

    class Meta:
        model = Collection
        fields = ["id", "name", "slug", "description", "tagline", "story", "image", "launch_year"]


class ProductImageSerializer(serializers.ModelSerializer):
    # Absolute URL (http://host/media/...) because the request is in the context.
    image = serializers.ImageField(read_only=True)

    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "is_primary"]


class ProductSummarySerializer(serializers.ModelSerializer):
    """Product as shown in the catalogue grid."""

    category = CategorySerializer(read_only=True)
    collection = CollectionSerializer(read_only=True)
    primary_image = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()
    stock_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "sku",
            "name",
            "slug",
            "price",
            "category",
            "collection",
            "primary_image",
            "in_stock",
            "stock_quantity",
        ]

    def get_stock_quantity(self, product):
        """Units customers can buy in the public catalogue; physical stock where they were not loaded (admin)."""
        return getattr(product, "available_units", product.stock_quantity)

    def get_in_stock(self, product):
        return self.get_stock_quantity(product) > 0

    def get_primary_image(self, product):
        image = product.primary_image
        if image is None:
            return None
        return ProductImageSerializer(image, context=self.context).data


class ProductFilterSerializer(serializers.Serializer):
    """Query parameters of the public product list (spec B1). An invalid value is refused, not ignored."""

    ORDERINGS = ["price", "-price", "created_at", "-created_at"]
    IN_STOCK, OUT_OF_STOCK = "in_stock", "out_of_stock"

    min_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    max_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    availability = serializers.ChoiceField(choices=[IN_STOCK, OUT_OF_STOCK], required=False)
    ordering = serializers.ChoiceField(choices=ORDERINGS, required=False)

    def validate(self, attrs):
        if "min_price" in attrs and "max_price" in attrs and attrs["min_price"] > attrs["max_price"]:
            raise serializers.ValidationError({"max_price": ["The maximum price is lower than the minimum price."]})
        return attrs


class ProductDetailSerializer(ProductSummarySerializer):
    """Full product as shown on its detail page."""

    images = ProductImageSerializer(many=True, read_only=True)

    class Meta(ProductSummarySerializer.Meta):
        fields = ProductSummarySerializer.Meta.fields + [
            "description",
            "tagline",
            "size",
            "burn_time",
            "includes",
            "notes_top",
            "notes_heart",
            "notes_base",
            "materials",
            "edition",
            "ritual",
            "images",
        ]


class AdminProductSerializer(ProductDetailSerializer):
    """Product as seen by administrators: also inactive products and audit dates."""

    class Meta(ProductDetailSerializer.Meta):
        fields = ProductDetailSerializer.Meta.fields + ["is_active", "created_at", "updated_at"]


# --- Public catalogue ------------------------------------------------------------


class RatingSerializer(serializers.Serializer):
    """Needs a queryset from apps.reviews.services.with_ratings."""

    rating_average = serializers.SerializerMethodField()
    review_count = serializers.IntegerField(read_only=True)

    RATING_FIELDS = ["rating_average", "review_count"]

    def get_rating_average(self, product):
        """One decimal, e.g. 4.3; null without visible reviews."""
        return None if product.rating_average is None else round(float(product.rating_average), 1)


class CatalogueProductSerializer(RatingSerializer, ProductSummarySerializer):
    class Meta(ProductSummarySerializer.Meta):
        fields = ProductSummarySerializer.Meta.fields + RatingSerializer.RATING_FIELDS


class CatalogueProductDetailSerializer(RatingSerializer, ProductDetailSerializer):
    class Meta(ProductDetailSerializer.Meta):
        fields = ProductDetailSerializer.Meta.fields + RatingSerializer.RATING_FIELDS
