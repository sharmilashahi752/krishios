"""Optimizer checks against small problems whose answers are known by hand."""
import pytest

from planner.optimizer import CropInput, Limits, optimize


def crop(key, net, cost=0.0, water=0.0, labour=0.0, **kw):
    # price*yield - cost = net  ->  use yield 1 and price = net + cost
    return CropInput(key=key, name=key, price=net + cost, yield_kg=1.0, cost=cost, water=water, labour=labour, **kw)


def area(result, key):
    return next(a.area for a in result.allocations if a.key == key)


def test_land_only_picks_best_crop():
    r = optimize([crop("a", 100), crop("b", 200)], Limits(land=2, budget=1e9))
    assert r.status == "optimal"
    assert area(r, "b") == pytest.approx(2)
    assert area(r, "a") == pytest.approx(0)
    assert r.profit == pytest.approx(400)
    assert r.usage["land"]["binding"]


def test_classic_two_constraint_problem():
    # max 3x + 5y ; x <= 4 (bound), 2y <= 12 (water), 3x + 2y <= 18 (labour). Answer x=2, y=6, Z=36.
    r = optimize(
        [crop("x", 3, water=0, labour=3, max_area=4), crop("y", 5, water=2, labour=2)],
        Limits(land=100, budget=1e9, water=12, labour=18),
    )
    assert r.status == "optimal"
    assert area(r, "x") == pytest.approx(2)
    assert area(r, "y") == pytest.approx(6)
    assert r.profit == pytest.approx(36)
    assert r.usage["water"]["binding"] and r.usage["labour"]["binding"]
    assert not r.usage["land"]["binding"]
    # Known shadow prices for this problem: water 1.5, labour 1
    assert r.usage["water"]["shadow_price"] == pytest.approx(1.5)
    assert r.usage["labour"]["shadow_price"] == pytest.approx(1.0)


def test_budget_limits_area():
    r = optimize([crop("a", 50, cost=100)], Limits(land=10, budget=300))
    assert area(r, "a") == pytest.approx(3)
    assert r.usage["budget"]["binding"]


def test_unsuitable_crop_gets_no_land():
    r = optimize([crop("good", 10), crop("bad", 1000, suitable=False)], Limits(land=5, budget=1e9))
    assert area(r, "bad") == 0
    assert area(r, "good") == pytest.approx(5)


def test_max_share_spreads_risk():
    r = optimize([crop("a", 100), crop("b", 90), crop("c", 10)], Limits(land=10, budget=1e9, max_share=0.4))
    assert area(r, "a") == pytest.approx(4)
    assert area(r, "b") == pytest.approx(4)
    assert area(r, "c") == pytest.approx(2)


def test_minimum_area_is_respected_even_if_less_profitable():
    r = optimize([crop("a", 100), crop("b", 10, min_area=1)], Limits(land=5, budget=1e9))
    assert area(r, "b") == pytest.approx(1)
    assert area(r, "a") == pytest.approx(4)


def test_infeasible_when_minimums_exceed_land():
    r = optimize([crop("a", 1, min_area=3), crop("b", 1, min_area=3)], Limits(land=5, budget=1e9))
    assert r.status == "infeasible"


def test_loss_making_crops_are_not_planted():
    r = optimize([crop("a", -50, cost=100)], Limits(land=5, budget=1e9))
    assert r.status == "optimal"
    assert area(r, "a") == 0
    assert "plant nothing" in r.message


@pytest.mark.parametrize("seed", range(20))
def test_random_problems_never_break_limits(seed):
    import random

    rnd = random.Random(seed)
    crops = [
        crop(str(i), rnd.uniform(-1e5, 5e5), cost=rnd.uniform(1e5, 6e5), water=rnd.uniform(3e3, 7e3),
             labour=rnd.uniform(150, 450))
        for i in range(5)
    ]
    lim = Limits(land=rnd.uniform(0.1, 3), budget=rnd.uniform(1e5, 2e6), water=rnd.uniform(1e3, 2e4),
                 labour=rnd.uniform(50, 800), max_share=rnd.choice([1.0, 0.5, 0.35]))
    r = optimize(crops, lim)
    assert r.status == "optimal" and r.checks_passed
    for name, u in r.usage.items():
        assert u["used"] <= u["limit"] + 1e-6, name
    assert all(a.area <= lim.max_share * lim.land + 1e-9 for a in r.allocations)


def test_irrigated_crops_share_irrigated_land():
    r = optimize(
        [crop("wet1", 100, needs_irrigation=True), crop("wet2", 90, needs_irrigation=True), crop("dry", 10)],
        Limits(land=10, budget=1e9, irrigated_land=4),
    )
    assert area(r, "wet1") + area(r, "wet2") == pytest.approx(4)
    assert area(r, "dry") == pytest.approx(6)
    assert r.usage["irrigated_land"]["binding"]


# ---------------------------------------------------------------- financial risk


def realistic(key, net, cost=100_000.0):
    # revenue = net + cost per hectare, so price shocks matter like on a real farm
    return CropInput(key=key, name=key, price=(net + cost) / 10_000, yield_kg=10_000, cost=cost, water=0, labour=0)


def test_profit_goal_puts_all_land_on_the_best_crop():
    r = optimize([realistic("a", 150_000), realistic("b", 140_000)], Limits(land=2, budget=1e9), risk="profit")
    assert area(r, "a") == pytest.approx(2)
    assert r.risk["goal"] == "profit" and r.risk["crops_used"] == 1


def test_safer_goals_spread_land_and_do_better_in_a_bad_season():
    crops = [realistic("a", 150_000), realistic("b", 140_000)]
    best = optimize(crops, Limits(land=2, budget=1e9), risk="profit")
    safe = optimize(crops, Limits(land=2, budget=1e9), risk="safe")
    assert safe.status == "optimal" and safe.checks_passed
    assert 0.2 < area(safe, "b") < 1.8  # both crops get land: their prices do not move together
    assert safe.risk["bad_season_profit"] > best.risk["bad_season_profit"]
    assert safe.profit <= best.profit + 1e-6  # safety costs some expected profit


def test_safe_plan_plants_nothing_when_every_mix_loses_in_a_bad_season():
    r = optimize([realistic("thin", 5_000)], Limits(land=1, budget=1e9), risk="safe")
    assert r.status == "optimal" and area(r, "thin") == 0
    assert "safest plan is to plant nothing" in r.message


def test_safe_plan_still_plants_when_prices_swing_a_lot():
    """The swings measured at Kalimati: every mix can lose, but planting nothing is no plan."""
    crops = [realistic("a", 120_000), realistic("b", 110_000)]
    crops[0].price_vol, crops[1].price_vol = 0.69, 0.48
    lim = Limits(land=2, budget=1e9)
    best, balanced, safe = (optimize(crops, lim, risk=g) for g in ("profit", "balanced", "safe"))
    assert safe.risk["crops_used"] and safe.risk["goal"] == "safe" and "loses the least" in safe.message
    assert best.risk["bad_season_profit"] < safe.risk["bad_season_profit"] < 0
    assert safe.risk["bad_season_profit"] >= balanced.risk["bad_season_profit"] - 1


@pytest.mark.parametrize("goal", ["balanced", "safe"])
@pytest.mark.parametrize("seed", range(5))
def test_risk_goals_never_break_limits(goal, seed):
    import random

    rnd = random.Random(seed)
    crops = [crop(str(i), rnd.uniform(-1e5, 5e5), cost=rnd.uniform(1e5, 6e5), water=rnd.uniform(3e3, 7e3),
                  labour=rnd.uniform(150, 450)) for i in range(5)]
    lim = Limits(land=rnd.uniform(0.1, 3), budget=rnd.uniform(1e5, 2e6), water=rnd.uniform(1e3, 2e4),
                 labour=rnd.uniform(50, 800), max_share=rnd.choice([1.0, 0.5]))
    r = optimize(crops, lim, risk=goal)
    assert r.status == "optimal" and r.checks_passed
    for u in r.usage.values():
        assert u["used"] <= u["limit"] * (1 + 1e-9) + 1e-6
    assert all(a.area <= lim.max_share * lim.land + 1e-9 for a in r.allocations)
