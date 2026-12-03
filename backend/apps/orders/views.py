"""
Order API (spec A5).

POST /api/orders/quote/   totals of the customer's cart with a delivery method
POST /api/orders/         creates a New / Unpaid order from the customer's cart
GET  /api/orders/         the customer's own orders, newest first
GET  /api/orders/{number}/   one own order; 404 for another customer's order

Logged-in customers only, always on their own cart and addresses. Creating an
order answers 201, or 200 with the same order when the request is repeated.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import checkout
from .models import Order
from .serializers import CustomerOrderSerializer, OrderInputSerializer, QuoteInputSerializer, quote_data


def _error_response(error):
    """Maps checkout errors to HTTP: 400 for a wrong choice, 409 when the cart cannot be ordered."""
    if isinstance(error, checkout.AddressNotFound):
        return Response({"address_id": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(error, checkout.DeliveryMethodNotFound):
        return Response({"delivery_method_id": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)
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
        except checkout.CheckoutError as error:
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
        except checkout.CheckoutError as error:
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
