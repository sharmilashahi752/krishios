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


def enough(farm):
    """For each crop with open orders: kg promised, kg in store, and kg the running cycles may still give.

    "May still give" is the planned yield minus what was picked, so it is a plan and not a promise."""
    promised, first = defaultdict(float), {}
    for o in still_open(farm):
        promised[o.crop] += o.left_kg
        first.setdefault(o.crop, o.deliver_on)
    out = []
    for crop, kg in promised.items():
        cycles = CropCycle.objects.filter(farm=farm, crop=crop).exclude(status=CropCycle.Status.CLOSED)

        def by_cycle(model):
            return dict(model.objects.filter(cycle__in=cycles).order_by().values_list("cycle").annotate(Sum("quantity_kg")))

        picked, sold = by_cycle(Harvest), by_cycle(Sale)
        store = sum(max(picked.get(c.id, 0) - sold.get(c.id, 0), 0) for c in cycles)
        coming = sum(max((c.planned_yield_kg or 0) - picked.get(c.id, 0), 0) for c in cycles)
        out.append({"crop": crop.name, "promised_kg": round(kg, 1), "store_kg": round(store, 1), "coming_kg": round(coming, 1),
                    "short_kg": round(max(kg - store - coming, 0), 1), "first": first[crop]})
    return sorted(out, key=lambda r: -r["short_kg"])
