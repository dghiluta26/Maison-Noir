"""
Sales statistics of a period (spec B4; P3 plan 4.5).

A sale is a Paid, Shipped or Delivered order whose payment was kept: cancelled, unpaid,
refunded and being-refunded orders do not count. It belongs to the day it was paid, in
the store's time zone. Names and amounts are the snapshots saved in the order; only the
category and collection come from the current product.
"""
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Case, Count, F, Sum, Value, When
from django.db.models.functions import TruncDate

from apps.catalog.models import Product

from .models import Order, OrderItem

TOP = 5
ZERO = Decimal("0.00")

Status = Order.Status
PaymentStatus = Order.PaymentStatus
SALE_STATUSES = [Status.PAID, Status.SHIPPED, Status.DELIVERED]


def store_time_zone():
    return ZoneInfo(settings.TIME_ZONE)


def _limits(start, end):
    """First moment of `start` and of the day after `end`; a day has 23 or 25 hours when the clock changes."""
    zone = store_time_zone()
    return (
        datetime.combine(start, time.min, tzinfo=zone),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone),
    )


def sales_statistics(start, end):
    """Statistics from `start` to `end`, both days included. Money is Decimal RON."""
    first, after = _limits(start, end)
    sales = Order.objects.filter(
        status__in=SALE_STATUSES, payment_status=PaymentStatus.PAID, paid_at__gte=first, paid_at__lt=after
    )
    items = OrderItem.objects.filter(order__in=sales)
    created = Order.objects.filter(created_at__gte=first, created_at__lt=after)

    daily = _daily(sales, start, end)
    revenue = sum((day["revenue"] for day in daily), ZERO)
    order_count = sum(day["order_count"] for day in daily)
    return {
        "revenue": revenue,
        "order_count": order_count,
        "average_order_value": _average(revenue, order_count),
        "products_sold": items.aggregate(units=Sum("quantity", default=0))["units"],
        "refunded": created.filter(payment_status=PaymentStatus.REFUNDED).aggregate(sum=Sum("total", default=ZERO))["sum"],
        "daily_sales": daily,
        "top_products": _top_products(items),
        "categories": _units_by(items, "product__category"),
        "collections": _units_by(items, "product__collection")[:TOP],
        "orders_by_state": _orders_by_state(created),
    }


def _average(revenue, order_count):
    """0.00 when there are no sales."""
    if not order_count:
        return ZERO
    return (revenue / order_count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _daily(sales, start, end):
    """One entry per day, also for the days without sales."""
    rows = (
        sales.annotate(day=TruncDate("paid_at", tzinfo=store_time_zone()))
        .order_by()
        .values("day")
        .annotate(revenue=Sum("total"), order_count=Count("id"))
    )
    by_day = {row["day"]: row for row in rows}
    empty = {"revenue": ZERO, "order_count": 0}
    days = [start + timedelta(days=number) for number in range((end - start).days + 1)]
    return [{**empty, **by_day.get(day, {}), "day": day} for day in days]


def _top_products(items):
    """The most sold products by units; equal units are ordered by revenue, then by product."""
    rows = list(
        items.order_by()
        .values("product_id")
        .annotate(units=Sum("quantity"), revenue=Sum("line_total"))
        .order_by("-units", "-revenue", "product_id")[:TOP]
    )
    ids = [row["product_id"] for row in rows]
    products = Product.objects.filter(pk__in=ids).with_relations().in_bulk()
    # A renamed product has several saved names: the one of its latest sale is shown.
    latest = {
        item.product_id: item
        for item in items.filter(product__in=ids).order_by("product_id", "-order__paid_at", "-id").distinct("product_id")
    }
    return [
        {
            "sku": latest[row["product_id"]].sku,
            "name": latest[row["product_id"]].product_name,
            "units": row["units"],
            "revenue": row["revenue"],
            "product": products[row["product_id"]],
        }
        for row in rows
    ]


def _units_by(items, relation):
    return list(
        items.order_by()
        .values(name=F(f"{relation}__name"), slug=F(f"{relation}__slug"))
        .annotate(units=Sum("quantity"))
        .order_by("-units", "name")
    )


def _orders_by_state(created):
    """All orders created in the period. A refund in progress or finished is a state of its own."""
    refund_states = [PaymentStatus.REFUND_PENDING, PaymentStatus.REFUNDED]
    rows = (
        created.annotate(
            state=Case(
                *(When(payment_status=state, then=Value(state.value)) for state in refund_states), default=F("status")
            )
        )
        .order_by()
        .values("state")
        .annotate(order_count=Count("id"))
    )
    counts = {row["state"]: row["order_count"] for row in rows}
    return [{"state": state, "order_count": counts.get(state, 0)} for state in [*Status.values, *(s.value for s in refund_states)]]
