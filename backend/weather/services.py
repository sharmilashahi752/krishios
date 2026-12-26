"""Seven-day forecast for a farm's district, and what it means for the crops.

Forecast data: Open-Meteo.com (CC BY 4.0). The free service needs no key and is
for non-commercial use only.
"""
import datetime as dt
import json
import logging
import re
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from config import background
from diary.models import CropCycle, Task

from .districts import District, find
from .irrigation import water_need

log = logging.getLogger(__name__)

DAYS = 7
TIMEOUT_S = 8
FRESH = dt.timedelta(hours=1)
OLD = dt.timedelta(hours=6)
KEEP_S = 24 * 3600  # an old forecast is better than none when the service is down
RETRY_S = 120  # after a failure, do not make every page wait for the timeout

# Nepal's DHM calls 50-100 mm in 24 hours heavy rain and 10-50 mm moderate.
HEAVY_MM, MODERATE_MM = 50, 10
DRY_MM, DRY_WEEK_MM = 1, 5
SPRAY_MAX_WIND_KMH, SPRAY_MAX_RAIN_CHANCE = 15, 30
# Air temperature in a forecast is measured about 2 m up; leaves on a clear night are colder.
COLD_C, COLD_CROPS = 3, {"Tomato", "Potato", "Cucumber"}
HEAT_C, HEAT_CROPS = 35, {"Tomato"}  # fruit set drops above this
# Hutton Criteria for late blight: on two days running, at least 10 °C all day
# and at least 6 hours with 90% humidity. Developed for potatoes in Britain.
BLIGHT_MIN_C, BLIGHT_RH, BLIGHT_HOURS, BLIGHT_CROPS = 10, 90, 6, {"Tomato", "Potato"}

RAIN_SENSITIVE_TASK = re.compile(
    r"fertili[sz]er|spray|pesticide|harvest|sow|transplant|seed tubers|मल|छर्क|विषादी|टिप्|रोप", re.I)

DAILY = ["weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_sum",
         "precipitation_probability_max", "wind_speed_10m_max", "et0_fao_evapotranspiration"]


class WeatherUnavailable(Exception):
    pass


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
        return json.load(r)


def _download(d: District) -> list[dict]:
    query = urllib.parse.urlencode({
        "latitude": d.lat, "longitude": d.lon, "daily": ",".join(DAILY), "hourly": "relative_humidity_2m",
        "timezone": settings.TIME_ZONE, "forecast_days": DAYS,
    }, safe=",/")
    raw = fetch_json(f"{settings.WEATHER_API_URL}?{query}")
    daily, hourly = raw["daily"], raw["hourly"]
    humid = {}
    for time, rh in zip(hourly["time"], hourly["relative_humidity_2m"]):
        humid[time[:10]] = humid.get(time[:10], 0) + (rh is not None and rh >= BLIGHT_RH)
    days = []
    for i, date in enumerate(daily["time"]):
        code, tmax, tmin, rain, chance, wind, et0 = (daily[k][i] for k in DAILY)
        if None in (tmax, tmin, rain):
            continue
        days.append({"date": date, "code": code, "temp_max": tmax, "temp_min": tmin, "rain_mm": rain,
                     "rain_chance": chance, "wind_kmh": wind, "humid_hours": humid.get(date, 0), "et0_mm": et0})
    if not days:
        raise ValueError("The forecast has no days")
    return days


def _refresh(d: District, key: str, failed: str) -> dict | None:
    try:
        saved = {"days": _download(d), "fetched_at": timezone.now()}
        cache.set(key, saved, KEEP_S)
        return saved
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        log.warning("Forecast for %s failed: %s", d.name, str(e)[:200])
        cache.set(failed, True, RETRY_S)
        return None
    finally:
        cache.delete(f"weather-busy:{d.lat},{d.lon}")


def forecast(d: District) -> dict:
    """{"days", "fetched_at", "stale"}. Cached per district, shared by all its farms."""
    key, failed = f"weather:{d.lat},{d.lon}", f"weather-failed:{d.lat},{d.lon}"
    saved = cache.get(key)
    stale = False
    if not saved or timezone.now() - saved["fetched_at"] > FRESH:
        stale = True
        if not cache.get(failed):
            if saved and background.allowed():
                # Some hours old is good enough to show at once. Called old only when a new one did not come.
                stale = timezone.now() - saved["fetched_at"] > OLD
                if cache.add(f"weather-busy:{d.lat},{d.lon}", True, 60):
                    background.start(_refresh, d, key, failed)
            else:
                new = _refresh(d, key, failed)
                saved, stale = new or saved, new is None
    today = timezone.localdate().isoformat()
    days = [x for x in saved["days"] if x["date"] >= today] if saved else []
    if not days:
        raise WeatherUnavailable
    return {"days": days, "fetched_at": saved["fetched_at"], "stale": stale}


def advice(days: list[dict], crops: set[str], tasks: list[Task]) -> list[dict]:
    """Farm warnings, most urgent first. The frontend writes the sentence for each
    `code` in the user's language; `level` is red, amber, blue or green."""
    out = []

    def add(level, code, dates, **params):
        out.append({"level": level, "code": code, "dates": dates, **params})

    heavy = [d for d in days if d["rain_mm"] >= HEAVY_MM]
    if heavy:
        add("red", "heavy_rain", [d["date"] for d in heavy], mm=max(d["rain_mm"] for d in heavy))

    hit = sorted(crops & COLD_CROPS)
    cold = [d for d in days if d["temp_min"] <= COLD_C]
    if hit and cold:
        add("red", "cold_night", [d["date"] for d in cold], temp=min(d["temp_min"] for d in cold), crops=hit)

    hit = sorted(crops & BLIGHT_CROPS)
    ok = [d["temp_min"] >= BLIGHT_MIN_C and d["humid_hours"] >= BLIGHT_HOURS for d in days]
    risky = [d["date"] for i, d in enumerate(days) if ok[i] and ((i > 0 and ok[i - 1]) or (i + 1 < len(ok) and ok[i + 1]))]
    if hit and risky:
        add("amber", "late_blight", risky, crops=hit)

    by_date = {d["date"]: d for d in days}
    for t in tasks:
        day = by_date.get(t.due_date.isoformat())
        if day and day["rain_mm"] >= MODERATE_MM and RAIN_SENSITIVE_TASK.search(t.title):
            add("amber", "task_in_rain", [day["date"]], task=t.title, mm=day["rain_mm"])

    hit = sorted(crops & HEAT_CROPS)
    hot = [d for d in days if d["temp_max"] >= HEAT_C]
    if hit and hot:
        add("amber", "heat", [d["date"] for d in hot], temp=max(d["temp_max"] for d in hot), crops=hit)

    total = sum(d["rain_mm"] for d in days)
    if crops and len(days) >= 5 and total < DRY_WEEK_MM:
        add("blue", "dry_week", [], mm=round(total, 1), days=len(days))

    calm = [d["date"] for d in days if d["rain_mm"] < DRY_MM
            and d["rain_chance"] is not None and d["rain_chance"] <= SPRAY_MAX_RAIN_CHANCE
            and d["wind_kmh"] is not None and d["wind_kmh"] <= SPRAY_MAX_WIND_KMH]
    if calm:
        add("green", "dry_calm_days", calm)
    return out


def farm_weather(farm) -> dict:
    d = find(farm.district)
    if d is None:
        return {"status": "no_district", "district": None, "days": [], "advice": [], "irrigation": []}
    where = {"district": d.name, "district_ne": d.name_ne, "headquarters": d.headquarters}
    try:
        f = forecast(d)
    except WeatherUnavailable:
        return {"status": "unavailable", **where, "days": [], "advice": [], "irrigation": []}
    cycles = list(CropCycle.objects.filter(farm=farm, status__in=["growing", "harvesting"])
                  .select_related("crop", "field").order_by("start_date", "id"))
    crops = {c.crop.name for c in cycles}
    tasks = list(Task.objects.filter(farm=farm, due_date__gte=f["days"][0]["date"], due_date__lte=f["days"][-1]["date"])
                 .exclude(status=Task.Status.DONE).order_by("due_date", "id"))
    from farms.sensors import soil_of_fields

    soil, field_of = soil_of_fields(farm), {c.id: c.field_id for c in cycles}
    return {"status": "ok", **where, **f, "advice": advice(f["days"], crops, tasks),
            "irrigation": [{**r, "soil": soil.get(field_of[r["cycle"]])} for r in water_need(f["days"], cycles)]}
