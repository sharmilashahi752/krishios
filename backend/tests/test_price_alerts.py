"""Price alerts: told when the Kalimati average reaches the farm's own price, once a week, and never to workers."""
import datetime as dt

import pytest
from advisor import prices
from advisor.models import Notification, PriceAlert
from crops import market
from crops.models import Crop, MarketPrice
from django.utils import timezone

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops, farm_setup  # noqa: F401
from .test_tenants import send


@pytest.fixture
def tomato(farm_setup, monkeypatch):  # noqa: F811
    monkeypatch.setattr(prices, "refresh_if_due", lambda wait=True: True)
    crop = Crop.objects.get(name="Tomato")

    def price(avg, days_ago=0):
        MarketPrice.objects.update_or_create(crop=crop, date=timezone.localdate() - dt.timedelta(days=days_ago), market=market.MARKET, commodity="Tomato Big",
                                             defaults={"min_npr_per_kg": avg, "max_npr_per_kg": avg, "avg_npr_per_kg": avg})
        prices.tell_all()
    return {**farm_setup, "crop": crop.id, "price": price}


def told(code):
    return sorted(Notification.objects.filter(code=code).values_list("user__username", flat=True))


def test_told_when_the_price_is_reached(tomato):
    send(tomato["owner"], "/api/price-alerts/", farm=tomato["farm"], crop=tomato["crop"], below=False, price_npr_per_kg="60")
    send(tomato["owner"], "/api/price-alerts/", farm=tomato["farm"], crop=tomato["crop"], below=True, price_npr_per_kg="30")
    tomato["price"](59.9)
    assert told("price_reached") == told("price_below") == []
    tomato["price"](60)
    tomato["price"](75)
    people = told("price_reached")
    assert people and len(people) == len(set(people)) and "ram" not in people and told("price_below") == []
    tomato["price"](30)
    assert told("price_below") == people


def test_an_old_price_is_not_news(tomato):
    send(tomato["owner"], "/api/price-alerts/", farm=tomato["farm"], crop=tomato["crop"], below=False, price_npr_per_kg="60")
    tomato["price"](90, days_ago=4)
    assert told("price_reached") == []


def test_rules(tomato):
    good = {"farm": tomato["farm"], "crop": tomato["crop"], "below": False, "price_npr_per_kg": "60"}
    a = send(tomato["owner"], "/api/price-alerts/", **good)
    r = send(tomato["owner"], "/api/price-alerts/", 400, **good)
    assert "already has" in str(r)
    for bad in ({"price_npr_per_kg": "0"}, {"price_npr_per_kg": None}, {"crop": 9999}):
        send(tomato["owner"], "/api/price-alerts/", 400, **{**good, "below": True, **bad})
    assert tomato["owner"].patch(f"/api/price-alerts/{a['id']}/", {"price_npr_per_kg": "65"}, format="json").status_code == 200
    send(tomato["worker"], "/api/price-alerts/", 403, **{**good, "below": True})
    assert tomato["worker"].get("/api/price-alerts/").data == [] and PriceAlert.objects.count() == 1


def test_a_broken_alert_does_not_lose_the_prices(tomato, monkeypatch):
    monkeypatch.setattr(prices, "tell_all", lambda: 1 / 0)
    monkeypatch.setattr(market, "fetch_json", lambda url: {"date": "2026-12-20", "prices": [
        {"commodityname": "Tomato Big", "commodityunit": "KG", "minprice": "40", "maxprice": "50", "avgprice": "45"}]})
    assert market.refresh() == 1


def test_copilot_fills_in_an_alert_and_a_new_price_replaces_the_old(tomato):
    from types import SimpleNamespace

    from accounts.models import Membership
    from copilot import records
    from copilot.tools import FarmTools
    from farms.models import Farm
    farm = Farm.objects.get(id=tomato["farm"])
    owner = Membership.objects.filter(organization=farm.organization, role="owner").first().user
    for price in (60, 70):
        t = FarmTools(owner, farm, "owner")
        t.run("propose_price_alert", {"crop": "tomato", "when": "rises", "price_npr_per_kg": price})
        assert t.actions[0]["data"]["crop"] == "Tomato" and PriceAlert.objects.count() == (price == 70)
        records.save(t.actions[0], SimpleNamespace(user=owner), farm)
    assert [str(a.price_npr_per_kg) for a in PriceAlert.objects.all()] == ["70.00"]
    t = FarmTools(owner, farm, "owner")
    for bad in ({"crop": "Gold"}, {"price_npr_per_kg": -5}, {"when": "soon"}):
        t.run("propose_price_alert", {"crop": "Tomato", "when": "falls", "price_npr_per_kg": 20, **bad})
    w = FarmTools(owner, farm, "worker")
    w.run("propose_price_alert", {"crop": "Tomato", "when": "falls", "price_npr_per_kg": 20})
    assert t.actions == w.actions == []
