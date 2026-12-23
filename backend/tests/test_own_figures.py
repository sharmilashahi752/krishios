"""The farm's own past results, offered to the planner."""
import datetime as dt

import pytest
from django.utils import timezone

from crops.models import Crop
from diary.models import CropCycle, Expense, Harvest, Sale
from farms.models import Farm

from .test_api import crops, farm_setup, register  # noqa: F401


@pytest.fixture
def farm(farm_setup):  # noqa: F811
    return Farm.objects.get(id=farm_setup["farm"])


def season(farm, crop, days_ago=200, status="closed", area=0.5, kg=0, sold=0, price=0, cost=0):
    day = timezone.localdate() - dt.timedelta(days=days_ago)
    c = CropCycle.objects.create(farm=farm, crop=crop, area_ha=area, start_date=day, status=status)
    if kg:
        Harvest.objects.create(cycle=c, date=day, quantity_kg=kg)
    if sold:
        Sale.objects.create(cycle=c, date=day, quantity_kg=sold, price_npr_per_kg=price)
    if cost:
        Expense.objects.create(farm=farm, cycle=c, date=day, category="seed", amount_npr=cost)
    return c


def figures(client, farm):
    return client.get(f"/api/farms/{farm.id}/own-figures/").data


def test_one_season_counts_half_and_two_count_two_thirds(farm_setup, farm):  # noqa: F811
    crop, o = Crop.objects.get(name="Tomato"), farm_setup["owner"]
    ref = crop.expected_yield_kg_per_ha
    season(farm, crop, kg=ref * 0.5 * 0.8, sold=100, price=30, cost=50_000)  # 80% of the usual yield
    row = figures(o, farm)[0]
    assert row["crop"] == crop.id and row["yield"]["seasons"] == 1 and not row["yield"]["far_off"]
    assert row["yield"]["own"] == pytest.approx(ref * 0.8) and row["yield"]["use"] == pytest.approx(ref * 0.9, abs=1)
    assert row["price"]["own"] == 30 and row["cost"]["own"] == 100_000
    season(farm, crop, days_ago=400, area=1.5, kg=ref * 1.5 * 0.4)  # the larger season weighs more
    y = figures(o, farm)[0]["yield"]
    assert y["own"] == pytest.approx(ref * 0.5) and y["use"] == pytest.approx(ref * (2 * 0.5 + 1) / 3, abs=1)
    assert figures(o, farm)[0]["price"]["seasons"] == 1  # nothing was sold in the second


def test_running_old_and_empty_seasons_do_not_count(farm_setup, farm):  # noqa: F811
    crop, o = Crop.objects.get(name="Tomato"), farm_setup["owner"]
    season(farm, crop, status="harvesting", kg=100)
    season(farm, crop, days_ago=5 * 365, kg=100)
    season(farm, crop)
    assert figures(o, farm) == []


def test_strange_results_are_flagged_and_workers_see_nothing(farm_setup, farm):  # noqa: F811
    crop = Crop.objects.get(name="Tomato")
    season(farm, crop, kg=10)
    assert figures(farm_setup["owner"], farm)[0]["yield"]["far_off"]
    assert farm_setup["worker"].get(f"/api/farms/{farm.id}/own-figures/").status_code == 403
    assert register("hari", "Hari Farm").get(f"/api/farms/{farm.id}/own-figures/").status_code == 404
