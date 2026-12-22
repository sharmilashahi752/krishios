"""Krishi Analytics: profitability across seasons and crops, and lessons for the next plan."""
from collections import defaultdict

from django.db.models import Sum
from django.utils import timezone

from config import bikram_sambat
from diary.models import CropCycle, Expense, Harvest, Sale, Task
from diary.reports import cycle_rows, farm_wide_cost
from planner.models import Plan


def _f(x):
    return float(x or 0)


def _roi(profit, cost):
    return profit / cost if cost else None


def season_rows(farm):
    """One row per approved/archived plan: planned vs actual."""
    out = []
    plans = Plan.objects.filter(farm=farm).exclude(status=Plan.Status.DRAFT).order_by("start_date")
    for p in plans:
        cycles = CropCycle.objects.filter(plan_item__plan=p).select_related("crop", "plan_item").prefetch_related("sales")
        rows = cycle_rows(cycles)
        planned_rev = sum(r["planned"]["revenue"] for r in rows)
        planned_cost = sum(r["planned"]["cost"] for r in rows)
        rev = sum(r["actual"]["revenue"] for r in rows)
        cost = sum(r["actual"]["cost"] for r in rows)
        closed = all(r["status"] == CropCycle.Status.CLOSED for r in rows) if rows else False
        out.append({
            "plan": p.id, "name": p.name, "season": p.season, "start_date": p.start_date, "status": p.status,
            "complete": closed,
            "planned": {"revenue": planned_rev, "cost": planned_cost, "profit": planned_rev - planned_cost,
                        "roi": _roi(planned_rev - planned_cost, planned_cost)},
            "actual": {"revenue": rev, "cost": cost, "profit": rev - cost, "roi": _roi(rev - cost, cost)},
            "profit_variance_pct": ((rev - cost) - (planned_rev - planned_cost)) / abs(planned_rev - planned_cost)
            if planned_rev - planned_cost else None,
            "crops": [{"crop": r["crop"], "area_ha": r["area_ha"], "planned_profit": r["planned"]["profit"],
                       "profit": r["actual"]["revenue"] - r["actual"]["cost"],
                       "planned_yield_kg": r["planned"]["yield_kg"], "harvested_kg": r["actual"]["harvested_kg"]}
                      for r in rows],
        })
    return out


def crop_rows(farm):
    """All cycles of a crop added together, ranked by actual profit per hectare."""
    cycles = CropCycle.objects.filter(farm=farm).select_related("crop", "plan_item").prefetch_related("sales")
    agg = defaultdict(lambda: defaultdict(float))
    for r in cycle_rows(cycles):
        a = agg[r["crop"]]
        a["cycles"] += 1
        a["area_ha"] += r["area_ha"]
        a["planned_yield_kg"] += r["planned"]["yield_kg"]
        a["harvested_kg"] += r["actual"]["harvested_kg"]
        a["sold_kg"] += r["actual"]["sold_kg"]
        a["planned_revenue"] += r["planned"]["revenue"]
        a["planned_cost"] += r["planned"]["cost"]
        a["revenue"] += r["actual"]["revenue"]
        a["cost"] += r["actual"]["cost"]
    out = []
    for crop, a in agg.items():
        profit = a["revenue"] - a["cost"]
        out.append({
            "crop": crop, "cycles": int(a["cycles"]), "area_ha": a["area_ha"],
            "revenue": a["revenue"], "cost": a["cost"], "profit": profit,
            "profit_per_ha": profit / a["area_ha"] if a["area_ha"] else None,
            "roi": _roi(profit, a["cost"]),
            "planned_profit": a["planned_revenue"] - a["planned_cost"],
            "yield_per_ha": a["harvested_kg"] / a["area_ha"] if a["area_ha"] else None,
            "planned_yield_per_ha": a["planned_yield_kg"] / a["area_ha"] if a["area_ha"] else None,
            "avg_price": a["revenue"] / a["sold_kg"] if a["sold_kg"] else None,
            "unsold_kg": max(a["harvested_kg"] - a["sold_kg"], 0),
        })
    out.sort(key=lambda r: -(r["profit_per_ha"] or -1e18))
    return out


def lessons(crops):
    """Plain-language findings the farmer can carry into the next plan."""
    tips = []
    for c in crops:
        if c["cycles"] == 0:
            continue
        py, ay = c["planned_yield_per_ha"], c["yield_per_ha"]
        if py and ay is not None and ay > 0 and abs(ay - py) / py >= 0.15:
            word = "below" if ay < py else "above"
            tips.append({"crop": c["crop"], "kind": "yield", "tone": "amber" if ay < py else "green",
                         "text": f"{c['crop']} yield was {abs(ay - py) / py:.0%} {word} plan "
                                 f"({ay:,.0f} vs {py:,.0f} kg/ha). Use {ay:,.0f} kg/ha in the next plan.",
                         "suggested": {"yield_kg_per_ha": round(ay)}})
        if c["profit"] < 0 and c["revenue"] > 0:
            tips.append({"crop": c["crop"], "kind": "loss", "tone": "red",
                         "text": f"{c['crop']} lost money ({c['profit']:,.0f} NPR). Check costs and price before planting it again."})
        if c["unsold_kg"] > 0 and c["unsold_kg"] > 0.15 * max(c["yield_per_ha"] or 0, 1) * c["area_ha"]:
            tips.append({"crop": c["crop"], "kind": "unsold", "tone": "amber",
                         "text": f"{c['unsold_kg']:,.0f} kg of {c['crop']} was harvested but not recorded as sold. "
                                 "Record sales, damage or home use so profit is accurate."})
    best = [c for c in crops if c["profit_per_ha"] and c["revenue"] > 0]
    if best:
        b = best[0]
        tips.insert(0, {"crop": b["crop"], "kind": "best", "tone": "green",
                        "text": f"{b['crop']} earned the most per hectare (NPR {b['profit_per_ha']:,.0f}/ha)."})
    return tips


def monthly_cashflow(farm, month=lambda d: d.strftime("%Y-%m")):
    """Money per month, oldest first. `month` turns a date into its month key."""
    months = defaultdict(lambda: {"revenue": 0.0, "expenses": 0.0})
    for e in Expense.objects.filter(farm=farm).only("date", "amount_npr"):
        months[month(e.date)]["expenses"] += float(e.amount_npr)
    for s in Sale.objects.filter(cycle__farm=farm).only("date", "quantity_kg", "price_npr_per_kg"):
        months[month(s.date)]["revenue"] += s.amount_npr
    out, running = [], 0.0
    for m, v in sorted(months.items()):
        running += v["revenue"] - v["expenses"]
        out.append({"month": m, **v, "net": v["revenue"] - v["expenses"], "cumulative": running})
    return out


def farm_analytics(farm):
    seasons = season_rows(farm)
    crops = crop_rows(farm)
    revenue = sum(c["revenue"] for c in crops)
    cost_cycles = sum(c["cost"] for c in crops)
    farm_wide = farm_wide_cost(farm)
    harvested = _f(Harvest.objects.filter(cycle__farm=farm).aggregate(s=Sum("quantity_kg"))["s"])
    rejected = _f(Harvest.objects.filter(cycle__farm=farm, grade__iexact="reject").aggregate(s=Sum("quantity_kg"))["s"])
    tasks = Task.objects.filter(farm=farm)
    done = tasks.filter(status=Task.Status.DONE).count()
    by_cat = [
        {"category": e["category"], "label": Expense.Category(e["category"]).label, "amount": _f(e["t"])}
        for e in Expense.objects.filter(farm=farm).values("category").annotate(t=Sum("amount_npr")).order_by("-t")
    ]
    from diary.loans import interest_cost

    interest = interest_cost(farm)
    other = _f(farm.other_income.aggregate(s=Sum("amount_npr"))["s"])
    profit = revenue + other - cost_cycles - farm_wide - interest
    return {
        "kpis": {
            "revenue": revenue,
            "expenses": cost_cycles + farm_wide,
            "other_income": other,
            "interest": interest,
            "profit": profit,
            "roi": _roi(profit, cost_cycles + farm_wide + interest),
            "harvested_kg": harvested,
            "loss_rate": rejected / harvested if harvested else None,
            "task_completion": done / tasks.count() if tasks.exists() else None,
            "seasons": len(seasons),
        },
        "seasons": seasons,
        "crops": crops,
        "monthly": monthly_cashflow(farm),
        "monthly_bs": monthly_cashflow(farm, bikram_sambat.month_key),
        "expenses_by_category": by_cat,
        "lessons": lessons(crops),
        "generated_at": timezone.now(),
    }
