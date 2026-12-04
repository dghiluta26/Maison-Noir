"""
Payments API (spec A6).

POST /api/payments/intent/    opens the payment of an own unpaid order
POST /api/payments/webhook/   events sent by Stripe (signature required)

Returns {"client_secret": "..."} for the card form; a repeated request returns the
same PaymentIntent. The order becomes Paid only through the signed webhook.
"""
import logging

import stripe
from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.discounts.services import DiscountError
from apps.inventory.services import InsufficientStock
from apps.orders.models import Order

from . import services, webhooks
from .serializers import PaymentIntentInputSerializer
from .stripe_client import PaymentsNotConfigured

logger = logging.getLogger(__name__)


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
        except (services.OrderNotPayable, services.PaymentProcessing, DiscountError) as error:
            return _error(error, status.HTTP_409_CONFLICT)
        except services.PaymentUnavailable as error:
            return _error(error, status.HTTP_503_SERVICE_UNAVAILABLE)
        except PaymentsNotConfigured as error:
            # The exception text is for developers, not for customers.
            return _error(error, status.HTTP_503_SERVICE_UNAVAILABLE, detail="Payments are not available at the moment.")
        return Response({"client_secret": client_secret})


class StripeWebhookView(APIView):
    """Public, because Stripe has no account here: the signature proves who is calling."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        if not settings.STRIPE_WEBHOOK_SECRET:
            logger.error("STRIPE_WEBHOOK_SECRET is missing: the Stripe event was refused.")
            return Response({"detail": "Webhook is not configured."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            # The signature covers the exact bytes that were sent, so the body is not parsed first.
            event = stripe.Webhook.construct_event(
                request.body, request.headers.get("Stripe-Signature", ""), settings.STRIPE_WEBHOOK_SECRET
            )
        except (ValueError, stripe.SignatureVerificationError):
            return Response({"detail": "Invalid signature or body."}, status=status.HTTP_400_BAD_REQUEST)
        if event.livemode:
            return Response({"detail": "Only test mode events are accepted."}, status=status.HTTP_400_BAD_REQUEST)
        # Any other error is a 500: nothing was saved and Stripe sends the event again.
        webhooks.handle_event(event)
        return Response({"received": True})


def _error(error, status_code, **extra):
    return Response({"code": error.code, "detail": str(error), **extra}, status=status_code)
