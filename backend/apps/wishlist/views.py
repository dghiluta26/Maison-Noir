"""
Wishlist API (spec B7), for logged-in customers.

GET    /api/wishlist/         the customer's favourites, newest first
POST   /api/wishlist/         {product_id}: 201 saved, 200 already saved, 409 not sold
DELETE /api/wishlist/{id}/    remove a favourite

Another customer's item id returns 404.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cart.services import ProductUnavailable

from . import services
from .models import WishlistItem
from .serializers import WishlistInputSerializer, WishlistItemSerializer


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
            return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_409_CONFLICT)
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
            return Response({"detail": "Favourite not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)
