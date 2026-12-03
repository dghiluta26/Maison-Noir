"""Only Stripe test keys are accepted. The values below are invented, not real keys."""
import pytest

from apps.payments.checks import stripe_test_key_check
from apps.payments.stripe_client import PaymentsNotConfigured, get_client


@pytest.mark.parametrize("key", ["sk_test_invented", "rk_test_invented"])
def test_test_key_is_accepted(settings, key):
    settings.STRIPE_SECRET_KEY = key

    assert get_client() is not None
    assert stripe_test_key_check(None) == []


@pytest.mark.parametrize("key", ["sk_live_invented", "pk_test_invented", "something-else"])
def test_other_keys_are_refused_without_showing_them(settings, key):
    settings.STRIPE_SECRET_KEY = key

    with pytest.raises(PaymentsNotConfigured) as error:
        get_client()
    assert key not in str(error.value)
    errors = stripe_test_key_check(None)
    assert [e.id for e in errors] == ["payments.E001"]
    assert key not in str(errors[0])


def test_missing_key_only_disables_payments(settings):
    settings.STRIPE_SECRET_KEY = ""

    with pytest.raises(PaymentsNotConfigured):
        get_client()
    assert stripe_test_key_check(None) == []


def test_automated_tests_have_no_key(settings):
    # Compared first, so a failure can never print a real key.
    has_key = bool(settings.STRIPE_SECRET_KEY)
    assert not has_key
