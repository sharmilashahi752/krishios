from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from crops.models import Crop
from diary.models import CropCycle, Task

from .models import Plan, PlanItem
from .optimizer import CropInput, Limits, optimize


def suitability(crop: Crop, season: str, irrigated_area: float | None):
    """Return (suitable, note, default_max_area)."""
    if not crop.active:
        return False, "Crop data is inactive.", None
    if season not in (crop.seasons or []):
        return False, f"Not usually grown in the {season} season.", None
    if crop.needs_irrigation and irrigated_area is not None:
        if irrigated_area <= 0:
            return False, "Needs irrigation, and no field is irrigated.", None
        return True, "Shares the irrigated land with other irrigated crops.", None
    return True, "", None


def irrigated_area(farm):
    """Irrigated hectares, or None if the farm has no fields recorded yet."""
    fields = list(farm.fields.all())
    return sum(f.area_ha for f in fields if f.irrigated) if fields else None


def build_inputs(farm, season, crop_rows):
    """crop_rows: list of dicts with crop (Crop) and optional overrides.

    Returns a list of dicts holding every PlanItem field (except results)."""
    def given(row, name, default):  # 0 is an answer; only an empty box means "use the KrishiOS figure"
        return default if row.get(name) is None else row[name]

    irrigated = irrigated_area(farm)
    items = []
    for row in crop_rows:
        crop = row["crop"]
        ok, note, default_max = suitability(crop, season, irrigated)
        if row.get("include") is False:
            ok, note = False, "Left out by the farmer."
        max_area = row.get("max_area_ha")
        items.append(
            dict(
                crop=crop,
                price_npr_per_kg=given(row, "price_npr_per_kg", crop.expected_price_npr_per_kg),
                yield_kg_per_ha=given(row, "yield_kg_per_ha", crop.expected_yield_kg_per_ha),
                cost_npr_per_ha=given(row, "cost_npr_per_ha", crop.cost_npr_per_ha),
                water_m3_per_ha=crop.water_m3_per_ha,
                labour_days_per_ha=crop.labour_days_per_ha,
                min_area_ha=row.get("min_area_ha") or 0.0,
                max_area_ha=max_area,
                suitable=ok,
                suitability_note=note,
            )
        )
    return items


def run(items, limits: dict, irrigated_land=None):
    crops = [
        CropInput(
            key=str(it["crop"].id), name=it["crop"].name, price=it["price_npr_per_kg"],
            yield_kg=it["yield_kg_per_ha"], cost=it["cost_npr_per_ha"], water=it["water_m3_per_ha"],
            labour=it["labour_days_per_ha"], min_area=it["min_area_ha"], max_area=it["max_area_ha"],
            suitable=it["suitable"], needs_irrigation=it["crop"].needs_irrigation,
        )
        for it in items
    ]
    return optimize(
        crops,
        Limits(
            land=limits["land_ha"], budget=limits["budget_npr"], water=limits.get("water_m3"),
            labour=limits.get("labour_days"), max_share=limits.get("max_share", 1.0),
            irrigated_land=irrigated_land,
        ),
        risk=limits.get("risk_goal", "profit"),
    )


RISK_GOALS = ("profit", "balanced", "safe")


def options(items, limits: dict, irrigated_land=None):
    """The three plans to choose between: highest profit, balanced and safer."""
    return {goal: run(items, {**limits, "risk_goal": goal}, irrigated_land) for goal in RISK_GOALS}


def result_to_dict(items, result):
    by_key = {a.key: a for a in result.allocations}
    rows = []
    for it in items:
        a = by_key.get(str(it["crop"].id))
        rows.append(
            {
                "crop": it["crop"].id,
                "crop_name": it["crop"].name,
                **{k: v for k, v in it.items() if k != "crop"},
                "area_ha": a.area if a else 0.0,
                "expected_revenue": a.revenue if a else 0.0,
                "expected_cost": a.cost if a else 0.0,
                "expected_profit": a.profit if a else 0.0,
                "break_even_price": a.break_even_price if a else None,
                "net_return_per_ha": it["price_npr_per_kg"] * it["yield_kg_per_ha"] - it["cost_npr_per_ha"],
            }
        )
    rows.sort(key=lambda r: (-r["area_ha"], r["crop_name"]))
    return {
        "solver_status": result.status,
        "solver_message": result.message,
        "expected_revenue": result.revenue,
        "expected_cost": result.cost,
        "expected_profit": result.profit,
        "usage": result.usage,
        "checks_passed": result.checks_passed,
        "risk": result.risk,
        "items": rows,
    }


@transaction.atomic
def save_plan(farm, user, header: dict, items, result) -> Plan:
    plan = Plan.objects.create(
        farm=farm, created_by=user, solver_status=result.status, solver_message=result.message[:255],
        expected_revenue=result.revenue, expected_cost=result.cost, expected_profit=result.profit,
        usage=result.usage, risk=result.risk, **header,
    )
    by_key = {a.key: a for a in result.allocations}
    for it in items:
        a = by_key.get(str(it["crop"].id))
        PlanItem.objects.create(
            plan=plan, area_ha=a.area if a else 0.0, expected_revenue=a.revenue if a else 0.0,
            expected_cost=a.cost if a else 0.0, expected_profit=a.profit if a else 0.0, **it,
        )
    return plan


@transaction.atomic
def approve_plan(plan: Plan, user, field_for_crop: dict | None = None):
    """Mark a plan approved and create one crop cycle (with standard tasks)
    for every crop that has land in the plan."""
    field_for_crop = field_for_crop or {}
    plan.status = Plan.Status.APPROVED
    plan.approved_by = user
    plan.approved_at = timezone.now()
    plan.save()
    cycles = []
    for item in plan.items.select_related("crop").filter(area_ha__gt=1e-6):
        crop = item.crop
        cycle = CropCycle.objects.create(
            farm=plan.farm,
            field=field_for_crop.get(crop.id),
            crop=crop,
            plan_item=item,
            area_ha=item.area_ha,
            start_date=plan.start_date,
            expected_end_date=plan.start_date + timedelta(days=crop.duration_days),
            planned_yield_kg=item.expected_yield_kg,
            planned_revenue=item.expected_revenue,
            planned_cost=item.expected_cost,
        )
        Task.objects.bulk_create(
            [
                Task(farm=plan.farm, cycle=cycle, title=f"{crop.name}: {t.title}",
                     due_date=plan.start_date + timedelta(days=t.day_offset))
                for t in crop.task_templates.all()
            ]
        )
        cycles.append(cycle)
    return cycles
