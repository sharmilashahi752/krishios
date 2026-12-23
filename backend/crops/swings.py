"""How much each crop's price really moves from one year to the next at Kalimati.

A farmer plans with what a crop sold for in the same months before. The swing is how far off that
is: the monthly average of each variety is compared with the same month a year earlier, and the
spread of those changes is the swing. The usual ups and downs within a year and a steady rise over
the years are not counted as risk. Without at least MIN_YEARS of comparisons for a crop there is no
answer, and the planner keeps its assumption."""
import math
import statistics
from collections import defaultdict

from django.core.cache import cache
from django.db.models import Avg, Count
from django.db.models.functions import ExtractMonth, ExtractYear

from .market import MARKET, is_import
from .models import MarketPrice

MIN_DAYS = 8  # prices in a month, so that a few odd days do not stand for it
MIN_YEARS = 3  # years compared with the year before
MIN_MONTHS = MIN_YEARS * 10
LOW, HIGH = 0.05, 0.80  # the simulated seasons make no sense beyond these
KEEP_S = 6 * 3600
KEY = "price-swings-2"


def measure() -> dict[int, dict]:
    """{crop id: {"swing": 0.31, "years": 9, "from": 2014, "to": 2023}} for crops with enough history."""
    months = defaultdict(dict)  # (crop, commodity) -> {(year, month): average}
    rows = (MarketPrice.objects.filter(market=MARKET).order_by()
            .values("crop", "commodity", y=ExtractYear("date"), m=ExtractMonth("date"))
            .annotate(avg=Avg("avg_npr_per_kg"), days=Count("id")).filter(days__gte=MIN_DAYS))
    for r in rows:
        if r["avg"] > 0 and not is_import(r["commodity"]):
            months[r["crop"], r["commodity"]][r["y"], r["m"]] = r["avg"]
    changes = defaultdict(lambda: defaultdict(list))  # crop -> (year, month) -> change of each variety
    for (crop, _), avg in months.items():
        for (y, m), now in avg.items():
            before = avg.get((y - 1, m))
            if before:
                changes[crop][y, m].append(math.log(now / before))
    sources = defaultdict(list)
    for crop, source in MarketPrice.objects.filter(market=MARKET).exclude(source="").order_by("source").values_list("crop", "source").distinct():
        sources[crop].append(source)
    out = {}
    for crop, by_month in changes.items():
        years = {y for y, _ in by_month}
        if len(by_month) >= MIN_MONTHS and len(years) >= MIN_YEARS:
            sd = statistics.stdev(statistics.fmean(v) for v in by_month.values())
            out[crop] = {"swing": round(min(max(sd, LOW), HIGH), 3), "years": len(years), "from": min(years), "to": max(years),
                         "sources": sources.get(crop, [])}
    return out


def swings() -> dict[int, dict]:
    found = cache.get(KEY)
    if found is None:
        found = measure()
        cache.set(KEY, found, KEEP_S)
    return found
