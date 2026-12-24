"""Weather: district lookup, forecast cache, crop warnings, access. No network."""
import datetime as dt
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.utils import timezone

from copilot.models import Conversation
from crops.models import Crop
from diary.models import CropCycle, Task
from farms.models import Farm
from tests.test_api import crops, farm_setup, register  # noqa: F401 (fixtures)
from weather import services
from weather.districts import DISTRICTS, find


def api_reply(**over):
    """An Open-Meteo style answer: 7 mild dry days from today unless overridden."""
    start = timezone.localdate()
    dates = [(start + dt.timedelta(days=i)).isoformat() for i in range(7)]
    daily = {"time": dates, "weather_code": [0] * 7, "temperature_2m_max": [24.0] * 7, "temperature_2m_min": [9.0] * 7,
             "precipitation_sum": [0.0] * 7, "precipitation_probability_max": [5] * 7, "wind_speed_10m_max": [8.0] * 7,
             "et0_fao_evapotranspiration": [2.0] * 7}
    daily.update(over)
    return {"daily": daily, "hourly": {"time": [f"{d}T{h:02}:00" for d in dates for h in range(24)],
                                       "relative_humidity_2m": [95 if h < 6 else 60 for _ in dates for h in range(24)]}}


def day(i=0, **kw):
    return {"date": f"2026-12-{20 + i}", "code": 0, "temp_max": 24, "temp_min": 9, "rain_mm": 0, "rain_chance": 5,
            "wind_kmh": 8, "humid_hours": 0, **kw}


def codes(days, crops=(), tasks=()):
    return {a["code"]: a for a in services.advice(days, set(crops), list(tasks))}


# ---------------------------------------------------------------- districts

def test_district_table_and_lookup():
    assert len(DISTRICTS) == len({d.name for d in DISTRICTS}) == len({d.name_ne for d in DISTRICTS}) == 77
    assert all(26.3 < d.lat < 30.5 and 80 < d.lon < 88.3 for d in DISTRICTS)
    for text in ("banke", " BANKE ", "Banke district", "बाँके"):
        assert find(text).name == "Banke"
    assert find("Kavre").name == "Kavrepalanchok"
    assert find("Nawalparasi") is None and find("Rukum") is None  # each is two districts now
    assert find("") is None and find("Delhi") is None


# ---------------------------------------------------------------- warnings

def test_rain_limits():
    assert "heavy_rain" not in codes([day(rain_mm=49.9)])
    a = codes([day(rain_mm=50), day(1, rain_mm=80)])["heavy_rain"]
    assert a["mm"] == 80 and a["dates"] == ["2026-12-20", "2026-12-21"]


def test_cold_and_heat_only_for_sensitive_crops():
    assert "cold_night" in codes([day(temp_min=3)], {"Potato", "Cabbage"})
    assert codes([day(temp_min=3)], {"Potato", "Cabbage"})["cold_night"]["crops"] == ["Potato"]
    assert "cold_night" not in codes([day(temp_min=3)], {"Cabbage"})
    assert "cold_night" not in codes([day(temp_min=3.1)], {"Potato"})
    assert "heat" in codes([day(temp_max=35)], {"Tomato"})
    assert "heat" not in codes([day(temp_max=35)], {"Potato"})


def test_late_blight_needs_two_days_running():
    wet = dict(temp_min=10, humid_hours=6)
    assert "late_blight" not in codes([day(0, **wet), day(1), day(2, **wet)], {"Potato"})
    assert codes([day(0), day(1, **wet), day(2, **wet)], {"Potato"})["late_blight"]["dates"] == ["2026-12-21", "2026-12-22"]
    assert "late_blight" not in codes([day(0, **wet), day(1, **wet)], {"Cabbage"})


def test_tasks_that_rain_would_spoil():
    due = dt.date(2026, 12, 20)
    tasks = [SimpleNamespace(title=t, due_date=due) for t in ("Cabbage: Top-dress fertilizer", "Repair fence")]
    found = [a for a in services.advice([day(rain_mm=12)], set(), tasks) if a["code"] == "task_in_rain"]
    assert [a["task"] for a in found] == ["Cabbage: Top-dress fertilizer"]
    assert "task_in_rain" not in codes([day(rain_mm=5)], (), tasks)


def test_dry_week_and_spray_days():
    week = [day(i) for i in range(7)]
    assert codes(week, {"Cabbage"})["dry_week"]["days"] == 7
    assert "dry_week" not in codes(week)  # nothing planted
    days = [day(0), day(1, wind_kmh=16), day(2, rain_mm=1), day(3, rain_chance=31), day(4, rain_chance=None)]
    assert codes(days)["dry_calm_days"]["dates"] == ["2026-12-20"]


# ---------------------------------------------------------------- forecast and API

def test_forecast_is_cached_and_old_copy_survives_an_outage(monkeypatch):
    calls = []
    monkeypatch.setattr(services, "fetch_json", lambda url: calls.append(url) or api_reply())
    d = find("Banke")
    f = services.forecast(d)
    assert len(f["days"]) == 7 and f["days"][0]["humid_hours"] == 6 and not f["stale"]
    services.forecast(d)
    assert len(calls) == 1

    def down(url):
        calls.append(url)
        raise OSError("down")

    monkeypatch.setattr(services, "fetch_json", down)
    monkeypatch.setattr(services, "FRESH", dt.timedelta(0))
    assert services.forecast(d)["stale"]
    services.forecast(d)
    assert len(calls) == 2, "does not retry straight after a failure"
    cache.clear()
    with pytest.raises(services.WeatherUnavailable):
        services.forecast(d)


def test_nobody_waits_for_a_new_forecast_while_there_is_one(monkeypatch, settings):
    settings.FETCH_IN_BACKGROUND = True
    started, d = [], find("Banke")
    monkeypatch.setattr(services.background, "start", lambda work, *args: started.append((work, args)))
    monkeypatch.setattr(services, "fetch_json", lambda url: api_reply())
    first = services.forecast(d)
    assert not started  # there was none: worth waiting for
    monkeypatch.setattr(services, "FRESH", dt.timedelta(0))
    again = services.forecast(d)
    services.forecast(d)
    assert again["fetched_at"] == first["fetched_at"] and not again["stale"] and len(started) == 1
    started[0][0](*started[0][1])
    assert services.forecast(d)["fetched_at"] > first["fetched_at"]
    monkeypatch.setattr(services, "fetch_json", lambda url: {"error": True})
    started[-1][0](*started[-1][1])
    assert services.forecast(d)["stale"]  # the last try failed, and the page says so


def test_broken_reply_counts_as_unavailable(monkeypatch):
    monkeypatch.setattr(services, "fetch_json", lambda url: {"error": True})
    with pytest.raises(services.WeatherUnavailable):
        services.forecast(find("Banke"))


def test_weather_endpoint_access_and_content(farm_setup, monkeypatch):
    fid, url = farm_setup["farm"], f"/api/farms/{farm_setup['farm']}/weather/"
    assert farm_setup["owner"].get(url).data["status"] == "unavailable"
    cache.clear()
    sent = []
    monkeypatch.setattr(services, "fetch_json", lambda u: sent.append(u) or api_reply(temperature_2m_min=[2.0] * 7))
    farm, today = Farm.objects.get(id=fid), timezone.localdate()
    CropCycle.objects.create(farm=farm, crop=Crop.objects.get(name="Potato"), area_ha=0.1, start_date=today, status="growing")
    CropCycle.objects.create(farm=farm, crop=Crop.objects.get(name="Tomato"), area_ha=0.1, start_date=today, status="closed")
    r = farm_setup["worker"].get(url)
    assert r.status_code == 200 and r.data["status"] == "ok" and r.data["district_ne"] == "बाँके"
    assert r.data["advice"][0]["code"] == "cold_night" and r.data["advice"][0]["crops"] == ["Potato"]
    assert "Main" not in sent[0] and "sita" not in sent[0].lower()  # only the district position is sent
    assert register("hari", "Hari Farm").get(url).status_code == 404

    farm_setup["owner"].patch(f"/api/farms/{fid}/", {"district": "Nawalparasi"}, format="json")
    assert farm_setup["owner"].get(url).data["status"] == "no_district"


def test_farm_without_growing_crops_or_with_done_tasks(farm_setup, monkeypatch):
    monkeypatch.setattr(services, "fetch_json", lambda u: api_reply(precipitation_sum=[12.0] * 7))
    farm = Farm.objects.get(id=farm_setup["farm"])
    for status in ("todo", "done"):
        Task.objects.create(farm=farm, title=f"Harvest {status}", due_date=timezone.localdate(), status=status)
    found = [a["task"] for a in services.farm_weather(farm)["advice"] if a["code"] == "task_in_rain"]
    assert found == ["Harvest todo"]


def test_copilot_answers_weather_offline(farm_setup, monkeypatch):
    monkeypatch.setattr(services, "fetch_json", lambda u: api_reply())
    owner = farm_setup["owner"]
    conv = owner.post("/api/conversations/", {"farm": farm_setup["farm"]}, format="json").data
    r = owner.post(f"/api/conversations/{conv['id']}/ask/", {"message": "Will it rain tomorrow?"}, format="json")
    assert r.status_code in (200, 201), r.data
    text = Conversation.objects.get(id=conv["id"]).messages.order_by("-id").first().content
    assert "Weather in Banke" in text
