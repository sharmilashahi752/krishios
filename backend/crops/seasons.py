"""In which months a crop usually sells for more, from years of Kalimati prices.

Each month's average is divided by the average of the twelve months around it, so a year
that was dear as a whole, or prices rising over the years, do not count as a season. The
level of a month is the middle value over the years, so one strange year does not decide.
"""
import statistics as st
from collections import defaultdict

from django.core.cache import cache
from django.db.models import Avg, Count, Max
from django.db.models.functions import ExtractMonth, ExtractYear

from .market import MARKET, is_import
from .models import MarketPrice

MIN_DAYS = 8  # days with a price, for a month to count
MIN_YEARS = 4  # years behind every month of the pattern
MIN_TEST_YEARS = 3
AHEAD = (2, 3, 4)  # months from planting to selling, for the check


def _levels(series, before=None):
    """{month 0-11: {year: level}} from [{year*12+month: price}], one per variety.
    `before` leaves out everything from that month number on."""
    found = defaultdict(lambda: defaultdict(list))
    for prices in series:
        for t, p in prices.items():
            around = range(t - 6, t + 6)
            if before is not None and around[-1] >= before:
                continue
            near = [prices[k] for k in around if k in prices]
            if len(near) >= 10:
                found[t % 12][t // 12].append(p / st.fmean(near))
    return {m: {y: st.fmean(v) for y, v in years.items()} for m, years in found.items()}


def _pattern(levels):
    if len(levels) < 12 or min(len(y) for y in levels.values()) < MIN_YEARS:
        return None
    return {m: st.median(y.values()) for m, y in levels.items()}


def _check(series):
    """Would the pattern have helped? Each year is guessed from the years before it only:
    the price some months later, as the price of the day, and the same moved by the pattern.
    Returns (typical error unmoved, typical error moved, years) or None."""
    plain, moved, tested = [], [], set()
    for year in sorted({t // 12 for prices in series for t in prices}):
        known = _pattern(_levels(series, before=year * 12))
        if not known:
            continue
        for prices in series:
            for t in range(year * 12, year * 12 + 12):
                for h in AHEAD:
                    if t in prices and t + h in prices:
                        real = prices[t + h]
                        plain.append(abs(prices[t] - real) / real)
                        moved.append(abs(prices[t] * known[(t + h) % 12] / known[t % 12] - real) / real)
                        tested.add(year)
    return (st.median(plain), st.median(moved), len(tested)) if len(tested) >= MIN_TEST_YEARS else None


def price_seasons() -> list[dict]:
    """Per crop with enough history: the twelve months, and whether the pattern may move a price."""
    rows = MarketPrice.objects.filter(market=MARKET).order_by()
    state = rows.aggregate(n=Count("id"), last=Max("id"))
    key = f"price-seasons-{state['n']}-{state['last']}"
    out = cache.get(key)
    if out is None:
        out = _measure(rows)
        cache.set(key, out, 86400)
    return out


def _measure(rows) -> list[dict]:
    crops = defaultdict(lambda: defaultdict(dict))
    for r in (rows.values("crop_id", "crop__name", "commodity", y=ExtractYear("date"), m=ExtractMonth("date"))
              .annotate(avg=Avg("avg_npr_per_kg"), days=Count("id")).filter(days__gte=MIN_DAYS)):
        if not is_import(r["commodity"]):
            crops[r["crop_id"], r["crop__name"]][r["commodity"]][r["y"] * 12 + r["m"] - 1] = r["avg"]
    out = []
    for (crop, name), by_variety in sorted(crops.items(), key=lambda kv: kv[0][1]):
        series = list(by_variety.values())
        levels = _levels(series)
        pattern = _pattern(levels)
        if not pattern:
            continue
        check = _check(series)
        years = sorted({y for m in levels.values() for y in m})
        out.append({
            "crop": crop, "name": name, "from": years[0], "to": years[-1],
            "months": [{"month": m + 1, "level": round(pattern[m], 3), "years": len(levels[m]),
                        "above": sum(v > 1 for v in levels[m].values())} for m in range(12)],
            # May the planner move a price by it? Only where that would have been nearer the truth.
            "helps": bool(check and check[1] < check[0]),
            "check": {"plain": round(check[0], 3), "moved": round(check[1], 3), "years": check[2]} if check else None,
            "sources": sorted(set(rows.filter(crop_id=crop).exclude(source="").values_list("source", flat=True))),
        })
    return out
