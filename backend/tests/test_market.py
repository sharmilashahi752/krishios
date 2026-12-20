"""Kalimati market prices: matching, saving, farm view, roles. No network."""
import datetime as dt

import pytest
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.utils import timezone

from copilot.models import Conversation
from crops import market
from crops.models import Crop, MarketPrice
from diary.models import CropCycle, Sale
from farms.models import Farm
from tests.test_api import crops, farm_setup, register  # noqa: F401 (fixtures)

LIST = [("Tomato Big(Indian)", "KG", 60, 70, 65), ("Tomato Small(Local)", "KG", 20, 30, 25),
        ("Tomato Small(Tunnel)", "KG", 35, 52, 43.5), ("Tree Tomato", "Kg", 100, 150, 125),
        ("Sweet Potato", "KG", 50, 60, 55), ("Cauli Local", "KG", 50, 60, 51.67),
        ("Cabbage(Local)", "KG", 15, 25, 21.67), ("Cabbage Red", "Doz", 15, 25, 20), ("Potato White", "KG", 0, 0, 0)]


def reply(date=None, rows=LIST):
    return {"status": 200, "date": str(date or timezone.localdate()), "prices": [
        dict(zip(("commodityname", "commodityunit", "minprice", "maxprice", "avgprice"), r)) for r in rows]}


def serve(monkeypatch, *args, **kw):
    monkeypatch.setattr(market, "fetch_json", lambda url: reply(*args, **kw))


def test_refresh_matches_crops_and_can_run_twice(crops, monkeypatch):
    serve(monkeypatch)
    assert market.refresh() == 5
    assert market.refresh() == 5 and MarketPrice.objects.count() == 5
    assert set(MarketPrice.objects.filter(crop__name="Tomato").values_list("commodity", flat=True)) == {
        "Tomato Big(Indian)", "Tomato Small(Local)", "Tomato Small(Tunnel)"}
    assert MarketPrice.objects.get(crop__name="Cauliflower").avg_npr_per_kg == 51.67
    assert not MarketPrice.objects.filter(crop__name="Potato").exists()  # sweet potato and a zero price


def test_headline_leaves_out_imports_unless_alone(crops, monkeypatch):
    serve(monkeypatch)
    market.refresh()
    tomato = MarketPrice.objects.filter(crop__name="Tomato")
    assert market.headline(list(tomato)) == pytest.approx(34.25)
    assert market.headline(list(tomato.filter(commodity__contains="Indian"))) == 65
    assert market.headline([]) is None


def test_change_compares_with_the_last_saved_day(crops, monkeypatch):
    today = timezone.localdate()
    serve(monkeypatch, today - dt.timedelta(days=3), [("Cabbage(Local)", "KG", 20, 40, 30)])
    market.refresh()
    cabbage = Crop.objects.get(name="Cabbage")
    assert market.crop_prices(cabbage)["change"] is None
    serve(monkeypatch)
    market.refresh()
    p = market.crop_prices(cabbage)
    assert p["avg"] == 21.67 and p["change"] == pytest.approx(-8.33)
    assert p["previous"]["date"] == today - dt.timedelta(days=3) and len(p["history"]) == 2


def test_outage_keeps_saved_prices_and_waits_before_retry(farm_setup, monkeypatch):
    serve(monkeypatch)
    market.refresh()
    calls = []

    def down(url):
        calls.append(url)
        raise OSError("down")

    monkeypatch.setattr(market, "fetch_json", down)
    url = f"/api/farms/{farm_setup['farm']}/market/"
    for _ in range(2):
        d = farm_setup["owner"].get(url).data
        assert d["reachable"] is False
        assert next(r for r in d["crops"] if r["name"] == "Cabbage")["price"]["avg"] == 21.67
    assert len(calls) == 1
    with pytest.raises(CommandError):
        call_command("fetch_market_prices")


def test_unexpected_reply_is_not_a_crash(farm_setup, monkeypatch):
    monkeypatch.setattr(market, "fetch_json", lambda url: {"message": "moved"})
    d = farm_setup["owner"].get(f"/api/farms/{farm_setup['farm']}/market/").data
    assert d["reachable"] is False and all(r["price"] is None for r in d["crops"])


def test_farm_view_roles_and_money(farm_setup, monkeypatch):
    serve(monkeypatch)
    url, today = f"/api/farms/{farm_setup['farm']}/market/", timezone.localdate()
    farm = Farm.objects.get(id=farm_setup["farm"])
    c = CropCycle.objects.create(farm=farm, crop=Crop.objects.get(name="Tomato"), area_ha=0.1, start_date=today,
                                 status="growing", planned_cost=40000, planned_yield_kg=1000)
    Sale.objects.create(cycle=c, date=today, quantity_kg=10, price_npr_per_kg="28.50")
    d = farm_setup["owner"].get(url).data
    first = d["crops"][0]
    assert d["reachable"] and first["name"] == "Tomato" and first["growing"]
    assert first["break_even"] == 40 and first["last_sale"]["price"] == 28.5
    assert d["crops"][1]["break_even"] is None
    row = farm_setup["worker"].get(url).data["crops"][0]
    assert row["price"]["avg"] == 34.25 and "break_even" not in row and "last_sale" not in row
    assert register("hari", "Hari Farm").get(url).status_code == 404
    crop = next(x for x in farm_setup["owner"].get("/api/crops/").data if x["name"] == "Tomato")
    assert crop["latest_market_price"]["avg_npr_per_kg"] == 34.25


def test_copilot_answers_price_offline(farm_setup, monkeypatch):
    cache.clear()
    serve(monkeypatch)
    o = farm_setup["owner"]
    conv = o.post("/api/conversations/", {"farm": farm_setup["farm"]}, format="json").data
    r = o.post(f"/api/conversations/{conv['id']}/ask/", {"message": "What is the Kalimati price of cabbage?"}, format="json")
    assert r.status_code in (200, 201), r.data
    text = Conversation.objects.get(id=conv["id"]).messages.order_by("-id").first().content
    assert "Cabbage: Rs 21.67" in text and "Tomato" not in text
