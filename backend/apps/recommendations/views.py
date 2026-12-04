"""
Recommendations API (spec B2).

GET /api/products/{slug}/recommendations/   public: similar products, at most 4
"""
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.catalog.serializers import CatalogueProductSerializer

from .services import similar_products


class RecommendationsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []  # public: ignore (possibly expired) tokens

    def get(self, request, slug):
        product = get_object_or_404(Product.objects.active(), slug=slug)
        products = similar_products(product)
        return Response(CatalogueProductSerializer(products, many=True, context={"request": request}).data)
