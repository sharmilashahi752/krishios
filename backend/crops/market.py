"""Daily wholesale prices from the Kalimati Fruits and Vegetable Market.

The market publishes one day at a time, so KrishiOS saves each day it sees and
the history grows from there. Prices are refreshed when somebody opens them, or
on a schedule with `python manage.py fetch_market_prices`.
"""
import datetime as dt
import json
import logging
import re
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from config import background

from .models import Crop, MarketPrice

log = logging.getLogger(__name__)

MARKET = "Kalimati (wholesale)"
TIMEOUT_S = 8
CHECK_EVERY_S = 3600  # the list can change during the morning
RETRY_S = 120
HISTORY_DAYS = 90
# Kalimati's name for a crop, where it differs from ours.
KALIMATI_NAMES = {"Cauliflower": "Cauli"}


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
        return json.load(r)


def is_import(commodity: str) -> bool:
    return "indian" in commodity.casefold()


def crop_matchers():
    """[(crop, pattern)] to find the market's names of our crops. The name must start with the
    crop's, so "Sweet Potato" and "Tree Tomato" stay out."""
    return [(c, re.compile(rf"{re.escape(KALIMATI_NAMES.get(c.name, c.name))}\b", re.I)) for c in Crop.objects.filter(active=True)]


def refresh() -> int:
    """Download today's list and save the rows for our crops. Returns how many.
    Raises OSError, or ValueError when the reply is not what we expect."""
    raw = fetch_json(settings.MARKET_PRICE_URL)
    try:
        date = dt.date.fromisoformat(raw["date"])
        listed = [(p["commodityname"].strip(), p["commodityunit"].strip().casefold(),
                   float(p["minprice"]), float(p["maxprice"]), float(p["avgprice"])) for p in raw["prices"]]
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"Unexpected reply from the market: {e!r}") from e
    saved = 0
    for crop, own in crop_matchers():
        for name, unit, low, high, avg in listed:
            if unit == "kg" and own.match(name) and 0 < low <= avg <= high:
                MarketPrice.objects.update_or_create(
                    crop=crop, date=date, market=MARKET, commodity=name,
                    defaults={"min_npr_per_kg": low, "max_npr_per_kg": high, "avg_npr_per_kg": avg})
                saved += 1
    if saved:
        from advisor import prices

        try:
            prices.tell_all()
        except Exception:  # the prices are saved; an alert that failed must not undo that
            log.exception("Price alerts failed")
    return saved


def _refresh_now() -> str:
    try:
        refresh()
        state = "ok"
    except (OSError, ValueError) as e:
        log.warning("Kalimati prices failed: %s", str(e)[:200])
        state = "failed"
    cache.set("market-prices", state, CHECK_EVERY_S if state == "ok" else RETRY_S)
    cache.set("market-prices-last", state, None)
    cache.delete("market-prices-busy")
    return state


def refresh_if_due(wait=True) -> bool:
    """Refresh at most once an hour. False when the market could not be reached the last time.
    While prices of the last days are saved, nobody waits for the market's website;
    with wait=False not even when there are none."""
    state = cache.get("market-prices")
    if state is None:
        state = cache.get("market-prices-last", "ok")
        if not cache.add("market-prices-busy", True, 60):
            return state == "ok"  # somebody else is fetching them
        recent = timezone.localdate() - dt.timedelta(days=3)
        if background.allowed() and (not wait or MarketPrice.objects.filter(market=MARKET, date__gte=recent).exists()):
            background.start(_refresh_now)
        else:
            state = _refresh_now()
    return state == "ok"


def headline(rows) -> float | None:
    """Average over a day's varieties. Imports from India are left out when
    Nepali varieties were on sale, because they are not what the farm sells."""
    rows = [r for r in rows if not is_import(r.commodity)] or rows
    return round(sum(r.avg_npr_per_kg for r in rows) / len(rows), 2) if rows else None


def crop_prices(crop, days=HISTORY_DAYS) -> dict | None:
    """Latest day by variety, the last earlier day to compare with, and the history."""
    since = timezone.localdate() - dt.timedelta(days=days)
    by_date: dict[dt.date, list[MarketPrice]] = {}
    for p in MarketPrice.objects.filter(crop=crop, market=MARKET, date__gte=since).order_by("date", "commodity"):
        by_date.setdefault(p.date, []).append(p)
    if not by_date:
        return None
    history = [{"date": d, "avg": headline(rows)} for d, rows in by_date.items()]
    last = history[-1]
    previous = history[-2] if len(history) > 1 else None
    return {
        "date": last["date"], "avg": last["avg"], "previous": previous,
        "change": round(last["avg"] - previous["avg"], 2) if previous else None,
        "varieties": [{"name": p.commodity, "imported": is_import(p.commodity), "min": p.min_npr_per_kg,
                       "max": p.max_npr_per_kg, "avg": p.avg_npr_per_kg} for p in by_date[last["date"]]],
        "history": history,
    }


def farm_market(farm, with_money: bool) -> dict:
    """Prices for every crop, the farm's own crops first. Break-even and sale
    prices are the farm's money figures, so workers do not get them."""
    from diary.models import CropCycle, Sale

    fresh = refresh_if_due()
    cycles: dict[int, list[CropCycle]] = {}
    for c in CropCycle.objects.filter(farm=farm).exclude(status=CropCycle.Status.CLOSED):
        cycles.setdefault(c.crop_id, []).append(c)
    rows = []
    for crop in Crop.objects.filter(active=True):
        mine = cycles.get(crop.id, [])
        row = {"crop": crop.id, "name": crop.name, "growing": bool(mine), "price": crop_prices(crop)}
        if with_money:
            cost, kg = sum(c.planned_cost for c in mine), sum(c.planned_yield_kg for c in mine)
            sale = Sale.objects.filter(cycle__farm=farm, cycle__crop=crop).order_by("-date", "-id").first()
            row["break_even"] = round(cost / kg, 2) if cost > 0 and kg > 0 else None
            row["last_sale"] = {"date": sale.date, "price": float(sale.price_npr_per_kg)} if sale else None
        rows.append(row)
    rows.sort(key=lambda r: not r["growing"])  # stable: names stay in order
    return {"market": MARKET, "reachable": fresh, "today": timezone.localdate(), "crops": rows}
