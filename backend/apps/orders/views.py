"""
Order API (spec A5).

POST /api/orders/quote/   totals of the customer's cart with a delivery method
POST /api/orders/         creates a New / Unpaid order from the customer's cart
GET  /api/orders/         the customer's own orders, newest first
GET  /api/orders/{number}/   one own order; 404 for another customer's order
POST /api/orders/{number}/cancel/   cancels an own order that was not shipped; a paid one is refunded in full

Logged-in customers only, always on their own cart and addresses. Creating an
order answers 201, or 200 with the same order when the request is repeated.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.discounts.services import DiscountError
from apps.payments.refunds import RefundNotPossible, RefundUnavailable
from apps.payments.services import PaymentProcessing, PaymentUnavailable
from apps.payments.stripe_client import PaymentsNotConfigured

from . import checkout, lifecycle
from .cancellation import Outcome, cancel_order
from .models import Order
from .serializers import CustomerOrderSerializer, OrderInputSerializer, QuoteInputSerializer, quote_data


def _error_response(error):
    """Maps checkout errors to HTTP: 400 for a wrong choice, 409 when the cart cannot be ordered."""
    if isinstance(error, checkout.AddressNotFound):
        return Response({"address_id": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(error, checkout.DeliveryMethodNotFound):
        return Response({"delivery_method_id": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(error, DiscountError):
        return Response({"discount_code": [str(error)], "code": error.code}, status=status.HTTP_400_BAD_REQUEST)
    data = {"code": error.code, "detail": str(error)}
    if isinstance(error, checkout.CartNotReady):
        data["items"] = error.items()
    return Response(data, status=status.HTTP_409_CONFLICT)


class OrderQuoteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = QuoteInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            quote = checkout.quote(request.user, **serializer.validated_data)
        except (checkout.CheckoutError, DiscountError) as error:
            return _error_response(error)
        return Response(quote_data(quote, request))


def _own_orders(user):
    return Order.objects.filter(user=user).prefetch_related(
        "items__product__category", "items__product__collection", "items__product__images", "payments"
    )


class OrderListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        orders = _own_orders(request.user)
        return Response(CustomerOrderSerializer(orders, many=True, context={"request": request}).data)

    def post(self, request):
        serializer = OrderInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order, created = checkout.create_order(request.user, **serializer.validated_data)
        except (checkout.CheckoutError, DiscountError) as error:
            return _error_response(error)
        return Response(
            CustomerOrderSerializer(order, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class OrderDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, number):
        order = _own_orders(request.user).filter(number=number).first()
        if order is None:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(CustomerOrderSerializer(order, context={"request": request}).data)


class OrderCancelView(APIView):
    """
    Cancels the customer's own order and returns it with the `outcome`. The rules, the refund
    and the stock are those of the administrator's cancellation; repeating a call is safe.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, number):
        order = _own_orders(request.user).filter(number=number).first()
        if order is None:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            outcome = cancel_order(order)
        except lifecycle.InvalidTransition as error:
            return _cancel_error(error.code, "This order can no longer be cancelled.", status.HTTP_409_CONFLICT)
        except PaymentProcessing as error:
            detail = "Your payment is being confirmed. Please try again in a moment."
            return _cancel_error(error.code, detail, status.HTTP_409_CONFLICT)
        except RefundNotPossible as error:
            return _cancel_error(error.code, "This order cannot be refunded.", status.HTTP_409_CONFLICT)
        except PaymentUnavailable as error:
            detail = "The order could not be cancelled. Please try again."
            return _cancel_error(error.code, detail, status.HTTP_503_SERVICE_UNAVAILABLE)
        except RefundUnavailable as error:
            detail = "Your refund was requested, but it is not confirmed yet."
            return _cancel_error(error.code, detail, status.HTTP_503_SERVICE_UNAVAILABLE)
        except PaymentsNotConfigured as error:
            detail = "Orders cannot be cancelled at the moment."
            return _cancel_error(error.code, detail, status.HTTP_503_SERVICE_UNAVAILABLE)
        if outcome == Outcome.REFUND_FAILED:
            detail = "The refund could not be completed, so your order was not cancelled."
            return _cancel_error(str(outcome), detail, status.HTTP_409_CONFLICT)

        order = _own_orders(request.user).get(pk=order.pk)
        data = CustomerOrderSerializer(order, context={"request": request}).data
        return Response({"outcome": str(outcome), "order": data})


def _cancel_error(code, detail, status_code):
    return Response({"code": code, "detail": detail}, status=status_code)
