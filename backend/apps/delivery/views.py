"""
GET /api/delivery-methods/   public list of active delivery methods (spec A5)

Costs and thresholds come from the database; the frontend only displays them.
The order total is always recalculated on the server at checkout.
"""
from rest_framework import generics
from rest_framework.permissions import AllowAny

from .models import DeliveryMethod
from .serializers import DeliveryMethodSerializer


class DeliveryMethodListView(generics.ListAPIView):
    queryset = DeliveryMethod.objects.filter(is_active=True)
    serializer_class = DeliveryMethodSerializer
    permission_classes = [AllowAny]
    authentication_classes = []  # public: ignore (possibly expired) tokens
    pagination_class = None
