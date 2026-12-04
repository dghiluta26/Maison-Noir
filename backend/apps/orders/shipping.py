"""
Shipping simulation (spec B6; P3 plan 4.2): a Paid order is shipped five minutes after its
payment. Delivered is set only by an administrator.

Only orders with a confirmation email are shipped, so orders paid before B6 stay as they are.
"""
import logging
from datetime import timedelta

from django.utils import timezone

from apps.notifications.models import Notification

from . import lifecycle
from .models import Order

logger = logging.getLogger(__name__)

SHIP_AFTER = timedelta(minutes=5)


def ship_due_orders():
    """Ships the orders whose time has come and returns how many were shipped. Repeating it is safe."""
    due = Order.objects.filter(
        status=Order.Status.PAID,
        payment_status=Order.PaymentStatus.PAID,
        paid_at__lte=timezone.now() - SHIP_AFTER,
        notifications__type=Notification.Type.CONFIRMATION,
    ).order_by("paid_at", "id")
    shipped = 0
    for order in list(due):
        try:
            # It locks the order and checks it again: a refund may have started meanwhile.
            shipped += lifecycle.mark_shipped(order)
        except lifecycle.InvalidTransition as error:
            logger.info("%s", error)
        except Exception:  # noqa: BLE001  one order must not stop the others
            logger.exception("Order %s could not be shipped.", order.number)
    return shipped
