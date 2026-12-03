"""Write serializers for the admin catalogue API (task 3.2; contract: docs/api/admin.md)."""
from pathlib import Path

from django.db.models import Count, Q
from django.utils.text import slugify
from PIL import Image
from rest_framework import serializers

from apps.users.models import User

from .models import Category, Collection, Product, ProductImage

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def validate_image_upload(file):
    """JPEG, PNG or WebP, at most 5 MB, and really an image (checked by Pillow)."""
    # The name decides the type the file is later served as.
    if Path(file.name).suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
        raise serializers.ValidationError("The file name must end in .jpg, .jpeg, .png or .webp.")
    if file.size > MAX_IMAGE_BYTES:
        raise serializers.ValidationError("The image must be at most 5 MB.")
    try:
        file.seek(0)
        with Image.open(file) as image:
            image_format = image.format
            image.verify()
    except Exception:
        raise serializers.ValidationError("Upload a valid JPEG, PNG or WebP image.")
    finally:
        file.seek(0)
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise serializers.ValidationError("Only JPEG, PNG and WebP images are accepted.")
    return file


class SlugFromNameSerializerMixin:
    """Fills an empty slug from the name and reports a duplicate as a field error."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        model = self.Meta.model
        if "slug" in attrs and not attrs["slug"]:
            del attrs["slug"]  # blank on update: keep the current slug; on create: generated below
        name = attrs.get("name", getattr(self.instance, "name", ""))
        slug = attrs.get("slug") or (None if self.instance else slugify(name))
        if slug:
            clash = model.objects.filter(slug=slug)
            if self.instance is not None:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({"slug": [f"Another item already uses the slug “{slug}”."]})
            attrs["slug"] = slug
        return attrs


# --- Products -----------------------------------------------------------------


class AdminProductWriteSerializer(SlugFromNameSerializerMixin, serializers.ModelSerializer):
    """
    Create/update a product. `category` and `collection` are given by slug.
    On update, `stock_quantity` goes through the inventory service (never below reserved units).
    """

    category = serializers.SlugRelatedField(slug_field="slug", queryset=Category.objects.all())
    collection = serializers.SlugRelatedField(slug_field="slug", queryset=Collection.objects.all())
    slug = serializers.SlugField(max_length=220, required=False, allow_blank=True)

    class Meta:
        model = Product
        fields = [
            "sku",
            "name",
            "slug",
            "category",
            "collection",
            "price",
            "stock_quantity",
            "is_active",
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
        ]
        extra_kwargs = {"price": {"min_value": 0}, "stock_quantity": {"min_value": 0}}

    def validate_sku(self, value):
        return value.strip().upper()


class AdminProductImageSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(validators=[validate_image_upload])

    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "is_primary", "sort_order"]


class AdminProductImageUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image", "alt_text", "is_primary", "sort_order"]
        read_only_fields = ["id", "image"]


# --- Categories and collections -----------------------------------------------


class AdminCategorySerializer(SlugFromNameSerializerMixin, serializers.ModelSerializer):
    slug = serializers.SlugField(max_length=120, required=False, allow_blank=True)
    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "sort_order", "product_count", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminCollectionSerializer(SlugFromNameSerializerMixin, serializers.ModelSerializer):
    slug = serializers.SlugField(max_length=170, required=False, allow_blank=True)
    image = serializers.ImageField(required=False, allow_null=True, validators=[validate_image_upload])
    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Collection
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "tagline",
            "story",
            "image",
            "launch_year",
            "sort_order",
            "product_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {"launch_year": {"min_value": 2000, "max_value": 2100}}


# --- Customers (read-only, minimal personal data) -------------------------------


def customers_with_counts():
    return User.objects.filter(role=User.Role.CUSTOMER).annotate(
        order_count=Count("orders", distinct=True),
        paid_order_count=Count("orders", filter=Q(orders__payment_status="paid"), distinct=True),
        address_count=Count("addresses", distinct=True),
    )


class AdminCustomerSerializer(serializers.ModelSerializer):
    order_count = serializers.IntegerField(read_only=True)
    paid_order_count = serializers.IntegerField(read_only=True)
    address_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "is_active",
            "date_joined",
            "last_login",
            "order_count",
            "paid_order_count",
            "address_count",
        ]
        read_only_fields = fields
