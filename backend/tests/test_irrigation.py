"""Crop water need: FAO-56 growth curve, rain, areas. Expected numbers worked out by hand."""
import datetime as dt
from types import SimpleNamespace

import pytest

from weather.irrigation import crop_stage, useful_rain, water_need

START = dt.date(2026, 10, 1)


def days(after, n=7, et0=2.0, rain=0.0):
    return [{"date": (START + dt.timedelta(days=after + i)).isoformat(), "et0_mm": et0, "rain_mm": rain} for i in range(n)]


def cycle(name="Potato", area=0.5, length=120, duration_days=100):
    return SimpleNamespace(id=1, crop=SimpleNamespace(name=name, duration_days=duration_days), field=None, area_ha=area,
                           start_date=START, expected_end_date=START + dt.timedelta(days=length) if length else None)


def test_growth_curve():
    # Potato in the field from day 5, 115 days long: the FAO stage lengths fit exactly.
    assert crop_stage("Potato", 4, 120) == ("nursery", None)
    assert crop_stage("Potato", 5, 120) == ("initial", 0.5)
    stage, kc = crop_stage("Potato", 5 + 25 + 15, 120)  # half way up from 0.50 to 1.15
    assert stage == "development" and kc == pytest.approx(0.825)
    assert crop_stage("Potato", 5 + 55, 120) == ("mid", 1.15)
    stage, kc = crop_stage("Potato", 5 + 85 + 15, 120)  # half way down to 0.75
    assert stage == "late" and kc == pytest.approx(0.95)
    assert crop_stage("Potato", 300, 120)[1] == pytest.approx(0.75)  # overdue crops stay at the last value


def test_shorter_season_squeezes_the_stages():
    assert crop_stage("Potato", 35, 120)[0] == "development"
    assert crop_stage("Potato", 35, 62.5)[0] == "mid"


def test_rain():
    assert useful_rain(0.3, 2) == 0  # below 0.2 x ET0
    assert useful_rain(10, 2) == pytest.approx(8)


def test_need_in_mid_season():
    row = water_need(days(60), [cycle()])[0]
    assert row["stage"] == "mid" and row["use_mm"] == pytest.approx(16.1)  # 7 x 2 x 1.15
    assert row["net_m3"] == pytest.approx(80.5)  # 16.1 mm x 10 x 0.5 ha
    wet = water_need(days(60, rain=1.0), [cycle()])[0]
    assert wet["rain_mm"] == pytest.approx(5.6) and wet["net_mm"] == pytest.approx(10.5)
    assert water_need(days(60, rain=20), [cycle()])[0]["net_m3"] == 0


def test_nursery_unknown_crop_and_missing_data():
    assert water_need(days(0), [cycle("Cabbage")])[0]["stage"] == "nursery"
    other = water_need(days(60), [cycle("Okra")])[0]
    assert other["stage"] is None and "net_mm" not in other
    assert water_need(days(60, et0=None), [cycle()]) == []
    assert water_need([{"date": "2026-12-01", "rain_mm": 0}], [cycle()]) == []  # forecast cached before ET0 was added
    assert water_need(days(60), [cycle(length=None)])[0]["stage"] == "mid"  # falls back to the crop's usual length
