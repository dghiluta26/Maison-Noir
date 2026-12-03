"""
Product reviews API (spec B3).

GET  /api/products/{slug}/reviews/        public: visible reviews, newest first, paginated
POST /api/products/{slug}/reviews/        verified buyer: {"rating": 1-5, "comment": "..."}
GET  /api/products/{slug}/reviews/mine/   the customer's own review, and whether one can be written
"""
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product

from . import services
from .models import Review
from .serializers import OwnReviewSerializer, ReviewInputSerializer, ReviewSerializer


class ReviewPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 24


def _product(slug):
    return get_object_or_404(Product.objects.active(), slug=slug)


class ProductReviewsView(GenericAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]
    pagination_class = ReviewPagination
    serializer_class = ReviewSerializer

    def get_authenticators(self):
        # Reading is public: ignore (possibly expired) tokens, as in the catalogue.
        return [] if self.request is not None and self.request.method == "GET" else super().get_authenticators()

    def get(self, request, slug):
        page = self.paginate_queryset(services.visible_reviews(_product(slug)))
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    def post(self, request, slug):
        product = _product(slug)
        serializer = ReviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review = services.create_review(request.user, product, **serializer.validated_data)
        except services.NotVerifiedBuyer as error:
            return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_403_FORBIDDEN)
        except services.AlreadyReviewed as error:
            return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_409_CONFLICT)
        return Response(OwnReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class OwnReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, slug):
        product = _product(slug)
        review = Review.objects.filter(user=request.user, product=product).select_related("user").first()
        reason = None
        if review is not None:
            reason = services.AlreadyReviewed.code
        elif not services.is_verified_buyer(request.user, product):
            reason = services.NotVerifiedBuyer.code
        return Response(
            {
                "review": OwnReviewSerializer(review).data if review else None,
                "can_review": reason is None,
                "reason": reason,
            }
        )
