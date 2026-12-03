"""Webhook endpoint (spec A6): only events signed by Stripe are accepted. The secret is invented."""
import hashlib
import hmac
import json
import time

import pytest
from rest_framework.test import APIClient

from apps.payments import webhooks
from apps.payments.models import Payment

URL = "/api/payments/webhook/"
SECRET = "whsec_invented"


@pytest.fixture(autouse=True)
def webhook_secret(settings):
    settings.STRIPE_WEBHOOK_SECRET = SECRET


@pytest.fixture
def handled(monkeypatch):
    events = []
    monkeypatch.setattr(webhooks, "handle_event", events.append)
    return events


def body_for(**changes):
    event = {
        "id": "evt_1",
        "object": "event",
        "type": "payment_intent.succeeded",
        "created": 1796300000,
        "livemode": False,
        "data": {"object": {"id": "pi_1", "object": "payment_intent", "amount_received": 61500, "currency": "ron"}},
    }
    return json.dumps({**event, **changes})


def sign(body, secret=SECRET, timestamp=None):
    timestamp = timestamp or int(time.time())
    digest = hmac.new(secret.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def send(body, signature=None, client=None):
    headers = {} if signature is None else {"Stripe-Signature": signature}
    return (client or APIClient()).generic("POST", URL, body, content_type="application/json", headers=headers)


def test_signed_event_is_accepted_without_login(handled):
    body = body_for()

    response = send(body, sign(body))

    assert response.status_code == 200
    assert [event.id for event in handled] == ["evt_1"]


def test_csrf_token_is_not_needed(handled):
    body = body_for()

    assert send(body, sign(body), APIClient(enforce_csrf_checks=True)).status_code == 200


def test_missing_or_wrong_signature_is_refused(handled):
    body = body_for()

    for signature in (None, "", "nonsense", sign(body, secret="whsec_other"), sign(body, timestamp=int(time.time()) - 3600)):
        assert send(body, signature).status_code == 400
    assert handled == []


def test_changed_body_is_refused(handled):
    signature = sign(body_for())

    assert send(body_for(id="evt_2"), signature).status_code == 400
    assert handled == []


def test_signed_body_that_is_not_json_is_refused(handled):
    assert send("not json", sign("not json")).status_code == 400
    assert handled == []


def test_live_event_is_refused(handled):
    body = body_for(livemode=True)

    assert send(body, sign(body)).status_code == 400
    assert handled == []


def test_without_a_secret_nothing_is_accepted(handled, settings):
    settings.STRIPE_WEBHOOK_SECRET = ""
    body = body_for()

    assert send(body, sign(body, secret="")).status_code == 503
    assert handled == []


def test_get_is_not_allowed():
    assert APIClient().get(URL).status_code == 405


def test_processing_error_is_a_500_so_stripe_retries(monkeypatch):
    def fail(event):
        raise RuntimeError("database is down")

    monkeypatch.setattr(webhooks, "handle_event", fail)
    body = body_for()

    assert send(body, sign(body), APIClient(raise_request_exception=False)).status_code == 500


@pytest.mark.django_db
def test_declined_payment_through_the_endpoint(make_order):
    order = make_order()
    Payment.objects.create(order=order, amount=order.total, stripe_payment_intent_id="pi_1")
    body = body_for(type="payment_intent.payment_failed")

    assert send(body, sign(body)).status_code == 200
    assert send(body, sign(body)).status_code == 200
    assert order.payments.get().status == Payment.Status.FAILED
