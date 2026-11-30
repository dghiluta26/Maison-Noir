"""
Cart API (spec A3) — contract: docs/api/cart.md.

POST   /api/cart/quote/              public: prices a guest cart (rate-limited)
GET    /api/cart/                    the customer's saved cart
POST   /api/cart/items/              add a product (quantity is added to the line)
PATCH  /api/cart/items/{id}/         set the quantity of a line
DELETE /api/cart/items/{id}/         remove a line
POST   /api/cart/merge/              merge the guest cart at login (safe to retry)

Customer routes act only on request.user's cart: another customer's line id
returns 404. Every response contains the whole cart priced by the server.
"""
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from . import services
from .models import CartItem
from .serializers import CartItemInputSerializer, GuestCartSerializer, MergeSerializer, QuantitySerializer, cart_data


class CartQuoteThrottle(AnonRateThrottle):
    """The quote is public; limit how often one visitor can call it."""

    rate = "60/min"


def _error_response(error):
    """Maps service errors to the documented HTTP responses."""
    if isinstance(error, services.QuantityExceedsStock):
        return Response(
            {"code": error.code, "detail": str(error), "items": [error.as_dict()]},
            status=status.HTTP_409_CONFLICT,
        )
    if isinstance(error, services.ProductUnavailable):
        return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_409_CONFLICT)
    if isinstance(error, services.LineQuantityTooHigh):
        return Response({"quantity": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(error, CartItem.DoesNotExist):
        return Response({"detail": "Cart item not found."}, status=status.HTTP_404_NOT_FOUND)
    raise error


CART_ERRORS = (
    services.QuantityExceedsStock,
    services.ProductUnavailable,
    services.LineQuantityTooHigh,
    CartItem.DoesNotExist,
)


class CartQuoteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []  # public: ignore (possibly expired) tokens
    throttle_classes = [CartQuoteThrottle]

    def post(self, request):
        serializer = GuestCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        priced = services.quote(serializer.validated_data["items"])
        return Response(cart_data(priced, request, include_unavailable_ids=True))


class CustomerCartView(APIView):
    """Base class: logged-in customer, responses with the whole priced cart."""

    permission_classes = [IsAuthenticated]

    def cart_response(self, status_code=status.HTTP_200_OK):
        return Response(cart_data(services.get_cart(self.request.user), self.request), status=status_code)


class CartView(CustomerCartView):
    def get(self, request):
        return self.cart_response()


class CartItemListView(CustomerCartView):
    def post(self, request):
        serializer = CartItemInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.add_item(request.user, **serializer.validated_data)
        except CART_ERRORS as error:
            return _error_response(error)
        return self.cart_response(status.HTTP_201_CREATED)


class CartItemDetailView(CustomerCartView):
    def patch(self, request, item_id):
        serializer = QuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.set_quantity(request.user, item_id, serializer.validated_data["quantity"])
        except CART_ERRORS as error:
            return _error_response(error)
        return self.cart_response()

    def delete(self, request, item_id):
        try:
            services.remove_item(request.user, item_id)
        except CART_ERRORS as error:
            return _error_response(error)
        return self.cart_response()


class CartMergeView(CustomerCartView):
    def post(self, request):
        serializer = MergeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        already_merged, adjustments = services.merge_guest_cart(
            request.user, serializer.validated_data["merge_id"], serializer.validated_data["items"]
        )
        data = cart_data(services.get_cart(request.user), request)
        data["merge"] = {
            "already_merged": already_merged,
            "adjustments": [adjustment.as_dict() for adjustment in adjustments],
        }
        return Response(data)
