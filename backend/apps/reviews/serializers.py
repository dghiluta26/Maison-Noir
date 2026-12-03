from rest_framework import serializers

from apps.catalog.models import Product
from apps.users.models import User

from .models import MAX_COMMENT_LENGTH, Review


class ReviewInputSerializer(serializers.Serializer):
    """Body of POST /products/{slug}/reviews/. The author and the hidden flag are never taken from the client."""

    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=MAX_COMMENT_LENGTH, required=False, allow_blank=True, default="")


class ReviewSerializer(serializers.ModelSerializer):
    """Public review: no email, id or full name of the author."""

    author = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["id", "author", "rating", "comment", "created_at"]
        read_only_fields = fields

    def get_author(self, review):
        """For example "Ana P."."""
        first, last = review.user.first_name.strip(), review.user.last_name.strip()
        return f"{first} {last[:1].upper()}." if last else first


class OwnReviewSerializer(ReviewSerializer):
    class Meta(ReviewSerializer.Meta):
        fields = [*ReviewSerializer.Meta.fields, "is_hidden"]
        read_only_fields = fields


# --- Administration ------------------------------------------------------------


class AdminReviewFilterSerializer(serializers.Serializer):
    """Query parameters of the admin list; an invalid value is refused instead of silently ignored."""

    is_hidden = serializers.ChoiceField(choices=["true", "false"], required=False)
    rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    product = serializers.SlugField(required=False)


class ReviewModerationSerializer(serializers.Serializer):
    """Body of PATCH /admin/reviews/{id}/: moderation can only hide or show a review."""

    is_hidden = serializers.BooleanField()


class ReviewedProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "sku", "name", "slug"]
        read_only_fields = fields


class ReviewCustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name"]
        read_only_fields = fields


class AdminReviewSerializer(serializers.ModelSerializer):
    product = ReviewedProductSerializer(read_only=True)
    customer = ReviewCustomerSerializer(source="user", read_only=True)

    class Meta:
        model = Review
        fields = ["id", "product", "customer", "rating", "comment", "is_hidden", "created_at", "updated_at"]
        read_only_fields = fields
