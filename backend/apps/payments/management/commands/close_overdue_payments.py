import logging
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import Error as DatabaseError, close_old_connections

from apps.payments.services import close_overdue_payments
from apps.payments.stripe_client import PaymentsNotConfigured

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Cancels unpaid PaymentIntents after the reservation time and releases their stock."

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, metavar="MINUTES", help="keep running and repeat after MINUTES")

    def handle(self, *args, every=None, **options):
        if every is not None and every < 1:
            raise CommandError("--every must be at least 1 minute.")
        if every is None:
            try:
                self.run_once()
            except PaymentsNotConfigured as error:
                raise CommandError(str(error)) from error
            return
        try:
            while True:
                try:
                    self.run_once()
                except PaymentsNotConfigured as error:
                    # The store works without Stripe, so the worker waits instead of stopping.
                    self.stderr.write(str(error))
                except DatabaseError:
                    # For example the database is restarting: the next run continues.
                    logger.exception("The worker could not use the database.")
                time.sleep(every * 60)
                close_old_connections()
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")

    def run_once(self):
        result = close_overdue_payments()
        self.stdout.write(f"Closed: {result.closed}, already paid: {result.paid}, try again later: {result.failed}")
