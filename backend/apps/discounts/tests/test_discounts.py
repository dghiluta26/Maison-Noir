"""Discount codes (spec B5): rules, checkout, use counting, payment, concurrency and admin API."""
import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.cart.models import Cart
from apps.catalog.models import Product
from apps.delivery.models import DeliveryMethod
from apps.discounts import services as discounts
from apps.discounts.models import DiscountCode, DiscountUse
from apps.orders import checkout, lifecycle
from apps.orders.models import Order
from apps.payments import services as payments
from apps.payments.models import Payment
from apps.payments.tests.test_services import fake  # noqa: F401  (fake Stripe)
from apps.users.models import Address, User

pytestmark = pytest.mark.django_db

ADMIN_URL = "/api/admin/discount-codes/"


def make_code(code="NOIR10", **changes):
    data = {
        "type": "percentage",
        "value": Decimal("10"),
        "expires_at": timezone.now() + timedelta(days=7),
        "max_uses": 100,
    }
    return DiscountCode.objects.create(code=code, **{**data, **changes})


def make_user(email, **changes):
    return User.objects.create_user(
        email=email, password="Parfum-de-nuit-26", first_name="Radu", last_name="M", **changes
    )


def make_address(user):
    return Address.objects.create(
        user=user,
        full_name="Ana Pop",
        phone="+40 712 345 678",
        street="Str. Unirii 10",
        city="Craiova",
        county="Dolj",
        postal_code="200585",
        is_default=True,
    )


def fill_cart(user, *lines):
    cart, _ = Cart.objects.get_or_create(user=user)
    cart.items.all().delete()
    for product, quantity in lines:
        cart.items.create(product=product, quantity=quantity)


def order_with(user, perfume, code="NOIR10", quantity=1):
    fill_cart(user, (perfume, quantity))
    address = Address.objects.filter(user=user).first() or make_address(user)
    order, _ = checkout.create_order(user, address.pk, DeliveryMethod.objects.get(code="standard").pk, code)
    return order


def age(order, minutes=600):
    """Makes the held use of this order older than the reservation time."""
    DiscountUse.objects.filter(order=order).update(updated_at=timezone.now() - timedelta(minutes=minutes))


def use_status(order):
    return DiscountUse.objects.get(order=order).status


@pytest.fixture
def perfume(catalogue):
    Product.objects.filter(sku="MN-AH-P").update(price=Decimal("300.00"), stock_quantity=20)
    return Product.objects.get(sku="MN-AH-P")


@pytest.fixture
def other(db):
    return make_user("radu@example.com")


@pytest.fixture
def api(customer):
    client = APIClient()
    client.force_authenticate(customer)
    return client


@pytest.fixture
def admin_api(db):
    client = APIClient()
    client.force_authenticate(make_user("admin@example.com", role="admin"))
    return client


# --- Amounts --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "value", "subtotal", "amount"),
    [
        ("percentage", "10", "300.00", "30.00"),
        ("percentage", "15", "149.99", "22.50"),  # 22.4985
        ("percentage", "50", "0.01", "0.01"),  # 0.005 is rounded half up
        ("percentage", "12.5", "99.99", "12.50"),
        ("percentage", "100", "300.00", "300.00"),
        ("fixed", "50", "300.00", "50.00"),
        ("fixed", "500", "300.00", "300.00"),
    ],
)
def test_amount(kind, value, subtotal, amount):
    code = DiscountCode(type=kind, value=Decimal(value))
    assert code.amount_for(Decimal(subtotal)) == Decimal(amount)


@pytest.mark.parametrize(
    "changes",
    [
        {"code": "noir10"},
        {"code": "NO IR"},
        {"value": Decimal("0")},
        {"value": Decimal("-5")},
        {"value": Decimal("100.01")},
        {"max_uses": 0},
        {"type": "gift"},
    ],
)
def test_database_refuses_invalid_codes(changes):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_code(**changes)


# --- Checkout -------------------------------------------------------------------


def quote(api, **body):
    method = DeliveryMethod.objects.get(code="standard")
    return api.post("/api/orders/quote/", {"delivery_method_id": method.pk, **body}, format="json")


@pytest.mark.parametrize("written", ["NOIR10", "noir10", "  noir 10 "])
def test_quote_with_a_code(api, customer, perfume, written):
    make_code()
    fill_cart(customer, (perfume, 1))

    response = quote(api, discount_code=written)

    assert response.status_code == 200
    assert response.data["discount_code"] == "NOIR10"
    assert response.data["discount_total"] == "30.00"
    assert response.data["total"] == "295.00"
    assert not DiscountUse.objects.exists()


@pytest.mark.parametrize("body", [{}, {"discount_code": ""}, {"discount_code": None}, {"discount_code": "  "}])
def test_quote_without_a_code(api, customer, perfume, body):
    fill_cart(customer, (perfume, 1))

    response = quote(api, **body)

    assert response.status_code == 200
    assert response.data["discount_code"] == ""
    assert response.data["discount_total"] == "0.00"


def test_free_delivery_is_decided_after_the_discount(api, customer, perfume):
    make_code()
    Product.objects.filter(pk=perfume.pk).update(price=Decimal("800.00"))
    fill_cart(customer, (perfume, 1))

    assert quote(api).data["delivery_cost"] == "0.00"
    with_code = quote(api, discount_code="NOIR10").data
    assert (with_code["discount_total"], with_code["delivery_cost"], with_code["total"]) == ("80.00", "25.00", "745.00")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"is_active": False}, "discount_not_found"),
        ({"expires_at": timezone.now() - timedelta(minutes=1)}, "discount_expired"),
        ({"code": "ANOTHER"}, "discount_not_found"),
    ],
)
def test_refused_codes(api, customer, perfume, changes, reason):
    make_code(**changes)
    fill_cart(customer, (perfume, 1))
    body = {"address_id": make_address(customer).pk, "discount_code": "NOIR10"}
    method = DeliveryMethod.objects.get(code="standard")

    for response in (
        quote(api, discount_code="NOIR10"),
        api.post("/api/orders/", {**body, "delivery_method_id": method.pk}, format="json"),
    ):
        assert response.status_code == 400
        assert response.data["code"] == reason
        assert response.data["discount_code"]
    assert not Order.objects.exists()


def test_the_browser_cannot_choose_the_discount(api, customer, perfume):
    fill_cart(customer, (perfume, 1))
    assert quote(api, discount_total="299.00").data["total"] == "325.00"


def test_a_full_discount_with_paid_delivery(api, customer, perfume):
    make_code(value=Decimal("100"))
    fill_cart(customer, (perfume, 1))
    assert quote(api, discount_code="NOIR10").data["total"] == "25.00"


def test_zero_total_is_refused(api, customer, perfume):
    DeliveryMethod.objects.filter(code="standard").update(cost=0)
    make_code(value=Decimal("100"))
    fill_cart(customer, (perfume, 1))

    response = quote(api, discount_code="NOIR10")

    assert response.status_code == 409
    assert response.data["code"] == "nothing_to_pay"


def test_order_saves_the_code_and_holds_one_use(api, customer, perfume):
    code = make_code()
    order = order_with(customer, perfume)

    assert (order.discount_code, order.discount_code_text) == (code, "NOIR10")
    assert (order.discount_total, order.total) == (Decimal("30.00"), Decimal("295.00"))
    assert use_status(order) == "active"
    assert api.get(f"/api/orders/{order.number}/").data["discount_code"] == "NOIR10"

    DiscountCode.objects.update(value=Decimal("50"), is_active=False)
    order.refresh_from_db()
    assert order.discount_total == Decimal("30.00")


def test_a_repeated_request_holds_one_use(customer, perfume):
    make_code()
    assert order_with(customer, perfume) == order_with(customer, perfume)
    assert DiscountUse.objects.count() == 1


def test_adding_a_code_makes_a_new_order(customer, perfume):
    make_code()
    assert order_with(customer, perfume, "") != order_with(customer, perfume, "NOIR10")


# --- Counting -------------------------------------------------------------------


def test_the_last_use_is_held_by_an_unpaid_order(customer, other, perfume):
    make_code(max_uses=1)
    order_with(customer, perfume)

    with pytest.raises(discounts.DiscountUsedUp):
        order_with(other, perfume)
    assert Order.objects.count() == 1


def test_cancelling_frees_the_use(customer, other, perfume):
    make_code(max_uses=1)
    order = order_with(customer, perfume)

    lifecycle.cancel_unpaid_order(order)

    assert use_status(order) == "released"
    order_with(other, perfume)


def test_an_order_left_unpaid_frees_the_use(customer, other, perfume):
    make_code(max_uses=1)
    old = order_with(customer, perfume)
    age(old)

    order_with(other, perfume)

    with pytest.raises(discounts.DiscountUsedUp):
        discounts.hold_for_payment(old)
    assert discounts.release_expired() == 1
    assert use_status(old) == "released"


def test_an_open_payment_keeps_the_use(customer, other, perfume):
    make_code(max_uses=1)
    order = order_with(customer, perfume)
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    age(order)

    assert discounts.release_expired() == 0
    with pytest.raises(discounts.DiscountUsedUp):
        order_with(other, perfume)


def test_a_customers_new_order_takes_over_the_last_use(customer, perfume):
    make_code(max_uses=1)
    old = order_with(customer, perfume)

    new = order_with(customer, perfume, quantity=2)

    assert (use_status(old), use_status(new)) == ("released", "active")


def test_payment_uses_the_code_once_and_a_refund_keeps_it(customer, other, perfume):
    make_code(max_uses=1)
    order = order_with(customer, perfume)
    lifecycle.mark_paid(order)
    lifecycle.mark_paid(order)
    assert use_status(order) == "used"

    lifecycle.request_refund(order)
    lifecycle.confirm_refund(order)

    assert use_status(order) == "used"
    assert DiscountUse.objects.count() == 1
    with pytest.raises(discounts.DiscountUsedUp):
        order_with(other, perfume)


def test_a_customer_cannot_use_the_last_use_twice(customer, perfume):
    make_code(max_uses=1)
    lifecycle.mark_paid(order_with(customer, perfume))
    with pytest.raises(discounts.DiscountUsedUp):
        order_with(customer, perfume, quantity=2)


# --- Payment --------------------------------------------------------------------


def test_stripe_gets_the_discounted_amount(fake, customer, perfume):  # noqa: F811
    make_code()
    order = order_with(customer, perfume)

    payments.start_payment(customer, order.number)

    assert fake.created_params[0]["amount"] == 29500


def test_a_held_use_keeps_its_price_after_expiry(fake, customer, perfume):  # noqa: F811
    make_code()
    order = order_with(customer, perfume)
    DiscountCode.objects.update(expires_at=timezone.now(), is_active=False)

    assert payments.start_payment(customer, order.number)


def test_paying_a_released_order_again(fake, api, customer, other, perfume):  # noqa: F811
    make_code(max_uses=1)
    order = order_with(customer, perfume)
    payments.start_payment(customer, order.number)
    payments.close_payments(order)
    assert use_status(order) == "released"

    payments.start_payment(customer, order.number)
    assert use_status(order) == "active"

    payments.close_payments(order)
    order_with(other, perfume)
    response = api.post("/api/payments/intent/", {"order_number": order.number}, format="json")
    assert response.status_code == 409
    assert response.data["code"] == "discount_used_up"
    assert not order.reservations.filter(status="active").exists()


def test_two_unpaid_orders_of_one_customer_share_the_last_use(fake, customer, other, perfume):  # noqa: F811
    make_code(max_uses=1)
    old = order_with(customer, perfume)
    payments.start_payment(customer, old.number)

    new = order_with(customer, perfume, quantity=2)
    assert (use_status(old), use_status(new)) == ("active", "released")

    payments.start_payment(customer, new.number)
    assert (use_status(old), use_status(new)) == ("released", "active")
    with pytest.raises(discounts.DiscountUsedUp):
        order_with(other, perfume)


def test_the_worker_releases_expired_uses(fake, customer, perfume):  # noqa: F811
    make_code()
    order = order_with(customer, perfume)
    age(order)

    payments.close_overdue_payments()

    assert use_status(order) == "released"


# --- Concurrency ----------------------------------------------------------------


def test_a_repeated_request_does_not_write_the_use_of_an_open_payment(fake, customer, perfume):  # noqa: F811
    """The webhook locks the order, then the use, then the cart: checkout holds the cart and must not wait for the use."""
    make_code()
    order = order_with(customer, perfume)
    payments.start_payment(customer, order.number)
    before = DiscountUse.objects.get(order=order).updated_at

    assert order_with(customer, perfume) == order

    assert DiscountUse.objects.get(order=order).updated_at == before
    assert use_status(order) == "active"


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_two_customers_cannot_take_the_last_use():
    call_command("seed_catalogue", verbosity=0)
    Product.objects.filter(sku="MN-AH-P").update(price=Decimal("300.00"), stock_quantity=20)
    perfume = Product.objects.get(sku="MN-AH-P")
    method, _ = DeliveryMethod.objects.get_or_create(
        code="standard",
        defaults={"name": "Standard", "cost": Decimal("25"), "estimated_days_min": 3, "estimated_days_max": 5},
    )
    make_code(max_uses=1)
    customers = [make_user(f"c{number}@example.com") for number in range(4)]
    addresses = {}
    for user in customers:
        fill_cart(user, (perfume, 1))
        addresses[user.pk] = make_address(user)
    barrier, results = threading.Barrier(len(customers)), []

    def buy(user):
        try:
            barrier.wait()
            checkout.create_order(user, addresses[user.pk].pk, method.pk, "NOIR10")
            results.append("ok")
        except discounts.DiscountUsedUp:
            results.append("used up")
        except Exception as error:  # noqa: BLE001
            results.append(repr(error))
        finally:
            connection.close()

    threads = [threading.Thread(target=buy, args=(user,)) for user in customers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["ok", "used up", "used up", "used up"]
    assert DiscountUse.objects.count() == Order.objects.count() == 1


# --- Admin API ------------------------------------------------------------------


def body(**changes):
    data = {
        "code": "noir 10",
        "type": "percentage",
        "value": "10.00",
        "expires_at": (timezone.now() + timedelta(days=7)).isoformat(),
        "max_uses": 5,
    }
    return {**data, **changes}


def test_access(api):
    assert APIClient().get(ADMIN_URL).status_code == 401
    assert api.get(ADMIN_URL).status_code == 403
    assert api.post(ADMIN_URL, body(), format="json").status_code == 403


def test_admin_creates_a_code(admin_api):
    response = admin_api.post(ADMIN_URL, body(), format="json")

    assert response.status_code == 201
    assert response.data["code"] == "NOIR10"
    assert (response.data["state"], response.data["remaining_uses"]) == ("active", 5)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"code": "N"}, "code"),
        ({"code": "NOIR%"}, "code"),
        ({"code": "taken"}, "code"),
        ({"value": "0"}, "value"),
        ({"value": "101"}, "value"),
        ({"type": "gift"}, "type"),
        ({"max_uses": 0}, "max_uses"),
        ({"expires_at": "2020-01-01T00:00:00Z"}, "expires_at"),
        ({"expires_at": None}, "expires_at"),
    ],
)
def test_admin_input_is_checked(admin_api, changes, field):
    make_code("TAKEN")
    response = admin_api.post(ADMIN_URL, body(**changes), format="json")
    assert response.status_code == 400
    assert field in response.data


def test_fixed_code_may_be_above_100(admin_api):
    response = admin_api.post(ADMIN_URL, body(type="fixed", value="150"), format="json")
    assert response.status_code == 201
    changed = admin_api.patch(f"{ADMIN_URL}{response.data['id']}/", {"type": "percentage"}, format="json")
    assert changed.status_code == 400


def test_admin_changes_a_code(admin_api, customer, other, perfume):
    code = make_code()
    order_with(customer, perfume)
    lifecycle.mark_paid(order_with(other, perfume))
    url = f"{ADMIN_URL}{code.pk}/"

    data = admin_api.get(url).data
    assert (data["used_count"], data["held_count"], data["remaining_uses"]) == (1, 1, 98)
    assert admin_api.patch(url, {"max_uses": 1}, format="json").status_code == 400
    assert admin_api.patch(url, {"code": "OTHER"}, format="json").status_code == 400
    assert admin_api.patch(url, {"max_uses": 2}, format="json").data["state"] == "used_up"
    assert admin_api.patch(url, {"is_active": False}, format="json").data["state"] == "inactive"
    assert admin_api.put(url, body(), format="json").status_code == 405


def test_only_an_unused_code_can_be_deleted(admin_api, customer, perfume):
    used, unused = make_code(), make_code("UNUSED")
    order_with(customer, perfume)

    response = admin_api.delete(f"{ADMIN_URL}{used.pk}/")
    assert (response.status_code, response.data["code"]) == (409, "protected")
    assert admin_api.delete(f"{ADMIN_URL}{unused.pk}/").status_code == 204


def test_admin_list(admin_api, django_assert_max_num_queries):
    make_code("OLD", expires_at=timezone.now() - timedelta(days=1))
    make_code("OFF", is_active=False, type="fixed")
    for number in range(8):
        make_code(f"CODE{number}")

    with django_assert_max_num_queries(3):
        rows = admin_api.get(ADMIN_URL).data["results"]
    assert rows[0]["code"] == "CODE7"
    assert {row["code"]: row["state"] for row in rows}["OLD"] == "expired"
    assert [row["code"] for row in admin_api.get(ADMIN_URL + "?is_active=false").data["results"]] == ["OFF"]
    assert [row["code"] for row in admin_api.get(ADMIN_URL + "?type=fixed").data["results"]] == ["OFF"]
    assert [row["code"] for row in admin_api.get(ADMIN_URL + "?search=old").data["results"]] == ["OLD"]
    assert admin_api.get(ADMIN_URL + "?is_active=maybe").status_code == 400
