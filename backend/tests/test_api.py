import datetime as dt

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from accounts.models import Membership

PW = "Str0ng-pass-123"


@pytest.fixture
def crops(db):
    call_command("seed_crops", verbosity=0)


def register(username, org):
    c = APIClient()
    r = c.post("/api/auth/register/", {"username": username, "password": PW, "organization_name": org}, format="json")
    assert r.status_code == 201, r.data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


def login(username):
    c = APIClient()
    r = c.post("/api/auth/token/", {"username": username, "password": PW}, format="json")
    assert r.status_code == 200
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


@pytest.fixture
def farm_setup(crops):
    owner = register("sita", "Sita Farm")
    org = owner.get("/api/organizations/").data[0]["id"]
    farm = owner.post("/api/farms/", {"organization": org, "name": "Main farm", "district": "Banke"}, format="json").data
    owner.post("/api/fields/", {"farm": farm["id"], "name": "Upper", "area_ha": 0.5, "irrigated": True}, format="json")
    owner.post("/api/fields/", {"farm": farm["id"], "name": "Lower", "area_ha": 0.3, "irrigated": False}, format="json")
    r = owner.post(f"/api/organizations/{org}/members/", {"username": "ram", "role": "worker", "password": PW}, format="json")
    assert r.status_code == 201
    owner.post(f"/api/organizations/{org}/members/", {"username": "gita", "role": "manager", "password": PW}, format="json")
    return {"owner": owner, "org": org, "farm": farm["id"], "worker": login("ram"), "manager": login("gita")}


def plan_payload(farm, **kw):
    return {"farm": farm, "season": "winter", "start_date": "2026-10-15", "land_ha": 0.8,
            "budget_npr": 250000, "water_m3": 4000, "labour_days": 250, **kw}


def test_tenant_isolation(farm_setup):
    other = register("hari", "Hari Farm")
    fid = farm_setup["farm"]
    assert other.get("/api/farms/").data == []
    assert other.get(f"/api/farms/{fid}/").status_code == 404
    # cannot create records pointing into another tenant's farm
    r = other.post("/api/expenses/", {"farm": fid, "date": "2026-10-01", "category": "seed", "amount_npr": "100"}, format="json")
    assert r.status_code == 400
    r = other.post("/api/plans/preview/", plan_payload(fid), format="json")
    assert r.status_code == 400


def test_preview_respects_limits_and_suitability(farm_setup):
    r = farm_setup["owner"].post("/api/plans/preview/", plan_payload(farm_setup["farm"]), format="json")
    assert r.status_code == 200, r.data
    d = r.data
    assert d["solver_status"] == "optimal" and d["checks_passed"]
    for u in d["usage"].values():
        assert u["used"] <= u["limit"] + 1e-6
    items = {i["crop_name"]: i for i in d["items"]}
    # Tomato and cucumber are not winter crops in the seed data
    assert items["Tomato"]["suitable"] is False and items["Tomato"]["area_ha"] == 0
    # all seed crops need irrigation, so together they fit on the 0.5 ha irrigated field
    assert sum(i["area_ha"] for i in d["items"]) <= 0.5 + 1e-9
    assert d["usage"]["irrigated_land"]["limit"] == pytest.approx(0.5)


def test_worker_permissions(farm_setup):
    w, fid = farm_setup["worker"], farm_setup["farm"]
    assert w.post("/api/plans/preview/", plan_payload(fid), format="json").status_code == 403
    assert w.get("/api/expenses/").data == []
    assert w.get(f"/api/farms/{fid}/report/").status_code == 403
    r = w.post("/api/expenses/", {"farm": fid, "date": "2026-10-01", "category": "seed", "amount_npr": "10"}, format="json")
    assert r.status_code == 403
    r = w.post("/api/activities/", {"farm": fid, "date": "2026-10-01", "description": "Weeding", "labour_hours": 4}, format="json")
    assert r.status_code == 201
    assert w.post(f"/api/organizations/{farm_setup['org']}/members/", {"username": "x", "role": "owner", "password": PW}, format="json").status_code == 403


def test_full_season_plan_vs_actual(farm_setup):
    o, m, w, fid = farm_setup["owner"], farm_setup["manager"], farm_setup["worker"], farm_setup["farm"]
    r = m.post("/api/plans/", plan_payload(fid), format="json")
    assert r.status_code == 201, r.data
    plan = r.data
    planted = [i for i in plan["items"] if i["area_ha"] > 0]
    assert planted

    r = o.post(f"/api/plans/{plan['id']}/approve/", {}, format="json")
    assert r.status_code == 200 and r.data["status"] == "approved"
    cycles = o.get("/api/cycles/", {"farm": fid}).data
    assert len(cycles) == len(planted)
    tasks = w.get("/api/tasks/", {"farm": fid}).data
    assert tasks, "standard tasks are created on approval"

    # worker completes a task but cannot rename it
    t = tasks[0]["id"]
    assert w.patch(f"/api/tasks/{t}/", {"status": "done"}, format="json").data["completed_at"]
    assert w.patch(f"/api/tasks/{t}/", {"title": "x"}, format="json").status_code == 403

    c = cycles[0]
    o.post("/api/expenses/", {"farm": fid, "cycle": c["id"], "date": "2026-10-20", "category": "seed", "amount_npr": "10000"}, format="json")
    o.post("/api/expenses/", {"farm": fid, "date": "2026-10-20", "category": "equipment", "amount_npr": "5000"}, format="json")
    assert w.post("/api/harvests/", {"cycle": c["id"], "date": "2027-01-20", "quantity_kg": 500}, format="json").status_code == 201
    o.post("/api/sales/", {"cycle": c["id"], "date": "2027-01-22", "buyer": "Kalimati trader", "quantity_kg": 400, "price_npr_per_kg": "30"}, format="json")

    rep = o.get(f"/api/farms/{fid}/report/", {"plan": plan["id"]}).data
    row = next(x for x in rep["cycles"] if x["cycle"] == c["id"])
    assert row["actual"]["revenue"] == pytest.approx(12000)
    assert row["actual"]["cost"] == pytest.approx(10000)
    assert row["actual"]["profit"] == pytest.approx(2000)
    assert row["actual"]["harvested_kg"] == pytest.approx(500)
    assert row["variance"]["profit"] == pytest.approx(2000 - row["planned"]["profit"])
    assert rep["totals"]["planned"]["profit"] == pytest.approx(plan["expected_profit"])
    full = o.get(f"/api/farms/{fid}/report/").data
    for key in ("revenue", "expenses"):
        assert sum(m[key] for m in full["monthly_bs"]) == pytest.approx(sum(m[key] for m in full["monthly"]))
    assert all(m["month"].startswith("20") and int(m["month"][:4]) >= 2080 for m in full["monthly_bs"])
    assert full["unallocated_expenses"] == pytest.approx(5000)

    # approved plans cannot be deleted or approved twice
    assert o.delete(f"/api/plans/{plan['id']}/").status_code == 400
    assert o.post(f"/api/plans/{plan['id']}/approve/", {}, format="json").status_code == 400


def test_inventory_stock_and_expense(farm_setup):
    o, fid = farm_setup["owner"], farm_setup["farm"]
    item = o.post("/api/inventory/", {"farm": fid, "name": "Urea", "category": "fertilizer", "unit": "kg", "low_stock_level": 10}, format="json").data
    r = o.post("/api/stock-movements/", {"item": item["id"], "date": "2026-10-01", "kind": "in", "quantity": 50,
                                         "unit_cost_npr": "40", "record_expense": True}, format="json")
    assert r.status_code == 201 and r.data["expense"]
    assert o.post("/api/stock-movements/", {"item": item["id"], "date": "2026-10-02", "kind": "out", "quantity": 60}, format="json").status_code == 400
    o.post("/api/stock-movements/", {"item": item["id"], "date": "2026-10-02", "kind": "out", "quantity": 45}, format="json")
    inv = o.get(f"/api/inventory/{item['id']}/").data
    assert inv["quantity"] == pytest.approx(5) and inv["low_stock"]
    exp = o.get("/api/expenses/", {"farm": fid}).data
    assert float(exp[0]["amount_npr"]) == pytest.approx(2000)


def test_only_staff_edit_crop_data(farm_setup):
    o = farm_setup["owner"]
    crop = o.get("/api/crops/").data[0]
    assert o.patch(f"/api/crops/{crop['id']}/", {"expected_price_npr_per_kg": 1}, format="json").status_code == 403


def test_audit_log_records_changes(farm_setup):
    log = farm_setup["owner"].get(f"/api/organizations/{farm_setup['org']}/audit-log/").data
    assert any(e["action"] == "create" and e["model"] == "Membership" for e in log)


def test_three_plan_options_and_saving_the_chosen_one(farm_setup):
    owner, fid = farm_setup["owner"], farm_setup["farm"]
    r = owner.post("/api/plans/options/", plan_payload(fid), format="json")
    assert r.status_code == 200, r.data
    assert set(r.data) == {"profit", "balanced", "safe"}
    for goal, d in r.data.items():
        assert d["solver_status"] == "optimal" and d["checks_passed"] and d["risk"]["goal"] == goal
        assert 0 <= d["risk"]["chance_of_loss"] <= 1
    assert r.data["profit"]["expected_profit"] >= r.data["safe"]["expected_profit"] - 1e-6
    r = owner.post("/api/plans/", plan_payload(fid, risk_goal="safe", name="Safe winter"), format="json")
    assert r.status_code == 201, r.data
    assert r.data["risk_goal"] == "safe" and r.data["risk"]["goal"] == "safe"
    assert farm_setup["worker"].post("/api/plans/options/", plan_payload(fid), format="json").status_code == 403
