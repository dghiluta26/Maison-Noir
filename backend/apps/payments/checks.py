"""Start-up check: the application refuses to run with a Stripe key that is not a test key."""
from django.conf import settings
from django.core.checks import Error, register

from .stripe_client import is_test_key


@register()
def stripe_test_key_check(app_configs, **kwargs):
    key = settings.STRIPE_SECRET_KEY
    if not key or is_test_key(key):
        return []
    return [
        Error(
            "STRIPE_SECRET_KEY is not a Stripe test key.",
            hint="Use the key that starts with sk_test_. Live keys are not allowed.",
            id="payments.E001",
        )
    ]
