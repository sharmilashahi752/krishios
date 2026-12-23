"""Planned vs actual profit and other farm summaries."""
from collections import defaultdict

from django.db.models import Sum
from django.utils import timezone

from config import bikram_sambat
from .models import CropCycle, Expense, Harvest, InventoryItem, Sale, Task


def _f(x):
    return float(x or 0)


def stock_charges(farm_id):
    """Value of stock used on each crop cycle, for stock bought as a whole-farm expense.

    If 50 kg of urea was bought for the whole farm and 20 kg went on the cauliflower,
    the cauliflower's cost includes 20 kg at the purchase price, and the whole-farm
    cost goes down by the same amount, so the farm total does not change. Only stock
    whose purchase was recorded as a whole-farm expense is charged (otherwise the
    money is either already on a crop or was never recorded). Oldest purchases are
    used first. Returns ({cycle_id: NPR}, {expense_id: NPR moved from it to crops})."""
    from .models import StockMovement

    lots = defaultdict(list)  # item -> [[qty left, unit cost, expense id], ...] oldest first
    charges, moved = defaultdict(float), defaultdict(float)
    for m in StockMovement.objects.filter(item__farm_id=farm_id).select_related("expense").order_by("date", "id"):
        if m.kind == StockMovement.Kind.IN and m.unit_cost_npr and m.expense_id and m.expense.cycle_id is None:
            lots[m.item_id].append([abs(m.quantity), float(m.unit_cost_npr), m.expense_id])
        elif m.kind == StockMovement.Kind.OUT and m.cycle_id:
            need = abs(m.quantity)
            for lot in lots[m.item_id]:
                take = min(need, lot[0])
                charges[m.cycle_id] += take * lot[1]
                moved[lot[2]] += take * lot[1]
                lot[0] -= take
                need -= take
                if need <= 1e-9:
                    break
            lots[m.item_id] = [lot for lot in lots[m.item_id] if lot[0] > 1e-9]
    return dict(charges), dict(moved)


def farm_wide_cost(farm, since=None, until=None):
    """Whole-farm expenses (not linked to a crop) in [since, until), minus the stock
    bought with them that was used on crops (that part is in the crops' cost)."""
    qs = Expense.objects.filter(farm=farm, cycle__isnull=True)
    if since:
        qs = qs.filter(date__gte=since)
    if until:
        qs = qs.filter(date__lt=until)
    moved = stock_charges(farm.id)[1]
    return sum(float(e.amount_npr) - moved.get(e.id, 0.0) for e in qs.only("id", "amount_npr"))


def cycle_rows(cycles):
    rows = []
    cycles = list(cycles)

    def totals(model, field):  # one question for all cycles, not one for each
        return dict(model.objects.filter(cycle__in=[c.id for c in cycles]).order_by().values_list("cycle").annotate(Sum(field)))

    harvests, expenses = totals(Harvest, "quantity_kg"), totals(Expense, "amount_npr")
    charges = {}
    for c in cycles:
        if c.farm_id not in charges:
            charges[c.farm_id] = stock_charges(c.farm_id)[0]
        harvested = _f(harvests.get(c.id))
        sold_kg = sum(s.quantity_kg for s in c.sales.all())
        revenue = sum(s.amount_npr for s in c.sales.all())
        stock_used = charges[c.farm_id].get(c.id, 0.0)
        cost = _f(expenses.get(c.id)) + stock_used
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
                "stock_used_cost": stock_used,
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
    unallocated = farm_wide_cost(farm)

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
        "note": "Actual profit uses recorded sales minus expenses linked to each crop cycle, plus stock "
                "used on it at its purchase price. Farm-wide expenses not linked to a crop are listed separately.",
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


def money_owed(farm):
    """Credit (udharo): what buyers still owe the farm and what the farm still owes shops,
    grouped by name, plus the cash that has actually come in and gone out."""
    today = timezone.localdate()

    def group(records, name_of, amount_of):
        people = defaultdict(lambda: {"due": 0.0, "count": 0, "oldest": None, "records": []})
        for r in records:
            if r.due_npr <= 0.005:
                continue
            key = name_of(r).strip() or ""
            p = people[key.lower()]
            p["name"] = key
            p["due"] += r.due_npr
            p["count"] += 1
            p["oldest"] = min(p["oldest"] or r.date, r.date)
            p["records"].append({"id": r.id, "date": r.date, "amount": amount_of(r), "paid": float(r.paid_npr or 0),
                                 "due": r.due_npr, "what": r._what})
        out = sorted(people.values(), key=lambda p: -p["due"])
        for p in out:
            p["days"] = (today - p["oldest"]).days
        return out

    sales = list(Sale.objects.filter(cycle__farm=farm).select_related("cycle__crop"))
    for s in sales:
        s._what = f"{s.quantity_kg:g} kg {s.cycle.crop.name}"
    expenses = list(Expense.objects.filter(farm=farm))
    for e in expenses:
        e._what = e.description or e.get_category_display()
    sold = sum(s.amount_npr for s in sales)
    spent = sum(float(e.amount_npr) for e in expenses)
    to_you = sum(s.due_npr for s in sales)
    you_owe = sum(e.due_npr for e in expenses)
    from .loans import finance_summary

    f = finance_summary(farm)
    cash_in = sold - to_you + f["other_income"] + f["borrowed"]
    cash_out = spent - you_owe + f["repaid"]
    return {
        "owed_to_you": to_you,
        "you_owe": you_owe,
        "cash_in": cash_in,
        "sales_cash_in": sold - to_you,
        "cash_out": cash_out,
        "cash_balance": cash_in - cash_out,
        "loans": f,
        "buyers": group(sales, lambda s: s.buyer, lambda s: s.amount_npr),
        "suppliers": group(expenses, lambda e: e.supplier, lambda e: float(e.amount_npr)),
    }
