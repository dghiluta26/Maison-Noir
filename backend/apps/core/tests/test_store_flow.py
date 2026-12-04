"""
Whole scenarios through the API: several features working together, as in the final demo.
Stripe is fake, but its webhook events are really signed. Emails stay in memory.
"""
import json
import threading
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.core import mail
from django.core.management import call_command
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from apps.cart.models import Cart
from apps.catalog.models import Product
from apps.delivery.models import DeliveryMethod
from apps.discounts.models import DiscountCode, DiscountUse
from apps.inventory.services import available_quantity
from apps.notifications import services as notifications
from apps.notifications.models import Notification
from apps.orders import checkout, lifecycle, shipping
from apps.orders.models import Order
from apps.payments import refunds, services as payments
from apps.payments.models import Payment
from apps.payments.tests.test_refunds import FakeStripe
from apps.payments.tests.test_services import FakeIntents
from apps.payments.tests.test_webhook_api import SECRET, send, sign
from apps.payments.tests.test_webhooks import make_event
from apps.payments.webhooks import handle_event
from apps.users.models import Address, User

pytestmark = pytest.mark.django_db

PASSWORD = "Parfum-de-nuit-26"
ADDRESS = {
    "full_name": "Ana Pop",
    "phone": "0712345678",
    "street": "Str. Unirii 10",
    "city": "Craiova",
    "county": "Dolj",
    "postal_code": "200585",
}


@pytest.fixture
def intents(monkeypatch, settings):
    settings.STRIPE_WEBHOOK_SECRET = SECRET
    fake = FakeIntents()
    monkeypatch.setattr(payments, "get_client", lambda: SimpleNamespace(v1=SimpleNamespace(payment_intents=fake)))
    return fake


@pytest.fixture
def fake_refunds(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(refunds, "get_client", lambda: fake)
    return fake


@pytest.fixture
def perfume(catalogue):
    Product.objects.filter(sku="MN-AH-P").update(price=Decimal("300.00"), stock_quantity=5)
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def admin(db):
    user = User.objects.create_user(
        email="admin@example.com", password=PASSWORD, first_name="Ada", last_name="Min", role="admin"
    )
    return signed_in(user.email)


def signed_in(email):
    client = APIClient()
    response = client.post("/api/auth/login/", {"email": email, "password": PASSWORD}, format="json")
    assert response.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


def new_customer(email="ana@shop.example"):
    body = {"email": email, "password": PASSWORD, "first_name": "Ana", "last_name": "Pop"}
    assert APIClient().post("/api/auth/register/", body, format="json").status_code == 201
    return signed_in(email)


def ok(response, status=200):
    assert response.status_code == status, response.data
    return response.data


def post(client, url, body=None, status=200):
    return ok(client.post(url, body or {}, format="json"), status)


def choices(client, code="", delivery="standard"):
    """Address and delivery of an order, saving the address the first time."""
    saved = ok(client.get("/api/addresses/"))
    address = saved[0] if saved else post(client, "/api/addresses/", ADDRESS, 201)
    method = next(m for m in ok(client.get("/api/delivery-methods/")) if m["code"] == delivery)
    return {"address_id": address["id"], "delivery_method_id": method["id"], "discount_code": code}


def place_order(client, product, quantity=1, code=""):
    post(client, "/api/cart/items/", {"product_id": product.pk, "quantity": quantity}, 201)
    return post(client, "/api/orders/", choices(client, code), 201)


def stripe_event(order_number, kind="succeeded", event_id="evt_1"):
    """Sends a signed event for the order's latest intent and returns the status code."""
    payment = Payment.objects.filter(order__number=order_number).first()
    intent = {
        "id": payment.stripe_payment_intent_id,
        "object": "payment_intent",
        "amount_received": int(payment.amount * 100),
        "currency": "ron",
    }
    body = json.dumps(
        {
            "id": event_id,
            "object": "event",
            "type": f"payment_intent.{kind}",
            "created": int(timezone.now().timestamp()),
            "livemode": False,
            "data": {"object": intent},
        }
    )
    return send(body, sign(body)).status_code


def pay(client, order, event_id="evt_1"):
    assert post(client, "/api/payments/intent/", {"order_number": order["number"]})["client_secret"]
    assert stripe_event(order["number"], event_id=event_id) == 200


def stock(product):
    return Product.objects.get(pk=product.pk).stock_quantity


def status_of(client, order):
    data = ok(client.get(f"/api/orders/{order['number']}/"))
    return data["status"], data["payment_status"]


def dashboard(admin):
    data = ok(admin.get("/api/admin/dashboard/"))
    return data["revenue"], data["order_count"], data["products_sold"]


# --- Scenarios ------------------------------------------------------------------


def test_the_demo_scenario(intents, perfume, admin):
    """Registration, search, bag, discount, payment, stock, emails, fulfilment, review, statistics."""
    post(
        admin,
        "/api/admin/discount-codes/",
        {"code": "noir10", "type": "percentage", "value": "10", "expires_at": "2099-01-01T00:00:00Z", "max_uses": 1},
        201,
    )
    customer = new_customer()
    found = ok(APIClient().get("/api/products/", {"search": perfume.name}))["results"]
    assert [product["slug"] for product in found] == [perfume.slug]

    order = place_order(customer, perfume, quantity=2, code="NOIR10")
    assert (order["discount_total"], order["total"]) == ("60.00", "565.00")
    assert (order["status"], order["payment_status"]) == ("new", "unpaid")
    assert stock(perfume) == 5

    post(customer, "/api/payments/intent/", {"order_number": order["number"]})
    assert intents.created_params[0]["amount"] == 56500
    assert available_quantity(perfume) == 3
    # Only the signed event makes the order Paid.
    assert status_of(customer, order) == ("new", "unpaid")
    assert send("{}", "t=1,v1=wrong").status_code == 400

    assert [stripe_event(order["number"]) for _ in range(2)] == [200, 200]
    assert status_of(customer, order) == ("paid", "paid")
    assert stock(perfume) == 3
    assert ok(customer.get("/api/cart/"))["items"] == []

    admin_url = f"/api/admin/orders/{order['number']}/"
    assert ok(admin.get(admin_url))["allowed_transitions"] == ["shipped", "cancelled"]
    post(admin, admin_url + "status/", {"status": "shipped"})
    post(admin, admin_url + "status/", {"status": "delivered"})
    notifications.send_due()
    assert [email.subject.split(order["number"])[1].strip() for email in mail.outbox] == [
        "is confirmed",
        "is on its way",
        "was delivered",
    ]
    assert "NOIR10" in mail.outbox[0].body

    reviews = f"/api/products/{perfume.slug}/reviews/"
    stranger = new_customer("dan@shop.example")
    assert stranger.post(reviews, {"rating": 5}, format="json").status_code == 403
    post(customer, reviews, {"rating": 4, "comment": "Superb"}, 201)
    product = ok(APIClient().get(f"/api/products/{perfume.slug}/"))
    assert float(product["rating_average"]) == 4 and product["review_count"] == 1

    assert dashboard(admin) == ("565.00", 1, 2)
    code = ok(admin.get("/api/admin/discount-codes/"))["results"][0]
    assert (code["used_count"], code["state"]) == (1, "used_up")


def test_a_declined_card_then_a_successful_payment(intents, perfume):
    customer = new_customer()
    order = place_order(customer, perfume)
    secret = post(customer, "/api/payments/intent/", {"order_number": order["number"]})["client_secret"]

    assert stripe_event(order["number"], "payment_failed") == 200
    assert status_of(customer, order) == ("new", "unpaid")
    assert stock(perfume) == 5 and len(ok(customer.get("/api/cart/"))["items"]) == 1
    assert not Notification.objects.exists()

    assert post(customer, "/api/payments/intent/", {"order_number": order["number"]})["client_secret"] == secret
    assert stripe_event(order["number"], event_id="evt_2") == 200
    assert status_of(customer, order) == ("paid", "paid")
    assert stock(perfume) == 4


def test_cancelling_a_paid_order_undoes_everything_but_the_code(intents, fake_refunds, perfume, admin):
    DiscountCode.objects.create(
        code="NOIR10", type="fixed", value=50, max_uses=1, expires_at=timezone.now() + timedelta(days=1)
    )
    customer = new_customer()
    order = place_order(customer, perfume, code="NOIR10")
    pay(customer, order)
    notifications.send_due()
    assert dashboard(admin) == ("275.00", 1, 1)

    result = post(customer, f"/api/orders/{order['number']}/cancel/")
    assert result["outcome"] == "refunded"
    assert post(customer, f"/api/orders/{order['number']}/cancel/")["outcome"] == "unchanged"

    assert status_of(customer, order) == ("cancelled", "refunded")
    assert len(fake_refunds.calls) == 1
    assert stock(perfume) == 5
    assert dashboard(admin) == ("0.00", 0, 0)
    assert DiscountUse.objects.get().status == "used"
    Order.objects.update(paid_at=timezone.now() - timedelta(hours=1))
    assert shipping.ship_due_orders() == 0
    notifications.send_due()
    assert [email.subject.split(order["number"])[1].strip() for email in mail.outbox] == [
        "is confirmed",
        "was cancelled and refunded",
    ]


def test_an_abandoned_payment_gives_back_the_stock_and_the_code(intents, perfume):
    DiscountCode.objects.create(
        code="NOIR10", type="fixed", value=50, max_uses=1, expires_at=timezone.now() + timedelta(days=1)
    )
    Product.objects.filter(pk=perfume.pk).update(stock_quantity=1)
    ana, dan = new_customer(), new_customer("dan@shop.example")
    order = place_order(ana, perfume, code="NOIR10")
    post(ana, "/api/payments/intent/", {"order_number": order["number"]})
    assert dan.post("/api/cart/items/", {"product_id": perfume.pk, "quantity": 1}, format="json").status_code == 409

    Order.objects.get().reservations.update(expires_at=timezone.now())
    call_command("close_overdue_payments")

    assert available_quantity(perfume) == 1
    second = place_order(dan, perfume, code="NOIR10")
    pay(dan, second, "evt_2")
    late = ana.post("/api/payments/intent/", {"order_number": order["number"]}, format="json")
    assert late.status_code == 409
    assert status_of(ana, order) == ("new", "unpaid")
    assert stock(perfume) == 0


@pytest.mark.parametrize(
    ("price", "discount", "total"),
    [
        ("849.99", "100.00", "774.99"),  # 749.99 after the discount: delivery is paid
        ("850.00", "100.00", "750.00"),  # 750.00 after the discount: free delivery
        ("750.00", "0.01", "774.99"),
    ],
)
def test_free_delivery_limit_after_the_discount_reaches_stripe(intents, perfume, price, discount, total):
    Product.objects.filter(pk=perfume.pk).update(price=price)
    DiscountCode.objects.create(
        code="MINUS", type="fixed", value=discount, max_uses=1, expires_at=timezone.now() + timedelta(days=1)
    )
    customer = new_customer()
    order = place_order(customer, perfume, code="MINUS")
    post(customer, "/api/payments/intent/", {"order_number": order["number"]})

    assert order["total"] == total
    assert intents.created_params[0]["amount"] == int(Decimal(total) * 100)


def test_a_price_change_after_the_order_does_not_change_it(intents, perfume):
    customer = new_customer()
    order = place_order(customer, perfume)
    Product.objects.filter(pk=perfume.pk).update(price=Decimal("999.00"), name="Renamed")

    pay(customer, order)

    data = ok(customer.get(f"/api/orders/{order['number']}/"))
    assert (data["total"], data["items"][0]["unit_price"]) == ("325.00", "300.00")
    assert data["items"][0]["product_name"] == perfume.name
    notifications.send_due()
    assert perfume.name in mail.outbox[0].body


def test_a_favourite_goes_to_the_bag_and_is_bought(intents, perfume):
    customer = new_customer()
    item = post(customer, "/api/wishlist/", {"product_id": perfume.pk}, 201)
    cart = post(customer, f"/api/wishlist/{item['id']}/move-to-cart/")
    assert cart["item_count"] == 1
    order = post(customer, "/api/orders/", choices(customer), 201)
    pay(customer, order)
    assert ok(customer.get("/api/wishlist/")) == []
    assert status_of(customer, order) == ("paid", "paid")


def test_a_sold_out_product_disappears_from_filters_and_recommendations(intents, perfume):
    Product.objects.filter(pk=perfume.pk).update(stock_quantity=1)
    neighbour = Product.objects.filter(collection=perfume.collection).exclude(pk=perfume.pk).first()
    Product.objects.filter(collection=perfume.collection).exclude(pk__in=[perfume.pk, neighbour.pk]).update(
        is_active=False
    )

    def recommended():
        data = ok(APIClient().get(f"/api/products/{neighbour.slug}/recommendations/"))
        return perfume.slug in [product["slug"] for product in data]

    assert recommended()
    customer = new_customer()
    pay(customer, place_order(customer, perfume))
    assert stock(perfume) == 0
    assert not recommended()


def test_a_customer_sees_nothing_of_another_customer(intents, perfume):
    ana, dan = new_customer(), new_customer("dan@shop.example")
    order = place_order(ana, perfume)
    number = order["number"]

    assert dan.get(f"/api/orders/{number}/").status_code == 404
    assert dan.post(f"/api/orders/{number}/cancel/").status_code == 404
    assert dan.post("/api/payments/intent/", {"order_number": number}, format="json").status_code == 404
    assert ok(dan.get("/api/orders/")) == [] and ok(dan.get("/api/addresses/")) == []
    assert ok(dan.get("/api/cart/"))["items"] == []
    stolen = {**choices(dan), "address_id": choices(ana)["address_id"]}
    post(dan, "/api/cart/items/", {"product_id": perfume.pk, "quantity": 1}, 201)
    assert dan.post("/api/orders/", stolen, format="json").status_code == 400


def test_the_migrations_match_the_models(db):
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)


# --- Simultaneous actions -------------------------------------------------------


def race(*actions):
    """Runs the actions at the same moment; returns their results, or the exceptions they raised."""
    barrier, results = threading.Barrier(len(actions)), [None] * len(actions)

    def run(index, action):
        try:
            barrier.wait()
            results[index] = action()
        except Exception as error:  # noqa: BLE001
            results[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=pair) for pair in enumerate(actions)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive(), "deadlock"
    return results


@pytest.fixture
def paid_order(make_order, perfume):
    order = make_order(subtotal=Decimal("300.00"), total=Decimal("325.00"))
    order.items.create(
        product=perfume, product_name=perfume.name, sku=perfume.sku,
        unit_price=Decimal("300.00"), quantity=1, line_total=Decimal("300.00"),
    )
    lifecycle.mark_paid(order)
    return order


concurrent = pytest.mark.django_db(transaction=True, serialized_rollback=True)


@concurrent
def test_shipping_and_refund_at_the_same_moment(paid_order):
    Order.objects.update(paid_at=timezone.now() - timedelta(minutes=6))

    race(shipping.ship_due_orders, lambda: lifecycle.request_refund(paid_order))

    paid_order.refresh_from_db()
    assert (paid_order.status, paid_order.payment_status) in {("shipped", "paid"), ("paid", "refund_pending")}


@concurrent
def test_two_workers_ship_once_and_send_each_email_once(paid_order):
    Order.objects.update(paid_at=timezone.now() - timedelta(minutes=6))

    assert sum(race(*[shipping.ship_due_orders] * 4)) == 1
    Notification.objects.update(next_attempt_at=timezone.now())
    results = race(*[notifications.send_due] * 4)

    assert sum(result.sent for result in results) == 2
    assert len(mail.outbox) == 2


@concurrent
def test_the_webhook_and_a_repeated_checkout_do_not_block_each_other(intents, customer, perfume):
    """Checkout locks the cart and the webhook empties it: none may wait for the other forever."""
    method, _ = DeliveryMethod.objects.get_or_create(
        code="standard",
        defaults={"name": "Standard", "cost": Decimal("25"), "estimated_days_min": 3, "estimated_days_max": 5},
    )
    DiscountCode.objects.create(
        code="NOIR10", type="fixed", value=50, max_uses=1, expires_at=timezone.now() + timedelta(days=1)
    )
    address = Address.objects.create(user=customer, **ADDRESS)
    Cart.objects.create(user=customer).items.create(product=perfume, quantity=1)

    def buy():
        return checkout.create_order(customer, address.pk, method.pk, "NOIR10")

    order, _ = buy()
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    event = make_event(amount=int(order.total * 100))

    results = race(lambda: handle_event(event), buy, lambda: handle_event(event), buy)

    assert sorted([results[0], results[2]]) == [False, True]
    for result in (results[1], results[3]):
        assert not isinstance(result, Exception) or isinstance(
            result, (checkout.CheckoutError, checkout.discounts.DiscountError)
        ), repr(result)
    order.refresh_from_db()
    assert order.status == "paid"
    assert stock(perfume) == 4
    assert DiscountUse.objects.get(order=order).status == "used"
    assert DiscountUse.objects.filter(status__in=["used", "active"]).count() == 1
