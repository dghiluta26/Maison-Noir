"""
The only place that creates a Stripe client. Payments run in Stripe test mode
only (spec 2.1): without a test key no client is created.
"""
import stripe
from django.conf import settings

TEST_KEY_PREFIXES = ("sk_test_", "rk_test_")


class PaymentsNotConfigured(Exception):
    """STRIPE_SECRET_KEY is missing or is not a test key."""

    code = "payments_not_configured"


def is_test_key(key):
    return key.startswith(TEST_KEY_PREFIXES)


def get_client():
    key = settings.STRIPE_SECRET_KEY
    if not is_test_key(key):
        # Never include the key in the message.
        raise PaymentsNotConfigured("STRIPE_SECRET_KEY must be a Stripe test key.")
    return stripe.StripeClient(key, max_network_retries=2)
