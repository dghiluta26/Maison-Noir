"""
Creates the two delivery methods agreed for P3 (spec A5: at least two, with
different costs). Uses get_or_create, so it never overwrites a cost an
administrator changed later, and it is safe on any existing database.
"""
from decimal import Decimal

from django.db import migrations

METHODS = [
    {
        "code": "standard",
        "name": "Standard delivery",
        "cost": Decimal("25.00"),
        "estimated_days_min": 3,
        "estimated_days_max": 5,
        "free_shipping_threshold": Decimal("750.00"),
        "sort_order": 1,
    },
    {
        "code": "express",
        "name": "Express delivery",
        "cost": Decimal("45.00"),
        "estimated_days_min": 1,
        "estimated_days_max": 2,
        "free_shipping_threshold": None,
        "sort_order": 2,
    },
]


def create_methods(apps, schema_editor):
    DeliveryMethod = apps.get_model("delivery", "DeliveryMethod")
    for method in METHODS:
        DeliveryMethod.objects.get_or_create(code=method["code"], defaults=method)


def remove_methods(apps, schema_editor):
    DeliveryMethod = apps.get_model("delivery", "DeliveryMethod")
    DeliveryMethod.objects.filter(code__in=[m["code"] for m in METHODS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("delivery", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_methods, remove_methods),
    ]
