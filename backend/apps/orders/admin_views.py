"""
Admin-only order API (spec A9; A10: blocked on the server for regular users).
Access: visitor -> 401, customer -> 403, admin -> 2xx.

GET  /api/admin/orders/                   paginated, newest first; ?status= ?payment_status= ?search=
GET  /api/admin/orders/{number}/          totals, items, payments, refund state, allowed transitions
POST /api/admin/orders/{number}/status/   {"status": "shipped" | "delivered" | "cancelled"}

Rules
- The status changes only through the order lifecycle; prices and addresses never change.
- Nobody can set Paid by hand: only the verified Stripe webhook does (409 invalid_transition).
- Cancelling a paid order refunds it in full. Repeating the cancellation is safe, and is
  how a pending or failed refund is tried again.
"""
from django.db.models import Sum
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.catalog.pagination import AdminPagination
from apps.payments.refunds import RefundNotPossible, RefundUnavailable
from apps.payments.services import PaymentProcessing, PaymentUnavailable
from apps.payments.stripe_client import PaymentsNotConfigured
from apps.users.permissions import IsAdminRole

from . import lifecycle
from .admin_serializers import (
    AdminOrderFilterSerializer,
    AdminOrderListSerializer,
    AdminOrderSerializer,
    OrderStatusInputSerializer,
)
from .cancellation import Outcome, cancel_order
from .models import Order


def _error(code, detail, status_code):
    return Response({"code": code, "detail": detail}, status=status_code)


class AdminOrderViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAdminRole]  # uses the default JWT authentication
    pagination_class = AdminPagination
    lookup_field = "number"
    filter_backends = [filters.SearchFilter]
    search_fields = ["number", "customer_email", "shipping_full_name"]

    def get_queryset(self):
        if self.action != "list":
            return Order.objects.select_related("user").prefetch_related(
                "payments", "items__product__category", "items__product__collection", "items__product__images"
            )
        params = AdminOrderFilterSerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        # Counting the items drops the model's default ordering.
        return (
            Order.objects.filter(**params.validated_data)
            .annotate(item_count=Sum("items__quantity", default=0))
            .order_by("-created_at", "-id")
        )

    def get_serializer_class(self):
        return AdminOrderListSerializer if self.action == "list" else AdminOrderSerializer

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, number=None):
        """Returns the order and the `outcome` of the change; "unchanged" when it already had taken effect."""
        serializer = OrderStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = self.get_object()
        try:
            outcome = _apply_status(order, serializer.validated_data["status"])
        except lifecycle.InvalidTransition as error:
            return Response(error.as_dict(), status=status.HTTP_409_CONFLICT)
        except (PaymentProcessing, RefundNotPossible) as error:
            return _error(error.code, str(error), status.HTTP_409_CONFLICT)
        except (PaymentUnavailable, RefundUnavailable) as error:
            detail = "Stripe did not answer, so the cancellation is not finished. Please try again."
            return _error(error.code, detail, status.HTTP_503_SERVICE_UNAVAILABLE)
        except PaymentsNotConfigured as error:
            detail = "Stripe is not configured on the server, so the order cannot be cancelled."
            return _error(error.code, detail, status.HTTP_503_SERVICE_UNAVAILABLE)
        if outcome == Outcome.REFUND_FAILED:
            detail = "Stripe could not refund the payment. The order is still Paid; you can try again."
            return _error(str(outcome), detail, status.HTTP_409_CONFLICT)

        order = self.get_queryset().get(pk=order.pk)
        return Response({"outcome": str(outcome), "order": self.get_serializer(order).data})


def _apply_status(order, new_status):
    if new_status == Order.Status.CANCELLED:
        return cancel_order(order)
    if new_status == Order.Status.SHIPPED:
        changed = lifecycle.mark_shipped(order)
    elif new_status == Order.Status.DELIVERED:
        changed = lifecycle.mark_delivered(order)
    else:
        raise lifecycle.InvalidTransition(order, f"set it to {Order.Status(new_status).label}")
    if changed:
        return new_status
    order.refresh_from_db()
    if order.status != new_status:  # for example Shipped requested for a delivered order
        raise lifecycle.InvalidTransition(order, f"set it to {Order.Status(new_status).label}")
    return Outcome.UNCHANGED
