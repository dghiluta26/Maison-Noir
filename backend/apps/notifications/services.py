"""
Saving and sending order emails (spec B6).

    queue      called by the order lifecycle, in the transaction of the status change
    send_due   called by the worker (process_orders)

Before an email is sent, its next attempt is saved and the row is unlocked: two workers
never send the same email, no lock is held while the mail server answers, and a worker that
stops in the middle only delays the email. Stopping exactly between the mail server's answer
and the saved result is the one case in which an email is sent twice.
"""
import logging
import smtplib
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order

from .emails import build_email
from .models import Notification

logger = logging.getLogger(__name__)

Type = Notification.Type
Status = Notification.Status

# Time until the next attempt, after attempt 1, 2, ... The last one only waits for its own result.
PAUSES = [timedelta(minutes=minutes) for minutes in (1, 5, 15, 60, 60)]
MAX_ATTEMPTS = len(PAUSES)


def queue(order, notification_type):
    """Saves one email for the order; a repeated call changes nothing."""
    Notification.objects.get_or_create(order=order, type=notification_type)


@dataclass
class SendResult:
    sent: int = 0
    failed: int = 0


def send_due():
    """Sends every email whose time has come."""
    result = SendResult()
    while (notification := _claim()) is not None:
        if _send(notification):
            result.sent += 1
        else:
            result.failed += 1
    return result


def retry_failed():
    """Gives the failed emails a new series of attempts. Returns how many there were."""
    return Notification.objects.filter(status=Status.FAILED).update(
        status=Status.PENDING, attempts=0, next_attempt_at=timezone.now(), updated_at=timezone.now()
    )


@transaction.atomic
def _claim():
    """The next due email with its attempt already counted, or None. Emails of other workers are skipped."""
    now = timezone.now()
    notification = (
        Notification.objects.select_for_update(skip_locked=True)
        .filter(status=Status.PENDING, next_attempt_at__lte=now)
        .order_by("next_attempt_at", "id")
        .first()
    )
    if notification is None:
        return None
    notification.attempts += 1
    notification.next_attempt_at = now + PAUSES[min(notification.attempts, MAX_ATTEMPTS) - 1]
    notification.save(update_fields=["attempts", "next_attempt_at", "updated_at"])
    return notification


def _send(notification):
    if notification.attempts > MAX_ATTEMPTS:  # the worker stopped during the last attempt
        return _not_sent(notification, "The last attempt was interrupted.", final=True)
    order = Order.objects.prefetch_related("items").get(pk=notification.order_id)
    if order.status == Order.Status.CANCELLED and notification.type != Type.REFUNDED:
        return _not_sent(notification, "The order was cancelled before the email was sent.", final=True)
    try:
        build_email(order, notification.type).send()
    except Exception as error:  # noqa: BLE001  one email must not stop the others
        logger.warning("The %s email of order %s was not sent: %s", notification.type, order.number, _reason(error))
        return _not_sent(notification, _reason(error), final=notification.attempts >= MAX_ATTEMPTS)
    Notification.objects.filter(pk=notification.pk).update(
        status=Status.SENT, sent_at=timezone.now(), last_error="", updated_at=timezone.now()
    )
    return True


def _reason(error):
    """Short and without the server's text, which may repeat addresses or credentials."""
    if isinstance(error, smtplib.SMTPResponseException):
        return f"{type(error).__name__} {error.smtp_code}"
    return type(error).__name__


def _not_sent(notification, reason, final):
    Notification.objects.filter(pk=notification.pk, status=Status.PENDING).update(
        status=Status.FAILED if final else Status.PENDING, last_error=reason[:200], updated_at=timezone.now()
    )
    return False
