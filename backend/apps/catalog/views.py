"""
Public, read-only catalogue API.

GET /api/categories/
GET /api/collections/
GET /api/products/                 ?search=  ?category=<slug>  ?collection=<slug>  ?page=
                                   ?min_price=  ?max_price=  ?availability=in_stock|out_of_stock
                                   ?ordering=price|-price|created_at|-created_at
GET /api/products/{slug}/

Only active products are visible; an inactive or unknown slug returns 404.
The catalogue is public and ignores any Authorization header.
All filters can be combined. Stock is what can be bought: units reserved in a checkout do not count.
"""
from rest_framework import filters, viewsets
from rest_framework.permissions import AllowAny

from apps.inventory.services import with_available_units
from apps.reviews.services import with_ratings

from .models import Category, Collection, Product
from .pagination import CataloguePagination
from .serializers import (
    CatalogueProductDetailSerializer,
    CatalogueProductSerializer,
    CategoryListSerializer,
    CollectionListSerializer,
    ProductFilterSerializer,
)


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategoryListSerializer
    permission_classes = [AllowAny]
    authentication_classes = []  # public: ignore (possibly expired) tokens
    pagination_class = None
    lookup_field = "slug"


class CollectionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Collection.objects.all()
    serializer_class = CollectionListSerializer
    permission_classes = [AllowAny]
    authentication_classes = []  # public: ignore (possibly expired) tokens
    pagination_class = None
    lookup_field = "slug"


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    authentication_classes = []  # public: ignore (possibly expired) tokens
    pagination_class = CataloguePagination
    lookup_field = "slug"
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "description", "sku", "collection__name", "category__name"]

    def get_queryset(self):
        queryset = with_ratings(with_available_units(Product.objects.active().with_relations()))

        if self.action == "list":
            category = self.request.query_params.get("category")
            collection = self.request.query_params.get("collection")
            if category:
                queryset = queryset.filter(category__slug=category)
            if collection:
                queryset = queryset.filter(collection__slug=collection)
            queryset = self._filter_and_order(queryset)

        return queryset

    def _filter_and_order(self, queryset):
        # An empty value (?min_price=) is the same as no filter.
        params = {name: value for name, value in self.request.query_params.items() if value}
        serializer = ProductFilterSerializer(data=params)
        serializer.is_valid(raise_exception=True)
        chosen = serializer.validated_data

        if "min_price" in chosen:
            queryset = queryset.filter(price__gte=chosen["min_price"])
        if "max_price" in chosen:
            queryset = queryset.filter(price__lte=chosen["max_price"])
        if "availability" in chosen:
            in_stock = chosen["availability"] == ProductFilterSerializer.IN_STOCK
            queryset = queryset.filter(available_units__gt=0) if in_stock else queryset.filter(available_units=0)
        if "ordering" in chosen:
            ordering = chosen["ordering"]
            # Equal prices or dates keep one order, so no product is repeated or lost between pages.
            queryset = queryset.order_by(ordering, "-id" if ordering == "-created_at" else "id")
        return queryset

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CatalogueProductDetailSerializer
        return CatalogueProductSerializer
