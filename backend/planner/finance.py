"""Krishi Finance: investment, break-even and risk analysis for a crop plan.

Everything here works from the figures saved with a plan (price, yield and
cost per hectare, and the area the optimizer allocated), so it is a scenario
analysis of the plan, not a forecast of market prices.
"""
from dataclasses import dataclass

import numpy as np
from django.db.models import Sum

from .optimizer import VOL, price_shocks


@dataclass
class Line:
    crop_id: int
    crop: str
    area_ha: float
    price: float  # NPR/kg
    yield_kg_per_ha: float
    cost_per_ha: float

    @property
    def revenue(self):
        return self.price * self.yield_kg_per_ha * self.area_ha

    @property
    def cost(self):
        return self.cost_per_ha * self.area_ha


def plan_lines(plan):
    return [
        Line(i.crop_id, i.crop.name, i.area_ha, i.price_npr_per_kg, i.yield_kg_per_ha, i.cost_npr_per_ha)
        for i in plan.items.select_related("crop").all()
        if i.area_ha > 1e-6
    ]


def _totals(lines, price=0.0, yld=0.0, cost=0.0):
    """Revenue, expenses and profit after percentage changes (e.g. -0.2 = -20%)."""
    revenue = sum(l.revenue for l in lines) * (1 + price) * (1 + yld)
    expenses = sum(l.cost for l in lines) * (1 + cost)
    return revenue, expenses, revenue - expenses


def scenario(lines, price=0.0, yld=0.0, cost=0.0):
    revenue, expenses, profit = _totals(lines, price, yld, cost)
    crops = []
    for l in lines:
        r = l.revenue * (1 + price) * (1 + yld)
        c = l.cost * (1 + cost)
        crops.append({"crop_id": l.crop_id, "crop": l.crop, "revenue": r, "cost": c, "profit": r - c})
    return {
        "revenue": revenue,
        "expenses": expenses,
        "profit": profit,
        "roi": profit / expenses if expenses else None,
        "crops": crops,
    }


def break_even(lines):
    """How far each driver can move against the farmer before profit reaches zero."""
    revenue, expenses, _ = _totals(lines)
    if revenue <= 0:
        return {"price_drop": None, "yield_drop": None, "cost_rise": None}
    drop = 1 - expenses / revenue  # same for price and yield (revenue is p*y)
    return {
        "price_drop": drop,
        "yield_drop": drop,
        "cost_rise": (revenue / expenses - 1) if expenses else None,
    }


def sensitivity(lines, step=0.2):
    """Profit change when one crop's price, yield or cost moves by ±step (tornado chart)."""
    _, _, base = _totals(lines)
    rows = []
    for l in lines:
        for driver in ("price", "yield", "cost"):
            size = l.cost if driver == "cost" else l.revenue
            # "low" = the bad case (price/yield down, cost up), "high" = the good case.
            low, high = base - size * step, base + size * step
            rows.append({"crop": l.crop, "driver": driver, "low": low - base, "high": high - base,
                         "swing": abs(high - low)})
    rows.sort(key=lambda r: -r["swing"])
    return {"base_profit": base, "step": step, "rows": rows[:10]}


def monte_carlo(lines, runs=5000, price_vol=0.2, yield_vol=0.15, cost_vol=0.08,
                price=0.0, yld=0.0, cost=0.0, seed=42, measured=None):
    """Simulate many seasons. Each run draws a market-wide price shock plus a
    crop-specific one, a yield shock per crop and a cost shock, around the
    chosen scenario. Returns the profit distribution.

    `measured` (crops/swings.py) replaces the assumed price swing of a crop. A calm or volatile
    market makes a measured swing smaller or larger in the same proportion."""
    if not lines:
        return None
    rng = np.random.default_rng(seed)
    runs = int(min(max(runs, 200), 20000))
    n = len(lines)
    rev = np.array([l.revenue for l in lines])
    cst = np.array([l.cost for l in lines])

    known = {l.crop: measured[l.crop_id] for l in lines if l.crop_id in (measured or {})}
    p_mult = price_shocks(rng, [known[l.crop]["swing"] * price_vol / VOL["price"] if l.crop in known else price_vol for l in lines], runs, price)
    y_mult = np.clip(1 + yld + rng.normal(0, yield_vol, size=(runs, n)), 0.0, None)
    c_mult = np.clip(1 + cost + rng.normal(0, cost_vol, size=(runs, 1)), 0.3, None)

    profit = (rev * p_mult * y_mult).sum(axis=1) - (cst * c_mult).sum(axis=1)
    counts, edges = np.histogram(profit, bins=30)
    p5, p10, p50, p90 = np.percentile(profit, [5, 10, 50, 90])
    tail = profit[profit <= p5]
    return {
        "runs": runs,
        "mean": float(profit.mean()),
        "p10": float(p10),
        "p50": float(p50),
        "p90": float(p90),
        "value_at_risk_5": float(p5),
        "expected_shortfall_5": float(tail.mean()) if tail.size else float(p5),
        "prob_loss": float((profit < 0).mean()),
        "histogram": [
            {"from": float(edges[i]), "to": float(edges[i + 1]), "count": int(counts[i])}
            for i in range(len(counts))
        ],
        "assumptions": {"price_volatility": price_vol, "yield_volatility": yield_vol, "cost_volatility": cost_vol,
                        "price_swings": known},
    }


def budget_tracking(plan):
    """Planned cost vs money actually spent, per crop cycle created from this plan."""
    from diary.models import CropCycle, Expense

    from diary.reports import farm_wide_cost, stock_charges

    cycles = CropCycle.objects.filter(plan_item__plan=plan).select_related("crop")
    used = stock_charges(plan.farm_id)[0]
    rows = []
    for c in cycles:
        spent = float(c.expenses.aggregate(s=Sum("amount_npr"))["s"] or 0) + used.get(c.id, 0.0)
        rows.append({"cycle": c.id, "crop": c.crop.name, "status": c.status, "planned_cost": c.planned_cost,
                     "spent": spent, "remaining": c.planned_cost - spent,
                     "used_share": spent / c.planned_cost if c.planned_cost else None})
    spent_total = sum(r["spent"] for r in rows)
    farm_wide = 0.0
    if plan.status == plan.Status.APPROVED and plan.approved_at:
        farm_wide = farm_wide_cost(plan.farm, since=plan.start_date)
    return {
        "budget": plan.budget_npr,
        "planned_cost": plan.expected_cost,
        "spent_on_crops": spent_total,
        "spent_farm_wide": farm_wide,
        "spent_total": spent_total + farm_wide,
        "remaining_budget": plan.budget_npr - spent_total - farm_wide,
        "cycles": rows,
    }


def overview(plan):
    lines = plan_lines(plan)
    base = scenario(lines)
    return {
        "plan": plan.id,
        "plan_name": plan.name,
        "status": plan.status,
        "investment": base["expenses"],
        "budget": plan.budget_npr,
        "unused_budget": plan.budget_npr - base["expenses"],
        "base": base,
        "break_even": break_even(lines),
        "sensitivity": sensitivity(lines),
        "budget_tracking": budget_tracking(plan) if plan.status == plan.Status.APPROVED else None,
        "note": "Scenario analysis of this plan's assumptions, not a prediction of future prices.",
    }
