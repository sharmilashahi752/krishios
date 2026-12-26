"""Price alerts: the farm chooses a crop and a price, and hears when the Kalimati average reaches it."""
import datetime as dt

from django.utils import timezone

from crops.market import crop_prices, refresh_if_due

from .models import PriceAlert

FRESH_DAYS = 3  # an older price is not news


def reached(alert, price):
    return price["avg"] <= alert.price_npr_per_kg if alert.below else price["avg"] >= alert.price_npr_per_kg


def signals(farm):
    from .signals import _signal

    alerts = list(PriceAlert.objects.filter(farm=farm).select_related("crop"))
    if alerts:
        refresh_if_due(wait=False)
    prices = {a.crop_id: crop_prices(a.crop, days=30) for a in alerts}
    for a in alerts:
        price = prices[a.crop_id]
        if price and price["date"] >= timezone.localdate() - dt.timedelta(days=FRESH_DAYS) and reached(a, price):
            yield _signal("price_below" if a.below else "price_reached", "amber" if a.below else "green", "/market", f"{a.crop.name}-{a.price_npr_per_kg:g}",
                          money=True, crop=a.crop.name, price=price["avg"], target=float(a.price_npr_per_kg), date=price["date"])


def tell_all():
    """After new prices came in, so nobody has to open the farm first. Each alert is told at most once a week."""
    from farms.models import Farm

    from .notify import send_signals

    for farm in Farm.objects.filter(price_alerts__isnull=False).distinct().select_related("organization"):
        send_signals(farm, list(signals(farm)))
