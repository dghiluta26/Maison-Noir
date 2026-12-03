"""
Admin-only sales dashboard (spec B4). Access: visitor -> 401, customer -> 403, admin -> 200.

GET /api/admin/dashboard/?from=2026-11-01&to=2026-11-30

Both days are included, in the store's time zone. Without dates: the last 30 days.
"""
from datetime import date, timedelta

from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.serializers import ProductSummarySerializer
from apps.users.permissions import IsAdminRole

from .statistics import sales_statistics, store_time_zone

DEFAULT_DAYS = 30
MAX_DAYS = 366
EARLIEST, LATEST = date(2000, 1, 1), date(2100, 12, 31)


class PeriodSerializer(serializers.Serializer):
    """Query parameters. `from` is a Python keyword, so the fields are declared in get_fields."""

    def get_fields(self):
        return {"from": serializers.DateField(required=False), "to": serializers.DateField(required=False)}

    def validate(self, attrs):
        for name, value in attrs.items():
            if not EARLIEST <= value <= LATEST:
                raise serializers.ValidationError({name: ["Choose a date between 2000 and 2100."]})
        end = attrs.get("to") or timezone.localdate(timezone=store_time_zone())
        start = attrs.get("from") or end - timedelta(days=DEFAULT_DAYS - 1)
        if start > end:
            raise serializers.ValidationError({"to": ["The end date is before the start date."]})
        if (end - start).days >= MAX_DAYS:
            raise serializers.ValidationError({"to": [f"Choose at most {MAX_DAYS} days."]})
        return {"start": start, "end": end}


def money(amount):
    return f"{amount:.2f}"


class AdminDashboardView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        # An empty value (?from=) is the same as no date.
        period = PeriodSerializer(data={name: value for name, value in request.query_params.items() if value})
        period.is_valid(raise_exception=True)
        start, end = period.validated_data["start"], period.validated_data["end"]
        data = sales_statistics(start, end)
        return Response(
            {
                **data,
                "from": start.isoformat(),
                "to": end.isoformat(),
                "currency": "RON",
                **{name: money(data[name]) for name in ("revenue", "average_order_value", "refunded")},
                "daily_sales": [
                    {"date": day["day"].isoformat(), "revenue": money(day["revenue"]), "order_count": day["order_count"]}
                    for day in data["daily_sales"]
                ],
                "top_products": [self._product(row) for row in data["top_products"]],
            }
        )

    def _product(self, row):
        product = ProductSummarySerializer(row["product"], context={"request": self.request}).data
        return {
            **row,
            "revenue": money(row["revenue"]),
            "product": {"slug": product["slug"], "primary_image": product["primary_image"]},
        }
