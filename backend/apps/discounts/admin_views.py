"""
Discount codes (spec B5). Access: visitor -> 401, customer -> 403, admin -> 2xx.

GET    /api/admin/discount-codes/        paginated, newest first; ?is_active= ?type= ?search=
POST   /api/admin/discount-codes/
GET    /api/admin/discount-codes/{id}/
PATCH  /api/admin/discount-codes/{id}/   everything but the code itself
DELETE /api/admin/discount-codes/{id}/   only a code no order ever had (409 protected); deactivate it instead
"""
from django.db import transaction
from django.db.models import ProtectedError
from rest_framework import filters, status, viewsets
from rest_framework.response import Response

from apps.catalog.pagination import AdminPagination
from apps.users.permissions import IsAdminRole

from .models import DiscountCode
from .serializers import AdminDiscountCodeSerializer, AdminDiscountFilterSerializer
from .services import with_use_counts


class AdminDiscountCodeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdminRole]
    pagination_class = AdminPagination
    serializer_class = AdminDiscountCodeSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filter_backends = [filters.SearchFilter]
    search_fields = ["code"]

    def get_queryset(self):
        queryset = with_use_counts(DiscountCode.objects.all())
        if self.action != "list":
            return queryset
        params = AdminDiscountFilterSerializer(
            data={name: value for name, value in self.request.query_params.items() if value}
        )
        params.is_valid(raise_exception=True)
        chosen = params.validated_data
        if "is_active" in chosen:
            queryset = queryset.filter(is_active=chosen["is_active"] == "true")
        if "type" in chosen:
            queryset = queryset.filter(type=chosen["type"])
        return queryset

    def perform_create(self, serializer):
        code = serializer.save()
        code.used_count = code.held_count = 0

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        # Locked first, so no checkout takes a use while max_uses is being lowered.
        code = self.get_object()
        DiscountCode.objects.select_for_update(no_key=True).get(pk=code.pk)
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        try:
            self.get_object().delete()
        except ProtectedError:
            detail = "This code was used by an order and cannot be deleted. Deactivate it instead."
            return Response({"code": "protected", "detail": detail}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)
