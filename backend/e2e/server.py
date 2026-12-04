"""
Server of the Playwright tests: python e2e/server.py

Creates the temporary database of config.settings.e2e, loads the catalogue and an
administrator, and starts the API on port 8001 with a fake Stripe.
"""
import itertools
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.e2e"

ADMIN_EMAIL, ADMIN_PASSWORD = "admin@shop.example", "Parfum-de-nuit-26"


class FakeStripe:
    """The part of the Stripe client that the store uses."""

    def __init__(self):
        self.numbers = itertools.count(1)
        self.intents, self.refunds = {}, {}
        intents = SimpleNamespace(create=self.create, retrieve=self.intents.__getitem__, cancel=self.cancel)
        refunds = SimpleNamespace(create=self.refund, retrieve=self.refunds.__getitem__, list=self.list_refunds)
        self.v1 = SimpleNamespace(payment_intents=intents, refunds=refunds)

    def create(self, params, options):
        key = options["idempotency_key"]
        for intent in self.intents.values():
            if intent.key == key:
                return intent
        intent_id = f"pi_e2e_{next(self.numbers)}"
        intent = SimpleNamespace(
            id=intent_id, key=key, client_secret=f"{intent_id}_secret_e2e",
            status="requires_payment_method", amount=params["amount"],
        )
        self.intents[intent_id] = intent
        return intent

    def cancel(self, intent_id):
        self.intents[intent_id].status = "canceled"
        return self.intents[intent_id]

    def refund(self, params, options):
        intent_id = params["payment_intent"]
        refund = SimpleNamespace(
            id=f"re_e2e_{next(self.numbers)}", status="succeeded",
            amount=self.intents[intent_id].amount, payment_intent=intent_id,
        )
        self.refunds[refund.id] = refund
        return refund

    def list_refunds(self, params):
        return SimpleNamespace(data=[r for r in self.refunds.values() if r.payment_intent == params["payment_intent"]])


def main():
    import django

    django.setup()
    from django.core.management import call_command
    from django.db import connection

    from apps.payments import refunds, services
    from apps.users.models import User

    # Replaces only the database named in the TEST setting.
    connection.creation.create_test_db(verbosity=0, autoclobber=True)
    call_command("seed_catalogue", verbosity=0)
    User.objects.create_superuser(ADMIN_EMAIL, ADMIN_PASSWORD, first_name="Ada", last_name="Admin")

    fake = FakeStripe()
    services.get_client = refunds.get_client = lambda: fake
    call_command("runserver", "8001", use_reloader=False, skip_checks=True)


if __name__ == "__main__":
    main()
