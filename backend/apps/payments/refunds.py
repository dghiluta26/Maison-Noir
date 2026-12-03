"""
Refunds at Stripe (P2 spec A6): a late payment that cannot be fulfilled is returned in full.

The payment must already be saved as "refund pending". No database lock is held while
Stripe answers, and the idempotency key makes a repeated call return the same refund.
"""
import logging

import stripe
from django.db import transaction
from django.utils import timezone

from .models import Payment
from .stripe_client import get_client

logger = logging.getLogger(__name__)

RefundStatus = Payment.RefundStatus


def refund_payment(payment):
    """
    Sends the full refund of a "refund pending" payment to Stripe and saves the answer.
    Does nothing when it was already sent. Raises StripeError when Stripe gives no
    answer: the refund stays pending and the call can be repeated.
    """
    if payment.refund_status != RefundStatus.PENDING or payment.stripe_refund_id:
        return
    client = get_client()
    try:
        refund = client.v1.refunds.create(
            params={"payment_intent": payment.stripe_payment_intent_id},
            options={"idempotency_key": f"refund-{payment.pk}"},
        )
    except stripe.InvalidRequestError as error:
        if error.code != "charge_already_refunded":
            raise
        # Already returned, for example by hand in the Stripe dashboard.
        _save(payment, None, "succeeded")
        return
    _save(payment, refund.id, refund.status)


@transaction.atomic
def _save(payment, refund_id, stripe_status):
    current = Payment.objects.select_for_update().get(pk=payment.pk)
    if current.refund_status != RefundStatus.PENDING:
        return
    current.stripe_refund_id = refund_id
    if stripe_status == "succeeded":
        current.refund_status = RefundStatus.SUCCEEDED
        current.refunded_at = timezone.now()
    elif stripe_status in ("failed", "canceled"):
        current.refund_status = RefundStatus.FAILED
        logger.error("The refund of payment %s failed at Stripe.", current.pk)
    current.save(update_fields=["stripe_refund_id", "refund_status", "refunded_at", "updated_at"])
