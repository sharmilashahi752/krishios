"""Review of a crop season: the parts explain the whole difference, and a wrong number in the AI text is seen."""
import datetime as dt

from advisor import season
from diary.models import CropCycle, Expense, Harvest, Sale
from django.utils import timezone

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops  # noqa: F401
from .test_buyer_page import setup
from .test_tenants import two  # noqa: F401


def begin(two):  # noqa: F811
    a, b, farm, cycle, _ = setup(two)
    for m in (Harvest, Sale, Expense):
        m.objects.all().delete()
    today = timezone.localdate()
    CropCycle.objects.filter(id=cycle.id).update(planned_yield_kg=1000, planned_revenue=40000, planned_cost=15000, plan_item=None, status="closed", area_ha=0.5)
    Harvest.objects.create(cycle=cycle, date=today, quantity_kg=900)
    Sale.objects.create(cycle=cycle, date=today, quantity_kg=800, price_npr_per_kg=35)
    Expense.objects.create(farm=farm, cycle=cycle, date=today, category="labour", amount_npr=12000)
    Expense.objects.create(farm=farm, cycle=cycle, date=today, category="seed", amount_npr=6000)
    return a, b, farm, CropCycle.objects.get(id=cycle.id)


def test_figures_add_up(two):  # noqa: F811
    _, _, farm, cycle = begin(two)
    d = season.figures(cycle)
    assert d["why_profit_differs"] == {"harvest": -4000, "not_sold": -4000, "price": -4000, "cost": -3000}
    assert sum(d["why_profit_differs"].values()) == d["actual"]["profit"] - d["planned"]["profit"] == -15000
    assert [(c["what"], c["percent_of_cost"]) for c in d["costs"]] == [("Labour", 67), ("Seeds and seedlings", 33)]
    assert d["actual"]["cost_per_kg_harvested"] == 20 and d["earlier_seasons"] is None and d["missing_records"] == []
    new = CropCycle.objects.create(farm=farm, crop=cycle.crop, area_ha=1, start_date=cycle.start_date + dt.timedelta(days=1))
    d = season.figures(new)  # nothing recorded yet
    assert d["why_profit_differs"] is None and d["missing_records"] == ["harvest", "sales", "costs", "plan"]
    assert d["plan_next_time_with"]["own_seasons"] == 1
    assert d["earlier_seasons"] == {"seasons": 1, "yield_kg_per_ha": 1800, "cost_per_ha": 36000, "price_per_kg": 35.0}


def test_numbers_that_are_not_in_the_records():
    data = {"a": 125000, "b": {"c": -4000.4}, "d": [17.5]}
    assert season.strange_numbers("Rs 1,25,000 and Rs 4,000, on 2026-12-26 (2083 Poush 11), 17.5, 3 times", data) == []
    assert season.strange_numbers("Rs 1,30,000, then Rs 1,30,000 and 400 kg.", data) == ["1,30,000", "400"]


def test_the_text(two, monkeypatch, settings):  # noqa: F811
    from billing.models import Usage

    a, b, farm, cycle = begin(two)
    url, asked = f"/api/cycles/{cycle.id}/review/", []
    settings.GEMINI_API_KEY = "x"
    monkeypatch.setattr("copilot.rag.gemini_client", lambda: None)
    monkeypatch.setattr(season, "gemini_client", lambda: object())

    class Reply:
        text = "### What went well\n- You sold ८०० kg.\n- Next time earn Rs 99,999."

    def generate(client, models, contents, config):
        asked.append((contents, config.system_instruction))
        return Reply, models

    monkeypatch.setattr("copilot.agent._generate", generate)
    assert a.get(url).data["review"] is None
    r = a.post(url, {"lang": "ne"}, format="json").data
    assert "800 kg" in r["content"] and r["strange_numbers"] == ["99,999"] and r["old"] is False
    assert "अर्को पटक" in asked[0][1] and "2083" in asked[0][0]
    assert a.get(url + "?lang=ne").data["review"]["content"] == r["content"] and a.get(url).data["review"] is None
    Expense.objects.create(farm=farm, cycle=cycle, date=timezone.localdate(), category="other", amount_npr=500)
    assert a.get(url + "?lang=ne").data["review"]["old"] is True
    assert b.get(url).status_code == 404 and b.post(url).status_code == 404

    used = lambda: sum(Usage.objects.filter(kind="ai_questions").values_list("count", flat=True))  # noqa: E731
    before = used()
    monkeypatch.setattr("copilot.agent._generate", lambda *x: 1 / 0)
    assert a.post(url).status_code == 503 and used() == before
    Harvest.objects.all().delete()
    assert a.post(url).status_code == 400 and used() == before
