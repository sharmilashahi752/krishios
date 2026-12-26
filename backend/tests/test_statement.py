"""The statement for a bank must agree with the farm's own profit and count each day once."""
import datetime as dt

import pytest
from diary.models import Loan, LoanRepayment
from diary.statement import _interest, fiscal_years
from farms.models import Farm

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops, register  # noqa: F401
from .test_tenants import send, two  # noqa: F401


def test_fiscal_years():
    ys = fiscal_years(dt.date(2026, 12, 26))
    assert [y[0] for y in ys] == ["2083/84", "2082/83", "2081/82"]
    assert str(ys[0][1]) == "2026-07-17" and ys[1][2] + dt.timedelta(days=1) == ys[0][1]
    assert fiscal_years(dt.date(2026, 7, 16))[0][0] == "2082/83"


def test_statement_agrees_with_the_farms_profit(two):  # noqa: F811
    a, mine, b, _ = two
    url = f"/api/farms/{mine['farms']}/statement/"
    s = a.get(url, {"from": "2000-01-01", "to": "2030-01-01"}).data
    row = a.get("/api/dashboard/").data["farms"][0]
    assert s["profit"] == pytest.approx(row["profit"], abs=0.02) and s["income"] > 0 and s["spent"] > 0
    assert s["farm_owes"] == pytest.approx(row["you_owe"]) and row["loans_owed"] == pytest.approx(sum(x["owed_now"] for x in s["loans"]))
    # Two halves make the whole.
    x = a.get(url, {"from": "2000-01-01", "to": "2026-12-19"}).data
    y = a.get(url, {"from": "2026-12-20", "to": "2030-01-01"}).data
    assert x["profit"] + y["profit"] == pytest.approx(s["profit"], abs=0.03)
    for bad in ({"from": "2026-01-01"}, {"from": "x", "to": "2026-01-01"}, {"from": "2026-02-01", "to": "2026-01-01"}):
        assert a.get(url, bad).status_code == 400
    assert b.get(url).status_code == 404 and a.get(url).status_code == 200


def test_interest_of_a_period_knows_only_repayments_until_then(two):  # noqa: F811
    _, mine, _, _ = two
    farm = Farm.objects.get(id=mine["farms"])
    farm.loans.all().delete()
    loan = Loan.objects.create(farm=farm, lender="Bank", amount_npr=36500, interest_rate_pct=10, date=dt.date(2026, 1, 1))  # Rs 10 a day
    LoanRepayment.objects.create(loan=loan, date=dt.date(2026, 4, 11), amount_npr=37500)  # 100 days: all paid back
    assert _interest(farm, dt.date(2026, 1, 1), dt.date(2026, 1, 31)) == pytest.approx(300)
    assert _interest(farm, dt.date(2026, 2, 1), dt.date(2026, 12, 31)) == pytest.approx(700)
    assert _interest(farm, dt.date(2025, 1, 1), dt.date(2025, 12, 31)) == 0
