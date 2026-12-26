"""What a growing crop may still give, from the farm's own finished seasons."""
import datetime as dt

import pytest
from crops.models import Crop
from diary import orders
from diary.models import CropCycle, Harvest, Order
from django.utils import timezone
from farms.models import Farm

from .test_api import crops, farm_setup, register  # noqa: F401


def season(farm, crop, start_ago, picks, status="closed", area=0.1, planned=0):
    start = timezone.localdate() - dt.timedelta(days=start_ago)
    c = CropCycle.objects.create(farm=farm, crop=crop, area_ha=area, start_date=start, status=status, planned_yield_kg=planned)
    for day, kg in picks:
        Harvest.objects.create(cycle=c, date=start + dt.timedelta(days=day), quantity_kg=kg)
    return c


@pytest.fixture
def farm(farm_setup):  # noqa: F811
    return Farm.objects.get(id=farm_setup["farm"])


def one(client, farm):
    row, = client.get(f"/api/farms/{farm.id}/forecast/").data
    return row


def test_only_the_plan_without_past_seasons(farm_setup, farm):  # noqa: F811
    crop, w = Crop.objects.get(name="Tomato"), farm_setup["worker"]
    c = season(farm, crop, 60, [(55, 40)], "harvesting", planned=300)
    r = one(w, farm)
    assert (r["picked_kg"], r["forecast_kg"], r["still_kg"], r["seasons"], r["low_kg"], r["late"]) == (40, 300, 260, 0, None, False)
    Harvest.objects.create(cycle=c, date=timezone.localdate(), quantity_kg=400)  # more than planned: never less than picked
    assert one(w, farm)["forecast_kg"] == 440 and one(w, farm)["still_kg"] == 0


def test_the_rest_comes_from_past_seasons(farm_setup, farm):  # noqa: F811
    crop, o = Crop.objects.get(name="Tomato"), farm_setup["owner"]
    crop.expected_yield_kg_per_ha = 4000  # the same as the farm's own, so the mix is 4000 too
    crop.save()
    season(farm, crop, 400, [(50, 100), (70, 300)])  # after day 60: 300 of 400
    c = season(farm, crop, 60, [], "growing", planned=900)
    r = one(o, farm)
    assert r["late"] and r["forecast_kg"] == 300 and r["low_kg"] is None  # a quarter was picked by now, and nothing here
    Harvest.objects.create(cycle=c, date=timezone.localdate(), quantity_kg=150)
    r = one(o, farm)
    assert (r["forecast_kg"], r["still_kg"], r["late"], r["planned_kg"]) == (450, 300, False, 900)
    season(farm, crop, 300, [(50, 200), (70, 200)])  # a second season gives a range
    r = one(o, farm)
    assert (r["low_kg"], r["high_kg"], r["seasons"]) == (350, 450, 2) and r["forecast_kg"] == pytest.approx(400, abs=1)
    # Orders use the same estimate, not the hopeful plan of 900 kg.
    Order.objects.create(farm=farm, crop=crop, buyer="Haat", quantity_kg=700, deliver_on=timezone.localdate())
    row, = orders.enough(farm)
    assert row["store_kg"] == 150 and row["coming_kg"] == pytest.approx(250, abs=1) and row["short_kg"] == pytest.approx(300, abs=1)


def test_a_season_past_its_end_promises_nothing_more(farm_setup, farm):  # noqa: F811
    crop = Crop.objects.get(name="Tomato")
    season(farm, crop, 400, [(50, 100), (70, 300)])
    season(farm, crop, 90, [(60, 120)], "harvesting", planned=500)
    assert one(farm_setup["owner"], farm)["still_kg"] == 0
