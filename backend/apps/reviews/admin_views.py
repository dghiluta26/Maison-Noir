"""
Review moderation (spec B3). Access: visitor -> 401, customer -> 403, admin -> 2xx.

GET   /api/admin/reviews/        paginated, newest first; ?is_hidden= ?rating= ?product=<slug> ?search=
GET   /api/admin/reviews/{id}/
PATCH /api/admin/reviews/{id}/   {"is_hidden": true | false}; nothing else can be changed
"""
from rest_framework import filters, viewsets
from rest_framework.response import Response

from apps.catalog.pagination import AdminPagination
from apps.users.permissions import IsAdminRole

from .models import Review
from .serializers import AdminReviewFilterSerializer, AdminReviewSerializer, ReviewModerationSerializer


class AdminReviewViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdminRole]
    pagination_class = AdminPagination
    serializer_class = AdminReviewSerializer
    http_method_names = ["get", "patch", "head", "options"]
    filter_backends = [filters.SearchFilter]
    search_fields = ["product__name", "product__sku", "user__email", "user__first_name", "user__last_name", "comment"]

    def get_queryset(self):
        queryset = Review.objects.select_related("user", "product")
        if self.action != "list":
            return queryset
        serializer = AdminReviewFilterSerializer(
            data={name: value for name, value in self.request.query_params.items() if value}
        )
        serializer.is_valid(raise_exception=True)
        chosen = serializer.validated_data
        if "is_hidden" in chosen:
            queryset = queryset.filter(is_hidden=chosen["is_hidden"] == "true")
        if "rating" in chosen:
            queryset = queryset.filter(rating=chosen["rating"])
        if "product" in chosen:
            queryset = queryset.filter(product__slug=chosen["product"])
        return queryset

    def partial_update(self, request, *args, **kwargs):
        review = self.get_object()
        serializer = ReviewModerationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review.is_hidden = serializer.validated_data["is_hidden"]
        review.save(update_fields=["is_hidden", "updated_at"])
        return Response(self.get_serializer(review).data)
