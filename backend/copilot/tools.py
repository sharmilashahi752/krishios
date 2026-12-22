"""Farm tools the assistant may call. Every tool runs for one farm the user
belongs to, checks the user's role, and only reads data. Changes are only
*proposed* (propose_task / propose_expense) and need the user's confirmation
in the app before anything is saved."""
import datetime as dt

from django.db.models import Sum
from django.utils import timezone

from accounts.permissions import EDITORS
from crops.models import Crop
from diary.models import CropCycle, Expense, InventoryItem, Sale, Task
from diary.reports import farm_summary

MONEY_DENIED = {"error": "Your role (worker) cannot see money figures. Ask the farm owner or manager."}


class FarmTools:
    def __init__(self, user, farm, role):
        self.user, self.farm, self.role = user, farm, role
        self.citations: list[dict] = []
        self.actions: list[dict] = []
        self.calls: list[dict] = []

    @property
    def can_see_money(self):
        return self.role in EDITORS

    # ------------------------------------------------------------ tools
    def farm_overview(self):
        f = self.farm
        data = farm_summary(f)
        data.update(
            farm=f.name, location=", ".join(x for x in (f.municipality, f.district) if x),
            total_area_ha=round(f.total_area_ha, 4), land_unit=f.preferred_land_unit,
            fields=[{"name": x.name, "area_ha": x.area_ha, "irrigated": x.irrigated, "soil": x.soil_type} for x in f.fields.all()],
            active_crops=[{"crop": c.crop.name, "area_ha": c.area_ha, "status": c.status, "started": str(c.start_date),
                           "expected_end": str(c.expected_end_date) if c.expected_end_date else None}
                          for c in CropCycle.objects.filter(farm=f).exclude(status="closed").select_related("crop")],
        )
        return data

    def list_tasks(self, when: str = "open"):
        today = timezone.localdate()
        qs = Task.objects.filter(farm=self.farm).select_related("assigned_to", "cycle__crop")
        if when == "today":
            qs = qs.filter(due_date=today)
        elif when == "tomorrow":
            qs = qs.filter(due_date=today + dt.timedelta(days=1))
        elif when == "this_week":
            qs = qs.filter(due_date__gte=today, due_date__lte=today + dt.timedelta(days=7))
        elif when == "overdue":
            qs = qs.filter(due_date__lt=today)
        elif when == "mine":
            qs = qs.filter(assigned_to=self.user)
        if when != "done":
            qs = qs.exclude(status=Task.Status.DONE)
        else:
            qs = qs.filter(status=Task.Status.DONE)
        return {"today": str(today), "filter": when, "tasks": [
            {"title": t.title, "due": str(t.due_date) if t.due_date else None, "status": t.status,
             "crop": t.cycle.crop.name if t.cycle else None,
             "assigned_to": (t.assigned_to.first_name or t.assigned_to.username) if t.assigned_to else None}
            for t in qs[:30]]}

    def expenses(self, crop: str = "", days: int = 0):
        if not self.can_see_money:
            return MONEY_DENIED
        qs = Expense.objects.filter(farm=self.farm)
        if crop:
            qs = qs.filter(cycle__crop__name__iexact=crop.strip())
        if days:
            qs = qs.filter(date__gte=timezone.localdate() - dt.timedelta(days=int(days)))
        total = float(qs.aggregate(s=Sum("amount_npr"))["s"] or 0)
        by_cat = {Expense.Category(r["category"]).label: float(r["t"]) for r in
                  qs.values("category").annotate(t=Sum("amount_npr")).order_by("-t")}
        by_crop = {(r["cycle__crop__name"] or "Whole farm (not linked to a crop)"): float(r["t"]) for r in
                   qs.values("cycle__crop__name").annotate(t=Sum("amount_npr")).order_by("-t")}
        return {"currency": "NPR", "crop": crop or "all", "total": total, "by_category": by_cat, "by_crop": by_crop}

    def crop_profitability(self):
        if not self.can_see_money:
            return MONEY_DENIED
        from analytics.services import crop_rows, season_rows

        return {"currency": "NPR", "crops": crop_rows(self.farm), "seasons": season_rows(self.farm)}

    def budget_status(self):
        if not self.can_see_money:
            return MONEY_DENIED
        from planner.finance import budget_tracking
        from planner.models import Plan

        plan = Plan.objects.filter(farm=self.farm, status=Plan.Status.APPROVED).order_by("-start_date").first()
        if not plan:
            return {"error": "No approved plan yet, so there is no season budget. Make one in Krishi Decide."}
        return {"plan": plan.name, "currency": "NPR", **budget_tracking(plan)}

    def check_crop_affordability(self, crop: str, area_ha: float = 0):
        if not self.can_see_money:
            return MONEY_DENIED
        c = Crop.objects.filter(name__iexact=crop.strip()).first()
        if not c:
            return {"error": f"No crop data for '{crop}'. Known crops: {', '.join(Crop.objects.values_list('name', flat=True))}"}
        budget = self.budget_status()
        remaining = budget.get("remaining_budget")
        used = sum(x.area_ha for x in CropCycle.objects.filter(farm=self.farm).exclude(status="closed"))
        free_land = max(self.farm.total_area_ha - used, 0)
        area = float(area_ha) if area_ha else free_land
        cost = c.cost_npr_per_ha * area
        return {
            "crop": c.name, "area_ha": area, "free_land_ha": free_land, "estimated_cost": cost,
            "estimated_revenue": c.expected_price_npr_per_kg * c.expected_yield_kg_per_ha * area,
            "remaining_budget": remaining, "affordable": (remaining is not None and cost <= remaining),
            "max_area_with_budget_ha": (remaining / c.cost_npr_per_ha) if remaining and c.cost_npr_per_ha else None,
            "seasons": c.seasons, "data_reviewed": c.reviewed,
            "note": "Uses the default crop figures. Run Krishi Decide for an optimized plan.",
        }

    def inventory(self):
        items = InventoryItem.objects.filter(farm=self.farm).prefetch_related("movements")
        return {"items": [{"name": i.name, "category": i.category, "quantity": round(i.quantity, 2), "unit": i.unit,
                           "low": i.low_stock_level > 0 and i.quantity <= i.low_stock_level} for i in items]}

    def sales(self, crop: str = ""):
        if not self.can_see_money:
            return MONEY_DENIED
        qs = Sale.objects.filter(cycle__farm=self.farm).select_related("cycle__crop")
        if crop:
            qs = qs.filter(cycle__crop__name__iexact=crop.strip())
        rows = list(qs[:200])
        return {"currency": "NPR", "count": len(rows), "kg": sum(s.quantity_kg for s in rows),
                "revenue": sum(s.amount_npr for s in rows),
                "recent": [{"date": str(s.date), "crop": s.cycle.crop.name, "buyer": s.buyer, "kg": s.quantity_kg,
                            "price": float(s.price_npr_per_kg)} for s in rows[:10]]}

    def disease_checks(self):
        from vision.models import Inspection

        return {"inspections": [
            {"date": i.created_at.date().isoformat(), "crop": i.crop.name if i.crop else None,
             "result": i.disease.name if i.disease else (i.predicted_label or i.status), "status": i.status,
             "confidence": round(i.confidence, 3) if i.confidence is not None else None}
            for i in Inspection.objects.filter(farm=self.farm).select_related("crop", "disease")[:10]]}

    def weather(self):
        from weather.services import farm_weather

        w = farm_weather(self.farm)
        if w["status"] == "no_district":
            return {"error": "This farm has no known district, so there is no forecast. Choose the district on the Weather page."}
        if w["status"] == "unavailable":
            return {"error": "The weather service could not be reached. Try again in a few minutes."}
        return {**w, "irrigation_note": "Need for the coming days only. net_mm and net_m3 are what the roots need; furrow or basin "
                                        "irrigation must supply about 1.7 times that, sprinkler 1.3, drip 1.1. The soil may still be wet "
                                        "from earlier watering, so tell the farmer to check it first."}

    def market_prices(self, crop: str = ""):
        from crops.market import farm_market

        data = farm_market(self.farm, with_money=self.can_see_money)
        rows = [r for r in data["crops"] if r["price"] and (not crop or r["name"].lower() == crop.strip().lower())]
        if not rows:
            return {"error": f"No Kalimati prices saved{' for ' + crop if crop else ''} yet."}
        for r in rows:
            r["price"]["history"] = r["price"]["history"][-14:]
        return {"market": data["market"], "currency": "NPR per kg", "today": str(data["today"]), "crops": rows,
                "note": "Wholesale prices in Kathmandu. Buyers at the farm usually pay less, after transport and commission."}

    def search_knowledge(self, query: str):
        from . import rag

        hits = rag.search(query, self.farm.organization_id, k=5)
        out = []
        for h in hits:
            n = next((c["n"] for c in self.citations if c["chunk"] == h["chunk"]), None)
            if n is None:
                n = len(self.citations) + 1
                self.citations.append({"n": n, **{k: h[k] for k in ("chunk", "document", "title", "source", "page")},
                                       "excerpt": h["text"][:300]})
            out.append({"cite_as": f"[{n}]", "title": h["title"], "page": h["page"], "text": h["text"]})
        return {"results": out} if out else {"results": [], "note": "Nothing relevant in the knowledge base."}

    def propose_task(self, title: str, due_date: str = "", crop: str = ""):
        if self.role not in EDITORS:
            return {"error": "Only owners and managers can add tasks."}
        action = {"id": len(self.actions) + 1, "type": "task", "status": "pending",
                  "data": {"title": title[:150], "due_date": due_date or None, "crop": crop or None},
                  "summary": f"Add task “{title}”" + (f" due {due_date}" if due_date else "")}
        self.actions.append(action)
        return {"proposed": True, "due_date": due_date or None, "message": "Shown to the user with a Confirm button. Nothing is saved until they confirm."}

    def propose_expense(self, amount_npr: float, category: str, description: str = "", crop: str = "", date: str = ""):
        if self.role not in EDITORS:
            return {"error": "Only owners and managers can record expenses."}
        if category not in Expense.Category.values:
            category = "other"
        action = {"id": len(self.actions) + 1, "type": "expense", "status": "pending",
                  "data": {"amount_npr": float(amount_npr), "category": category, "description": description[:200],
                           "crop": crop or None, "date": date or str(timezone.localdate())},
                  "summary": f"Record expense NPR {float(amount_npr):,.0f} ({category})" + (f" for {crop}" if crop else "")}
        self.actions.append(action)
        return {"proposed": True, "date": action["data"]["date"], "message": "Shown to the user with a Confirm button. Nothing is saved until they confirm."}

    # ------------------------------------------------------------ registry
    def run(self, name, args):
        fn = getattr(self, name, None) if name in TOOL_NAMES else None
        if fn is None:
            return {"error": f"Unknown tool {name}"}
        args = dict(args or {})
        if args.get("crop"):  # in a Nepali chat the model may send the Nepali name
            args["crop"] = Crop.objects.filter(name_ne=args["crop"].strip()).values_list("name", flat=True).first() or args["crop"]
        try:
            result = fn(**args)
        except TypeError as e:
            result = {"error": f"Bad arguments: {e}"}
        call = {"tool": name, "args": args, "label": TOOL_LABELS.get(name, name)}
        if name == "search_knowledge" and isinstance(result, dict):
            ns = {int(r["cite_as"][1:-1]) for r in result.get("results", [])}
            call["found"] = [{k: c[k] for k in ("n", "chunk", "title", "excerpt")} for c in self.citations if c["n"] in ns]
        self.calls.append(call)
        return result


S = lambda **p: {"type": "object", "properties": p}  # noqa: E731
STR = {"type": "string"}
NUM = {"type": "number"}

DECLARATIONS = [
    {"name": "farm_overview", "description": "Farm profile: location, fields, land, active crop cycles, task counts, low stock.", "parameters": S()},
    {"name": "list_tasks", "description": "Farm tasks. when: today, tomorrow, this_week, overdue, mine, open or done.",
     "parameters": S(when={"type": "string", "enum": ["today", "tomorrow", "this_week", "overdue", "mine", "open", "done"]})},
    {"name": "expenses", "description": "Money spent (NPR), by category and by crop. Optional crop name and last N days.",
     "parameters": S(crop=STR, days={"type": "integer"})},
    {"name": "crop_profitability", "description": "Actual revenue, cost, profit, ROI and yield. 'crops' adds up every season; for one season use that season's own 'crops' list (planned vs actual).", "parameters": S()},
    {"name": "budget_status", "description": "Season budget of the latest approved plan: spent vs planned per crop and remaining budget.", "parameters": S()},
    {"name": "check_crop_affordability", "description": "Whether a crop can be grown with the remaining budget and free land. area_ha optional.",
     "parameters": {**S(crop=STR, area_ha=NUM), "required": ["crop"]}},
    {"name": "inventory", "description": "Stock of seeds, fertilizer, pesticide, tools and produce, with low-stock flags.", "parameters": S()},
    {"name": "sales", "description": "Recorded sales: kg, revenue, buyers and prices. Optional crop.", "parameters": S(crop=STR)},
    {"name": "disease_checks", "description": "Recent Krishi Vision leaf photo results on this farm.", "parameters": S()},
    {"name": "weather", "description": "Seven-day forecast for the farm's district (rain, temperature, wind) warnings for its crops and tasks, and how much irrigation each growing crop needs (FAO-56). Covers the district headquarters, not the exact field.", "parameters": S()},
    {"name": "market_prices", "description": "Kalimati (Kathmandu) wholesale prices per kg: latest day by variety, change since the previous saved day, recent history. Optional crop.", "parameters": S(crop=STR)},
    {"name": "search_knowledge", "description": "Search agricultural guides and the farm's documents. Use for any farming advice question; cite results with their cite_as marker.",
     "parameters": {**S(query=STR), "required": ["query"]}},
    {"name": "propose_task", "description": "Propose adding a task. The user must confirm it in the app. due_date as YYYY-MM-DD.",
     "parameters": {**S(title=STR, due_date=STR, crop=STR), "required": ["title"]}},
    {"name": "propose_expense", "description": "Propose recording an expense. category one of seed, fertilizer, pesticide, labour, irrigation, equipment, transport, other. The user must confirm.",
     "parameters": {**S(amount_npr=NUM, category=STR, description=STR, crop=STR, date=STR), "required": ["amount_npr", "category"]}},
]
TOOL_NAMES = {d["name"] for d in DECLARATIONS}
TOOL_LABELS = {
    "farm_overview": "Read farm overview", "list_tasks": "Checked tasks", "expenses": "Checked expenses",
    "crop_profitability": "Checked crop profitability", "budget_status": "Checked season budget",
    "check_crop_affordability": "Checked crop budget", "inventory": "Checked inventory", "sales": "Checked sales",
    "disease_checks": "Checked disease photos", "weather": "Checked weather", "market_prices": "Checked market prices", "search_knowledge": "Searched knowledge base",
    "propose_task": "Proposed a task", "propose_expense": "Proposed an expense",
}
