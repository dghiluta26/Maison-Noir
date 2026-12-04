"""Order emails and the shipping simulation (spec B6; task 4.2). Emails stay in memory."""
import smtplib
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.core.mail import EmailMultiAlternatives
from django.core.management import CommandError, call_command
from django.db import IntegrityError, OperationalError, connection, transaction
from django.utils import timezone

from apps.catalog.models import Product
from apps.notifications import services
from apps.notifications.emails import build_email
from apps.notifications.management.commands import process_orders
from apps.notifications.models import Notification
from apps.orders import lifecycle, shipping
from apps.orders.models import Order, OrderItem
from apps.payments.models import Payment
from apps.payments.tests.test_webhooks import make_event
from apps.payments.webhooks import handle_event

pytestmark = pytest.mark.django_db


@pytest.fixture
def order(make_order, catalogue):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=10)
    product = Product.objects.get(sku="MN-AH-P")
    order = make_order()
    OrderItem.objects.create(
        order=order, product=product, product_name="After Hours <Parfum>", sku=product.sku,
        unit_price=Decimal("590.00"), quantity=1, line_total=Decimal("590.00"),
    )
    return order


@pytest.fixture
def clock(monkeypatch):
    """A clock that the test moves forward. Ask for it before the order is paid."""

    class Clock:
        def __init__(self):
            self.now = timezone.now()

        def forward(self, **time):
            self.now += timedelta(**time)

    clock = Clock()
    monkeypatch.setattr(timezone, "now", lambda: clock.now)
    return clock


@pytest.fixture
def paid(order, clock):
    lifecycle.mark_paid(order)
    Notification.objects.update(next_attempt_at=clock.now)
    return order


@pytest.fixture
def broken_mail(monkeypatch):
    """The mail server refuses everything until `broken_mail.clear()`."""
    broken = [True]
    original = EmailMultiAlternatives.send

    def send(self, fail_silently=False):
        if broken:
            raise smtplib.SMTPAuthenticationError(535, b"secret-password refused")
        return original(self, fail_silently)

    monkeypatch.setattr(EmailMultiAlternatives, "send", send)
    return broken


def types(order):
    return sorted(order.notifications.values_list("type", flat=True))


def only(order):
    return order.notifications.get()


# --- Saving ---------------------------------------------------------------------


def test_each_status_saves_one_email(order):
    for change in (lifecycle.mark_paid, lifecycle.mark_shipped, lifecycle.mark_delivered):
        change(order)
        change(order)
    assert types(order) == ["confirmation", "delivered", "shipped"]
    assert mail.outbox == []


def test_a_repeated_webhook_sends_one_confirmation(order):
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    handle_event(make_event())
    handle_event(make_event())
    handle_event(make_event(event_id="evt_2"))

    services.send_due()
    services.send_due()

    assert [email.to for email in mail.outbox] == [[order.customer_email]]


def test_a_broken_mail_server_does_not_affect_the_payment(order, broken_mail):
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    handle_event(make_event())
    services.send_due()
    order.refresh_from_db()
    assert order.status == "paid"


def test_no_email_when_the_status_change_is_undone(order):
    with pytest.raises(RuntimeError), transaction.atomic():
        lifecycle.mark_paid(order)
        raise RuntimeError
    assert not Notification.objects.exists()


def test_unpaid_and_cancelled_orders_have_no_email(order):
    lifecycle.cancel_unpaid_order(order)
    assert types(order) == []


def test_database_allows_one_email_per_type(paid):
    with pytest.raises(IntegrityError), transaction.atomic():
        Notification.objects.create(order=paid, type="confirmation")


# --- Content --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "subject", "title"),
    [
        ("confirmation", "is confirmed", "Thank you for your order"),
        ("shipped", "is on its way", "Your order is on its way"),
        ("delivered", "was delivered", "Your order has arrived"),
    ],
)
def test_email_content(order, settings, kind, subject, title):
    settings.FRONTEND_URL = "http://shop.test"
    email = build_email(order, kind)
    html, mime_type = email.alternatives[0]

    assert subject in email.subject and order.number in email.subject
    assert email.to == [order.customer_email]
    assert mime_type == "text/html"
    for body in (email.body, html):
        assert title in body
        assert order.number in body
        assert "590.00 RON" in body and "615.00 RON" in body
        assert "Str. Unirii 10" in body
        assert f"http://shop.test/account/orders/{order.number}" in body
        assert "Discount" not in body
    assert "After Hours <Parfum>" in email.body
    assert "After Hours &lt;Parfum&gt;" in html


def test_email_with_a_discount_and_free_delivery(order):
    order.discount_code_text, order.discount_total = "NOIR10", Decimal("59.00")
    order.delivery_cost, order.total = Decimal("0.00"), Decimal("531.00")
    email = build_email(order, "confirmation")
    for body in (email.body, email.alternatives[0][0]):
        assert "NOIR10" in body and "59.00 RON" in body and "Free" in body


# --- Sending --------------------------------------------------------------------


def test_sent_once(paid):
    assert services.send_due() == services.SendResult(sent=1)
    assert services.send_due() == services.SendResult()
    assert only(paid).status == "sent" and only(paid).sent_at
    assert len(mail.outbox) == 1


def test_sent_outside_any_transaction(paid, monkeypatch):
    blocks = len(connection.savepoint_ids)

    def check(order, kind):
        assert len(connection.savepoint_ids) == blocks
        return build_email(order, kind)

    monkeypatch.setattr(services, "build_email", check)
    assert services.send_due().sent == 1


def test_retry_after_a_failure(paid, clock, broken_mail):
    assert services.send_due() == services.SendResult(failed=1)
    assert services.send_due() == services.SendResult()  # not before its time

    broken_mail.clear()
    clock.forward(minutes=1)
    assert services.send_due() == services.SendResult(sent=1)
    assert only(paid).attempts == 2 and only(paid).last_error == ""


def test_gives_up_after_five_attempts_and_can_be_retried(paid, clock, broken_mail):
    for _ in range(8):
        services.send_due()
        clock.forward(hours=2)
    failed = only(paid)
    assert (failed.status, failed.attempts) == ("failed", 5)
    assert failed.last_error == "SMTPAuthenticationError 535"  # never the server's text

    broken_mail.clear()
    assert services.retry_failed() == 1
    assert services.send_due().sent == 1


def test_one_failure_does_not_stop_the_others(paid, make_order, monkeypatch):
    second = make_order(status="paid", payment_status="paid", paid_at=timezone.now())
    services.queue(second, "confirmation")

    def build(order, kind):
        if order.pk == paid.pk:
            raise ValueError("bad order")
        return build_email(order, kind)

    monkeypatch.setattr(services, "build_email", build)
    Notification.objects.update(next_attempt_at=timezone.now())
    assert services.send_due() == services.SendResult(sent=1, failed=1)


def test_a_worker_that_stopped_while_sending_only_delays_the_email(paid, clock):
    services._claim()  # and then the worker stops
    assert services.send_due() == services.SendResult()
    clock.forward(minutes=1)
    assert services.send_due() == services.SendResult(sent=1)


def test_stopped_during_the_last_attempt(paid):
    Notification.objects.update(attempts=5)
    assert services.send_due() == services.SendResult(failed=1)
    assert only(paid).status == "failed"
    assert mail.outbox == []


def test_no_confirmation_for_an_order_cancelled_meanwhile(paid):
    lifecycle.request_refund(paid)
    lifecycle.confirm_refund(paid)
    Notification.objects.update(next_attempt_at=timezone.now())
    assert services.send_due() == services.SendResult(sent=1, failed=1)
    assert paid.notifications.get(type="confirmation").status == "failed"
    assert [email.subject for email in mail.outbox] == [
        f"Your MAISON NOIR order {paid.number} was cancelled and refunded"
    ]


def test_refund_email_is_sent_once_and_only_after_the_refund(paid):
    services.send_due()
    lifecycle.request_refund(paid)
    assert types(paid) == ["confirmation"]

    lifecycle.confirm_refund(paid)
    lifecycle.confirm_refund(paid)
    Notification.objects.update(next_attempt_at=timezone.now())
    services.send_due()
    services.send_due()

    assert len(mail.outbox) == 2
    html = mail.outbox[1].alternatives[0][0]
    for body in (mail.outbox[1].body, html):
        assert "615.00 RON were refunded to your card" in body
        assert "Str. Unirii 10" not in body


def test_a_failed_refund_sends_no_email(paid):
    lifecycle.request_refund(paid)
    lifecycle.refund_failed(paid)
    assert types(paid) == ["confirmation"]


# --- Shipping simulation --------------------------------------------------------


def test_shipped_five_minutes_after_payment(paid, clock):
    clock.forward(minutes=4, seconds=59)
    assert shipping.ship_due_orders() == 0

    clock.forward(seconds=1)
    assert shipping.ship_due_orders() == 1
    assert shipping.ship_due_orders() == 0

    paid.refresh_from_db()
    assert paid.status == "shipped"
    assert types(paid) == ["confirmation", "shipped"]


def test_a_worker_started_late_ships_everything_due(paid, clock):
    clock.forward(days=3)
    assert shipping.ship_due_orders() == 1


def test_refunded_cancelled_and_unpaid_orders_never_ship(paid, make_order, clock):
    make_order()
    lifecycle.request_refund(paid)
    clock.forward(hours=1)
    assert shipping.ship_due_orders() == 0

    lifecycle.confirm_refund(paid)
    assert shipping.ship_due_orders() == 0
    assert types(paid) == ["confirmation", "refunded"]


def test_refund_requested_at_the_same_moment(paid, clock, monkeypatch):
    clock.forward(minutes=10)
    original = lifecycle.mark_shipped

    def refund_first(order):
        lifecycle.request_refund(order)
        return original(order)

    monkeypatch.setattr(lifecycle, "mark_shipped", refund_first)
    assert shipping.ship_due_orders() == 0
    paid.refresh_from_db()
    assert paid.status == "paid"


def test_failed_refund_lets_the_order_ship(paid, clock):
    lifecycle.request_refund(paid)
    lifecycle.refund_failed(paid)
    clock.forward(minutes=5)
    assert shipping.ship_due_orders() == 1


def test_orders_paid_before_the_feature_stay_paid(make_order):
    make_order(status="paid", payment_status="paid", paid_at=timezone.now() - timedelta(days=5))
    assert shipping.ship_due_orders() == 0


def test_shipped_by_the_administrator_first(paid, clock):
    lifecycle.mark_shipped(paid)
    clock.forward(minutes=10)
    assert shipping.ship_due_orders() == 0
    services.send_due()
    assert len([email for email in mail.outbox if "on its way" in email.subject]) == 1


def test_never_delivered_automatically(paid, clock):
    clock.forward(days=30)
    shipping.ship_due_orders()
    shipping.ship_due_orders()
    assert Order.objects.get(pk=paid.pk).status == "shipped"


# --- Worker command -------------------------------------------------------------


def test_command_ships_and_sends(paid, clock, capsys):
    clock.forward(minutes=6)
    call_command("process_orders")
    assert "Orders shipped: 1, emails sent: 2, not sent: 0" in capsys.readouterr().out


def test_command_retries_failed_emails(paid):
    Notification.objects.update(status="failed", attempts=5)
    call_command("process_orders", "--retry-failed")
    assert len(mail.outbox) == 1


def test_command_refuses_a_wrong_interval():
    with pytest.raises(CommandError):
        call_command("process_orders", "--every", "0")


def test_the_command_survives_a_database_error(monkeypatch):
    runs = []

    def run(self):
        runs.append(1)
        if len(runs) == 2:
            raise OperationalError
        if len(runs) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(process_orders.Command, "run_once", run)
    monkeypatch.setattr(process_orders, "close_old_connections", lambda: None)
    monkeypatch.setattr(process_orders.time, "sleep", lambda seconds: None)
    call_command("process_orders", "--every", "1")
    assert len(runs) == 3


def test_emails_can_only_go_to_the_mailtrap_sandbox():
    from config.settings import base

    assert base.EMAIL_HOST == "sandbox.smtp.mailtrap.io"
