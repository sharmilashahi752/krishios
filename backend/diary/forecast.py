"""How much each running crop may still give, from the farm's own finished seasons.

    picked so far + (usual yield of this area) x (the share past seasons gave after this day)

With no finished season of the crop on this farm it falls back to the planned yield and says so.
The range is what the farm's own seasons would each have given; with fewer than two there is none."""
import datetime as dt

from django.utils import timezone

from .models import CropCycle, Harvest

LATE_SHARE = 0.25  # past seasons had given this much by now, and nothing is picked yet
MAX_SEASONS = 6


def _seasons(farm, crops):
    """{crop: [(area, {day since planting: kg})]} of the newest finished seasons with a harvest."""
    from analytics.services import OWN_YEARS

    since = timezone.localdate() - dt.timedelta(days=366 * OWN_YEARS)
    done = list(CropCycle.objects.filter(farm=farm, crop__in=crops, status=CropCycle.Status.CLOSED, start_date__gte=since, area_ha__gt=0))
    picks = {}
    for cycle, date, kg in Harvest.objects.filter(cycle__in=done).values_list("cycle", "date", "quantity_kg"):
        picks.setdefault(cycle, []).append((date, kg))
    out = {}
    for c in done:
        seasons = out.setdefault(c.crop_id, [])
        if sum(kg for _, kg in picks.get(c.id, [])) > 0 and len(seasons) < MAX_SEASONS:
            seasons.append((c.area_ha, [((date - c.start_date).days, kg) for date, kg in picks[c.id]]))
    return out


def forecast(farm):
    from analytics.services import own_figures

    from .orders import kg_by_cycle

    today = timezone.localdate()
    running = list(CropCycle.objects.filter(farm=farm, status__in=[CropCycle.Status.GROWING, CropCycle.Status.HARVESTING])
                   .select_related("crop", "field").order_by("start_date", "id"))
    if not running:
        return []
    past = _seasons(farm, {c.crop_id for c in running})
    usual = {f["crop"]: f["yield"]["use"] for f in own_figures(farm) if "yield" in f}
    picked = kg_by_cycle(Harvest, running)
    out = []
    for c in running:
        have, seasons, day = float(picked.get(c.id, 0)), past.get(c.crop_id, []), (today - c.start_date).days
        planned = c.planned_yield_kg or c.crop.expected_yield_kg_per_ha * c.area_ha
        row = {"cycle": c.id, "crop": c.crop.name, "field": c.field.name if c.field else "", "picked_kg": round(have, 1),
               "planned_kg": round(planned, 1), "seasons": len(seasons), "low_kg": None, "high_kg": None, "late": False}
        if seasons:
            later = [(sum(kg for d, kg in picks if d > day), sum(kg for _, kg in picks), area) for area, picks in seasons]
            after = sum(rest / total for rest, total, _ in later) / len(later)
            total = have + after * usual.get(c.crop_id, c.crop.expected_yield_kg_per_ha) * c.area_ha
            row["late"] = not have and 1 - after >= LATE_SHARE
            if len(seasons) > 1:
                each = [have + rest / area * c.area_ha for rest, _, area in later]
                # The middle figure also leans on the KrishiOS yield, so it can lie outside the farm's own seasons.
                row["low_kg"], row["high_kg"] = round(min(*each, total), 1), round(max(*each, total), 1)
        else:
            total = max(planned, have)
        out.append({**row, "forecast_kg": round(total, 1), "still_kg": round(total - have, 1)})
    return out
