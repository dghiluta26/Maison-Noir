"""Delivery methods (spec A5): two methods, different costs, from the database."""
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.delivery.models import DeliveryMethod

pytestmark = pytest.mark.django_db

URL = "/api/delivery-methods/"


def test_migration_creates_standard_and_express():
    standard = DeliveryMethod.objects.get(code="standard")
    express = DeliveryMethod.objects.get(code="express")

    assert standard.cost == Decimal("25.00")
    assert (standard.estimated_days_min, standard.estimated_days_max) == (3, 5)
    assert standard.free_shipping_threshold == Decimal("750.00")
    assert express.cost == Decimal("45.00")
    assert (express.estimated_days_min, express.estimated_days_max) == (1, 2)
    assert express.free_shipping_threshold is None


def test_list_is_public_and_ordered():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer expired-or-garbage")

    response = client.get(URL)

    assert response.status_code == 200
    assert [m["code"] for m in response.json()] == ["standard", "express"]
    assert response.json()[0] == {
        "id": response.json()[0]["id"],
        "code": "standard",
        "name": "Standard delivery",
        "cost": "25.00",
        "estimated_days_min": 3,
        "estimated_days_max": 5,
        "free_shipping_threshold": "750.00",
    }


def test_costs_come_from_the_database():
    DeliveryMethod.objects.filter(code="express").update(cost=Decimal("49.90"))

    express = next(m for m in APIClient().get(URL).json() if m["code"] == "express")

    assert express["cost"] == "49.90"


def test_inactive_methods_are_hidden():
    DeliveryMethod.objects.filter(code="express").update(is_active=False)

    assert [m["code"] for m in APIClient().get(URL).json()] == ["standard"]


def test_list_is_read_only():
    assert APIClient().post(URL, {}, format="json").status_code in (401, 403, 405)


@pytest.mark.parametrize(
    "subtotal, expected",
    [
        ("0.00", "25.00"),
        ("749.99", "25.00"),
        ("750.00", "0.00"),
        ("800.00", "0.00"),
    ],
)
def test_standard_is_free_from_750_ron(subtotal, expected):
    standard = DeliveryMethod.objects.get(code="standard")

    assert standard.cost_for(Decimal(subtotal)) == Decimal(expected)


@pytest.mark.parametrize("subtotal", ["0.00", "750.00", "5000.00"])
def test_express_is_never_free(subtotal):
    express = DeliveryMethod.objects.get(code="express")

    assert express.cost_for(Decimal(subtotal)) == Decimal("45.00")


def test_plan_examples():
    """P3 plan: 800 − 60 discount + 25 = 765 RON; 750 net + free Standard = 750 RON."""
    standard = DeliveryMethod.objects.get(code="standard")

    net = Decimal("800.00") - Decimal("60.00")
    assert net + standard.cost_for(net) == Decimal("765.00")
    assert Decimal("750.00") + standard.cost_for(Decimal("750.00")) == Decimal("750.00")
