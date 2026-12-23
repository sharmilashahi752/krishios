"""Money records: credit both ways, stock used on crops, and totals that agree."""
import pytest

from .test_ai_modules import approved, plan_payload  # noqa: F401  (fixtures)
from .test_api import crops, farm_setup  # noqa: F401


def _cycle(owner, fid):
    return owner.get(f"/api/cycles/?farm={fid}").data[0]


def test_credit_sale_and_credit_purchase_show_as_money_owed(approved):
    o, fid = approved["owner"], approved["farm"]
    c = _cycle(o, fid)
    o.post("/api/harvests/", {"cycle": c["id"], "date": "2026-12-01", "quantity_kg": 300}, format="json")
    paid = o.post("/api/sales/", {"cycle": c["id"], "date": "2026-12-02", "buyer": "Ram Traders",
                                  "quantity_kg": 100, "price_npr_per_kg": "50"}, format="json")
    credit = o.post("/api/sales/", {"cycle": c["id"], "date": "2026-12-03", "buyer": "ram traders ",
                                    "quantity_kg": 100, "price_npr_per_kg": "40", "paid_npr": "1000"}, format="json")
    assert paid.status_code == credit.status_code == 201
    assert paid.data["due_npr"] == 0 and credit.data["due_npr"] == pytest.approx(3000)
    o.post("/api/expenses/", {"farm": fid, "date": "2026-11-01", "category": "fertilizer", "supplier": "Agrovet",
                              "amount_npr": "8000", "paid_npr": "5000"}, format="json")

    m = o.get(f"/api/farms/{fid}/money/").data
    assert m["owed_to_you"] == pytest.approx(3000) and m["you_owe"] == pytest.approx(3000)
    assert m["buyers"][0]["name"].strip().lower() == "ram traders" and m["buyers"][0]["count"] == 1
    assert m["suppliers"][0]["due"] == pytest.approx(3000)
    assert m["cash_in"] == pytest.approx(5000 + 1000) and m["cash_out"] == pytest.approx(5000)
    assert o.get(f"/api/farms/{fid}/summary/").data["money"]["owed_to_you"] == pytest.approx(3000)
    assert approved["worker"].get(f"/api/farms/{fid}/money/").status_code == 403

    # the buyer pays the rest
    o.patch(f"/api/sales/{credit.data['id']}/", {"paid_npr": "4000"}, format="json")
    assert o.get(f"/api/farms/{fid}/money/").data["owed_to_you"] == 0


def test_money_checks_reject_impossible_numbers(approved):
    o, fid = approved["owner"], approved["farm"]
    c = _cycle(o, fid)
    o.post("/api/harvests/", {"cycle": c["id"], "date": "2026-12-01", "quantity_kg": 100}, format="json")
    r = o.post("/api/sales/", {"cycle": c["id"], "date": "2026-12-02", "quantity_kg": 120, "price_npr_per_kg": "50"}, format="json")
    assert r.status_code == 400 and "100.0 kg" in str(r.data["quantity_kg"])
    ok = o.post("/api/sales/", {"cycle": c["id"], "date": "2026-12-02", "quantity_kg": 100, "price_npr_per_kg": "50"}, format="json")
    assert ok.status_code == 201
    # editing the same sale does not count itself twice
    assert o.patch(f"/api/sales/{ok.data['id']}/", {"quantity_kg": 90}, format="json").status_code == 200
    r = o.post("/api/sales/", {"cycle": c["id"], "date": "2026-12-02", "quantity_kg": 5, "price_npr_per_kg": "50",
                               "paid_npr": "500"}, format="json")
    assert r.status_code == 400 and "paid_npr" in r.data
    r = o.post("/api/expenses/", {"farm": fid, "date": "2026-11-01", "category": "seed", "amount_npr": "100",
                                  "paid_npr": "-1"}, format="json")
    assert r.status_code == 400 and "paid_npr" in r.data


def test_stock_used_on_a_crop_counts_in_its_cost_and_totals_still_agree(approved):
    o, fid = approved["owner"], approved["farm"]
    c = _cycle(o, fid)
    item = o.post("/api/inventory/", {"farm": fid, "name": "Urea", "category": "fertilizer", "unit": "kg"}, format="json").data
    o.post("/api/stock-movements/", {"item": item["id"], "date": "2026-10-01", "kind": "in", "quantity": 50,
                                     "unit_cost_npr": "40", "record_expense": True}, format="json")
    o.post("/api/stock-movements/", {"item": item["id"], "date": "2026-10-05", "kind": "in", "quantity": 50,
                                     "unit_cost_npr": "50", "record_expense": True}, format="json")
    # 60 kg used on the crop: 50 kg at Rs 40 (oldest first) + 10 kg at Rs 50 = Rs 2,500
    o.post("/api/stock-movements/", {"item": item["id"], "date": "2026-10-10", "kind": "out", "quantity": 60,
                                     "cycle": c["id"]}, format="json")
    rep = o.get(f"/api/farms/{fid}/report/").data
    row = next(x for x in rep["cycles"] if x["cycle"] == c["id"])
    assert row["actual"]["stock_used_cost"] == pytest.approx(2500)
    assert row["actual"]["cost"] == pytest.approx(2500)
    assert rep["unallocated_expenses"] == pytest.approx(4500 - 2500)
    a = o.get(f"/api/farms/{fid}/analytics/").data["kpis"]
    assert a["expenses"] == pytest.approx(4500)  # nothing counted twice or lost
    assert o.get(f"/api/farms/{fid}/summary/").data["money"]["spent"] == pytest.approx(a["expenses"])
    fin = o.get(f"/api/plans/{approved['plan']}/finance/").data
    b = fin["budget_tracking"]
    assert b["spent_on_crops"] == pytest.approx(2500)


def test_loan_interest_repayments_and_subsidy(approved):
    import datetime as dt

    from diary.loans import loan_status
    from diary.models import Loan

    o, fid = approved["owner"], approved["farm"]
    loan = o.post("/api/loans/", {"farm": fid, "lender": "Krishi Sahakari", "source": "cooperative", "amount_npr": "100000",
                                  "interest_rate_pct": 12, "date": "2026-01-01", "due_date": "2027-01-01"}, format="json")
    assert loan.status_code == 201, loan.data
    lid = loan.data["id"]
    # 73 days at 12% a year on Rs 1,00,000 = Rs 2,400 interest; a Rs 12,400 payment clears it and Rs 10,000 of the loan
    r = o.post("/api/loan-repayments/", {"loan": lid, "date": "2026-03-15", "amount_npr": "12400"}, format="json")
    assert r.status_code == 201, r.data
    s = loan_status(Loan.objects.get(id=lid), dt.date(2026, 3, 15))
    assert s["interest_paid"] == pytest.approx(2400) and s["principal_left"] == pytest.approx(90000)
    # 365 days later: 90,000 x 12% = 10,800 more interest
    s = loan_status(Loan.objects.get(id=lid), dt.date(2027, 3, 15))
    assert s["interest_unpaid"] == pytest.approx(10800) and s["overdue"]

    too_much = o.post("/api/loan-repayments/", {"loan": lid, "date": "2026-03-16", "amount_npr": "200000"}, format="json")
    assert too_much.status_code == 400 and "amount_npr" in too_much.data
    early = o.post("/api/loan-repayments/", {"loan": lid, "date": "2025-12-01", "amount_npr": "100"}, format="json")
    assert early.status_code == 400

    assert o.post("/api/other-income/", {"farm": fid, "date": "2026-11-01", "kind": "subsidy", "source": "PMAMP",
                                         "amount_npr": "20000"}, format="json").status_code == 201
    k = o.get(f"/api/farms/{fid}/analytics/").data["kpis"]
    assert k["other_income"] == pytest.approx(20000) and k["interest"] > 2400
    assert k["profit"] == pytest.approx(k["revenue"] + 20000 - k["expenses"] - k["interest"])
    # borrowed money is cash in but never income or profit
    assert k["revenue"] == 0
    m = o.get(f"/api/farms/{fid}/money/").data
    assert m["cash_in"] == pytest.approx(100000 + 20000) and m["cash_out"] == pytest.approx(12400)
    money = o.get(f"/api/farms/{fid}/summary/").data["money"]
    assert money["loans_owed"] > 90000

    worker = approved["worker"]
    assert worker.get(f"/api/loans/?farm={fid}").data == [] or worker.get(f"/api/loans/?farm={fid}").status_code == 403
    assert worker.post("/api/other-income/", {"farm": fid, "date": "2026-11-01", "amount_npr": "1"}, format="json").status_code in (400, 403)


def test_the_report_asks_the_database_the_same_few_questions_for_any_number_of_crops(farm_setup, django_assert_max_num_queries):  # noqa: F811
    from crops.models import Crop
    from diary.models import CropCycle, Expense, Harvest
    from diary.reports import cycle_rows

    crop, farm = Crop.objects.first(), farm_setup["farm"]
    for n in range(1, 9):
        c = CropCycle.objects.create(farm_id=farm, crop=crop, area_ha=1, start_date="2026-01-01")
        for _ in range(2):
            Expense.objects.create(farm_id=farm, cycle=c, date="2026-01-02", category="seed", amount_npr=n)
            Harvest.objects.create(cycle=c, date="2026-03-02", quantity_kg=n * 10)
    with django_assert_max_num_queries(6):
        rows = cycle_rows(CropCycle.objects.order_by("id").select_related("crop", "plan_item").prefetch_related("sales"))
    assert [(r["actual"]["cost"], r["actual"]["harvested_kg"]) for r in rows] == [(2 * n, 20 * n) for n in range(1, 9)]
