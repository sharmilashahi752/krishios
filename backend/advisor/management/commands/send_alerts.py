"""Run once or twice a day, so people have their alerts before they open the app."""
import datetime as dt
import logging

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import Organization, SentOnce
from advisor.models import Notification
from advisor.notify import send_plan_notices, send_signals
from advisor.signals import collect
from farms import sensors
from farms.models import Farm

log = logging.getLogger(__name__)
KEEP_DAYS = 90


class Command(BaseCommand):
    help = "Check every farm and put new alerts in its members' notifications."

    def handle(self, *args, **opts):
        settings.FETCH_IN_BACKGROUND = False  # this program ends before a background fetch would
        before, failed = Notification.objects.count(), 0
        for farm in Farm.objects.select_related("organization"):
            try:
                send_signals(farm, collect(farm))
            except Exception:  # one farm's bad record must not stop the others
                log.exception("Alerts for farm %s failed", farm.id)
                failed += 1
        for org in Organization.objects.select_related("subscription__tier"):
            send_plan_notices(org)
        new = Notification.objects.count() - before
        Notification.objects.filter(created_at__lt=timezone.now() - dt.timedelta(days=KEEP_DAYS)).delete()
        sensors.forget_old()
        # A phone sends its waiting records long before this.
        SentOnce.objects.filter(created_at__lt=timezone.now() - dt.timedelta(days=KEEP_DAYS)).delete()
        self.stdout.write(f"{new} new notifications" + (f", {failed} farms failed" if failed else ""))
