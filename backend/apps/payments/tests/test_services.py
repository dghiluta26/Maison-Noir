"""Payment service with a fake Stripe (spec A6, A7; task 2.4). Nothing reaches the network."""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
import stripe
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


class FakeSessions:
    """Behaves like client.v1.checkout.sessions, including idempotency keys."""

    def __init__(self):
        self.sessions = {}
        self.by_key = {}
        self.created_params = []
        self.create_error = None
        self.retrieve_error = None
        self.before_create_returns = None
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
            number = len(self.sessions) + 1
            session = SimpleNamespace(id=f"cs_fake_{number}", client_secret=f"cs_fake_{number}_secret", status="open")
            self.by_key[key] = self.sessions[session.id] = session
            self.created_params.append(params)
        if self.before_create_returns:
            self.before_create_returns()
        return self.by_key[key]

    def retrieve(self, session_id):
        self._check_no_transaction()
        if self.retrieve_error:
            raise self.retrieve_error
        return self.sessions[session_id]

    def expire(self, session_id):
        self._check_no_transaction()
        session = self.sessions[session_id]
        if session.status != "open":
            raise stripe.InvalidRequestError("not open", param=None)
        session.status = "expired"
        return session


@pytest.fixture
def fake(monkeypatch):
    sessions = FakeSessions()
    client = SimpleNamespace(v1=SimpleNamespace(checkout=SimpleNamespace(sessions=sessions)))
    monkeypatch.setattr(services, "get_client", lambda: client)
    return sessions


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


def test_opens_a_session_and_reserves_stock(fake, new_order, perfume):
    order = new_order()

    secret = pay(order)

    payment = order.payments.get()
    assert secret == "cs_fake_1_secret"
    assert payment.stripe_checkout_session_id == "cs_fake_1"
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
    price = params["line_items"][0]["price_data"]
    assert price["unit_amount"] == 120500
    assert price["currency"] == "ron"
    assert params["allowed_payment_method_types"] == ["card"]
    assert params["ui_mode"] == "elements"
    assert params["payment_intent_data"]["metadata"] == params["metadata"]
    assert params["metadata"]["order_number"] == order.number
    assert params["return_url"].endswith(f"/checkout/confirmation/{order.number}")


def test_session_never_outlives_the_reservation(fake, new_order, settings):
    settings.STOCK_RESERVATION_MINUTES = 5
    order = new_order()

    pay(order)

    expires_at = fake.created_params[0]["expires_at"]
    assert order.reservations.get().expires_at.timestamp() >= expires_at
    assert expires_at - timezone.now().timestamp() > 30 * 60


def test_repeated_call_returns_the_same_session(fake, new_order):
    order = new_order()

    assert pay(order) == pay(order)
    assert len(fake.sessions) == 1
    assert order.payments.count() == 1
    assert active_reservations(order) == 1


def test_parallel_request_shares_the_session(fake, new_order):
    order = new_order()
    secrets = []

    def second_request():
        fake.before_create_returns = None
        secrets.append(pay(order))

    fake.before_create_returns = second_request
    secrets.append(pay(order))

    assert len(set(secrets)) == 1
    assert len(fake.sessions) == 1


def test_expired_session_is_replaced(fake, new_order):
    order = new_order()
    pay(order)
    fake.sessions["cs_fake_1"].status = "expired"

    assert pay(order) == "cs_fake_2_secret"
    assert sorted(order.payments.values_list("status", flat=True)) == ["expired", "pending"]
    assert active_reservations(order) == 1


def test_completed_session_is_not_paid_again(fake, new_order):
    order = new_order()
    pay(order)
    fake.sessions["cs_fake_1"].status = "complete"

    with pytest.raises(services.PaymentProcessing):
        pay(order)
    assert len(fake.sessions) == 1
    assert active_reservations(order) == 1


@pytest.mark.parametrize("state", ["paid", "cancelled"])
def test_paid_or_cancelled_order_cannot_be_paid(fake, new_order, state):
    order = new_order()
    if state == "paid":
        lifecycle.mark_paid(order)
    else:
        lifecycle.cancel_unpaid_order(order)

    with pytest.raises(services.OrderNotPayable):
        pay(order)
    assert not fake.sessions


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
    assert not fake.sessions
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


def test_unreachable_stripe_keeps_an_open_session_reserved(fake, new_order):
    order = new_order()
    pay(order)
    fake.retrieve_error = stripe.APIConnectionError("no network")

    with pytest.raises(services.PaymentUnavailable):
        pay(order)
    assert order.payments.get().status == Payment.Status.PENDING
    assert active_reservations(order) == 1


def test_order_cancelled_while_stripe_answers_leaves_no_open_session(fake, new_order):
    order = new_order()
    fake.before_create_returns = lambda: lifecycle.cancel_unpaid_order(order)

    with pytest.raises(services.PaymentUnavailable):
        pay(order)
    assert fake.sessions["cs_fake_1"].status == "expired"
    assert order.payments.get().stripe_checkout_session_id is None


def test_interrupted_attempt_is_replaced(fake, new_order):
    order = new_order()
    payment = Payment.objects.create(order=order, amount=order.total)
    Payment.objects.filter(pk=payment.pk).update(created_at=timezone.now() - timedelta(minutes=6))

    pay(order)

    payment.refresh_from_db()
    assert payment.status == Payment.Status.FAILED
    assert order.payments.filter(status=Payment.Status.PENDING).count() == 1


def test_paying_a_new_order_closes_the_earlier_one(fake, new_order):
    """The earlier order held both units; its session is expired before the new one reserves."""
    earlier, later = new_order(quantity=2), new_order(quantity=1)
    pay(earlier)

    assert pay(later) == "cs_fake_2_secret"

    assert fake.sessions["cs_fake_1"].status == "expired"
    assert earlier.payments.get().status == Payment.Status.EXPIRED
    assert active_reservations(earlier) == 0
    assert active_reservations(later) == 1
    earlier.refresh_from_db()
    assert earlier.status == Order.Status.NEW


def test_earlier_order_already_paid_at_stripe_is_left_for_the_webhook(fake, new_order):
    earlier, later = new_order(), new_order()
    pay(earlier)
    fake.sessions["cs_fake_1"].status = "complete"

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

    assert fake.sessions["cs_fake_1"].status == "open"
    assert active_reservations(theirs) == 1


def test_without_a_key_nothing_is_reserved(new_order):
    order = new_order()

    with pytest.raises(PaymentsNotConfigured):
        pay(order)
    assert not order.payments.exists()
    assert not order.reservations.exists()
