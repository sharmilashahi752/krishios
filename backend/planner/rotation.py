"""Plan several seasons together, field by field, with crop rotation.

A mixed-integer linear programme. For field f, season s, crop i of family g:

    x_f,s,i >= 0   hectares           y_f,s,g in {0, 1}   family g grows on field f in season s

    maximize   sum (p_s,i*y_i - c_i) * x_f,s,i
    subject to sum_{i in g} x_f,s,i <= area_f * y_f,s,g     (a field grows one family per season)
               sum_g y_f,s,g <= 1
               y_f,s,g + y_f,t,g <= 1     for 0 < t - s <= rest       (rotation)
               y_f,s,g = 0                if the field had family g within `rest` seasons before
               cost per season <= budget,  labour per season <= labour,
               sum_f x_f,s,i <= max_share * land                      for every season

The guides in the knowledge base say not to follow a crop with one of its own family, and
advise 2-3 years between them. `rest` is how many seasons must pass, so rest=2 with
three seasons a year brings a family back after one year: sooner than the guides advise.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from diary.models import CropCycle

from crops.swings import swings

from .optimizer import TOL, Allocation, CropInput, Result, risk_summary

SEASONS = ("spring", "summer", "winter")  # in the order of the calendar year
STARTS = {"spring": (2, 15), "summer": (6, 1), "winter": (10, 1)}  # an assumption; plans can start on another day
TIME_LIMIT_S = 10
GAP = 0.001


def season_index(day: dt.date) -> int:
    """Seasons counted one after another, so a difference of 1 is the next season."""
    if day.month == 1:
        return (day.year - 1) * 3 + 2
    return day.year * 3 + (0 if day.month <= 5 else 1 if day.month <= 9 else 2)


def season_start(index: int) -> dt.date:
    return dt.date(index // 3, *STARTS[SEASONS[index % 3]])


def next_season(today: dt.date) -> int:
    i = season_index(today)
    while season_start(i) < today:
        i += 1
    return i


def cycle_season(c: CropCycle) -> int:
    """The season of the middle of the crop: a winter crop is often started in September."""
    end = c.expected_end_date or c.start_date + dt.timedelta(days=c.crop.duration_days)
    return season_index(c.start_date + (end - c.start_date) / 2)


def price_in(row, index: int) -> float:
    """The price of a crop planted in this season. row["level"] says how dear each month is
    against the average of the year; without it the price is the same in every season."""
    sold = season_start(index) + dt.timedelta(days=row["crop"].duration_days)
    return row["price"] * row.get("level", {}).get(sold.month, 1.0)


def family(crop) -> str:
    return crop.family or f"crop {crop.id}"  # an unknown family is only kept apart from itself


def solve(fields, crops, seasons, history, busy, *, budget, labour=None, max_share=1.0, rest=2):
    """fields: [(id, area, irrigated)]; crops: [dict(id, family, net {season: Rs/ha}, cost, labour, seasons, irrigation)];
    seasons: season indexes in order; history: {field: [(season, family)]}; busy: {(field, season)}.

    Returns (x, proven) with x = {(field, season, crop): ha}, or (None, False)."""
    land = sum(a for _, a, _ in fields)
    families = sorted({c["family"] for c in crops})
    xs = [(f, s, i) for f, _, _ in fields for s in seasons for i in range(len(crops))]
    ys = [(f, s, g) for f, _, _ in fields for s in seasons for g in families]
    xi = {k: n for n, k in enumerate(xs)}
    yi = {k: len(xs) + n for n, k in enumerate(ys)}
    n = len(xs) + len(ys)
    upper = np.ones(n)
    area = {f: a for f, a, _ in fields}
    wet = {f: w for f, _, w in fields}
    for (f, s, i), k in xi.items():
        c = crops[i]
        ok = SEASONS[s % 3] in c["seasons"] and (wet[f] or not c["irrigation"]) and (f, s) not in busy
        upper[k] = area[f] if ok else 0.0
    for (f, s, g), k in yi.items():
        if any(g == past and abs(s - t) <= rest for t, past in history.get(f, [])):
            upper[k] = 0.0

    rows, limit = [], []

    def at_most(parts, value):
        row = np.zeros(n)
        for k, v in parts:
            row[k] += v
        rows.append(row)
        limit.append(value)

    for f, _, _ in fields:
        for p, s in enumerate(seasons):
            at_most([(yi[f, s, g], 1) for g in families], 1)
            for g in families:
                at_most([(xi[f, s, i], 1) for i, c in enumerate(crops) if c["family"] == g] + [(yi[f, s, g], -area[f])], 0)
                for t in seasons[p + 1:]:
                    if t - s <= rest:
                        at_most([(yi[f, s, g], 1), (yi[f, t, g], 1)], 1)
    for s in seasons:
        cells = [(xi[f, s, i], c) for f, _, _ in fields for i, c in enumerate(crops)]
        at_most([(k, c["cost"]) for k, c in cells], budget)
        if labour is not None:
            at_most([(k, c["labour"]) for k, c in cells], labour)
        if max_share < 1:
            for i in range(len(crops)):
                at_most([(xi[f, s, i], 1) for f, _, _ in fields], max_share * land)

    gain = np.zeros(n)
    for (_, s, i), k in xi.items():
        gain[k] = -crops[i]["net"][s]
    res = milp(gain, constraints=LinearConstraint(np.array(rows), -np.inf, np.array(limit)), bounds=Bounds(np.zeros(n), upper),
               integrality=np.r_[np.zeros(len(xs)), np.ones(len(ys))], options={"time_limit": TIME_LIMIT_S, "mip_rel_gap": GAP})
    if res.x is None:
        return None, False
    x = {key: float(res.x[k]) for key, k in xi.items() if res.x[k] > 1e-5}
    check(x, fields, crops, seasons, history, budget=budget, labour=labour, max_share=max_share, rest=rest)
    return x, res.status == 0


def check(x, fields, crops, seasons, history, *, budget, labour, max_share, rest):
    """Work every rule out again from the answer, without the solver's matrices."""
    slack = 1 + 1e-4
    grown = defaultdict(set)
    for (f, s, i), _ in x.items():
        grown[f, s].add(crops[i]["family"])
    for f, a, _ in fields:
        past = history.get(f, [])
        for s in seasons:
            assert len(grown[f, s]) <= 1, "two families on one field"
            assert sum(v for (g, t, _), v in x.items() if (g, t) == (f, s)) <= a * slack, "more than the field"
            for fam in grown[f, s]:
                assert not any(0 < t - s <= rest and fam in grown[f, t] for t in seasons), "family came back too soon"
                assert not any(fam == p and abs(s - t) <= rest for t, p in past), "family was there just before"
    land = sum(a for _, a, _ in fields)
    for s in seasons:
        now = [(i, v) for (_, t, i), v in x.items() if t == s]
        assert sum(crops[i]["cost"] * v for i, v in now) <= budget * slack + 1, "over budget"
        assert labour is None or sum(crops[i]["labour"] * v for i, v in now) <= labour * slack + 0.01, "too much labour"
        assert all(sum(v for j, v in now if j == i) <= max_share * land * slack for i in range(len(crops))), "over the share"


def plan(farm, crop_rows, today, *, seasons_ahead=3, rest=2, budget, labour=None, max_share=1.0):
    """crop_rows: [dict(crop, price, yield, cost, level)], see price_in. Returns (answer for the screen, drafts to save)."""
    fields = [f for f in farm.fields.all() if f.area_ha > 0]
    first = next_season(today)
    seasons = list(range(first, first + seasons_ahead))
    crops = [{"id": r["crop"].id, "name": r["crop"].name, "family": family(r["crop"]), "seasons": r["crop"].seasons or [],
              "net": {s: price_in(r, s) * r["yield"] - r["cost"] for s in seasons}, "cost": r["cost"], "labour": r["crop"].labour_days_per_ha,
              "irrigation": r["crop"].needs_irrigation} for r in crop_rows]
    history, busy, last = defaultdict(list), set(), {}
    no_field = 0
    for c in CropCycle.objects.filter(farm=farm).select_related("crop").order_by("start_date"):
        s = cycle_season(c)
        if s < first - rest:
            continue
        if c.field_id is None:
            no_field += 1
            continue
        history[c.field_id].append((s, family(c.crop)))
        last[c.field_id] = c.crop.name
        if s >= first and c.status != CropCycle.Status.CLOSED:
            busy.add((c.field_id, s))

    shape = [(f.id, f.area_ha, f.irrigated) for f in fields]
    limits = {"budget": budget, "labour": labour, "max_share": max_share}
    x, proven = solve(shape, crops, seasons, history, busy, rest=rest, **limits) if fields and crops else ({}, True)
    if x is None:
        return None, []
    free, _ = solve(shape, crops, seasons, {}, busy, rest=0, **limits) if fields and crops else ({}, True)

    def total(answer, key, s=None):
        return sum((crops[i][key][t] if key == "net" else crops[i][key]) * v for (_, t, i), v in answer.items() if s is None or t == s)

    out = {
        "seasons": [{"season": SEASONS[s % 3], "start_date": season_start(s), "expected_profit": total(x, "net", s),
                     "expected_cost": total(x, "cost", s), "labour_days": total(x, "labour", s),
                     "area_ha": sum(v for (_, t, _), v in x.items() if t == s)} for s in seasons],
        "fields": [{"id": f.id, "name": f.name, "area_ha": f.area_ha, "irrigated": f.irrigated, "last_crop": last.get(f.id),
                    "seasons": [{"busy": (f.id, s) in busy,
                                 "crops": [{"crop": crops[i]["id"], "crop_name": crops[i]["name"], "area_ha": v,
                                            "expected_profit": crops[i]["net"][s] * v}
                                           for (g, t, i), v in sorted(x.items()) if (g, t) == (f.id, s)]} for s in seasons]}
                   for f in fields],
        "expected_profit": total(x, "net"),
        "profit_without_rotation": max(total(free, "net"), total(x, "net")) if free is not None else None,
        "proven_best": proven,
        "cycles_without_field": no_field,
    }
    drafts = [(s, {i: [(f, v) for (f, t, j), v in sorted(x.items()) if (t, j) == (s, i)]
                   for i in {j for (_, t, j) in x if t == s}}) for s in seasons]
    return out, [(s, {crops[i]["id"]: where for i, where in d.items()}) for s, d in drafts if d]


def as_result(items, areas, *, land, budget, labour) -> Result:
    """The shape planner.services.save_plan stores, for areas that are already decided."""
    measured = swings()
    rows, used = [], {"land": 0.0, "budget": 0.0, "labour": 0.0}
    inputs, x = [], []
    for it in items:
        a, c = areas.get(it["crop"].id, 0.0), it["crop"]
        revenue, cost = it["price_npr_per_kg"] * it["yield_kg_per_ha"] * a, it["cost_npr_per_ha"] * a
        rows.append(Allocation(key=str(c.id), name=c.name, area=a, revenue=revenue, cost=cost, profit=revenue - cost,
                               water=it["water_m3_per_ha"] * a, labour=it["labour_days_per_ha"] * a,
                               break_even_price=it["cost_npr_per_ha"] / it["yield_kg_per_ha"] if it["yield_kg_per_ha"] > 0 else None))
        used["land"] += a
        used["budget"] += cost
        used["labour"] += it["labour_days_per_ha"] * a
        inputs.append(CropInput(str(c.id), c.name, it["price_npr_per_kg"], it["yield_kg_per_ha"], it["cost_npr_per_ha"],
                                it["water_m3_per_ha"], it["labour_days_per_ha"], price_vol=measured.get(c.id, {}).get("swing")))
        x.append(a)
    limit = {"land": land, "budget": budget, "labour": labour}
    usage = {k: {"used": used[k], "limit": limit[k], "slack": max(limit[k] - used[k], 0.0),
                 "binding": limit[k] - used[k] <= max(TOL, 1e-4 * limit[k]), "shadow_price": None}
             for k in used if limit[k] is not None}
    revenue, cost = sum(r.revenue for r in rows), sum(r.cost for r in rows)
    return Result("optimal", "Made together with the seasons after it, with crop rotation.", rows, revenue, cost, revenue - cost,
                  usage, True, {"goal": "profit", **risk_summary(inputs, x),
                               "price_swings": {it["crop"].name: measured[it["crop"].id] for it in items if it["crop"].id in measured}})
