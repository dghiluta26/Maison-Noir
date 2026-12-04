"""Payment service with a fake Stripe (spec A6, A7; task 2.4). Nothing reaches the network."""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
import stripe
from django.core.management import CommandError, call_command
from django.db import connection
from django.utils import timezone

from apps.catalog.models import Product
from apps.inventory.models import StockReservation
from apps.inventory.services import InsufficientStock, available_quantity
from apps.orders import lifecycle
from apps.orders.models import Order, OrderItem
from apps.payments import services
from apps.payments.models import Payment
from apps.payments.stripe_client import PaymentsNotConfigured
from apps.users.models import User

pytestmark = pytest.mark.django_db


class FakeIntents:
    """Behaves like client.v1.payment_intents, including idempotency keys."""

    def __init__(self):
        self.intents = {}
        self.by_key = {}
        self.created_params = []
        self.create_error = None
        self.retrieve_error = None
        self.before_create_returns = None
        self.paid_before_cancel = False
        self.outer_atomic_blocks = len(connection.savepoint_ids)

    def _check_no_transaction(self):
        # pytest wraps the test in one transaction; a service transaction adds a savepoint.
        assert len(connection.savepoint_ids) == self.outer_atomic_blocks, "Stripe called inside a transaction"

    def create(self, params, options):
        self._check_no_transaction()
        if self.create_error:
            raise self.create_error
        key = options["idempotency_key"]
        if key not in self.by_key:
            number = len(self.intents) + 1
            intent = SimpleNamespace(
                id=f"pi_fake_{number}", client_secret=f"pi_fake_{number}_secret", status="requires_payment_method"
            )
            self.by_key[key] = self.intents[intent.id] = intent
            self.created_params.append(params)
        if self.before_create_returns:
            self.before_create_returns()
        return self.by_key[key]

    def retrieve(self, intent_id):
        self._check_no_transaction()
        if self.retrieve_error:
            raise self.retrieve_error
        return SimpleNamespace(**vars(self.intents[intent_id]))

    def cancel(self, intent_id):
        self._check_no_transaction()
        intent = self.intents[intent_id]
        if self.paid_before_cancel:
            intent.status = "succeeded"
        if intent.status not in services.OPEN_STATUSES:
            raise stripe.InvalidRequestError("cannot be cancelled", param=None)
        intent.status = "canceled"
        return intent


@pytest.fixture
def fake(monkeypatch):
    intents = FakeIntents()
    client = SimpleNamespace(v1=SimpleNamespace(payment_intents=intents))
    monkeypatch.setattr(services, "get_client", lambda: client)
    return intents


@pytest.fixture
def perfume(catalogue):
    Product.objects.filter(sku="MN-AH-P").update(stock_quantity=2)
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def new_order(make_order, perfume):
    def factory(quantity=1, **overrides):
        subtotal = Decimal("590.00") * quantity
        order = make_order(subtotal=subtotal, total=subtotal + Decimal("25.00"), **overrides)
        OrderItem.objects.create(
            order=order,
            product=perfume,
            product_name=perfume.name,
            sku=perfume.sku,
            unit_price=Decimal("590.00"),
            quantity=quantity,
            line_total=subtotal,
        )
        return order

    return factory


def pay(order):
    return services.start_payment(order.user, order.number)


def active_reservations(order):
    return order.reservations.filter(status=StockReservation.Status.ACTIVE).count()


def test_opens_an_intent_and_reserves_stock(fake, new_order, perfume):
    order = new_order()

    secret = pay(order)

    payment = order.payments.get()
    assert secret == "pi_fake_1_secret"
    assert payment.stripe_payment_intent_id == "pi_fake_1"
    assert (payment.status, payment.amount) == (Payment.Status.PENDING, order.total)
    assert active_reservations(order) == 1
    perfume.refresh_from_db()
    assert perfume.stock_quantity == 2
    order.refresh_from_db()
    assert (order.status, order.payment_status) == ("new", "unpaid")


def test_request_uses_the_order_total_in_bani_and_cards_only(fake, new_order):
    order = new_order(quantity=2)

    pay(order)

    params = fake.created_params[0]
    assert (params["amount"], params["currency"]) == (120500, "ron")
    assert params["allowed_payment_method_types"] == ["card"]
    assert params["metadata"] == {
        "order_id": str(order.pk),
        "order_number": order.number,
        "payment_id": str(order.payments.get().pk),
    }


def test_repeated_call_returns_the_same_intent(fake, new_order):
    order = new_order()

    assert pay(order) == pay(order)
    assert len(fake.intents) == 1
    assert order.payments.count() == 1
    assert active_reservations(order) == 1


def test_parallel_request_shares_the_intent(fake, new_order):
    order = new_order()
    secrets = []

    def second_request():
        fake.before_create_returns = None
        secrets.append(pay(order))

    fake.before_create_returns = second_request
    secrets.append(pay(order))

    assert len(set(secrets)) == 1
    assert len(fake.intents) == 1


def test_cancelled_intent_is_replaced(fake, new_order):
    order = new_order()
    pay(order)
    fake.intents["pi_fake_1"].status = "canceled"

    assert pay(order) == "pi_fake_2_secret"
    assert sorted(order.payments.values_list("status", flat=True)) == ["cancelled", "pending"]
    assert active_reservations(order) == 1


@pytest.mark.parametrize("status", ["processing", "succeeded"])
def test_completed_intent_is_not_paid_again(fake, new_order, status):
    order = new_order()
    pay(order)
    fake.intents["pi_fake_1"].status = status

    with pytest.raises(services.PaymentProcessing):
        pay(order)
    assert len(fake.intents) == 1
    assert active_reservations(order) == 1


def decline(order):
    """What the webhook does after payment_intent.payment_failed (2.5)."""
    order.payments.update(status=Payment.Status.FAILED)


def test_retry_after_a_declined_card_uses_the_same_intent(fake, new_order):
    order = new_order()
    secret = pay(order)
    decline(order)

    assert pay(order) == secret
    assert len(fake.intents) == 1
    assert order.payments.get().status == Payment.Status.PENDING
    assert active_reservations(order) == 1


def test_declined_payment_of_an_earlier_order_is_closed(fake, new_order):
    earlier, later = new_order(), new_order()
    pay(earlier)
    decline(earlier)

    pay(later)

    assert fake.intents["pi_fake_1"].status == "canceled"
    assert earlier.payments.get().status == Payment.Status.CANCELLED
    assert active_reservations(earlier) == 0


def test_intent_paid_just_before_cancelling_is_left_for_the_webhook(fake, new_order):
    earlier, later = new_order(), new_order()
    pay(earlier)
    fake.paid_before_cancel = True

    pay(later)

    assert earlier.payments.get().status == Payment.Status.PENDING
    assert active_reservations(earlier) == 1


@pytest.mark.parametrize("state", ["paid", "cancelled"])
def test_paid_or_cancelled_order_cannot_be_paid(fake, new_order, state):
    order = new_order()
    if state == "paid":
        lifecycle.mark_paid(order)
    else:
        lifecycle.cancel_unpaid_order(order)

    with pytest.raises(services.OrderNotPayable):
        pay(order)
    assert not fake.intents


def test_another_customers_order_is_not_found(fake, new_order):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )

    with pytest.raises(Order.DoesNotExist):
        services.start_payment(other, new_order().number)


def test_missing_stock_creates_nothing(fake, new_order):
    order = new_order(quantity=3)

    with pytest.raises(InsufficientStock):
        pay(order)
    assert not fake.intents
    assert not order.payments.exists()
    assert not order.reservations.exists()


@pytest.mark.parametrize(
    "error",
    [stripe.APIConnectionError("no network"), stripe.InvalidRequestError("bad", param=None), stripe.AuthenticationError("key")],
)
def test_stripe_failure_releases_stock_and_allows_a_retry(fake, new_order, perfume, error):
    order = new_order()
    fake.create_error = error

    with pytest.raises(services.PaymentUnavailable):
        pay(order)
    assert order.payments.get().status == Payment.Status.FAILED
    assert active_reservations(order) == 0
    assert available_quantity(perfume) == 2

    fake.create_error = None
    assert pay(order)
    assert active_reservations(order) == 1


def test_unreachable_stripe_keeps_an_open_intent_reserved(fake, new_order):
    order = new_order()
    pay(order)
    fake.retrieve_error = stripe.APIConnectionError("no network")

    with pytest.raises(services.PaymentUnavailable):
        pay(order)
    assert order.payments.get().status == Payment.Status.PENDING
    assert active_reservations(order) == 1


def test_order_cancelled_while_stripe_answers_leaves_no_open_intent(fake, new_order):
    order = new_order()
    fake.before_create_returns = lambda: lifecycle.cancel_unpaid_order(order)

    with pytest.raises(services.PaymentUnavailable):
        pay(order)
    assert fake.intents["pi_fake_1"].status == "canceled"
    assert order.payments.get().stripe_payment_intent_id is None


def test_interrupted_attempt_is_replaced(fake, new_order):
    order = new_order()
    payment = Payment.objects.create(order=order, amount=order.total)
    Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(minutes=6))

    pay(order)

    payment.refresh_from_db()
    assert payment.status == Payment.Status.FAILED
    assert order.payments.filter(status=Payment.Status.PENDING).count() == 1


def test_paying_a_new_order_closes_the_earlier_one(fake, new_order):
    """The earlier order held both units; its intent is cancelled before the new one reserves."""
    earlier, later = new_order(quantity=2), new_order(quantity=1)
    pay(earlier)

    assert pay(later) == "pi_fake_2_secret"

    assert fake.intents["pi_fake_1"].status == "canceled"
    assert earlier.payments.get().status == Payment.Status.CANCELLED
    assert active_reservations(earlier) == 0
    assert active_reservations(later) == 1
    earlier.refresh_from_db()
    assert earlier.status == Order.Status.NEW


def test_earlier_order_already_paid_at_stripe_is_left_for_the_webhook(fake, new_order):
    earlier, later = new_order(), new_order()
    pay(earlier)
    fake.intents["pi_fake_1"].status = "succeeded"

    pay(later)

    assert earlier.payments.get().status == Payment.Status.PENDING
    assert active_reservations(earlier) == 1


def test_other_customers_payments_are_untouched(fake, new_order):
    other = User.objects.create_user(
        email="radu@example.com", password="Parfum-de-nuit-26", first_name="Radu", last_name="M"
    )
    theirs, mine = new_order(user=other), new_order()
    pay(theirs)

    pay(mine)

    assert fake.intents["pi_fake_1"].status == "requires_payment_method"
    assert active_reservations(theirs) == 1


def test_without_a_key_nothing_is_reserved(new_order):
    order = new_order()

    with pytest.raises(PaymentsNotConfigured):
        pay(order)
    assert not order.payments.exists()
    assert not order.reservations.exists()


def make_overdue(order):
    order.reservations.update(expires_at=timezone.now() - timedelta(minutes=1))


def test_overdue_payment_is_cancelled_and_its_stock_released(fake, new_order, perfume):
    order = new_order(quantity=2)
    pay(order)
    make_overdue(order)

    assert services.close_overdue_payments() == services.OverdueResult(closed=1)

    assert fake.intents["pi_fake_1"].status == "canceled"
    assert order.payments.get().status == Payment.Status.CANCELLED
    assert available_quantity(perfume) == 2
    order.refresh_from_db()
    assert order.status == Order.Status.NEW
    assert services.close_overdue_payments() == services.OverdueResult()
    assert pay(order) == "pi_fake_2_secret"


def test_payment_within_the_reservation_time_is_kept(fake, new_order):
    order = new_order()
    pay(order)

    assert services.close_overdue_payments() == services.OverdueResult()
    assert active_reservations(order) == 1


def test_overdue_declined_payment_is_closed(fake, new_order):
    order = new_order()
    pay(order)
    decline(order)
    make_overdue(order)

    assert services.close_overdue_payments().closed == 1
    assert active_reservations(order) == 0


def test_overdue_interrupted_attempt_is_closed(fake, new_order):
    order = new_order()
    services._reserve_and_prepare(order)
    make_overdue(order)

    assert services.close_overdue_payments().closed == 1
    assert order.payments.get().status == Payment.Status.FAILED
    assert active_reservations(order) == 0


@pytest.mark.parametrize("status", ["processing", "succeeded"])
def test_overdue_payment_already_paid_keeps_its_stock(fake, new_order, status):
    order = new_order()
    pay(order)
    make_overdue(order)
    fake.intents["pi_fake_1"].status = status

    assert services.close_overdue_payments() == services.OverdueResult(paid=1)
    assert order.payments.get().status == Payment.Status.PENDING
    assert active_reservations(order) == 1


def test_overdue_payment_keeps_its_stock_when_stripe_is_unreachable(fake, new_order):
    order = new_order()
    pay(order)
    make_overdue(order)
    fake.retrieve_error = stripe.APIConnectionError("no network")

    assert services.close_overdue_payments() == services.OverdueResult(failed=1)
    assert active_reservations(order) == 1


def test_command_closes_overdue_payments(fake, new_order, capsys):
    order = new_order()
    pay(order)
    make_overdue(order)

    call_command("close_overdue_payments")

    assert "Closed: 1, already paid: 0, try again later: 0" in capsys.readouterr().out


def test_command_without_a_key_explains_the_problem(db):
    with pytest.raises(CommandError, match="test key"):
        call_command("close_overdue_payments")


def test_command_keeps_running_without_a_key_or_database(db, monkeypatch, capsys):
    from django.db import OperationalError

    from apps.payments.management.commands import close_overdue_payments as command

    runs = []

    def run(self):
        runs.append(1)
        if len(runs) == 1:
            raise PaymentsNotConfigured("no test key")
        if len(runs) == 2:
            raise OperationalError
        raise KeyboardInterrupt

    monkeypatch.setattr(command.Command, "run_once", run)
    monkeypatch.setattr(command, "close_old_connections", lambda: None)
    monkeypatch.setattr(command.time, "sleep", lambda seconds: None)
    call_command("close_overdue_payments", "--every", "5")

    assert len(runs) == 3
    assert "no test key" in capsys.readouterr().err
