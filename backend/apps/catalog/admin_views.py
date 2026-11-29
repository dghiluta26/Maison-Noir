"""
Admin-only catalogue API (spec A9; A10: blocked on the server for regular users).
Contract: docs/api/admin.md. Access: visitor -> 401, customer -> 403, admin -> 2xx.

Products     GET/POST /api/admin/products/          GET/PATCH/DELETE /api/admin/products/{slug}/
Images       POST /api/admin/products/{slug}/images/                      (multipart upload)
             PATCH/DELETE /api/admin/products/{slug}/images/{id}/
Categories   GET/POST /api/admin/categories/        GET/PATCH/DELETE /api/admin/categories/{slug}/
Collections  GET/POST /api/admin/collections/       GET/PATCH/DELETE /api/admin/collections/{slug}/
Customers    GET /api/admin/customers/              GET /api/admin/customers/{id}/   (read-only)

Rules
- Stock edits go through apps.inventory.services.set_stock: never below units that
  customers have reserved in checkout (409 stock_below_reserved).
- A product that was ever ordered or reserved is deactivated instead of deleted
  (order history keeps pointing at it); other products are deleted with their images.
- Categories and collections that still contain products cannot be deleted (409 protected).
"""
from django.db import transaction
from django.db.models import Count, ProtectedError
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.inventory import services as inventory
from apps.users.permissions import IsAdminRole

from .admin_serializers import (
    AdminCategorySerializer,
    AdminCollectionSerializer,
    AdminCustomerSerializer,
    AdminProductImageSerializer,
    AdminProductImageUpdateSerializer,
    AdminProductWriteSerializer,
    customers_with_counts,
)
from .models import Category, Collection, Product, ProductImage
from .pagination import AdminPagination
from .serializers import AdminProductSerializer


def conflict(code, detail):
    return Response({"code": code, "detail": detail}, status=status.HTTP_409_CONFLICT)


class AdminViewSetMixin:
    permission_classes = [IsAdminRole]  # uses the default JWT authentication
    pagination_class = AdminPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]


# --- Products -----------------------------------------------------------------


class AdminProductViewSet(AdminViewSetMixin, viewsets.ModelViewSet):
    lookup_field = "slug"
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "description", "sku", "collection__name", "category__name"]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        queryset = Product.objects.with_relations()
        is_active = self.request.query_params.get("is_active")
        if self.action == "list" and is_active in ("true", "false"):
            queryset = queryset.filter(is_active=is_active == "true")
        return queryset

    def get_serializer_class(self):
        if self.action in ("create", "partial_update"):
            return AdminProductWriteSerializer
        return AdminProductSerializer

    def _read(self, product, response_status=status.HTTP_200_OK):
        product = self.get_queryset().get(pk=product.pk)
        return Response(AdminProductSerializer(product, context=self.get_serializer_context()).data, status=response_status)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        return self._read(product, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        product = self.get_object()
        serializer = self.get_serializer(product, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        new_stock = data.pop("stock_quantity", None)
        try:
            with transaction.atomic():
                if data:
                    for field, value in data.items():
                        setattr(product, field, value)
                    # Only the sent fields: never write back a stock value read before a
                    # concurrent payment changed it.
                    product.save(update_fields=[*data, "updated_at"])
                if new_stock is not None:
                    inventory.set_stock(product, new_stock)  # locked; refuses < reserved units
        except inventory.StockUpdateBelowReserved as error:
            return conflict(error.code, str(error))
        return self._read(product)

    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        if product.order_items.exists() or product.reservations.exists():
            if product.is_active:
                product.is_active = False
                product.save(update_fields=["is_active", "updated_at"])
            return Response(
                {
                    "deleted": False,
                    "deactivated": True,
                    "detail": "This product appears in orders, so it was deactivated instead of deleted.",
                },
                status=status.HTTP_200_OK,
            )
        files = [image.image for image in product.images.all()]
        product.delete()
        for file in files:
            file.delete(save=False)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # --- images ---

    @action(detail=True, methods=["post"], url_path="images", parser_classes=[MultiPartParser, FormParser])
    def upload_image(self, request, slug=None):
        product = self.get_object()
        serializer = AdminProductImageSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            Product.objects.select_for_update().filter(pk=product.pk).first()
            has_images = product.images.exists()
            make_primary = serializer.validated_data.get("is_primary", False) or not has_images
            if make_primary:
                product.images.filter(is_primary=True).update(is_primary=False)
            image = serializer.save(product=product, is_primary=make_primary)
        return Response(AdminProductImageSerializer(image, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["patch", "delete"], url_path=r"images/(?P<image_id>\d+)")
    def image_detail(self, request, slug=None, image_id=None):
        product = self.get_object()
        image = product.images.filter(pk=image_id).first()
        if image is None:
            return Response({"detail": "Image not found."}, status=status.HTTP_404_NOT_FOUND)

        if request.method == "DELETE":
            with transaction.atomic():
                was_primary = image.is_primary
                file = image.image
                image.delete()
                if was_primary:
                    replacement = product.images.order_by("sort_order", "id").first()
                    if replacement:
                        replacement.is_primary = True
                        replacement.save(update_fields=["is_primary", "updated_at"])
            file.delete(save=False)
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = AdminProductImageUpdateSerializer(image, data=request.data, partial=True, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if serializer.validated_data.get("is_primary"):
                product.images.exclude(pk=image.pk).filter(is_primary=True).update(is_primary=False)
            elif serializer.validated_data.get("is_primary") is False and image.is_primary:
                return Response(
                    {"is_primary": ["Choose another image as primary instead of unsetting this one."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            image = serializer.save()
        return Response(AdminProductImageUpdateSerializer(image, context=self.get_serializer_context()).data)


# --- Categories and collections -----------------------------------------------


class ProtectedDeleteMixin:
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance.delete()
        except ProtectedError:
            return conflict("protected", f"“{instance}” still contains products; move or delete them first.")
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminCategoryViewSet(AdminViewSetMixin, ProtectedDeleteMixin, viewsets.ModelViewSet):
    serializer_class = AdminCategorySerializer
    lookup_field = "slug"
    pagination_class = None

    def get_queryset(self):
        return Category.objects.annotate(product_count=Count("products"))


class AdminCollectionViewSet(AdminViewSetMixin, ProtectedDeleteMixin, viewsets.ModelViewSet):
    serializer_class = AdminCollectionSerializer
    lookup_field = "slug"
    pagination_class = None
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        return Collection.objects.annotate(product_count=Count("products"))

    def perform_update(self, serializer):
        old_image = serializer.instance.image if "image" in serializer.validated_data else None
        collection = serializer.save()
        if old_image and old_image.name != (collection.image.name if collection.image else None):
            old_image.delete(save=False)


# --- Customers ----------------------------------------------------------------


class AdminCustomerViewSet(AdminViewSetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminCustomerSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ["email", "first_name", "last_name"]

    def get_queryset(self):
        return customers_with_counts().order_by("-date_joined")
