"""
Saved delivery addresses of the logged-in customer (spec A4).

GET    /api/addresses/                 list own addresses (default first)
POST   /api/addresses/                 create; the first one becomes the default
GET    /api/addresses/{id}/            one own address
PATCH  /api/addresses/{id}/            edit fields (not is_default)
DELETE /api/addresses/{id}/            delete; a deleted default is replaced
POST   /api/addresses/{id}/default/    make this the default address

Every query is limited to request.user, so another customer's address id
returns 404 (it is never revealed that it exists). Visitors get 401.
"""
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import addresses
from .address_serializers import AddressSerializer
from .models import Address


class AddressViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AddressSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None  # at most MAX_ADDRESSES_PER_USER rows
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        make_default = data.pop("make_default", False)
        serializer.instance = addresses.create_address(self.request.user, data, make_default=make_default)

    def perform_update(self, serializer):
        make_default = serializer.validated_data.pop("make_default", False)
        address = serializer.save()
        if make_default:
            addresses.set_default(address)

    def perform_destroy(self, instance):
        addresses.delete_address(instance)

    @action(detail=True, methods=["post"])
    def default(self, request, pk=None):
        address = addresses.set_default(self.get_object())
        return Response(self.get_serializer(address).data, status=status.HTTP_200_OK)
