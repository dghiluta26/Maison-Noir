"""
Order API (spec A5).

POST /api/orders/quote/   totals of the customer's cart with a delivery method
POST /api/orders/         creates a New / Unpaid order from the customer's cart

Logged-in customers only, always on their own cart and addresses. Creating an
order answers 201, or 200 with the same order when the request is repeated.
Order history and details (GET) are task 3.1.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import checkout
from .serializers import OrderInputSerializer, OrderSerializer, QuoteInputSerializer, quote_data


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


class OrderListView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = OrderInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order, created = checkout.create_order(request.user, **serializer.validated_data)
        except checkout.CheckoutError as error:
            return _error_response(error)
        return Response(
            OrderSerializer(order).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
