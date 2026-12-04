"""
Wishlist API (spec B7), for logged-in customers.

GET    /api/wishlist/         the customer's favourites, newest first
POST   /api/wishlist/         {product_id}: 201 saved, 200 already saved, 409 not sold
DELETE /api/wishlist/{id}/    remove a favourite
POST   /api/wishlist/{id}/move-to-cart/   add one unit to the cart and remove the favourite;
                                          returns the cart, or 409 and the favourite stays saved

Another customer's item id returns 404.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cart.serializers import cart_data
from apps.cart.services import ProductUnavailable, get_cart
from apps.cart.views import CART_ERRORS, error_response

from . import services
from .models import WishlistItem
from .serializers import WishlistInputSerializer, WishlistItemSerializer


def _not_found():
    return Response({"detail": "Favourite not found."}, status=status.HTTP_404_NOT_FOUND)


class WishlistView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = services.wishlist_items(request.user)
        return Response(WishlistItemSerializer(items, many=True, context={"request": request}).data)

    def post(self, request):
        serializer = WishlistInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item_id, created = services.add_product(request.user, serializer.validated_data["product_id"])
        except ProductUnavailable as error:
            return error_response(error)
        item = services.wishlist_items(request.user).get(pk=item_id)
        return Response(
            WishlistItemSerializer(item, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class WishlistItemView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, item_id):
        try:
            services.remove_item(request.user, item_id)
        except WishlistItem.DoesNotExist:
            return _not_found()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WishlistMoveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, item_id):
        try:
            services.move_to_cart(request.user, item_id)
        except WishlistItem.DoesNotExist:
            return _not_found()
        except CART_ERRORS as error:
            return error_response(error)
        return Response(cart_data(get_cart(request.user), request))
