"""What on this farm needs attention now, found by joining records that sit on different pages:
weather with crops and leaf photos, stock left to sell with market prices, spending with the plan.

These are plain rules, so they work without internet or an AI key, and the AI only explains and
orders them (brief.py). Each signal has a `code` and `params`; the app writes the sentence in the
reader's language. `money` marks the ones workers never get."""
import datetime as dt

from django.db.models import Q
from django.utils import timezone

from diary import orders, safety
from diary.loans import finance_summary
from diary.models import CropCycle, Harvest, Sale, Task
from diary.reports import farm_summary, money_owed
from farms import sensors
from planner.finance import budget_tracking
from planner.models import Plan
from vision.models import Inspection
from vision.nearby import nearby, really

from . import prices

LEVELS = ("red", "amber", "green", "blue")
RECENT_PHOTO_DAYS = 14
RECHECK_DAYS, FOLLOW_PHOTO_DAYS = 5, 21  # ask for a new photo after 5 days, stop asking after 21
WATER_MM = 10  # below this in a week, watering is not worth a reminder
HARVEST_SOON_DAYS, CLOSE_AFTER_DAYS, NEXT_PLAN_DAYS = 7, 14, 30
UNSOLD_KG = 50
PRICE_RISE = 0.10  # against the average of the earlier saved days
PRICE_DAYS, MIN_PRICE_DAYS = 7, 3  # with fewer saved days, nobody knows what is usual
OVER_BUDGET = 1.10
LOAN_SOON_DAYS, CREDIT_OLD_DAYS = 30, 30
DELIVER_SOON_DAYS = 2


def _signal(code, level, link, subject="", money=False, task=None, **params):
    return {"code": code, "level": level, "link": link, "subject": subject, "money": money, "task": task, "params": params}


def _due(today, days=0):
    return {"due_date": today + dt.timedelta(days=days)}


def _weather(farm, today, sick):
    from weather.services import farm_weather

    w = farm_weather(farm)
    if w["status"] != "ok":
        return
    for a in w["advice"]:
        p = {k: v for k, v in a.items() if k not in ("level", "code")}
        if a["code"] == "late_blight":
            found = sorted({crop for crop, disease in sick if disease == "Late blight"} & set(a["crops"]))
            if found:  # the photo and the forecast together are more urgent than either alone
                yield _signal("blight_spreading", "red", "/vision", ",".join(found), task=_due(today), crops=found, dates=a["dates"])
                continue
        if a["level"] in ("red", "amber"):
            yield _signal(a["code"], a["level"], "/weather", a.get("task", ""), **p)
    # A sensor in the field knows better than the weather whether the soil is still wet, and "soil_dry" says when it is not.
    dry = [i for i in w["irrigation"] if (i.get("net_mm") or 0) >= WATER_MM and not i["soil"]]
    for i in dry:
        yield _signal("water", "blue", "/weather", str(i["cycle"]), task={**_due(today), "cycle": i["cycle"]},
                      crop=i["crop"], mm=i["net_mm"], m3=i["net_m3"], days=i["days"])


def photo_results(farm, days):
    """(crop, disease, day) of recent leaf photos, oldest first: what the farm said it really was,
    or else a result that is confident or that the farm confirmed."""
    rows = Inspection.objects.filter(farm=farm, created_at__gte=timezone.now() - dt.timedelta(days=days)).select_related(
        "disease__crop", "corrected_disease__crop").order_by("created_at", "id")
    for i in rows:
        d = really(i)
        if d and d.crop:
            yield d.crop.name, d, timezone.localdate(i.created_at)


def sick_crops(farm):
    """(crop, disease) seen in recent leaf photos and not marked wrong."""
    return sorted({(crop, d.name) for crop, d, _ in photo_results(farm, RECENT_PHOTO_DAYS) if not d.is_healthy})


def _sick(farm, today, spreading):
    """One step for each sick crop: check it now, take a new photo after some days, or look at
    the rest of the field once the newest photo is healthy. One healthy leaf proves little, so
    that is never told as cured."""
    seen, healthy = {}, {}
    for n, (crop, d, day) in enumerate(photo_results(farm, FOLLOW_PHOTO_DAYS)):
        if d.is_healthy:
            healthy[crop] = (n, day)
        else:
            seen[crop, d.name] = (n, day)
    for (crop, disease), (n, day) in sorted(seen.items()):
        p = {"crop": crop, "disease": disease, "date": day}
        subject = f"{crop}-{disease}"
        if disease == "Late blight" and crop in spreading:
            continue
        if crop in healthy and healthy[crop][0] > n:
            yield _signal("looks_better", "blue", "/vision", subject, **{**p, "date": healthy[crop][1]})
        elif day <= today - dt.timedelta(days=RECHECK_DAYS):
            yield _signal("recheck_photo", "amber", "/vision", subject, task=_due(today), **p)
        else:
            yield _signal("disease_found", "amber", "/vision", subject, task=_due(today), crop=crop, disease=disease)


def _nearby(farm, today, sick):
    """Other farms in the district found a disease of a crop that grows here and is not sick yet."""
    growing = set(CropCycle.objects.filter(farm=farm, status__in=["growing", "harvesting"]).values_list("crop__name", flat=True))
    for r in nearby(farm):
        if r["crop"] in growing and (r["crop"], r["disease"]) not in sick:
            yield _signal("nearby_disease", "amber", "/vision", f"{r['crop']}-{r['disease']}", task=_due(today), **r)


def _crops(farm, today):
    cycles = list(CropCycle.objects.filter(farm=farm).exclude(status=CropCycle.Status.CLOSED).select_related("crop"))
    waiting = {w["cycle"]: w for w in safety.still_waiting(farm)}
    for w in waiting.values():
        yield _signal("harvest_wait", "amber", "/harvests", str(w["cycle"]), crop=w["crop"], item=w["item"], date=w["until"])
    picked, sold = orders.kg_by_cycle(Harvest, cycles), orders.kg_by_cycle(Sale, cycles)
    for c in cycles:
        c.harvested, c.sold = picked.get(c.id, 0), sold.get(c.id, 0)
        end = c.expected_end_date
        if c.id not in waiting and end and not c.harvested and end <= today + dt.timedelta(days=HARVEST_SOON_DAYS):
            yield _signal("harvest_due", "amber", "/harvests", str(c.id), task={**_due(today), "cycle": c.id},
                          crop=c.crop.name, date=end)
        elif end and c.harvested and end < today - dt.timedelta(days=CLOSE_AFTER_DAYS):
            yield _signal("close_cycle", "blue", "/cycles", str(c.id), crop=c.crop.name, date=end)
    soon = today + dt.timedelta(days=NEXT_PLAN_DAYS)
    draft = Plan.objects.filter(farm=farm, status=Plan.Status.DRAFT).exists()
    if farm.fields.exists() and not draft and all(c.expected_end_date and c.expected_end_date <= soon for c in cycles):
        yield _signal("plan_next", "blue", "/planner", money=True)
    yield from _to_sell(farm, cycles)


def _to_sell(farm, cycles):
    from crops.market import crop_prices, refresh_if_due

    left = {}
    for c in cycles:
        if c.harvested - c.sold >= UNSOLD_KG:
            left[c.crop] = left.get(c.crop, 0) + c.harvested - c.sold
    if left:
        refresh_if_due(wait=False)  # the other advice must not wait for the market
    for crop, kg in left.items():
        price = crop_prices(crop, days=30)
        earlier = [h["avg"] for h in price["history"][:-1][-PRICE_DAYS:]] if price else []
        usual = sum(earlier) / len(earlier) if len(earlier) >= MIN_PRICE_DAYS else None
        if usual and price["avg"] >= usual * (1 + PRICE_RISE):
            yield _signal("price_up", "green", "/market", crop.name, money=True, crop=crop.name, kg=round(kg),
                          price=price["avg"], usual=round(usual, 2), date=price["date"])
        else:
            yield _signal("unsold", "blue", "/harvests", crop.name, money=True, crop=crop.name, kg=round(kg),
                          price=price["avg"] if price else None, date=price["date"] if price else None)


def _orders(farm, today):
    for o in orders.still_open(farm):
        if o.deliver_on <= today + dt.timedelta(days=DELIVER_SOON_DAYS):
            p = {"buyer": o.buyer, "crop": o.crop.name, "kg": round(o.left_kg, 1), "date": o.deliver_on}
            if o.deliver_on < today:
                yield _signal("order_late", "red", "/orders", str(o.id), money=True, task=_due(today), **p)
            else:
                yield _signal("order_due", "amber", "/orders", str(o.id), money=True, task=_due(today), **p)
    for r in orders.enough(farm):
        if r["short_kg"] >= 1:
            yield _signal("order_short", "amber", "/orders", r["crop"], money=True, crop=r["crop"], kg=r["short_kg"], promised=r["promised_kg"])


def _money(farm):
    for l in finance_summary(farm)["loans"]:
        if l["overdue"]:
            yield _signal("loan_overdue", "red", "/loans", str(l["id"]), money=True, lender=l["lender"], amount=round(l["owed_now"]), date=l["due_date"])
        elif l["days_to_due"] is not None and l["days_to_due"] <= LOAN_SOON_DAYS:
            yield _signal("loan_due", "amber", "/loans", str(l["id"]), money=True, lender=l["lender"], amount=round(l["owed_now"]), date=l["due_date"])
    for b in money_owed(farm)["buyers"]:
        if b["days"] >= CREDIT_OLD_DAYS:
            yield _signal("buyer_owes", "amber", "/money", b["name"], money=True, buyer=b["name"], amount=round(b["due"]), days=b["days"])
    plan = Plan.objects.filter(farm=farm, status=Plan.Status.APPROVED).order_by("-start_date").first()
    if plan:
        for r in budget_tracking(plan)["cycles"]:
            if r["status"] != CropCycle.Status.CLOSED and (r["used_share"] or 0) > OVER_BUDGET:
                yield _signal("over_budget", "amber", "/finance", str(r["cycle"]), money=True, crop=r["crop"],
                              spent=round(r["spent"]), planned=round(r["planned_cost"]))


def collect(farm):
    """Everything that is the same for every member."""
    today = timezone.localdate()
    sick = sick_crops(farm)
    out = list(_weather(farm, today, sick))
    spreading = {c for s in out if s["code"] == "blight_spreading" for c in s["params"]["crops"]}
    out += _sick(farm, today, spreading)
    out += _nearby(farm, today, sick)
    for i in farm_summary(farm)["low_stock"]:
        out.append(_signal("low_stock", "amber", "/inventory", str(i["id"]), task=_due(today, 2),
                           item=i["name"], quantity=round(i["quantity"], 1), unit=i["unit"]))
    out += sensors.signals(farm)
    out += _crops(farm, today)
    out += _orders(farm, today)
    out += _money(farm)
    out += prices.signals(farm)
    return out


def for_member(farm, base, user, role):
    """The signals one member may see, most urgent first. Without a user: what all members with
    this role share, for the AI plan they all read."""
    today = timezone.localdate()
    late = Task.objects.filter(farm=farm, due_date__lt=today).exclude(status=Task.Status.DONE)
    if role == "worker":
        base = [s for s in base if not s["money"]]
        if user:
            late = late.filter(Q(assigned_to=user) | Q(assigned_to__isnull=True))
    first = late.order_by("due_date").first()
    if first:
        base = [*base, _signal("tasks_overdue", "red", "/tasks", n=late.count(), task_title=first.title, date=first.due_date)]
    return sorted(base, key=lambda s: LEVELS.index(s["level"]))
