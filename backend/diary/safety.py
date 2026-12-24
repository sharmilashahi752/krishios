"""Waiting days after a pesticide: how long the label says to wait before picking.

A use is stock of a pesticide taken out for a crop. The days come from the label and are typed in
with the item; without them nobody can say whether the wait is over, and this never guesses."""
import datetime as dt

from django.utils import timezone

from .models import CropCycle, InventoryItem, StockMovement


def _used(**where):
    return StockMovement.objects.filter(kind=StockMovement.Kind.OUT, item__category=InventoryItem.Category.PESTICIDE,
                                        **where).select_related("item", "cycle__crop").order_by("date", "id")


def still_waiting(farm):
    """Growing crops that should not be picked yet; one row for each crop cycle, with its latest safe day."""
    today, out = timezone.localdate(), {}
    for m in _used(cycle__farm=farm, date__lte=today).exclude(cycle__status=CropCycle.Status.CLOSED):
        if m.item.waiting_days:
            until = m.date + dt.timedelta(days=m.item.waiting_days)
            if until > today and (m.cycle_id not in out or until > out[m.cycle_id]["until"]):
                out[m.cycle_id] = {"cycle": m.cycle_id, "crop": m.cycle.crop.name, "item": m.item.name, "used": m.date, "until": until}
    return list(out.values())


def before_harvest(harvest):
    """Pesticide uses on this crop up to the day it was picked. `ok` is None when the label's days are not recorded."""
    rows = []
    for m in _used(cycle=harvest.cycle_id, date__lte=harvest.date):
        days, wait = (harvest.date - m.date).days, m.item.waiting_days
        rows.append({"name": m.item.name, "date": m.date, "days": days, "waiting_days": wait, "ok": None if wait is None else days >= wait})
    return rows


def without_crop(harvest):
    """How many pesticide uses in this crop's time were not linked to any crop, so they may belong here."""
    return _used(item__farm=harvest.cycle.farm_id, cycle=None, date__gte=harvest.cycle.start_date, date__lte=harvest.date).count()


def buyer_page(harvest):
    """What anyone with the link may read. No money, no amounts, no people."""
    c = harvest.cycle
    return {"farm": c.farm.name, "municipality": c.farm.municipality, "district": c.farm.district, "crop": c.crop.name,
            "planted": c.start_date, "harvested": harvest.date, "grade": harvest.grade, "sprays": before_harvest(harvest)}
