"""Shared pytest fixtures for the whole backend."""
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command


@pytest.fixture(autouse=True)
def temporary_media(settings, tmp_path):
    """Uploaded and seeded files go to a temporary folder, never to the real backend/media/."""
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def catalogue(db):
    """The seeded MAISON NOIR catalogue (32 products)."""
    call_command("seed_catalogue", stdout=StringIO())


@pytest.fixture
def customer(db):
    from apps.users.models import User

    return User.objects.create_user(
        email="ana@example.com", password="Parfum-de-nuit-26", first_name="Ana", last_name="Pop"
    )


@pytest.fixture
def make_order(db, customer):
    """Factory for a valid order with snapshot fields filled in; override any field by keyword."""
    from apps.delivery.models import DeliveryMethod
    from apps.orders.models import Order

    def factory(**overrides):
        # get_or_create: transactional tests (real concurrency) flush the database
        # afterwards, which also removes the rows created by the data migration.
        standard, _ = DeliveryMethod.objects.get_or_create(
            code="standard",
            defaults={
                "name": "Standard delivery",
                "cost": Decimal("25.00"),
                "estimated_days_min": 3,
                "estimated_days_max": 5,
                "free_shipping_threshold": Decimal("750.00"),
                "sort_order": 1,
            },
        )
        data = {
            "user": customer,
            "customer_email": customer.email,
            "delivery_method": standard,
            "delivery_method_name": standard.name,
            "shipping_full_name": "Ana Pop",
            "shipping_phone": "+40712345678",
            "shipping_street": "Str. Unirii 10",
            "shipping_city": "Craiova",
            "shipping_county": "Dolj",
            "shipping_postal_code": "200585",
            "subtotal": Decimal("590.00"),
            "discount_total": Decimal("0.00"),
            "delivery_cost": Decimal("25.00"),
            "total": Decimal("615.00"),
        }
        data.update(overrides)
        return Order.objects.create(**data)

    return factory
