from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from crops.models import Crop
from crops.swings import swings
from diary.models import CropCycle, Task

from .models import Plan, PlanItem
from . import rotation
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


def used_swings(items):
    """The measured price swings behind a result, by crop name, to show and to save with a plan."""
    found = swings()
    return {it["crop"].name: found[it["crop"].id] for it in items if it["crop"].id in found}


def run(items, limits: dict, irrigated_land=None):
    measured = used_swings(items)
    crops = [
        CropInput(
            key=str(it["crop"].id), name=it["crop"].name, price=it["price_npr_per_kg"],
            yield_kg=it["yield_kg_per_ha"], cost=it["cost_npr_per_ha"], water=it["water_m3_per_ha"],
            labour=it["labour_days_per_ha"], min_area=it["min_area_ha"], max_area=it["max_area_ha"],
            suitable=it["suitable"], needs_irrigation=it["crop"].needs_irrigation,
            price_vol=measured.get(it["crop"].name, {}).get("swing"),
        )
        for it in items
    ]
    result = optimize(
        crops,
        Limits(
            land=limits["land_ha"], budget=limits["budget_npr"], water=limits.get("water_m3"),
            labour=limits.get("labour_days"), max_share=limits.get("max_share", 1.0),
            irrigated_land=irrigated_land,
        ),
        risk=limits.get("risk_goal", "profit"),
    )
    if result.risk:
        result.risk["price_swings"] = measured
    return result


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
def save_plan(farm, user, header: dict, items, result, field_areas=None) -> Plan:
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
            expected_cost=a.cost if a else 0.0, expected_profit=a.profit if a else 0.0,
            field_areas=(field_areas or {}).get(it["crop"].id, []), **it,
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
        # The rotation planner has already chosen the fields; the farmer can still name another one.
        known = {f.id: f for f in plan.farm.fields.all()}
        parts = [(field_for_crop.get(crop.id), item.area_ha)]
        if item.field_areas and crop.id not in field_for_crop:
            parts = [(known.get(field), ha) for field, ha in item.field_areas]
        for field, ha in parts:
            share = ha / item.area_ha
            cycle = CropCycle.objects.create(
                farm=plan.farm,
                field=field,
                crop=crop,
                plan_item=item,
                area_ha=ha,
                start_date=plan.start_date,
                expected_end_date=plan.start_date + timedelta(days=crop.duration_days),
                planned_yield_kg=item.expected_yield_kg * share,
                planned_revenue=item.expected_revenue * share,
                planned_cost=item.expected_cost * share,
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


def rotation_plan(farm, *, use_own=False, use_months=False, seasons_ahead, rest, budget_npr, labour_days=None, max_share=1.0, user=None):
    """Several seasons planned together. With a user the seasons are also saved as draft plans."""
    from analytics.services import own_figures
    from crops.seasons import price_seasons

    level = {s["crop"]: {m["month"]: m["level"] for m in s["months"]} for s in price_seasons() if s["helps"]} if use_months else {}
    own = {o["crop"]: o for o in own_figures(farm)} if use_own else {}

    def figure(crop, name, reference):
        return own.get(crop.id, {}).get(name, {}).get("use", reference)

    rows = [{"crop": c, "price": figure(c, "price", c.expected_price_npr_per_kg),
             "yield": figure(c, "yield", c.expected_yield_kg_per_ha), "cost": figure(c, "cost", c.cost_npr_per_ha),
             "level": level.get(c.id, {})}
            for c in Crop.objects.filter(active=True)]
    out, drafts = rotation.plan(farm, rows, timezone.localdate(), seasons_ahead=seasons_ahead, rest=rest,
                                budget=budget_npr, labour=labour_days, max_share=max_share)
    if out is None or user is None:
        return out, []
    land = sum(f.area_ha for f in farm.fields.all())
    plans = []
    with transaction.atomic():
        for index, areas in drafts:
            season, start = rotation.SEASONS[index % 3], rotation.season_start(index)
            items = build_inputs(farm, season, [{"crop": r["crop"], "price_npr_per_kg": round(rotation.price_in(r, index), 2), "yield_kg_per_ha": r["yield"],
                                                 "cost_npr_per_ha": r["cost"]} for r in rows])
            result = rotation.as_result(items, {c: sum(ha for _, ha in w) for c, w in areas.items()}, land=land, budget=budget_npr, labour=labour_days)
            header = dict(name=f"{season.title()} plan {start:%Y-%m-%d}", season=season, start_date=start, land_ha=land,
                          budget_npr=budget_npr, labour_days=labour_days, max_share=max_share, risk_goal="profit")
            plans.append(save_plan(farm, user, header, items, result, areas))
    return out, plans
