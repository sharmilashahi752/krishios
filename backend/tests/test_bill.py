"""A photo of a shop bill becomes expenses only after a person has checked the lines."""
import io

import pytest
from diary import bill
from diary.models import Expense
from PIL import Image

from .test_ai_modules import leaf_png, tmp_media  # noqa: F401
from .test_api import crops, farm_setup, register  # noqa: F401
from .test_real_use import send
from .test_second_opinion import answers, used

LINES = [{"what": "Urea 2 bags", "category": "fertilizer", "amount": 1500}, {"what": "Tomato seed", "category": "seed", "amount": 500}]
GOOD = {"is_bill": True, "shop": "Kohalpur Agrovet", "year": 2083, "month": 9, "day": 5, "lines": LINES, "discount": 0, "added": 0,
        "total": 2000, "paid": -1, "unsure": False}


def test_dates_as_printed():
    assert str(bill.bill_date(2083, 9, 5)[0]) == "2026-12-20" and bill.bill_date(2026, 12, 20)[1] is False
    for bad in ((2083, 9, 31), (83, 9, 5), (0, 0, 0), (2083, 13, 1), (2100, 1, 1)):
        assert bill.bill_date(*bad)[0] is None, bad


def test_every_bs_day_goes_there_and_back():
    from config import bikram_sambat as bs
    from datetime import timedelta
    for i in range(0, 6500, 7):
        d = bs.FIRST_DAY + timedelta(days=i)
        assert bs.to_ad(*bs.to_bs(d)) == d


def test_numbers_are_checked_in_code():
    r = bill.tidy(GOOD)
    assert r["warnings"] == [] and r["paid"] is None and [x["amount"] for x in r["lines"]] == [1500, 500]
    # 10% off: each line gets its share, and the lines are exactly the total.
    r = bill.tidy({**GOOD, "discount": 200, "total": 1800})
    assert [x["amount"] for x in r["lines"]] == [1350, 450] and r["warnings"] == ["spread"]
    r = bill.tidy({**GOOD, "added": 260, "total": 2260, "paid": 1000})
    assert sum(x["amount"] for x in r["lines"]) == 2260 and r["paid"] == 1000
    assert bill.tidy({**GOOD, "total": 2500})["warnings"] == ["does_not_add_up"]
    r = bill.tidy({**GOOD, "total": 0})
    assert r["total"] == 2000 and r["warnings"] == ["no_total"]
    r = bill.tidy({**GOOD, "lines": []})
    assert r["lines"] == [{"what": "", "category": "other", "amount": 2000}]
    assert bill.tidy({**GOOD, "year": 2090})["date"] is None  # not in the table, never guessed
    assert bill.tidy({**GOOD, "is_bill": False}) == {"is_bill": False} == bill.tidy({**GOOD, "lines": [], "total": 0})


@pytest.fixture
def shop(farm_setup, settings, monkeypatch):  # noqa: F811
    settings.GEMINI_API_KEY = "test"
    answers(monkeypatch, GOOD)
    base = f"/api/farms/{farm_setup['farm']}"
    return {**farm_setup, "read": lambda c, f=None: c.post(f"{base}/read-bill/", {"image": f or leaf_png()}, format="multipart"), "save": f"{base}/save-bill/"}


def test_reading_saves_nothing(shop):
    n = Expense.objects.count()
    r = shop["read"](shop["owner"])
    assert r.status_code == 200 and str(r.data["date"]) == "2026-12-20" and Expense.objects.count() == n and used() == 1
    assert shop["read"](shop["worker"]).status_code == 403 and used() == 1
    assert shop["read"](register("hari", "Hari Farm")).status_code == 404


@pytest.mark.parametrize("bad", [RuntimeError("503"), "not json", {**GOOD, "total": "x"}, {**GOOD, "lines": [{"what": "x"}]}])
def test_a_failed_answer_costs_nothing(shop, monkeypatch, bad):
    answers(monkeypatch, bad)
    assert shop["read"](shop["owner"]).status_code == 503 and used() == 0


def test_only_photos_and_limits(shop, monkeypatch, settings):
    text = io.BytesIO(b"hello")
    text.name = "bill.png"
    assert shop["read"](shop["owner"], text).status_code == 400 and used() == 0
    big = io.BytesIO()
    Image.new("1", (9000, 9000)).save(big, "PNG")
    big.seek(0)
    big.name = "bill.png"
    assert shop["read"](shop["owner"], big).status_code == 400
    from billing import services
    monkeypatch.setattr(services, "consume", lambda *a: False)
    assert shop["read"](shop["owner"]).status_code == 402
    settings.GEMINI_API_KEY = ""
    assert shop["read"](shop["owner"]).status_code == 400


def test_saving_is_all_or_nothing_and_credit_is_shared_out(shop):
    rows = [{"description": "Urea", "category": "fertilizer", "amount_npr": "1500"}, {"description": "Seed", "category": "seed", "amount_npr": "500"}]
    good = {"date": "2026-12-20", "supplier": "Kohalpur Agrovet", "rows": rows, "paid_npr": "1600"}
    n = Expense.objects.count()
    for bad in ({"paid_npr": "2000.01"}, {"paid_npr": "-1"}, {"rows": []}, {"rows": [*rows, {**rows[0], "amount_npr": "0"}]}, {"date": "2083-09-05"},
                {"rows": [{**rows[0], "category": "gold"}]}, {"cycle": 999999}):
        assert send(shop["owner"], shop["save"], **{**good, **bad}).status_code == 400, bad
    assert send(shop["worker"], shop["save"], **good).status_code == 403
    assert Expense.objects.count() == n
    r = send(shop["owner"], shop["save"], **good)
    assert r.status_code == 201 and [(e["paid_npr"], e["due_npr"]) for e in r.data] == [("1500.00", 0), ("100.00", 400)]
    assert shop["read"](shop["owner"]).data["warnings"] == ["saved_before"]
    r = send(shop["owner"], shop["save"], **{**good, "paid_npr": None})
    assert [e["paid_npr"] for e in r.data] == [None, None]
