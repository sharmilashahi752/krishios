"""Soil moisture sensors: only a known key can send, and the farm hears when its own limit is passed."""
import datetime as dt

import pytest
from advisor import signals
from advisor.models import Notification
from diary.models import CropCycle
from django.core.cache import cache
from django.utils import timezone
from farms import sensors
from farms.models import Farm, Sensor, SensorReading
from rest_framework.test import APIClient

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops  # noqa: F401
from .test_tenants import send, two  # noqa: F401

URL = "/api/sensor-reading/"


@pytest.fixture
def one(two):  # noqa: F811
    cache.clear()
    a, mine, b, _ = two
    s = Sensor.objects.get(id=mine["sensors"])
    key = send(a, f"/api/sensors/{s.id}/key/", 200)["key"]

    def put(k=key, **body):
        return APIClient().post(URL, body, format="json", headers={"X-Sensor-Key": k} if k else {})
    return {"a": a, "b": b, "farm": Farm.objects.get(id=mine["farms"]), "id": s.id, "put": put, "key": key}


def codes(farm):
    return [s["code"] for s in sensors.signals(farm)]


def later(sensor, **ago):
    Sensor.objects.filter(id=sensor).update(last_at=timezone.now() - dt.timedelta(**ago))
    SensorReading.objects.filter(sensor=sensor).update(at=timezone.now() - dt.timedelta(**ago))


def test_only_a_known_key_can_send(one):
    for bad in ("", "x", one["key"] + "a"):
        assert one["put"](bad, moisture_pct=40).status_code == 401
    assert not SensorReading.objects.exists()
    assert one["put"](moisture_pct=40).data == {"moisture_pct": 40}
    fresh = send(one["a"], f"/api/sensors/{one['id']}/key/", 200)["key"]
    assert one["put"](moisture_pct=40).status_code == 401 and one["put"](fresh, moisture_pct=41).status_code == 200
    assert one["b"].post(f"/api/sensors/{one['id']}/key/").status_code == 404
    row = one["a"].get(f"/api/sensors/{one['id']}/").data
    assert row["last_pct"] == 41 and "key_hash" not in row
    # What the board sends cannot be written by hand.
    one["a"].patch(f"/api/sensors/{one['id']}/", {"last_pct": 5, "key_hash": "x"}, format="json")
    assert Sensor.objects.get(id=one["id"]).last_pct == 41


@pytest.mark.parametrize("bad", [{}, {"raw": "1"}, {"raw": True}, {"raw": 1e300}, {"moisture_pct": 101}, {"moisture_pct": -1}, {"raw": 5, "temperature_c": 900}])
def test_a_broken_reading_is_refused(one, bad):
    assert one["put"](**bad).status_code == 400 and not SensorReading.objects.exists()
    assert APIClient().post(URL, "[1]", content_type="application/json", headers={"X-Sensor-Key": one["key"]}).status_code == 400
    assert APIClient().post(URL, '{"raw": NaN}', content_type="application/json", headers={"X-Sensor-Key": one["key"]}).status_code == 400


def test_the_percentage_lies_between_the_farmers_two_readings(one):
    url = f"/api/sensors/{one['id']}/"
    assert one["put"](raw=2900).data == {"moisture_pct": None} and not SensorReading.objects.exists()  # not set up yet
    assert one["a"].patch(url, {"dry_raw": 2900, "wet_raw": 2900}, format="json").status_code == 400
    r = one["a"].patch(url, {"dry_raw": 2900, "wet_raw": 1300}, format="json")  # most cheap sensors read lower when wet
    assert r.data["last_pct"] == 0  # the last reading is worked out again at once
    assert [one["put"](raw=x).data["moisture_pct"] for x in (2100, 1300, 1000, 3300)] == [50, 100, 100, 0]
    assert SensorReading.objects.count() == 1  # sent within five minutes, so only the newest is kept
    later(one["id"], minutes=6)
    one["put"](raw=2100, temperature_c=18.5)
    assert SensorReading.objects.count() == 2
    points = one["a"].get(f"{url}readings/").data
    assert points[-1]["temperature_c"] == 18.5 and len(points) in (1, 2)


def test_a_dry_field_is_told_at_once_and_a_wet_one_needs_no_water(one, monkeypatch):
    farm = one["farm"]
    one["put"](moisture_pct=20)
    assert codes(farm) == []  # nobody said what is too dry
    one["a"].patch(f"/api/sensors/{one['id']}/", {"water_below_pct": 35}, format="json")
    one["put"](moisture_pct=50)
    assert codes(farm) == [] and not Notification.objects.filter(code="soil_dry").exists()
    one["put"](moisture_pct=30)
    one["put"](moisture_pct=29)
    assert codes(farm) == ["soil_dry"] and Notification.objects.filter(code="soil_dry", farm=farm).count() == farm.organization.memberships.count()

    cycle = CropCycle.objects.filter(farm=farm).first()
    cycle.field_id = Sensor.objects.get(id=one["id"]).field_id
    cycle.status = "growing"
    cycle.save()

    def water():
        soil = sensors.soil_of_fields(farm).get(cycle.field_id)
        row = {"cycle": cycle.id, "crop": "Tomato", "net_mm": 40, "net_m3": 3, "days": 7, "soil": soil}
        monkeypatch.setattr("weather.services.farm_weather", lambda f: {"status": "ok", "advice": [], "irrigation": [row]})
        return [s["code"] for s in signals.collect(farm) if s["code"] in ("water", "soil_dry", "sensor_silent")]
    assert water() == ["soil_dry"]  # said once, by the better witness
    one["put"](moisture_pct=60)
    assert water() == []
    later(one["id"], hours=30)
    assert water() == ["water", "sensor_silent"]  # an old reading is not trusted


def test_each_dry_spell_is_told_once(one):
    def told():
        return Notification.objects.filter(code="soil_dry").values("key").distinct().count()

    one["put"](moisture_pct=20)
    one["a"].patch(f"/api/sensors/{one['id']}/", {"water_below_pct": 35}, format="json")
    one["put"](moisture_pct=20)
    assert told() == 1  # it was dry already when the limit was set
    for pct in (36, 34, 37, 33):  # wobbles around the limit
        one["put"](moisture_pct=pct)
    assert told() == 1
    one["put"](moisture_pct=70)  # watered
    later(one["id"], days=2)
    from unittest import mock
    with mock.patch.object(sensors.timezone, "now", return_value=timezone.now() + dt.timedelta(hours=1)):
        one["put"](moisture_pct=30)
    assert told() == 2  # dry again in the same week


def test_one_dry_sensor_makes_the_field_dry_and_the_weather_page_knows(one):
    f = Sensor.objects.get(id=one["id"]).field_id
    now = timezone.now()
    Sensor.objects.filter(id=one["id"]).update(last_pct=60, last_at=now, water_below_pct=35)
    Sensor.objects.create(field_id=f, name="Corner", last_pct=20, last_at=now, water_below_pct=35)
    Sensor.objects.create(field_id=f, name="Broken", last_pct=5, last_at=now - dt.timedelta(days=3), water_below_pct=35)
    assert sensors.soil_of_fields(one["farm"]) == {f: {"state": "dry", "pct": 20, "limit": 35}}


def test_copilot_export_and_old_readings(one):
    from copilot.tools import FarmTools
    from accounts import export
    one["put"](moisture_pct=33)
    field = next(x for x in FarmTools(None, one["farm"], "worker").farm_overview()["fields"] if "soil_sensors" in x)
    assert field["soil_sensors"][0]["moisture_pct"] == 33 and field["soil_sensors"][0]["too_dry"] is False
    assert "key_hash" not in next(iter(export.rows(Sensor, "field__farm__organization", one["farm"].organization)))
    later(one["id"], days=401)
    sensors.forget_old()
    assert not SensorReading.objects.exists()
