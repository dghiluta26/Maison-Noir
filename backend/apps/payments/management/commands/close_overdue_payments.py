import time

from django.core.management.base import BaseCommand, CommandError

from apps.payments.services import close_overdue_payments
from apps.payments.stripe_client import PaymentsNotConfigured


class Command(BaseCommand):
    help = "Cancels unpaid PaymentIntents after the reservation time and releases their stock."

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, metavar="MINUTES", help="keep running and repeat after MINUTES")

    def handle(self, *args, every=None, **options):
        if every is not None and every < 1:
            raise CommandError("--every must be at least 1 minute.")
        try:
            self.run_once()
            while every:
                time.sleep(every * 60)
                self.run_once()
        except PaymentsNotConfigured as error:
            raise CommandError(str(error)) from error
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")

    def run_once(self):
        result = close_overdue_payments()
        self.stdout.write(f"Closed: {result.closed}, already paid: {result.paid}, try again later: {result.failed}")
