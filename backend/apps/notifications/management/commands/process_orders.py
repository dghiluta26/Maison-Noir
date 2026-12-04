import logging
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import Error as DatabaseError, close_old_connections

from apps.notifications import services
from apps.orders.shipping import ship_due_orders

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Ships the orders paid more than five minutes ago and sends the waiting order emails."

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, metavar="SECONDS", help="keep running and repeat after SECONDS")
        parser.add_argument("--retry-failed", action="store_true", help="first try the failed emails again")

    def handle(self, *args, every=None, retry_failed=False, **options):
        if every is not None and every < 1:
            raise CommandError("--every must be at least 1 second.")
        if retry_failed:
            self.stdout.write(f"Failed emails to try again: {services.retry_failed()}")
        try:
            self.run_once()
            while every:
                time.sleep(every)
                try:
                    close_old_connections()
                    self.run_once()
                except DatabaseError:
                    # For example the database is restarting: the next run continues.
                    logger.exception("The worker could not use the database.")
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")

    def run_once(self):
        shipped = ship_due_orders()
        result = services.send_due()
        if shipped or result.sent or result.failed:
            self.stdout.write(f"Orders shipped: {shipped}, emails sent: {result.sent}, not sent: {result.failed}")
            self.stdout.flush()
