"""Planned vs actual profit and other farm summaries."""
from collections import defaultdict

from django.db.models import Sum
from django.utils import timezone

from config import bikram_sambat
from .models import CropCycle, Expense, Harvest, InventoryItem, Sale, Task


def _f(x):
    return float(x or 0)


def cycle_rows(cycles):
    rows = []
    for c in cycles:
        harvested = _f(c.harvests.aggregate(s=Sum("quantity_kg"))["s"])
        sold_kg = sum(s.quantity_kg for s in c.sales.all())
        revenue = sum(s.amount_npr for s in c.sales.all())
        cost = _f(c.expenses.aggregate(s=Sum("amount_npr"))["s"])
        planned_profit = c.planned_revenue - c.planned_cost
        planned_price = c.plan_item.price_npr_per_kg if c.plan_item_id else (
            c.planned_revenue / c.planned_yield_kg if c.planned_yield_kg else None)
        rows.append({
            "cycle": c.id,
            "crop": c.crop.name,
            "status": c.status,
            "area_ha": c.area_ha,
            "start_date": c.start_date,
            "planned": {
                "yield_kg": c.planned_yield_kg, "revenue": c.planned_revenue, "cost": c.planned_cost,
                "profit": planned_profit, "price_per_kg": planned_price,
                "yield_per_ha": c.planned_yield_kg / c.area_ha if c.area_ha else None,
            },
            "actual": {
                "harvested_kg": harvested, "sold_kg": sold_kg, "revenue": revenue, "cost": cost,
                "profit": revenue - cost,
                "price_per_kg": revenue / sold_kg if sold_kg else None,
                "yield_per_ha": harvested / c.area_ha if c.area_ha else None,
            },
            "variance": {
                "revenue": revenue - c.planned_revenue,
                "cost": cost - c.planned_cost,
                "profit": (revenue - cost) - planned_profit,
                "yield_kg": harvested - c.planned_yield_kg,
            },
        })
    return rows


def farm_report(farm, plan_id=None):
    cycles = CropCycle.objects.filter(farm=farm).select_related("crop", "plan_item").prefetch_related("sales")
    if plan_id:
        cycles = cycles.filter(plan_item__plan_id=plan_id)
    rows = cycle_rows(cycles)

    planned = {k: sum(r["planned"][k] for r in rows) for k in ("revenue", "cost", "profit", "yield_kg")}
    actual = {k: sum(r["actual"][k] for r in rows) for k in ("revenue", "cost", "profit", "harvested_kg")}

    expenses = Expense.objects.filter(farm=farm)
    if plan_id:
        expenses = expenses.filter(cycle__plan_item__plan_id=plan_id)
    by_category = [
        {"category": e["category"], "label": Expense.Category(e["category"]).label, "amount": _f(e["total"])}
        for e in expenses.values("category").annotate(total=Sum("amount_npr")).order_by("-total")
    ]
    unallocated = _f(Expense.objects.filter(farm=farm, cycle__isnull=True).aggregate(s=Sum("amount_npr"))["s"])

    sales = Sale.objects.filter(cycle__farm=farm)
    if plan_id:
        sales = sales.filter(cycle__plan_item__plan_id=plan_id)

    def by_month(key):
        months = defaultdict(lambda: {"revenue": 0.0, "expenses": 0.0})
        for e in expenses:
            months[key(e.date)]["expenses"] += float(e.amount_npr)
        for s in sales:
            months[key(s.date)]["revenue"] += s.amount_npr
        return [{"month": m, **v} for m, v in sorted(months.items())]

    return {
        "farm": farm.id,
        "plan": plan_id,
        "cycles": rows,
        "totals": {"planned": planned, "actual": actual,
                   "profit_variance": actual["profit"] - planned["profit"]},
        "expenses_by_category": by_category,
        "unallocated_expenses": unallocated if not plan_id else None,
        "monthly": by_month(lambda d: d.strftime("%Y-%m")),
        "monthly_bs": by_month(bikram_sambat.month_key),
        "note": "Actual profit uses recorded sales minus expenses linked to each crop cycle. "
                "Farm-wide expenses not linked to a crop are listed separately.",
    }


def farm_summary(farm, user=None):
    today = timezone.localdate()
    tasks = Task.objects.filter(farm=farm).exclude(status=Task.Status.DONE)
    items = InventoryItem.objects.filter(farm=farm).prefetch_related("movements")
    return {
        "open_tasks": tasks.count(),
        "overdue_tasks": tasks.filter(due_date__lt=today).count(),
        "due_this_week": tasks.filter(due_date__gte=today, due_date__lte=today + timezone.timedelta(days=7)).count(),
        "active_cycles": CropCycle.objects.filter(farm=farm).exclude(status=CropCycle.Status.CLOSED).count(),
        "low_stock": [{"id": i.id, "name": i.name, "quantity": i.quantity, "unit": i.unit}
                      for i in items if i.low_stock_level > 0 and i.quantity <= i.low_stock_level],
        "harvest_kg_total": _f(Harvest.objects.filter(cycle__farm=farm).aggregate(s=Sum("quantity_kg"))["s"]),
    }
