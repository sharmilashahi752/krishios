from django.core.management.base import BaseCommand, CommandError

from accounts.models import TwoStep


class Command(BaseCommand):
    help = "Switch off two-step sign-in for one person, also a platform admin, who lost the phone and the recovery codes."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, username, **options):
        if not TwoStep.objects.filter(user__username=username).delete()[0]:
            raise CommandError("Two-step sign-in is not on for this username.")
        self.stdout.write("Switched off. The password stays the same.")
