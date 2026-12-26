"""A photo of a notebook page: the model copies, the code works out dates and what may be saved."""
import datetime as dt

import pytest
from diary import notebook
from diary.models import Expense

from .test_ai_modules import leaf_png, tmp_media  # noqa: F401
from .test_api import crops, farm_setup, register  # noqa: F401
from .test_second_opinion import answers, used


def line(y=0, m=0, d=0, amount=100, direction="out", **more):
    return {"date": "/".join(str(x) for x in (y, m, d) if x) or "-", "what": "Urea", "amount": amount, "direction": direction, "category": "fertilizer", "crop": "", "hard": False, **more}


def page(*lines, year=0, total=0):
    return {"is_notebook": True, "page_year": year, "lines": list(lines), "total": total}


def test_dates_are_completed_in_code_and_never_guessed():
    def dates(*a, **k):
        return [str(x["date"]) for x in notebook.tidy(page(*a, **k))["lines"]]
    # The year of the page, a gap, a two-digit year, and that year for the lines below it.
    assert dates(line(m=8, d=3), line(), line(83, 8, 5), line(m=8, d=6), year=2083) == ["2026-11-19", "2026-11-19", "2026-11-21", "2026-11-22"]
    assert dates(line(m=8, d=3), line()) == ["None", "None"]  # no year anywhere
    assert dates(line(2083, 8, 33), line()) == ["None", "None"]  # and the line below a bad date does not take an older one
    assert dates(line(26, 8, 3), line(2026, 11, 19), line(2090, 1, 1), line(2084, 8, 3)) == ["None", "2026-11-19", "None", "None"]


@pytest.mark.parametrize("text,ymd", [
    ("०८३/८/३", (83, 8, 3)), ("2083-08-03", (2083, 8, 3)), ("३/८/२०८३", (2083, 8, 3)), ("8/3", (0, 8, 3)), ("Kartik 5", (0, 7, 5)), ("५ मंसिर", (0, 8, 5)),
    ("कात्तिक ५, २०८३", (2083, 7, 5)), ("2083 Mangsir 5", (2083, 8, 5)), ('"', None), ("", None), ("-", None), ("〃", None), ("?8", (0, 0, 0)), ("Dec 5", (0, 0, 0))])
def test_a_date_as_it_is_written(text, ymd):
    assert notebook.written_date(text) == ymd


def test_day_first_is_seen_from_the_whole_page():
    def dates(*texts):
        return [str(x["date"]) for x in notebook.tidy(page(*[{**line(), "date": t} for t in texts], year=2083))["lines"]]
    assert dates("8/3", "8/25") == ["2026-11-19", "2026-12-11"]
    assert dates("3/8", "25/8", "Mangsir 3") == ["2026-11-19", "2026-12-11", "2026-11-19"]
    assert dates("25/8", "8/25", "8/3") == ["2026-12-11", "2026-12-11", "None"]


def test_sums_and_directions():
    rows = [line(2083, 8, 3, 900), line(amount=300, direction="in"), line(amount=100)]
    for total, fits in ((1300, True), (1000, True), (300, True), (700, True), (1250, False), (0, True)):
        assert ("does_not_add_up" in notebook.tidy(page(*rows, total=total))["warnings"]) is not fits, total
    r = notebook.tidy(page(line(2083, 8, 3, 0), line(2083, 8, 3, 5, direction="x", category="gold")))
    assert [(x["direction"], x["category"]) for x in r["lines"]] == [("unsure", "other")]
    assert notebook.tidy(page()) == {"is_notebook": False} == notebook.tidy({**page(line(2083, 8, 3)), "is_notebook": False})


@pytest.mark.django_db
def test_reading_saves_nothing_and_knows_what_is_saved(farm_setup, settings, monkeypatch):  # noqa: F811
    settings.GEMINI_API_KEY = "test"
    answers(monkeypatch, page(line(2083, 8, 3, 1900), line(2083, 8, 4, 1900)))
    f = farm_setup
    url = f"/api/farms/{f['farm']}/read-notebook/"

    def read(c):
        return c.post(url, {"image": leaf_png()}, format="multipart")
    Expense.objects.create(farm_id=f["farm"], date=dt.date(2026, 11, 19), amount_npr="1900", category="other")
    n = Expense.objects.count()
    r = read(f["owner"])
    assert r.status_code == 200 and [x["saved_before"] for x in r.data["lines"]] == [True, False]
    assert Expense.objects.count() == n and used() == 1
    assert read(f["worker"]).status_code == 403 and read(register("hari", "Hari Farm")).status_code == 404 and used() == 1
    answers(monkeypatch, "not json")
    assert read(f["owner"]).status_code == 503 and used() == 1
