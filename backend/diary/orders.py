"""Orders from buyers: what was promised, what of it was delivered, and whether the crop will be enough."""
from collections import defaultdict

from django.db.models import Sum

from .models import CropCycle, Harvest, Order, Sale


def with_delivered(orders):
    return orders.annotate(delivered=Sum("sales__quantity_kg"))


def still_open(farm):
    """Open orders with `left_kg`, the first delivery first."""
    rows = with_delivered(Order.objects.filter(farm=farm, closed=False)).select_related("crop").order_by("deliver_on", "id")
    return [o for o in rows if o.left_kg > 0.05]


def kg_by_cycle(model, cycles):
    """{cycle id: kg} of harvests or sales; a cycle without any is left out."""
    return dict(model.objects.filter(cycle__in=cycles).order_by().values_list("cycle").annotate(Sum("quantity_kg")))


def enough(farm):
    """For each crop with open orders: kg promised, kg in store, and kg the running cycles may still give.

    "May still give" comes from the farm's own finished seasons of the crop (forecast.py). Without any it is the
    planned yield minus what was picked. Either way it is not a promise."""
    from .forecast import forecast

    promised, first = defaultdict(float), {}
    for o in still_open(farm):
        promised[o.crop] += o.left_kg
        first.setdefault(o.crop, o.deliver_on)
    running = list(CropCycle.objects.filter(farm=farm, crop__in=promised).exclude(status=CropCycle.Status.CLOSED))
    picked, sold = kg_by_cycle(Harvest, running), kg_by_cycle(Sale, running)
    still = {r["cycle"]: r["still_kg"] for r in (forecast(farm) if promised else []) if r["seasons"]}
    out = []
    for crop, kg in promised.items():
        cycles = [c for c in running if c.crop_id == crop.id]
        store = sum(max(picked.get(c.id, 0) - sold.get(c.id, 0), 0) for c in cycles)
        coming = sum(still.get(c.id, max((c.planned_yield_kg or 0) - picked.get(c.id, 0), 0)) for c in cycles)
        out.append({"crop": crop.name, "promised_kg": round(kg, 1), "store_kg": round(store, 1), "coming_kg": round(coming, 1),
                    "short_kg": round(max(kg - store - coming, 0), 1), "first": first[crop]})
    return sorted(out, key=lambda r: -r["short_kg"])
