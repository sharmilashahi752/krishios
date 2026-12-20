from django.core.management.base import BaseCommand, CommandError

from crops.market import refresh


class Command(BaseCommand):
    help = "Save today's Kalimati wholesale prices. Run it once a day to keep the history complete."

    def handle(self, *args, **opts):
        try:
            n = refresh()
        except (OSError, ValueError) as e:
            raise CommandError(f"Could not get prices from Kalimati: {e}") from e
        self.stdout.write(self.style.SUCCESS(f"Saved {n} prices."))
