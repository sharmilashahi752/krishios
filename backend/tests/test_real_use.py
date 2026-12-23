"""Mistakes and misuse found by using KrishiOS as a real owner, a worker and a stranger (Dec 2026)."""
import datetime as dt

import pytest
from django.utils import timezone

from accounts.models import Membership
from diary.models import CropCycle, Expense, Loan

from .test_ai_modules import approved  # noqa: F401  (fixtures)
from .test_api import crops, farm_setup  # noqa: F401

TODAY = "2026-12-22"
PW = "Str0ngpass!x"


def send(client, url, **body):
    return client.post(url, body, format="json")


def change(client, url, **body):
    return client.patch(url, body, format="json")


@pytest.fixture
def farm(approved):
    o, fid = approved["owner"], approved["farm"]
    return {**approved, "o": o, "fid": fid, "cycle": o.get(f"/api/cycles/?farm={fid}").data[0]["id"],
            "org": o.get(f"/api/farms/{fid}/").data["organization"]}


@pytest.fixture
def urea(farm):
    return send(farm["o"], "/api/inventory/", farm=farm["fid"], name="Urea", unit="kg", category="fertilizer").data["id"]


# ------------------------------------------------------------------ privacy


def test_worker_sees_no_money_in_cycles_or_stock(farm, urea):
    o, w, fid = farm["o"], farm["worker"], farm["fid"]
    send(o, "/api/stock-movements/", item=urea, date=TODAY, kind="in", quantity=10, unit_cost_npr="40")
    for row in w.get(f"/api/cycles/?farm={fid}").data:
        assert row["planned_revenue"] is None and row["planned_cost"] is None and row["planned_yield_kg"]
    assert w.get(f"/api/stock-movements/?item__farm={fid}").data[0]["unit_cost_npr"] is None
    assert o.get(f"/api/cycles/?farm={fid}").data[0]["planned_revenue"] > 0
    assert o.get(f"/api/stock-movements/?item__farm={fid}").data[0]["unit_cost_npr"] == "40.00"


def test_worker_changes_only_own_harvests(farm):
    o, w = farm["o"], farm["worker"]
    theirs = send(o, "/api/harvests/", cycle=farm["cycle"], date=TODAY, quantity_kg=10).data["id"]
    own = send(w, "/api/harvests/", cycle=farm["cycle"], date=TODAY, quantity_kg=10).data["id"]
    assert change(w, f"/api/harvests/{theirs}/", quantity_kg=1).status_code == 403
    assert w.delete(f"/api/harvests/{theirs}/").status_code == 403
    assert change(w, f"/api/harvests/{own}/", quantity_kg=9).status_code == 200


def test_manager_cannot_take_or_delete_the_farm(farm):
    m, fid = farm["manager"], farm["fid"]
    own = send(m, "/api/organizations/", name="Manager's own").data["id"]
    assert change(m, f"/api/farms/{fid}/", organization=own).status_code == 400
    assert m.delete(f"/api/farms/{fid}/").status_code == 403
    assert change(m, f"/api/farms/{fid}/", name="Renamed").status_code == 200
    assert farm["o"].get(f"/api/farms/{fid}/").data["organization"] == farm["org"]


def test_adding_people_cannot_let_a_stranger_in_or_lock_the_owner_out(farm, client):
    o, url = farm["o"], f"/api/organizations/{farm['org']}/members/"
    client.post("/api/auth/register/", {"username": "Bikash", "password": PW, "organization_name": "Other"}, "application/json")
    r = send(o, url, username="bikash", role="worker", password=PW)  # meant as a new account
    assert r.status_code == 400 and "username" in r.data
    r = send(o, url, username="bikash", role="worker")  # meant that person
    assert r.status_code == 201 and r.data["invited"] and r.data["username"] == "Bikash"  # asked, not added
    me = o.get("/api/auth/me/").data
    assert send(o, url, username=me["username"], role="worker").status_code == 400
    assert Membership.objects.get(organization=farm["org"], user_id=me["id"]).role == "owner"
    assert send(o, url, username="a/b c", role="worker", password=PW).status_code == 400


def test_sign_up_works_with_an_expired_login_and_refuses_bad_usernames(db, client):
    body = {"username": "hari", "password": PW, "organization_name": "Hari farm"}
    r = client.post("/api/auth/register/", body, "application/json", headers={"Authorization": "Bearer old"})
    assert r.status_code == 201
    r = client.post("/api/auth/register/", {**body, "username": "ram bahadur"}, "application/json")
    assert r.status_code == 400 and "username" in r.json()


# ------------------------------------------------------------------ records


def test_deleting_a_cycle_cannot_lose_harvests_and_sales(farm):
    o, c = farm["o"], farm["cycle"]
    h = send(o, "/api/harvests/", cycle=c, date=TODAY, quantity_kg=100).data["id"]
    assert o.delete(f"/api/cycles/{c}/").status_code == 400
    assert o.delete(f"/api/harvests/{h}/").status_code == 204
    assert o.delete(f"/api/cycles/{c}/").status_code == 204


def test_harvest_cannot_drop_below_what_was_sold(farm):
    o, c = farm["o"], farm["cycle"]
    h = send(o, "/api/harvests/", cycle=c, date=TODAY, quantity_kg=100).data["id"]
    send(o, "/api/sales/", cycle=c, date=TODAY, quantity_kg=60, price_npr_per_kg="50")
    assert change(o, f"/api/harvests/{h}/", quantity_kg=50).status_code == 400
    assert o.delete(f"/api/harvests/{h}/").status_code == 400
    assert change(o, f"/api/harvests/{h}/", quantity_kg=60).status_code == 200


def test_dates_that_cannot_be_right_are_refused(farm, urea):
    o, fid, c = farm["o"], farm["fid"], farm["cycle"]
    late = str(timezone.localdate() + dt.timedelta(days=3))
    for d in ("2083-09-07", late, "0026-12-01"):  # 2083 is this year in Bikram Sambat
        for url, body in [
            ("/api/expenses/", {"farm": fid, "category": "seed", "amount_npr": 10}),
            ("/api/harvests/", {"cycle": c, "quantity_kg": 1}),
            ("/api/activities/", {"farm": fid, "description": "x"}),
            ("/api/stock-movements/", {"item": urea, "kind": "in", "quantity": 1}),
            ("/api/loans/", {"farm": fid, "lender": "x", "amount_npr": 10, "interest_rate_pct": 1}),
            ("/api/other-income/", {"farm": fid, "amount_npr": 10}),
        ]:
            r = send(o, url, date=d, **body)
            assert r.status_code == 400 and "date" in r.data, (url, d)


def test_impossible_cycles_and_hours_are_refused(farm):
    o, fid = farm["o"], farm["fid"]
    crop = CropCycle.objects.get(id=farm["cycle"]).crop_id
    ok = {"farm": fid, "crop": crop, "area_ha": 0.1, "start_date": TODAY}
    for bad in ({"area_ha": 0}, {"area_ha": -1}, {"expected_end_date": "2020-01-01"}, {"planned_cost": -5}):
        assert send(o, "/api/cycles/", **{**ok, **bad}).status_code == 400, bad
    assert send(o, "/api/cycles/", **ok).status_code == 201
    assert send(o, "/api/activities/", farm=fid, date=TODAY, description="x", labour_hours=-5).status_code == 400


def test_records_stay_on_their_farm(farm):
    o, fid = farm["o"], farm["fid"]
    other = send(o, "/api/farms/", organization=farm["org"], name="Second").data["id"]
    e = send(o, "/api/expenses/", farm=fid, cycle=farm["cycle"], date=TODAY, category="seed", amount_npr=10).data["id"]
    assert change(o, f"/api/expenses/{e}/", farm=other).status_code == 400
    assert change(o, f"/api/expenses/{e}/", farm=fid, amount_npr=20).status_code == 200


# ------------------------------------------------------------------ stock


def test_stock_cannot_go_below_zero(farm, urea):
    o, url = farm["o"], "/api/stock-movements/"
    into = send(o, url, item=urea, date=TODAY, kind="in", quantity=10).data["id"]
    out = send(o, url, item=urea, date=TODAY, kind="out", quantity=8).data["id"]
    assert change(o, f"{url}{out}/", quantity=100).status_code == 400
    assert change(o, f"{url}{into}/", quantity=5).status_code == 400
    assert send(o, url, item=urea, date=TODAY, kind="adjust", quantity=-3).status_code == 400
    assert send(o, url, item=urea, date=TODAY, kind="in", quantity=1, unit_cost_npr="-9").status_code == 400
    assert o.delete(f"{url}{into}/").status_code == 400
    assert change(o, f"{url}{out}/", quantity=10).status_code == 200
    assert o.get(f"/api/inventory/{urea}/").data["quantity"] == 0
    assert send(o, "/api/inventory/", farm=farm["fid"], name="urea").status_code == 400


def test_correcting_a_purchase_corrects_its_expense(farm, urea):
    o, url = farm["o"], "/api/stock-movements/"
    m = send(o, url, item=urea, date=TODAY, kind="in", quantity=10, unit_cost_npr="50", record_expense=True).data
    assert change(o, f"{url}{m['id']}/", quantity=20).status_code == 200
    e = Expense.objects.get(id=m["expense"])
    assert float(e.amount_npr) == 1000 and "20 kg" in e.description
    e.description = "Agrovet bill 12"
    e.save()
    change(o, f"{url}{m['id']}/", note="only a note")
    e.refresh_from_db()
    assert e.description == "Agrovet bill 12"
    # money is never deleted as a side effect
    assert o.delete(f"{url}{m['id']}/").status_code == 400
    assert o.delete(f"/api/expenses/{e.id}/").status_code == 204
    assert o.delete(f"{url}{m['id']}/").status_code == 204


# ------------------------------------------------------------------ loans


def test_loan_cannot_be_repaid_twice_or_shrunk_below_repayments(farm):
    o, url = farm["o"], "/api/loan-repayments/"
    loan = send(o, "/api/loans/", farm=farm["fid"], lender="Sahakari", amount_npr="1000", interest_rate_pct=12, date="2026-01-01").data["id"]
    paid = send(o, url, loan=loan, date="2026-06-01", amount_npr="1000")
    assert paid.status_code == 201
    r = send(o, url, loan=loan, date="2026-02-01", amount_npr="1000")  # earlier date, same loan
    assert r.status_code == 400 and "amount_npr" in r.data
    assert send(o, url, loan=loan, date="2026-02-01", amount_npr="20").status_code == 201
    assert change(o, f"/api/loans/{loan}/", amount_npr="500").status_code == 400
    assert change(o, f"/api/loans/{loan}/", date="2026-05-01").status_code == 400
    assert change(o, f"/api/loans/{loan}/", amount_npr="2000", purpose="tunnel").status_code == 200
    assert Loan.objects.get(id=loan).repayments.count() == 2


def test_farm_list_and_farm_page_show_the_same_profit(farm):
    o, fid = farm["o"], farm["fid"]
    send(o, "/api/expenses/", farm=fid, date=TODAY, category="seed", amount_npr=100)
    send(o, "/api/other-income/", farm=fid, date=TODAY, amount_npr=500)
    row = next(f for f in o.get("/api/dashboard/").data["farms"] if f["id"] == fid)
    assert row["profit"] == pytest.approx(o.get(f"/api/farms/{fid}/summary/").data["money"]["profit"]) == pytest.approx(400)


# ------------------------------------------------------------------ planner


def _options(farm, **over):
    body = {"farm": farm["fid"], "season": "winter", "start_date": TODAY, "land_ha": 0.2, "budget_npr": 200000, **over}
    return send(farm["o"], "/api/plans/", **body)


def test_planner_says_why_nothing_can_be_planted(farm):
    assert "no budget" in _options(farm, budget_npr=0).data["solver_message"]
    o = farm["o"]
    dry = send(o, "/api/farms/", organization=farm["org"], name="Dry").data["id"]
    send(o, "/api/fields/", farm=dry, name="a", area_ha=1, irrigated=False)
    r = send(o, "/api/plans/", farm=dry, season="winter", start_date=TODAY, land_ha=1, budget_npr=200000)
    assert "None of these crops can be planted" in r.data["solver_message"]
    assert o.post(f"/api/plans/{r.data['id']}/approve/", {}, format="json").status_code == 400


def test_planner_uses_a_typed_zero(farm):
    crops = [{"crop": c["id"], "price_npr_per_kg": 0} for c in farm["o"].get("/api/crops/").data]
    r = _options(farm, crops=crops)
    assert r.data["expected_revenue"] == 0 and "No crop is expected to make a profit" in r.data["solver_message"]


def test_odd_numbers_do_not_crash_the_api(farm):
    o = farm["o"]
    assert send(o, f"/api/plans/{farm['plan']}/simulate/", price_change="nan").status_code == 200
    assert o.get("/api/copilot/search/?farm=abc&q=x").status_code == 404


# ------------------------------------------------------------------ copilot, vision


def test_bad_copilot_proposal_is_refused_not_a_crash(farm):
    from copilot.models import Conversation

    o, fid = farm["o"], farm["fid"]
    conv = Conversation.objects.get(id=send(o, "/api/conversations/", farm=fid).data["id"])
    actions = [{"id": 1, "type": "task", "status": "pending", "summary": "", "data": {"title": "Weed", "due_date": "tomorrow"}},
               {"id": 2, "type": "expense", "status": "pending", "summary": "",
                "data": {"amount_npr": -5.0, "category": "seed", "date": TODAY}},
               {"id": 3, "type": "expense", "status": "pending", "summary": "",
                "data": {"amount_npr": 99.999, "category": "seed", "date": TODAY}}]
    msg = conv.messages.create(role="assistant", content="", actions=actions)
    before = Expense.objects.count()
    codes = [send(o, f"/api/conversations/{conv.id}/actions/{msg.id}/{n}/", decision="confirm").status_code for n in (1, 2, 3)]
    assert codes == [400, 400, 200] and Expense.objects.count() == before + 1


def test_disease_alert_goes_away_when_marked_wrong(farm):
    from django.core.management import call_command

    from vision.models import Disease, Inspection

    call_command("seed_diseases")
    i = Inspection.objects.create(farm_id=farm["fid"], image="x.jpg", status="confident",
                                  disease=Disease.objects.filter(is_healthy=False).first())
    url = f"/api/farms/{farm['fid']}/summary/"
    assert farm["o"].get(url).data["disease_alerts"] == 1
    send(farm["o"], f"/api/inspections/{i.id}/feedback/", feedback="wrong")
    assert farm["o"].get(url).data["disease_alerts"] == 0
