"""Kalimati market prices: matching, saving, farm view, roles. No network."""
import datetime as dt

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.utils import timezone
from rest_framework.test import APIClient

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


def test_nobody_waits_for_a_slow_market_while_prices_are_saved(crops, monkeypatch, settings):  # noqa: F811
    settings.MARKET_PRICES_IN_BACKGROUND = True
    started = []

    class Thread:
        def __init__(self, target, daemon):
            self.start = lambda: started.append(target)

    monkeypatch.setattr(market.threading, "Thread", Thread)
    monkeypatch.setattr(market.connection, "close", lambda: None)
    assert market.refresh_if_due() is False and not started  # nothing saved yet: worth waiting for
    cache.clear()
    serve(monkeypatch)
    market.refresh()
    assert market.refresh_if_due() and market.refresh_if_due() and len(started) == 1  # only one fetches at a time
    monkeypatch.setattr(market, "fetch_json", lambda url: {"message": "moved"})
    started[0]()
    assert market.refresh_if_due() is False and len(started) == 1  # the page now says that the market did not answer
    MarketPrice.objects.update(date=timezone.localdate() - dt.timedelta(days=4))
    cache.clear()
    serve(monkeypatch)
    assert market.refresh_if_due() and len(started) == 1  # old prices: worth waiting for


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


def history(path, years=range(2016, 2021)):
    """Tomato goes 35% up one year and back down the next; cabbage rises 5% every year; both have a
    strong season. Potato has one year only."""
    lines = ["Commodity,Date,Unit,Minimum,Maximum,Average"]
    for y in years:
        for m in range(1, 13):
            season = 1.8 if m in (7, 8, 9) else 1
            for d in range(1, 11):
                day = f"{y}-{m:02}-{d:02}"
                tomato, cabbage = 40 * season * (1.35 if y % 2 else 1), 20 * season * 1.05 ** (y - 2016)
                lines.append(f"Tomato Small(Local),{day},KG,Rs {tomato - 5:.2f},Rs {tomato + 5:.2f},Rs {tomato:.2f}")
                lines.append(f"Cabbage(Local),{day},Kg,{cabbage - 5:.2f},{cabbage + 5:.2f},{cabbage:.2f}")
                lines.append(f"Sweet Potato,{day},KG,50,60,55")
                if y == 2016:
                    lines.append(f"Potato White,{day},KG,30,40,35")
    lines += ["Cabbage(Local),not a date,KG,1,2,1.5", "Cabbage(Local),2016-02-20,KG,30,20,25", "Cabbage(Local),2016-02-21,Doz,30,40,35"]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_price_swings_are_measured_from_loaded_history(crops, tmp_path, capsys):  # noqa: F811
    import math

    from crops.swings import swings

    assert swings() == {}
    call_command("load_price_history", str(history(tmp_path / "p.csv")))
    out = capsys.readouterr().out
    assert "2 rows left out" in out and "1320 prices added" in out
    found = {Crop.objects.get(id=k).name: v for k, v in swings().items()}
    assert set(found) == {"Tomato", "Cabbage"}  # one year of potato says nothing
    assert found["Tomato"]["swing"] == pytest.approx(math.log(1.35), abs=0.01)
    assert found["Tomato"] | {"swing": 0} == {"swing": 0, "years": 4, "from": 2017, "to": 2020, "sources": ["Open Data Nepal"]}
    assert found["Cabbage"]["swing"] == 0.05  # neither the season nor the steady rise is a risk
    call_command("load_price_history", str(tmp_path / "p.csv"))
    assert "0 prices added" in capsys.readouterr().out
    # Undo takes away the loaded prices only, not those saved from the market itself.
    own = MarketPrice.objects.create(crop=Crop.objects.get(name="Tomato"), date="2026-12-20", commodity="Tomato Small(Local)",
                                     min_npr_per_kg=1, max_npr_per_kg=3, avg_npr_per_kg=2)
    call_command("load_price_history", "--undo")
    assert "1320 prices from Open Data Nepal removed" in capsys.readouterr().out
    assert list(MarketPrice.objects.all()) == [own] and swings() == {}
    (tmp_path / "bad.csv").write_text("a,b\n1,2")
    with pytest.raises(CommandError, match="no column"):
        call_command("load_price_history", str(tmp_path / "bad.csv"))


def test_measured_swings_change_the_risk_but_not_the_expected_figures(farm_setup, tmp_path):  # noqa: F811
    o, farm = farm_setup["owner"], farm_setup["farm"]
    tomato, cabbage = Crop.objects.get(name="Tomato"), Crop.objects.get(name="Cabbage")
    body = lambda c: {"farm": farm, "name": "P", "season": c.seasons[0], "start_date": "2027-02-01", "land_ha": 0.5,  # noqa: E731
                      "budget_npr": 500000, "crops": [{"crop": c.id}]}
    preview = lambda c: o.post("/api/plans/preview/", body(c), format="json").data  # noqa: E731
    before = {c.name: preview(c) for c in (tomato, cabbage)}
    call_command("load_price_history", str(history(tmp_path / "p.csv")))
    after = {c.name: preview(c) for c in (tomato, cabbage)}
    pick = lambda d: d["options"]["profit"] if "options" in d else d  # noqa: E731
    for name in before:
        b, a = pick(before[name]), pick(after[name])
        assert b["risk"]["price_swings"] == {} and set(a["risk"]["price_swings"]) == {name}
        assert a["expected_profit"] == b["expected_profit"] > 0
    assert pick(after["Tomato"])["risk"]["bad_season_profit"] < pick(before["Tomato"])["risk"]["bad_season_profit"]
    assert pick(after["Cabbage"])["risk"]["bad_season_profit"] > pick(before["Cabbage"])["risk"]["bad_season_profit"]


def test_a_crop_without_history_gets_the_same_seasons_as_before():
    import numpy as np

    from planner.finance import Line, monte_carlo
    from planner.optimizer import CropInput, risk_summary

    lines = [Line(1, "A", 1, 30, 20000, 300000), Line(2, "B", 1, 20, 25000, 250000)]
    assumed = monte_carlo(lines)
    same = monte_carlo(lines, measured={1: {"swing": 0.2}, 9: {"swing": 0.7}})
    assert {k: v for k, v in same.items() if k != "assumptions"} == {k: v for k, v in assumed.items() if k != "assumptions"}
    assert monte_carlo(lines, measured={1: {"swing": 0.5}})["p10"] < assumed["p10"]
    crop = [CropInput("1", "A", 30, 20000, 300000, 0, 0)]
    # The figure of the version before measured swings, so that saved plans can still be compared.
    rng = np.random.default_rng(7)
    p = np.clip(1 + rng.normal(0, 0.2 * np.sqrt(0.5), (4000, 1)) + rng.normal(0, 0.2 * np.sqrt(0.5), (4000, 1)), 0.05, None)
    y, c = np.clip(1 + rng.normal(0, 0.15, (4000, 1)), 0, None), np.clip(1 + rng.normal(0, 0.08, (4000, 1)), 0.3, None)
    assert risk_summary(crop, [1])["expected_profit"] == pytest.approx(float((600000 * p * y - 300000 * c).mean()))


def test_history_without_column_names_and_with_the_month_first(crops, tmp_path):  # noqa: F811
    from django.core.management import call_command

    f = tmp_path / "later.csv"
    f.write_text("Tomato Small(Local),1/5/2021,Kg,30,35,32.5\nTomato Small(Local),12/31/2021,Kg,40,50,45\n"
                 "Tomato Small(Local),2023-09-28,KG,Rs 70.00,Rs 80.00,Rs 75.00\nTomato Small(Local),31/12/2021,Kg,1,1,1\n", encoding="utf-8")
    call_command("load_price_history", str(f))
    assert [(str(p.date), p.avg_npr_per_kg) for p in MarketPrice.objects.order_by("date")] == [
        ("2021-01-05", 32.5), ("2021-12-31", 45), ("2023-09-28", 75)]
    # The plain list stays short however much history is loaded.
    c = APIClient()
    c.force_authenticate(User.objects.create_user("reader"))
    assert c.get("/api/market-prices/").data == []


def test_price_seasons_find_the_dear_months_and_prove_themselves(farm_setup, tmp_path, monkeypatch):  # noqa: F811
    from crops import seasons

    client, farm = farm_setup["owner"], farm_setup["farm"]
    assert client.get("/api/price-seasons/").data == []
    call_command("load_price_history", str(history(tmp_path / "short.csv", range(2016, 2019))))
    assert client.get("/api/price-seasons/").data == []  # three years are not a pattern
    call_command("load_price_history", str(history(tmp_path / "p.csv", range(2016, 2026))))
    found = {r["name"]: r for r in client.get("/api/price-seasons/").data}
    assert set(found) == {"Cabbage", "Tomato"}  # one year of potato says nothing
    cabbage = found["Cabbage"]
    level = {m["month"]: m["level"] for m in cabbage["months"]}
    assert min(level[m] for m in (7, 8, 9)) > 1.4 > 1 > max(level[m] for m in (1, 2, 3, 4, 5, 6, 10, 11, 12))
    assert all(m["above"] == (m["years"] if m["month"] in (7, 8, 9) else 0) for m in cabbage["months"])
    assert cabbage["helps"] and cabbage["check"]["moved"] < 0.1 and cabbage["check"]["years"] >= 3
    assert cabbage["sources"] == ["Open Data Nepal"]
    # A pattern that turns around after the years it was learned from must not move a price.
    turned = [{y * 12 + m: 20 + 5 * abs(6 - m if y < 2020 else (m + 6) % 12 - 6) for y in range(2014, 2024) for m in range(12)}]
    plain, moved, years = seasons._check(turned)
    assert moved > plain and years >= 3
    conv = client.post("/api/conversations/", {"farm": farm}, format="json").data
    client.post(f"/api/conversations/{conv['id']}/ask/", {"message": "Which months are best to sell cabbage?"}, format="json")
    text = Conversation.objects.get(id=conv["id"]).messages.order_by("-id").first().content
    assert "Cabbage (201" in text and "+" in text and "Tomato" not in text and "January" not in text
    assert "too much from year to year" not in text
    monkeypatch.setattr(seasons, "price_seasons", lambda: [{**cabbage, "helps": False}])
    client.post(f"/api/conversations/{conv['id']}/ask/", {"message": "Which months are best to sell cabbage?"}, format="json")
    assert "too much from year to year" in Conversation.objects.get(id=conv["id"]).messages.order_by("-id").first().content
