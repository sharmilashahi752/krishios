"""Farm tools the assistant may call. Every tool runs for one farm the user
belongs to, checks the user's role, and only reads data. Changes are only
*proposed* (the propose_ tools) and need the user's confirmation
in the app before anything is saved."""
import datetime as dt

from django.db.models import Sum
from django.utils import timezone

from accounts.permissions import EDITORS
from crops.models import Crop
from diary import orders, safety
from diary.models import CropCycle, Expense, InventoryItem, Sale, Task
from diary.reports import farm_summary
from farms import sensors
from farms.models import LAND_UNITS_HA

from . import records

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
            total_area_ha=round(f.total_area_ha, 4), total_area_in={u: round(f.total_area_ha / ha, 2) for u, ha in LAND_UNITS_HA.items() if u != "ha"}, land_unit=f.preferred_land_unit,
            fields=[{"name": x.name, "area_ha": x.area_ha, "water_can_be_brought_to_it": x.irrigated, "soil": x.soil_type, **self._soil(x)} for x in f.fields.prefetch_related("soil_tests", "sensors")],
            do_not_harvest_before=[{"crop": w["crop"], "date": str(w["until"]), "because": f"{w['item']} was used on {w['used']}"}
                                   for w in safety.still_waiting(f)],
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
        from analytics.services import crop_rows, farm_profit, season_rows

        crops = crop_rows(self.farm)
        w = {k: round(v, 2) for k, v in farm_profit(self.farm, crops).items()}
        return {"currency": "NPR", "whole_farm": {
                    "sales": w["revenue"], "subsidies_and_other_income": w["other_income"], "cost_of_the_crops": w["cost_crops"],
                    "costs_that_belong_to_no_crop": w["farm_wide"], "loan_interest": w["interest"], "total_profit": w["profit"]},
                "crops": crops, "seasons": season_rows(self.farm)}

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

    def plants_for_area(self, row_cm: float, plant_cm: float):
        """How many plants fit, so that the model does not work it out itself."""
        row_cm, plant_cm = float(row_cm), float(plant_cm)
        if not (5 <= row_cm <= 1000 and 5 <= plant_cm <= 1000):
            return {"error": "Spacing must be between 5 and 1000 cm."}
        per_ha = 10_000 / (row_cm / 100 * plant_cm / 100)
        return {"row_cm": row_cm, "plant_cm": plant_cm, "plants_per": {u: round(per_ha * ha) for u, ha in LAND_UNITS_HA.items()},
                "plants_on_each_field": {f.name: round(per_ha * f.area_ha) for f in self.farm.fields.all()},
                "note": "Without paths, drains or gaps, so a real field holds fewer. Raise some more seedlings than this to fill gaps."}

    def money_owed(self):
        """Credit: buyers, shops, daily workers and loans."""
        if not self.can_see_money:
            return MONEY_DENIED
        from diary.models import Labourer
        from diary.reports import money_owed
        from diary.wages import owed

        m = money_owed(self.farm)
        people = Labourer.objects.filter(farm=self.farm).prefetch_related("work_days__expense")
        workers = [{"name": p.name, "day_wage": float(p.day_wage_npr), "days_worked": sum(w.days for w in p.work_days.all()),
                    "wages_not_paid": round(owed(p), 2)} for p in people if p.active or owed(p) > 0.005]
        wages = set(Expense.objects.filter(farm=self.farm, work_day__isnull=False).values_list("id", flat=True))
        shops = []
        for s in m["suppliers"]:
            left = [r for r in s["records"] if r["id"] not in wages]
            if left:
                shops.append({"name": s["name"] or "no name recorded", "you_owe": round(sum(r["due"] for r in left), 2), "oldest": str(min(r["date"] for r in left))})
        return {"currency": "NPR", "buyers_owe_you_total": round(m["owed_to_you"], 2),
                "buyers": [{"name": b["name"] or "no name recorded", "owes_you": round(b["due"], 2), "oldest": str(b["oldest"])} for b in m["buyers"][:20]],
                "you_owe_total_without_loans": round(m["you_owe"], 2), "you_owe_total_with_loans": round(m["you_owe"] + m["loans"]["owed_now"], 2),
                "unpaid_wages_total": round(sum(w["wages_not_paid"] for w in workers), 2), "shops_and_others": shops[:20], "workers": workers[:40],
                "loans": [{"lender": x["lender"], "you_owe": round(x["owed_now"], 2), "due": str(x["due_date"] or "")} for x in m["loans"]["loans"] if not x["closed"]]}

    def harvest_forecast(self):
        from diary.forecast import forecast

        return {"crops": forecast(self.farm), "note": "forecast_kg is the whole season, still_kg what may still come: an estimate from the farm's own "
                "finished seasons (seasons = how many; 0 means only the plan). It does not know this season's weather or disease."}

    def sales(self, crop: str = ""):
        if not self.can_see_money:
            return MONEY_DENIED
        qs = Sale.objects.filter(cycle__farm=self.farm).select_related("cycle__crop")
        if crop:
            qs = qs.filter(cycle__crop__name__iexact=crop.strip())
        rows = list(qs[:200])
        return {"currency": "NPR", "count": len(rows), "kg": sum(s.quantity_kg for s in rows),
                "revenue": sum(s.amount_npr for s in rows),
                "open_orders": [{"buyer": o.buyer, "crop": o.crop.name, "kg_left": round(o.left_kg, 1), "deliver_on": str(o.deliver_on)}
                                for o in orders.still_open(self.farm)[:20]],
                "about_coming_kg": "What the growing crops may still give this season. It has no date: do not say it comes before a delivery day.",
                "promised_and_available": [{**r, "store_and_coming_kg": round(r["store_kg"] + r["coming_kg"], 1), "first": str(r["first"])} for r in orders.enough(self.farm)],
                "recent": [{"date": str(s.date), "crop": s.cycle.crop.name, "buyer": s.buyer, "kg": s.quantity_kg,
                            "price": float(s.price_npr_per_kg)} for s in rows[:10]]}

    @staticmethod
    def _soil(field):
        return {**FarmTools._soil_test(field), **FarmTools._sensors(field)}

    @staticmethod
    def _sensors(field):
        rows = [{"sensor": s.name, "moisture_pct": None if s.last_pct is None else round(s.last_pct, 1), "farmer_waters_below_pct": s.water_below_pct,
                 "measured": timezone.localtime(s.last_at).strftime("%Y-%m-%d %H:%M"), "too_old_to_use": not sensors.is_fresh(s),
                 "too_dry": sensors.is_dry(s)} for s in field.sensors.all() if s.last_at]
        return {"soil_sensors": rows, "about_moisture_pct": "Percent between the farmer's own dry (0) and just watered (100) reading. "
                "Without farmer_waters_below_pct nobody has said what is too dry."} if rows else {}

    @staticmethod
    def _soil_test(field):
        t = next(iter(field.soil_tests.all()), None)
        if t is None:
            return {}
        numbers = {k: getattr(t, k) for k in ("ph", "organic_matter_pct", "nitrogen_pct", "phosphorus_kg_ha", "potash_kg_ha") if getattr(t, k) is not None}
        dose = {k: getattr(t, f"dose_{k}_kg") for k in "npk" if getattr(t, f"dose_{k}_kg") is not None}
        if dose:
            numbers[f"dose_advised_by_the_laboratory_kg_per_{t.dose_per}"] = {**dose, "crop": t.dose_crop or None}
        return {"soil_test": {"date": str(t.date), **numbers}}

    def disease_checks(self):
        from vision.models import Inspection
        from vision.nearby import DAYS, nearby

        return {f"other_farms_in_the_district_last_{DAYS}_days": nearby(self.farm), "inspections": [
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

    def best_selling_months(self, crop: str = ""):
        import calendar

        from crops.seasons import price_seasons

        rows = [r for r in price_seasons() if not crop or r["name"].lower() == crop.strip().lower()]
        if not rows:
            return {"error": f"There are not enough years of Kalimati prices{' for ' + crop if crop else ''} to tell the good months."}
        out = []
        for r in rows:
            months = [{"month": calendar.month_name[m["month"]], "percent_against_year_average": round(m["level"] * 100 - 100),
                       "years_above_average": f"{m['above']} of {m['years']}"} for m in r["months"]]
            months.sort(key=lambda m: -m["percent_against_year_average"])
            out.append({"crop": r["name"], "years": f"{r['from']} to {r['to']}", "months_dearest_first": months,
                        "can_be_relied_on": "yes, as a rough guide" if r["helps"] else "NO: in a test on past years this pattern did not foretell the price. Say so first, and do not answer yes or no."})
        return {"market": "Kalimati (wholesale)", "crops": out,
                "note": "What was usual in past years at Kalimati, not a forecast. A dear month is often dear because little grows then, "
                        "so check that the crop can grow at that time."}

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

    # Proposals: nothing is saved until the person presses Confirm (see records.py).
    def _propose(self, kind, data, summary):
        action = records.propose(kind, self.user, self.role, self.farm, data, summary, self.actions)
        shown = {k: v for k, v in action["data"].items() if v not in (None, "") and k not in ("cycle", "item")}
        if kind == "sale":
            shown["total_npr"] = round(data["quantity_kg"] * float(data["price_npr_per_kg"]), 2)
        return {"proposed": True, "shown_to_farmer": shown,
                "message": "Shown to the farmer with a Confirm button. Nothing is saved until they press it."}

    def _cycle(self, crop, cycle_id, required=False):
        c = records.find_cycle(self.farm, crop, cycle_id, required)
        return {"cycle": c.id if c else None, "crop": c.crop.name if c else None}

    def propose_task(self, title: str, due_date: str = "", crop: str = "", cycle_id: int = 0):
        return self._propose("task", {"title": title[:150], "due_date": due_date or None, **self._cycle(crop, cycle_id)},
                             f"Add task “{title}”" + (f" due {due_date}" if due_date else ""))

    def propose_expense(self, amount_npr: float, category: str, description: str = "", crop: str = "", date: str = "",
                        supplier: str = "", paid_npr: float | None = None, cycle_id: int = 0):
        category = records.category(category)
        data = {"amount_npr": records.money(amount_npr, "amount_npr"), "category": category, "description": description[:200],
                "supplier": supplier[:120], "paid_npr": None if paid_npr is None else records.money(paid_npr, "paid_npr"),
                "date": date or records.today(), **self._cycle(crop, cycle_id)}
        return self._propose("expense", data, f"Record expense NPR {float(amount_npr):,.0f} ({category})" + (f" for {crop}" if crop else ""))

    def propose_harvest(self, quantity_kg: float, crop: str = "", date: str = "", grade: str = "", notes: str = "", cycle_id: int = 0):
        data = {"quantity_kg": records.number(quantity_kg, "quantity_kg"), "date": date or records.today(), "grade": grade[:20],
                "notes": notes[:200], **self._cycle(crop, cycle_id, required=True)}
        return self._propose("harvest", data, f"Record harvest {data['quantity_kg']:g} kg {data['crop']}")

    def propose_sale(self, quantity_kg: float, price_npr_per_kg: float, crop: str = "", buyer: str = "", date: str = "",
                     paid_npr: float | None = None, cycle_id: int = 0):
        data = {"quantity_kg": records.number(quantity_kg, "quantity_kg"), "price_npr_per_kg": records.money(price_npr_per_kg, "price_npr_per_kg"),
                "buyer": buyer[:120], "date": date or records.today(),
                "paid_npr": None if paid_npr is None else records.money(paid_npr, "paid_npr"), **self._cycle(crop, cycle_id, required=True)}
        return self._propose("sale", data, f"Record sale {data['quantity_kg']:g} kg {data['crop']} at NPR {data['price_npr_per_kg']}")

    def propose_daily_work(self, description: str, labour_hours: float = 0, crop: str = "", date: str = "", cycle_id: int = 0):
        data = {"description": description[:1000], "labour_hours": records.number(labour_hours or 0, "labour_hours"),
                "date": date or records.today(), **self._cycle(crop, cycle_id)}
        return self._propose("activity", data, f"Record daily work “{description[:150]}”")

    def propose_price_alert(self, crop: str, when: str, price_npr_per_kg: float):
        if when not in ("rises", "falls"):
            return {"error": "when must be rises or falls."}
        crop = Crop.objects.filter(name__iexact=crop.strip()).values_list("name", flat=True).first() or crop.strip()[:60]
        data = {"crop": crop, "below": when == "falls", "price_npr_per_kg": records.money(price_npr_per_kg, "price_npr_per_kg")}
        return self._propose("price_alert", data, f"Tell me when {data['crop']} {when} to Rs {data['price_npr_per_kg']} per kg at Kalimati")

    def propose_stock(self, item: str, kind: str, quantity: float, quantity_unit: str, total_cost_npr: float | None = None, crop: str = "",
                      date: str = "", cycle_id: int = 0):
        if kind not in ("in", "out"):
            return {"error": "kind must be in or out."}
        it = records.find_item(self.farm, item)
        if quantity_unit.strip().lower() != it.unit.lower():  # "2 bags" must not become 2 kg
            return {"error": f"{it.name} is counted in {it.unit}, not {quantity_unit}. If the farmer did not say how many {it.unit} that is, ask."}
        qty = records.number(quantity, "quantity")
        # The price of one unit is worked out here: the model mixed up the price of a bag and of a kilo.
        cost = records.money(records.number(total_cost_npr, "total_cost_npr") / qty, "price") if total_cost_npr and qty > 0 and kind == "in" else None
        data = {"item": it.id, "item_name": it.name, "unit": it.unit, "kind": kind, "quantity": qty,
                "unit_cost_npr": cost, "record_expense": cost is not None, "date": date or records.today(), **self._cycle(crop, cycle_id)}
        return self._propose("stock", data, f"Record stock {kind} {data['quantity']:g} {it.unit} {it.name}")

    # ------------------------------------------------------------ registry
    def run(self, name, args):
        fn = getattr(self, name, None) if name in TOOL_NAMES else None
        if fn is None:
            return {"error": f"Unknown tool {name}"}
        args = dict(args or {})
        if args.get("crop"):  # in a Nepali chat the model may send the Nepali name
            args["crop"] = Crop.objects.filter(name_ne=args["crop"].strip()).values_list("name", flat=True).first() or args["crop"]
        try:
            if name in RECORDS:  # first of all, so that nobody is asked for details of a record they may not make
                records.check_role(RECORDS[name], self.role)
            result = fn(**args)
        except records.Refused as e:
            result = {"error": str(e)}
        except (TypeError, ValueError) as e:
            result = {"error": f"Bad arguments: {e}"}
        call = {"tool": name, "args": args, "label": TOOL_LABELS.get(name, name)}
        if name == "search_knowledge" and isinstance(result, dict):
            ns = {int(r["cite_as"][1:-1]) for r in result.get("results", [])}
            call["found"] = [{k: c[k] for k in ("n", "chunk", "title", "excerpt")} for c in self.citations if c["n"] in ns]
        self.calls.append(call)
        return result


RECORDS = {"propose_task": "task", "propose_expense": "expense", "propose_harvest": "harvest", "propose_sale": "sale",
           "propose_daily_work": "activity", "propose_stock": "stock",
           "propose_price_alert": "price_alert"}

S = lambda **p: {"type": "object", "properties": p}  # noqa: E731
STR = {"type": "string"}
NUM = {"type": "number"}
INT = {"type": "integer"}

DECLARATIONS = [
    {"name": "farm_overview", "description": "Farm profile: location, fields with their newest soil test and soil moisture sensors (use it for \"is my field dry\"), land, active crop cycles, task counts, low stock.", "parameters": S()},
    {"name": "list_tasks", "description": "Farm tasks. when: today, tomorrow, this_week, overdue, mine, open or done.",
     "parameters": S(when={"type": "string", "enum": ["today", "tomorrow", "this_week", "overdue", "mine", "open", "done"]})},
    {"name": "expenses", "description": "Money spent (NPR), by category and by crop. Optional crop name and last N days.",
     "parameters": S(crop=STR, days={"type": "integer"})},
    {"name": "crop_profitability", "description": "Actual revenue, cost, profit, ROI and yield. For the total profit of the farm use whole_farm: it also has costs that belong to no crop, subsidies and loan interest. 'crops' adds up every season; for one season use that season's own 'crops' list (planned vs actual).", "parameters": S()},
    {"name": "budget_status", "description": "Season budget of the latest approved plan: spent vs planned per crop, spent on the whole farm, spent_total (both) and remaining budget (below zero: over budget by that much).", "parameters": S()},
    {"name": "check_crop_affordability", "description": "Whether a crop can be grown with the remaining budget and free land. area_ha optional.",
     "parameters": {**S(crop=STR, area_ha=NUM), "required": ["crop"]}},
    {"name": "inventory", "description": "Stock of seeds, fertilizer, pesticide, tools and produce, with low-stock flags.", "parameters": S()},
    {"name": "plants_for_area", "description": "How many plants fit in one ropani, kattha, bigha or hectare, and on each field, at a spacing in cm taken from the guides or from the farmer. Call it once for each spacing.",
     "parameters": {**S(row_cm=NUM, plant_cm=NUM), "required": ["row_cm", "plant_cm"]}},
    {"name": "money_owed", "description": "Who owes money to the farm and whom the farm owes: buyers, shops, unpaid wages of each daily worker (with day wage and days worked) and loans.", "parameters": S()},
    {"name": "harvest_forecast", "description": "How many kg each growing crop has given and may still give this season, from the farm's own past seasons.", "parameters": S()},
    {"name": "sales", "description": "Recorded sales: kg, revenue, buyers and prices; open orders of buyers, and whether the crop will be enough for them. Optional crop.", "parameters": S(crop=STR)},
    {"name": "disease_checks", "description": "Recent Krishi Vision leaf photo results on this farm.", "parameters": S()},
    {"name": "weather", "description": "Seven-day forecast for the farm's district (rain, temperature, wind) warnings for its crops and tasks, and how much irrigation each growing crop needs (FAO-56). Covers the district headquarters, not the exact field.", "parameters": S()},
    {"name": "market_prices", "description": "Kalimati (Kathmandu) wholesale prices per kg: latest day by variety, change since the previous saved day, recent history. Optional crop.", "parameters": S(crop=STR)},
    {"name": "best_selling_months", "description": "In which months a crop usually sells for more or less at Kalimati, from years of past prices. Use for when to sell or when to plant for a good price. Optional crop.", "parameters": S(crop=STR)},
    {"name": "search_knowledge", "description": "Search agricultural guides and the farm's documents. Use for any farming advice question; cite results with their cite_as marker.",
     "parameters": {**S(query=STR), "required": ["query"]}},
    {"name": "propose_task", "description": "Fill in a task to do later. Dates are YYYY-MM-DD.",
     "parameters": {**S(title=STR, due_date=STR, crop=STR, cycle_id=INT), "required": ["title"]}},
    {"name": "propose_expense", "description": "Fill in money spent. category one of seed, fertilizer, pesticide, labour, irrigation, equipment, transport, other. "
     "paid_npr only if part of it is still owed (0 if nothing is paid yet).",
     "parameters": {**S(amount_npr=NUM, category=STR, description=STR, supplier=STR, paid_npr=NUM, crop=STR, date=STR, cycle_id=INT),
                    "required": ["amount_npr", "category", "date"]}},
    {"name": "propose_harvest", "description": "Fill in a harvest in kg. grade only if said, e.g. A or B.",
     "parameters": {**S(crop=STR, quantity_kg=NUM, grade=STR, notes=STR, date=STR, cycle_id=INT), "required": ["crop", "quantity_kg", "date"]}},
    {"name": "propose_sale", "description": "Fill in a sale: kg and price for one kg (divide if the farmer gives the total). "
     "paid_npr only if the buyer still owes part of it (0 if nothing is paid yet).",
     "parameters": {**S(crop=STR, quantity_kg=NUM, price_npr_per_kg=NUM, buyer=STR, paid_npr=NUM, date=STR, cycle_id=INT),
                    "required": ["crop", "quantity_kg", "price_npr_per_kg", "date"]}},
    {"name": "propose_daily_work", "description": "Fill in field work that was already done (weeding, watering, spraying) for the daily log. For fertilizer, seed or pesticide taken from stock use propose_stock instead. "
     "labour_hours is people times hours, only if said.",
     "parameters": {**S(description=STR, labour_hours=NUM, crop=STR, date=STR, cycle_id=INT), "required": ["description", "date"]}},
    {"name": "propose_stock", "description": "Fill in a stock movement of an item already in the stock list: kind in (bought) or out (used), quantity in the item's own unit (see the inventory tool) and quantity_unit the unit the farmer said. "
     "total_cost_npr is what the whole purchase cost; with it the purchase is also saved as an expense, so do not call propose_expense for the same purchase.",
     "parameters": {**S(item=STR, kind={"type": "string", "enum": ["in", "out"]}, quantity=NUM, quantity_unit=STR, total_cost_npr=NUM, crop=STR, date=STR, cycle_id=INT),
                    "required": ["item", "kind", "quantity", "quantity_unit", "date"]}},
    {"name": "propose_price_alert", "description": "Fill in a price alert: KrishiOS then tells the farmer when the Kalimati average price per kg of a crop rises to (when=rises) or falls to (when=falls) a price. "
     "Only when the farmer asks to be told or warned about a market price. If they gave no price, ask for it.",
     "parameters": {**S(crop=STR, when={"type": "string", "enum": ["rises", "falls"]}, price_npr_per_kg=NUM), "required": ["crop", "when", "price_npr_per_kg"]}},
]
TOOL_NAMES = {d["name"] for d in DECLARATIONS}
TOOL_LABELS = {
    "farm_overview": "Read farm overview", "list_tasks": "Checked tasks", "expenses": "Checked expenses",
    "crop_profitability": "Checked crop profitability", "budget_status": "Checked season budget",
    "check_crop_affordability": "Checked crop budget", "inventory": "Checked inventory", "money_owed": "Checked money owed", "harvest_forecast": "Checked the harvest forecast", "plants_for_area": "Counted plants for the area", "sales": "Checked sales",
    "disease_checks": "Checked disease photos", "weather": "Checked weather", "market_prices": "Checked market prices", "best_selling_months": "Checked past market prices", "search_knowledge": "Searched knowledge base",
    "propose_task": "Proposed a task", "propose_expense": "Proposed an expense",
    "propose_harvest": "Filled in a harvest", "propose_sale": "Filled in a sale", "propose_daily_work": "Filled in daily work",
    "propose_stock": "Filled in a stock movement", "propose_price_alert": "Filled in a price alert",
}
