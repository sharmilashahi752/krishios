"""Several seasons planned together, and the change log that shows old and new values."""
import datetime as dt
import itertools

import pytest

from crops.models import Crop
from diary.models import CropCycle, Expense
from farms.models import Farm, Field
from planner import rotation
from planner.models import Plan

from .test_api import crops, farm_setup, register  # noqa: F401

TODAY = dt.date(2026, 12, 23)
URL = "/api/plans/rotation/"


def send(client, url, expect, **body):
    r = client.post(url, body, format="json")
    assert r.status_code == expect, (url, r.data)
    return r.data


@pytest.fixture
def farm(farm_setup, monkeypatch):  # noqa: F811
    f = Farm.objects.get(id=farm_setup["farm"])
    f.fields.all().delete()
    for name, area, wet in (("Upper", 0.5, True), ("Lower", 0.3, True), ("Dry", 0.1, False)):
        Field.objects.create(farm=f, name=name, area_ha=area, irrigated=wet)
    monkeypatch.setattr("planner.services.timezone.localdate", lambda *a: TODAY)
    return f


def grown(farm, field, crop, start, end, status="closed"):
    return CropCycle.objects.create(farm=farm, field=farm.fields.get(name=field), crop=Crop.objects.get(name=crop), area_ha=0.3,
                                    start_date=start, expected_end_date=end, status=status)


def families(data):
    fam = dict(Crop.objects.values_list("name", "family"))
    return {f["name"]: [{fam[c["crop_name"]] for c in s["crops"]} for s in f["seasons"]] for f in data["fields"]}


def ask(farm_setup, farm, expect=200, **body):  # noqa: F811
    return send(farm_setup["owner"], URL, expect, farm=farm.id, **{"budget_npr": 2_000_000, **body})


def test_seasons_follow_each_other():
    i = rotation.season_index
    assert i(dt.date(2027, 1, 20)) == i(dt.date(2026, 11, 1)) == i(dt.date(2027, 2, 1)) - 1
    assert i(dt.date(2027, 6, 1)) == i(dt.date(2027, 5, 31)) + 1 == i(dt.date(2027, 10, 1)) - 1
    assert rotation.season_start(rotation.next_season(TODAY)) == dt.date(2027, 2, 15)
    assert rotation.season_start(rotation.next_season(dt.date(2027, 2, 16))) == dt.date(2027, 6, 1)


def test_a_family_does_not_come_back_too_soon(farm_setup, farm):  # noqa: F811
    for rest, seasons in ((1, 3), (2, 6)):
        data = ask(farm_setup, farm, rest=rest, seasons_ahead=seasons)
        assert data["proven_best"] and data["expected_profit"] > 0
        for name, per_season in families(data).items():
            assert all(len(s) <= 1 for s in per_season)
            for a, b in itertools.combinations(range(seasons), 2):
                assert b - a > rest or not per_season[a] & per_season[b], (name, per_season)
        assert not any(families(data)["Dry"])  # every crop needs water
        assert data["profit_without_rotation"] >= data["expected_profit"]


def test_the_history_of_a_field_counts(farm_setup, farm):  # noqa: F811
    assert families(ask(farm_setup, farm))["Upper"][0] == {"Solanaceae"}  # tomato earns the most
    # Planted in September but grown over the winter, so it is the season before spring.
    grown(farm, "Upper", "Potato", dt.date(2026, 9, 20), dt.date(2026, 12, 30), "harvesting")
    data = ask(farm_setup, farm)
    assert not any("Solanaceae" in s for s in families(data)["Upper"][:2])  # winter, so not in spring or summer
    assert next(f for f in data["fields"] if f["name"] == "Upper")["last_crop"] == "Potato"
    # A field that is already planted for the coming season is left alone.
    grown(farm, "Lower", "Cucumber", dt.date(2027, 2, 15), dt.date(2027, 5, 6), "planned")
    lower = next(f for f in ask(farm_setup, farm)["fields"] if f["name"] == "Lower")
    assert lower["seasons"][0] == {"busy": True, "crops": []}
    CropCycle.objects.create(farm=farm, crop=Crop.objects.first(), area_ha=0.1, start_date=TODAY)
    assert ask(farm_setup, farm)["cycles_without_field"] == 1


def test_it_finds_the_same_best_as_trying_every_choice(farm):
    """One season-crop choice per field, plenty of money: the best can be found by hand."""
    crops_ = [{"id": n, "family": f, "net": {s: net * (3 if n == 3 and s == 4 else 1) for s in (3, 4, 5)}, "cost": 1, "labour": 0, "seasons": list(rotation.SEASONS), "irrigation": False}
              for n, (f, net) in enumerate([("a", 9.0), ("a", 7.0), ("b", 5.0), ("c", 2.0)])]
    fields, seasons = [(1, 0.5, True), (2, 0.3, True)], [3, 4, 5]
    history = {1: [(2, "a")], 2: [(1, "b")]}
    x, proven = rotation.solve(fields, crops_, seasons, history, set(), budget=1e9, rest=2)
    best = 0
    for f, area, _ in fields:
        def ok(row):
            fam = [crops_[c]["family"] for c in row]
            return len(set(fam)) == 3 and not any(fam[n] == g and s - t <= 2 for n, s in enumerate(seasons) for t, g in history[f])
        best += area * max(sum(crops_[c]["net"][s] for s, c in zip(seasons, row)) for row in itertools.product(range(4), repeat=3) if ok(row)) \
            if any(ok(r) for r in itertools.product(range(4), repeat=3)) else 0
    assert proven and best > 0
    assert sum(crops_[i]["net"][s] * v for (_, s, i), v in x.items()) == pytest.approx(best, rel=0.002)


def test_limits_hold_and_drafts_become_cycles_on_the_right_fields(farm_setup, farm):  # noqa: F811
    o = farm_setup["owner"]
    data = ask(farm_setup, farm, 201, budget_npr=150_000, labour_days=90, save=True)
    assert len(data["plans"]) == 3
    for s in data["seasons"]:
        assert s["expected_cost"] <= 150_001 and s["labour_days"] <= 90.1
    for pk, season in zip(data["plans"], data["seasons"]):
        plan = o.get(f"/api/plans/{pk}/").data
        assert plan["status"] == "draft" and plan["season"] == season["season"] and str(plan["start_date"]) == str(season["start_date"])
        assert plan["expected_profit"] == pytest.approx(season["expected_profit"], rel=1e-6)
    # Tomato on both wet fields must become two cycles that add up to the plan.
    plan = Plan.objects.get(id=ask(farm_setup, farm, 201, save=True, rest=1)["plans"][0])
    item = plan.items.order_by("-area_ha").first()
    item.field_areas = [[farm.fields.get(name="Upper").id, item.area_ha * 0.75], [farm.fields.get(name="Lower").id, item.area_ha * 0.25]]
    item.save()
    send(o, f"/api/plans/{plan.id}/approve/", 200)
    cycles = list(CropCycle.objects.filter(plan_item=item).order_by("-area_ha"))
    assert [c.field.name for c in cycles] == ["Upper", "Lower"]
    assert sum(c.planned_cost for c in cycles) == pytest.approx(item.expected_cost)
    assert o.get(f"/api/farms/{farm.id}/report/?plan={plan.id}").status_code == 200


def test_who_may_ask(farm_setup, farm):  # noqa: F811
    body = {"farm": farm.id, "budget_npr": 1000}
    assert farm_setup["worker"].post(URL, body, format="json").status_code == 403
    assert register("hari", "Hari Farm").post(URL, body, format="json").status_code == 400
    farm.fields.all().delete()
    ask(farm_setup, farm, 400)


def test_change_log_shows_old_and_new(farm_setup):  # noqa: F811
    o, farm_id, org = farm_setup["owner"], farm_setup["farm"], farm_setup["org"]

    def log():
        return [x for x in o.get(f"/api/organizations/{org}/audit-log/").data if x["model"] == "Expense" and x["action"] == "update"]

    e = send(o, "/api/expenses/", 201, farm=farm_id, date="2026-12-20", category="seed", amount_npr="500")["id"]
    assert o.patch(f"/api/expenses/{e}/", {"amount_npr": "50", "supplier": "Agrovet"}, format="json").status_code == 200
    assert sorted(log()[0]["changes"]) == [["amount_npr", "500.00", "50.00"], ["supplier", None, "Agrovet"]]
    o.patch(f"/api/expenses/{e}/", {"amount_npr": "50.0"}, format="json")  # nothing changed, so nothing to tell
    assert len(log()) == 1 and Expense.objects.get(id=e).amount_npr == 50


def test_the_price_of_the_selling_month_moves_the_order(farm_setup, farm, monkeypatch):  # noqa: F811
    crop = Crop.objects.get(name="Potato")
    plain = ask(farm_setup, farm)
    months = [{"month": m, "level": 1.0} for m in range(1, 13)]
    monkeypatch.setattr("crops.seasons.price_seasons", lambda: [{"crop": crop.id, "helps": True, "months": months}])
    same = ask(farm_setup, farm, use_months=True)
    assert same["expected_profit"] == pytest.approx(plain["expected_profit"], rel=2e-3)
    monkeypatch.setattr("crops.seasons.price_seasons", lambda: [{"crop": c.id, "helps": c.id == crop.id, "months": [{"month": m, "level": 5.0} for m in range(1, 13)]}
                                                              for c in Crop.objects.all()])
    dear = ask(farm_setup, farm, use_months=True)
    assert dear["expected_profit"] > plain["expected_profit"] and ask(farm_setup, farm)["expected_profit"] == plain["expected_profit"]
    saved = ask(farm_setup, farm, 201, use_months=True, save=True)
    prices = {(i.crop.name, i.price_npr_per_kg) for p in Plan.objects.filter(id__in=saved["plans"]) for i in p.items.all()}
    potato = {v for n, v in prices if n == "Potato"}
    assert list(potato) == [pytest.approx(5 * crop.expected_price_npr_per_kg)]  # the saved plans hold the price they were made with
    assert sum(p.expected_profit for p in Plan.objects.filter(id__in=saved["plans"])) == pytest.approx(saved["expected_profit"], rel=1e-3)
    assert {v for n, v in prices if n == "Tomato"} <= {Crop.objects.get(name="Tomato").expected_price_npr_per_kg}  # not proven, not moved
