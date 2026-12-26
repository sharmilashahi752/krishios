"""The advisor: signals that join records from different pages, who sees them, and the AI plan."""
import datetime as dt
from types import SimpleNamespace

import pytest
from django.utils import timezone

from accounts.models import Membership
from advisor import brief, signals
from advisor.models import Brief, Notification
from billing import services
from crops.models import Crop, MarketPrice
from diary.models import CropCycle, Expense, Harvest, InventoryItem, Loan, Sale, Task
from farms.models import Farm
from vision.models import Disease, Inspection

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops, farm_setup, register  # noqa: F401
from .test_tenants import send

TODAY = timezone.localdate


@pytest.fixture
def farm(farm_setup):  # noqa: F811
    return Farm.objects.get(id=farm_setup["farm"])


def codes(client, farm):
    return [s["code"] for s in client.get(f"/api/farms/{farm.id}/advisor/").data["signals"]]


def cycle(farm, crop="Potato", start=-60, end=60, **kw):
    return CropCycle.objects.create(farm=farm, crop=Crop.objects.get(name=crop), area_ha=0.3, status="growing",
                                    start_date=TODAY() + dt.timedelta(days=start),
                                    expected_end_date=TODAY() + dt.timedelta(days=end), **kw)


def photo(farm, crop="Potato", name="Late blight", **kw):
    d, _ = Disease.objects.get_or_create(label=f"{crop}_{name}", defaults={"crop": Crop.objects.get(name=crop), "name": name})
    return Inspection.objects.create(farm=farm, disease=d, crop=d.crop, image="x.jpg", **{"status": "confident", **kw})


def blight_weather(monkeypatch):
    from weather import services as w

    days = [{"date": (TODAY() + dt.timedelta(days=i)).isoformat(), "code": 3, "temp_max": 20, "temp_min": 12, "rain_mm": 2,
             "rain_chance": 60, "wind_kmh": 5, "humid_hours": 9, "et0_mm": 3} for i in range(7)]
    monkeypatch.setattr(w, "forecast", lambda d: {"days": days, "fetched_at": timezone.now(), "stale": False})


def test_photo_and_forecast_together_are_urgent(farm, farm_setup, monkeypatch):  # noqa: F811
    cycle(farm)
    blight_weather(monkeypatch)
    assert "late_blight" in codes(farm_setup["owner"], farm)
    photo(farm)
    rows = farm_setup["owner"].get(f"/api/farms/{farm.id}/advisor/").data["signals"]
    assert rows[0]["code"] == "blight_spreading" and rows[0]["params"]["crops"] == ["Potato"]
    assert not {"late_blight", "disease_found"} & {r["code"] for r in rows}  # said once
    Inspection.objects.update(feedback="wrong")
    assert "late_blight" in codes(farm_setup["owner"], farm)


def test_photos_that_do_not_count(farm):
    photo(farm, status="uncertain")
    photo(farm, name="Healthy")
    Disease.objects.filter(name="Healthy").update(is_healthy=True)
    old = photo(farm, name="Early blight")
    Inspection.objects.filter(id=old.id).update(created_at=timezone.now() - dt.timedelta(days=20))
    assert signals.sick_crops(farm) == []


def test_stock_to_sell_and_a_good_price(farm):
    c = cycle(farm, "Cabbage")
    Harvest.objects.create(cycle=c, date=TODAY(), quantity_kg=500)
    Sale.objects.create(cycle=c, date=TODAY(), quantity_kg=100, price_npr_per_kg=20)

    def price(days_ago, avg):
        MarketPrice.objects.create(crop=c.crop, date=TODAY() - dt.timedelta(days=days_ago), market="Kalimati (wholesale)",
                                   commodity="Cabbage", min_npr_per_kg=avg, max_npr_per_kg=avg, avg_npr_per_kg=avg)

    def find():
        return next(s for s in signals.collect(farm) if s["code"] in ("unsold", "price_up"))

    assert find()["params"]["price"] is None
    price(2, 30), price(1, 30), price(0, 36)
    assert find()["code"] == "unsold"  # two earlier days say little
    price(3, 30)
    MarketPrice.objects.filter(date=TODAY()).update(avg_npr_per_kg=32)
    assert find()["code"] == "unsold" and find()["params"]["kg"] == 400
    MarketPrice.objects.filter(date=TODAY()).update(avg_npr_per_kg=36)
    s = find()
    assert s["code"] == "price_up" and s["params"]["usual"] == 30 and s["money"]


def test_money_signals_never_reach_workers(farm, farm_setup):  # noqa: F811
    c = cycle(farm, planned_cost=1000)
    Expense.objects.create(farm=farm, cycle=c, date=TODAY(), category="seed", amount_npr=5000)
    Loan.objects.create(farm=farm, lender="Bank", amount_npr=5000, interest_rate_pct=10, date=TODAY() - dt.timedelta(days=90),
                        due_date=TODAY() - dt.timedelta(days=1))
    Harvest.objects.create(cycle=c, date=TODAY(), quantity_kg=500)
    Sale.objects.create(cycle=c, date=TODAY() - dt.timedelta(days=40), quantity_kg=100, price_npr_per_kg=20, paid_npr=0, buyer="Hari")
    InventoryItem.objects.create(farm=farm, name="Urea", low_stock_level=5)
    assert {"loan_overdue", "buyer_owes", "unsold", "low_stock"} <= set(codes(farm_setup["owner"], farm))
    assert codes(farm_setup["worker"], farm) == ["low_stock"]
    bell = [n["code"] for n in farm_setup["worker"].get("/api/notifications/").data]
    assert bell == ["low_stock"]
    # A manager who becomes a worker loses the old money messages as well.
    manager = farm_setup["manager"]
    assert "loan_overdue" in [n["code"] for n in manager.get("/api/notifications/").data]
    Membership.objects.filter(user__username="gita").update(role="worker")
    assert [n["code"] for n in manager.get("/api/notifications/").data] == ["low_stock"]
    Membership.objects.filter(user__username="gita").delete()
    assert manager.get("/api/notifications/").data == []


def test_overdue_tasks_are_your_own_or_nobodys(farm, farm_setup):  # noqa: F811
    gita = Membership.objects.get(user__username="gita").user
    Task.objects.create(farm=farm, title="Weed", due_date=TODAY() - dt.timedelta(days=2), assigned_to=gita)
    assert "tasks_overdue" in codes(farm_setup["owner"], farm) and "tasks_overdue" not in codes(farm_setup["worker"], farm)


def test_harvest_and_next_plan(farm):
    def now():
        return {s["code"] for s in signals.collect(farm)}

    assert "plan_next" in now()  # nothing growing
    c = cycle(farm, end=5)
    assert {"harvest_due", "plan_next"} <= now()
    CropCycle.objects.filter(id=c.id).update(expected_end_date=TODAY() - dt.timedelta(days=30))
    Harvest.objects.create(cycle=c, date=TODAY() - dt.timedelta(days=30), quantity_kg=10)
    assert "close_cycle" in now() and "harvest_due" not in now()
    cycle(farm, end=60)
    assert "plan_next" not in now()


def test_the_same_alert_comes_once(farm, farm_setup):  # noqa: F811
    from django.core.management import call_command

    InventoryItem.objects.create(farm=farm, name="Urea", low_stock_level=5)
    for _ in range(3):
        codes(farm_setup["owner"], farm)
        call_command("send_alerts")
    owner = farm_setup["owner"]
    assert len(owner.get("/api/notifications/").data) == 1
    n = owner.get("/api/notifications/").data[0]
    assert send(farm_setup["worker"], "/api/notifications/read/", 200, id=n["id"])["unread"] == 1  # only your own
    assert send(owner, "/api/notifications/read/", 200)["unread"] == 0
    assert Notification.objects.filter(read_at__isnull=True).count() == 2


def test_assigned_task_rings_once_and_not_for_yourself(farm, farm_setup):  # noqa: F811
    ids = {m.user.username: m.user_id for m in Membership.objects.select_related("user")}
    owner = farm_setup["owner"]
    t = send(owner, "/api/tasks/", farm=farm.id, title="Weed", assigned_to=ids["ram"])
    send(owner, "/api/tasks/", farm=farm.id, title="Mine", assigned_to=ids["sita"])
    owner.patch(f"/api/tasks/{t['id']}/", {"title": "Weed again"}, format="json")
    assert list(Notification.objects.values_list("user__username", "code")) == [("ram", "task_assigned")]


# ------------------------------------------------------------------ the plan the AI writes


@pytest.fixture
def ai(settings, monkeypatch):
    """Stands in for Gemini and keeps what it was sent."""
    seen = []
    settings.GEMINI_API_KEY = "x"
    monkeypatch.setattr("copilot.rag.gemini_client", lambda: None)
    monkeypatch.setattr(brief, "gemini_client", lambda: object())

    def generate(client, models, contents, config):
        seen.append((contents, config.system_instruction))
        return SimpleNamespace(text="1. **Check the potatoes.**"), models

    monkeypatch.setattr("copilot.agent._generate", generate)
    return seen


def test_brief_is_shared_by_role_and_costs_one_question(farm, farm_setup, ai):  # noqa: F811
    Loan.objects.create(farm=farm, lender="Secret Bank", amount_npr=5000, interest_rate_pct=10,
                        date=TODAY() - dt.timedelta(days=90), due_date=TODAY() - dt.timedelta(days=1))
    url, owner, worker = f"/api/farms/{farm.id}/brief/", farm_setup["owner"], farm_setup["worker"]
    assert "Check the potatoes" in send(owner, url, 200)["content"]
    assert "Secret Bank" in ai[0][0]
    get = f"/api/farms/{farm.id}/advisor/"
    assert farm_setup["manager"].get(get).data["brief"] and worker.get(get).data["brief"] is None
    assert owner.get(get + "?lang=ne").data["brief"] is None
    send(worker, url, 200)
    assert "Secret Bank" not in ai[1][0] and "the workers" in ai[1][1]
    send(owner, url, 200, lang="ne")
    assert "Nepali" in ai[2][1] and "B.S." in ai[2][1]
    assert services.usage(farm_setup["org"])["ai_questions"] == 3 and Brief.objects.count() == 3


def test_every_signal_is_explained_to_the_ai():
    import inspect
    import re

    from farms import sensors
    from weather import services as weather

    codes = set(re.findall(r'_signal\("(\w+)"', inspect.getsource(signals) + inspect.getsource(sensors) + '_signal("price_below" _signal("price_reached"'))
    codes |= set(re.findall(r'add\("(?:red|amber)", "(\w+)"', inspect.getsource(weather)))
    assert len(codes) >= 17 and codes == set(brief.MEANING)


def test_failed_brief_is_not_charged_and_limits_hold(farm, farm_setup, ai, monkeypatch):  # noqa: F811
    from billing.models import PlanTier

    url, owner = f"/api/farms/{farm.id}/brief/", farm_setup["owner"]
    monkeypatch.setattr("copilot.agent._generate", lambda *a: 1 / 0)
    send(owner, url, 503)
    assert services.usage(farm_setup["org"])["ai_questions"] == 0
    PlanTier.objects.update(ai_questions=0)
    send(owner, url, 402)


def test_advisor_is_closed_to_others_and_works_without_ai(farm, farm_setup):  # noqa: F811
    hari = register("hari", "Hari Farm")
    assert hari.get(f"/api/farms/{farm.id}/advisor/").status_code == 404
    assert hari.post(f"/api/farms/{farm.id}/brief/").status_code == 404
    assert farm_setup["owner"].get(f"/api/farms/{farm.id}/advisor/").data["ai"] is False
    send(farm_setup["owner"], f"/api/farms/{farm.id}/brief/", 400)


def test_a_sick_crop_is_followed_until_the_newest_photo_is_healthy(farm, monkeypatch):
    def taken(i, days_ago):
        Inspection.objects.filter(id=i.id).update(created_at=timezone.now() - dt.timedelta(days=days_ago))

    def now():
        return [(s["code"], s["params"]["disease"]) for s in signals.collect(farm) if s["link"] == "/vision"]

    sick = photo(farm, name="Early blight")
    assert now() == [("disease_found", "Early blight")]
    taken(sick, 6)
    assert now() == [("recheck_photo", "Early blight")]
    healthy = photo(farm, name="Healthy")
    Disease.objects.filter(name="Healthy").update(is_healthy=True)
    assert now() == [("looks_better", "Early blight")]
    taken(healthy, 8)  # a healthy leaf from before the sick one says nothing
    assert now() == [("recheck_photo", "Early blight")]
    taken(sick, 22)
    assert now() == []


def test_the_farms_own_correction_counts(farm):
    right = Disease.objects.create(label="Potato_Leaf roll", crop=Crop.objects.get(name="Potato"), name="Leaf roll")
    photo(farm, name="Early blight", feedback="wrong", corrected_disease=right)
    photo(farm, "Tomato", "Leaf mold", status="uncertain", feedback="correct")
    assert signals.sick_crops(farm) == [("Potato", "Leaf roll"), ("Tomato", "Leaf mold")]
