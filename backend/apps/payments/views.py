"""
Payments API (spec A6).

POST /api/payments/intent/   opens the payment of an own unpaid order

Returns {"client_secret": "..."} for the card form; a repeated request returns the
same PaymentIntent. The order becomes Paid only through the signed webhook (2.5).
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.inventory.services import InsufficientStock
from apps.orders.models import Order

from . import services
from .serializers import PaymentIntentInputSerializer
from .stripe_client import PaymentsNotConfigured


class PaymentIntentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PaymentIntentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            client_secret = services.start_payment(request.user, serializer.validated_data["order_number"])
        except Order.DoesNotExist:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        except InsufficientStock as error:
            return _error(error, status.HTTP_409_CONFLICT, items=[shortage.as_dict() for shortage in error.shortages])
        except (services.OrderNotPayable, services.PaymentProcessing) as error:
            return _error(error, status.HTTP_409_CONFLICT)
        except services.PaymentUnavailable as error:
            return _error(error, status.HTTP_503_SERVICE_UNAVAILABLE)
        except PaymentsNotConfigured as error:
            # The exception text is for developers, not for customers.
            return _error(error, status.HTTP_503_SERVICE_UNAVAILABLE, detail="Payments are not available at the moment.")
        return Response({"client_secret": client_secret})


def _error(error, status_code, **extra):
    return Response({"code": error.code, "detail": str(error), **extra}, status=status_code)
