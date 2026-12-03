"""Sales dashboard API (spec B4; task 4.5)."""
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem
from apps.users.models import User

pytestmark = pytest.mark.django_db

URL = "/api/admin/dashboard/"
ROMANIA = ZoneInfo("Europe/Bucharest")
Status = Order.Status
PaymentStatus = Order.PaymentStatus
NOVEMBER = {"from": "2026-11-01", "to": "2026-11-30"}


def client_for(user=None):
    client = APIClient()
    if user is not None:
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def admin(db):
    return client_for(
        User.objects.create_superuser(email="admin@example.com", password="x", first_name="A", last_name="M")
    )


def local(year, month, day, hour=12, minute=0, second=0):
    return datetime(year, month, day, hour, minute, second, tzinfo=ROMANIA)


@pytest.fixture
def sell(make_order, catalogue):
    """An order with the given {sku: quantity}; delivery 25.00."""

    def factory(lines, paid_at, status=Status.PAID, payment_status=PaymentStatus.PAID):
        products = {sku: Product.objects.get(sku=sku) for sku in lines}
        subtotal = sum((products[sku].price * quantity for sku, quantity in lines.items()), Decimal("0.00"))
        order = make_order(
            subtotal=subtotal, total=subtotal + 25, status=status, payment_status=payment_status, paid_at=paid_at
        )
        if paid_at:
            Order.objects.filter(pk=order.pk).update(created_at=paid_at)
        for sku, quantity in lines.items():
            product = products[sku]
            OrderItem.objects.create(
                order=order, product=product, product_name=product.name, sku=sku,
                unit_price=product.price, quantity=quantity, line_total=product.price * quantity,
            )
        order.refresh_from_db()
        return order

    return factory


def get(admin, **params):
    response = admin.get(URL, params)
    assert response.status_code == 200, response.json()
    return response.json()


def day(data, date):
    return next(entry for entry in data["daily_sales"] if entry["date"] == date)


# --- Access ---------------------------------------------------------------------


def test_only_administrators_see_the_statistics(customer):
    assert client_for().get(URL).status_code == 401
    assert client_for(customer).get(URL).status_code == 403


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_statistics_are_read_only(admin, method):
    assert getattr(admin, method)(URL).status_code == 405


# --- Known results ----------------------------------------------------------------


def test_known_sales(admin, sell):
    perfume, candle = Product.objects.get(sku="MN-AH-P").price, Product.objects.get(sku="MN-AH-C").price
    sell({"MN-AH-P": 2, "MN-AH-C": 1}, local(2026, 11, 3), status=Status.DELIVERED)
    sell({"MN-AH-C": 3}, local(2026, 11, 3, 18), status=Status.SHIPPED)
    sell({"MN-AH-P": 1}, local(2026, 11, 20))

    data = get(admin, **NOVEMBER)

    first_day = 2 * perfume + candle + 25 + 3 * candle + 25
    revenue = first_day + perfume + 25
    assert (data["from"], data["to"], data["currency"]) == ("2026-11-01", "2026-11-30", "RON")
    assert data["revenue"] == f"{revenue:.2f}"
    assert data["order_count"] == 3
    assert Decimal(data["average_order_value"]) == (revenue / 3).quantize(Decimal("0.01"))
    assert data["products_sold"] == 7
    assert len(data["daily_sales"]) == 30
    assert day(data, "2026-11-03") == {"date": "2026-11-03", "revenue": f"{first_day:.2f}", "order_count": 2}
    assert day(data, "2026-11-04") == {"date": "2026-11-04", "revenue": "0.00", "order_count": 0}
    assert [entry["date"] for entry in data["daily_sales"]] == sorted(entry["date"] for entry in data["daily_sales"])
    assert sum(Decimal(entry["revenue"]) for entry in data["daily_sales"]) == revenue
    assert [(row["sku"], row["units"], row["revenue"]) for row in data["top_products"]] == [
        ("MN-AH-C", 4, f"{4 * candle:.2f}"),
        ("MN-AH-P", 3, f"{3 * perfume:.2f}"),
    ]
    product = Product.objects.get(sku="MN-AH-C")
    assert data["top_products"][0]["product"]["slug"] == product.slug
    assert data["categories"][0] == {"name": product.category.name, "slug": product.category.slug, "units": 4}
    assert data["collections"] == [{"name": product.collection.name, "slug": product.collection.slug, "units": 7}]


def test_empty_period(admin, sell):
    sell({"MN-AH-P": 1}, local(2026, 11, 3))

    data = get(admin, **{"from": "2026-10-01", "to": "2026-10-02"})

    assert (data["revenue"], data["order_count"], data["average_order_value"]) == ("0.00", 0, "0.00")
    assert (data["products_sold"], data["refunded"]) == (0, "0.00")
    assert data["top_products"] == data["categories"] == data["collections"] == []
    assert [entry["revenue"] for entry in data["daily_sales"]] == ["0.00", "0.00"]
    assert {entry["order_count"] for entry in data["orders_by_state"]} == {0}


def test_average_is_rounded_to_bani(admin, sell, make_order):
    for total in ("10.00", "10.00", "10.01"):
        make_order(
            subtotal=Decimal(total), delivery_cost=Decimal("0.00"), total=Decimal(total),
            status=Status.PAID, payment_status=PaymentStatus.PAID, paid_at=local(2026, 11, 5),
        )
    make_order(
        subtotal=Decimal("10.01"), delivery_cost=Decimal("0.00"), total=Decimal("10.01"),
        status=Status.PAID, payment_status=PaymentStatus.PAID, paid_at=local(2026, 11, 6),
    )

    assert get(admin, **{"from": "2026-11-05", "to": "2026-11-05"})["average_order_value"] == "10.00"
    assert get(admin, **{"from": "2026-11-05", "to": "2026-11-06"})["average_order_value"] == "10.01"  # 10.005


# --- What counts as a sale ----------------------------------------------------------


@pytest.mark.parametrize(
    "status, payment_status",
    [
        (Status.NEW, PaymentStatus.UNPAID),
        (Status.CANCELLED, PaymentStatus.UNPAID),
        (Status.CANCELLED, PaymentStatus.REFUNDED),
        (Status.PAID, PaymentStatus.REFUND_PENDING),
    ],
)
def test_other_orders_are_not_sales(admin, sell, status, payment_status):
    order = sell({"MN-AH-P": 1}, local(2026, 11, 3), status=status, payment_status=payment_status)

    data = get(admin, **NOVEMBER)

    assert (data["revenue"], data["order_count"], data["products_sold"]) == ("0.00", 0, 0)
    assert data["top_products"] == []
    refunded = payment_status == PaymentStatus.REFUNDED
    assert data["refunded"] == (f"{order.total:.2f}" if refunded else "0.00")


def test_orders_by_state_cover_every_order_of_the_period(admin, sell):
    for status, payment_status in [
        (Status.NEW, PaymentStatus.UNPAID),
        (Status.PAID, PaymentStatus.PAID),
        (Status.PAID, PaymentStatus.REFUND_PENDING),
        (Status.CANCELLED, PaymentStatus.REFUNDED),
        (Status.CANCELLED, PaymentStatus.UNPAID),
        (Status.DELIVERED, PaymentStatus.PAID),
    ]:
        sell({"MN-AH-P": 1}, local(2026, 11, 3), status=status, payment_status=payment_status)

    counts = {entry["state"]: entry["order_count"] for entry in get(admin, **NOVEMBER)["orders_by_state"]}

    assert counts == {
        "new": 1, "paid": 1, "shipped": 0, "delivered": 1, "cancelled": 1, "refund_pending": 1, "refunded": 1,
    }


def test_snapshots_are_used_after_the_catalogue_changes(admin, sell):
    order = sell({"MN-AH-P": 1}, local(2026, 11, 3))
    item = order.items.get()
    Product.objects.filter(sku="MN-AH-P").update(name="Renamed", price=Decimal("1.00"), is_active=False)

    data = get(admin, **NOVEMBER)

    assert data["revenue"] == f"{order.total:.2f}"
    assert data["top_products"][0]["name"] == item.product_name
    assert data["top_products"][0]["revenue"] == f"{item.line_total:.2f}"


def test_renamed_product_is_one_row_with_its_latest_name(admin, sell):
    sell({"MN-AH-P": 1}, local(2026, 11, 3))
    Product.objects.filter(sku="MN-AH-P").update(name="New name")
    sell({"MN-AH-P": 1}, local(2026, 11, 4))

    (row,) = get(admin, **NOVEMBER)["top_products"]

    assert (row["name"], row["units"]) == ("New name", 2)


def test_top_products_are_five_in_a_stable_order(admin, sell):
    products = list(Product.objects.order_by("price", "pk")[:7])
    for product in products:
        sell({product.sku: 1}, local(2026, 11, 3))
    sell({products[0].sku: 1}, local(2026, 11, 4))

    rows = get(admin, **NOVEMBER)["top_products"]

    assert len(rows) == 5
    assert rows[0]["sku"] == products[0].sku  # more units win over a higher price
    expected = sorted(products[1:], key=lambda product: (-product.price, product.pk))[:4]
    assert [row["sku"] for row in rows[1:]] == [product.sku for product in expected]


# --- Days in Romanian time -----------------------------------------------------------


def test_both_days_of_the_period_are_included(admin, sell):
    sell({"MN-AH-P": 1}, local(2026, 11, 2, 23, 59, 59))
    sell({"MN-AH-P": 1}, local(2026, 11, 3, 0, 0, 0))
    sell({"MN-AH-P": 1}, local(2026, 11, 4, 23, 59, 59))
    sell({"MN-AH-P": 1}, local(2026, 11, 5, 0, 0, 0))

    data = get(admin, **{"from": "2026-11-03", "to": "2026-11-04"})

    assert data["order_count"] == 2
    assert [entry["order_count"] for entry in data["daily_sales"]] == [1, 1]


def test_a_sale_belongs_to_its_romanian_day(admin, sell):
    sell({"MN-AH-P": 1}, datetime(2026, 11, 3, 22, 30, tzinfo=dt_timezone.utc))  # 00:30 on 4 November
    sell({"MN-AH-P": 1}, datetime(2026, 7, 3, 21, 30, tzinfo=dt_timezone.utc))  # 00:30 on 4 July (summer time)

    assert day(get(admin, **NOVEMBER), "2026-11-04")["order_count"] == 1
    assert day(get(admin, **{"from": "2026-07-01", "to": "2026-07-31"}), "2026-07-04")["order_count"] == 1


@pytest.mark.parametrize("date, hours", [("2026-03-29", 23), ("2026-10-25", 25)])
def test_days_when_the_clock_changes(admin, sell, date, hours):
    start = datetime.fromisoformat(date).replace(tzinfo=ROMANIA).astimezone(dt_timezone.utc)
    sell({"MN-AH-P": 1}, start)
    sell({"MN-AH-P": 1}, start + timedelta(hours=hours) - timedelta(seconds=1))
    sell({"MN-AH-P": 1}, start - timedelta(seconds=1))
    sell({"MN-AH-P": 1}, start + timedelta(hours=hours))

    data = get(admin, **{"from": date, "to": date})

    assert (data["order_count"], len(data["daily_sales"])) == (2, 1)
    assert data["daily_sales"][0]["order_count"] == 2


# --- Period ---------------------------------------------------------------------------


def test_default_is_the_last_30_days(admin, sell):
    sell({"MN-AH-P": 1}, timezone.now())

    data = get(admin)

    today = timezone.localdate()
    assert (data["from"], data["to"]) == ((today - timedelta(days=29)).isoformat(), today.isoformat())
    assert (len(data["daily_sales"]), data["order_count"]) == (30, 1)


def test_one_date_is_enough(admin):
    assert get(admin, to="2026-11-30")["from"] == "2026-11-01"
    assert get(admin, **{"from": timezone.localdate().isoformat()})["to"] == timezone.localdate().isoformat()
    assert len(get(admin, **{"from": "", "to": ""})["daily_sales"]) == 30


def test_a_whole_leap_year_is_allowed(admin):
    assert len(get(admin, **{"from": "2028-01-01", "to": "2028-12-31"})["daily_sales"]) == 366


@pytest.mark.parametrize(
    "params, field",
    [
        ({"from": "x"}, "from"),
        ({"to": "2026-02-30"}, "to"),
        ({"from": "01.11.2026"}, "from"),
        ({"from": "2026-11-01T00:00:00"}, "from"),
        ({"from": "0001-01-01", "to": "0001-01-02"}, "from"),
        ({"to": "9999-12-31"}, "to"),
        ({"from": "2026-11-02", "to": "2026-11-01"}, "to"),
        ({"from": "2026-01-01", "to": "2027-01-02"}, "to"),
        ({"from": "2026-11-01' OR 1=1--"}, "from"),
    ],
)
def test_invalid_period_is_400(admin, params, field):
    response = admin.get(URL, params)

    assert (response.status_code, list(response.json())) == (400, [field])


def test_number_of_queries_does_not_grow_with_the_sales(admin, sell, django_assert_max_num_queries):
    for number, product in enumerate(Product.objects.all()[:8]):
        sell({product.sku: number + 1}, local(2026, 11, number + 1))

    with django_assert_max_num_queries(11):
        get(admin, **NOVEMBER)
