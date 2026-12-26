"""Records from a file: all rows or none, once, and only for the owner and managers of that farm."""
import time

from accounts.models import AuditLog
from diary.models import Expense, Sale

from .test_ai_modules import farm_setup, tmp_media  # noqa: F401
from .test_api import crops  # noqa: F401
from .test_tenants import DAY, register, send, two  # noqa: F401


def row(**more):
    return {"date": DAY, "category": "seed", "description": "Seed", "supplier": "", "amount_npr": "120.00", "cycle": None, "paid_npr": None, **more}


def test_rows_are_saved_together_and_once(farm_setup):  # noqa: F811
    url, owner = f"/api/farms/{farm_setup['farm']}/import/expenses/", farm_setup["owner"]
    n = Expense.objects.count()
    r = owner.post(url, {"rows": [row(), row(amount_npr="-1")]}, format="json")
    assert r.status_code == 400 and "row 2" in r.data and Expense.objects.count() == n  # the first row is not saved either
    for _ in range(2):
        r = owner.post(url, {"rows": [row(), row(paid_npr="20")]}, format="json", HTTP_IDEMPOTENCY_KEY="file-1")
        assert r.status_code in (200, 201)
    assert Expense.objects.count() == n + 2 and AuditLog.objects.filter(summary__startswith="From a file").count() == 2
    assert Expense.objects.order_by("-id").first().due_npr == 100
    for bad in ({}, {"rows": []}, {"rows": "x"}, {"rows": [1]}, {"rows": [row()] * 501}, []):
        assert owner.post(url, bad, format="json").status_code == 400
    assert farm_setup["worker"].post(url, {"rows": [row()]}, format="json").status_code == 403
    assert register("hari", "Hari Farm").post(url, {"rows": [row()]}, format="json").status_code == 404


def test_another_business_cannot_be_reached_through_a_row(two):  # noqa: F811
    a, mine, _, theirs = two
    r = a.post(f"/api/farms/{mine['farms']}/import/expenses/", {"rows": [row(cycle=theirs["cycles"])]}, format="json")
    assert r.status_code == 400
    r = a.post(f"/api/farms/{mine['farms']}/import/expenses/", {"rows": [row(farm=theirs["farms"], description="Mine")]}, format="json")
    assert r.status_code == 201 and Expense.objects.get(description="Mine").farm_id == mine["farms"]


def test_the_largest_file_is_quick(farm_setup):  # noqa: F811
    start = time.monotonic()
    r = farm_setup["owner"].post(f"/api/farms/{farm_setup['farm']}/import/expenses/", {"rows": [row(description=f"R{i}") for i in range(500)]}, format="json")
    assert r.status_code == 201 and r.data == {"saved": 500}
    assert time.monotonic() - start < 20


def test_harvests_and_sales(two):  # noqa: F811
    a, mine, _, theirs = two
    url = f"/api/farms/{mine['farms']}/import/"
    kg = {"cycle": mine["cycles"], "date": DAY, "quantity_kg": "70"}
    sale = {**kg, "buyer": "Ram", "price_npr_per_kg": "30.00", "paid_npr": None}
    r = a.post(url + "sales/", {"rows": [{**sale, "quantity_kg": "5", "line": 2}, {**sale, "quantity_kg": "9000", "line": 7}]}, format="json")
    assert r.status_code == 400 and "row 7" in r.data and not Sale.objects.filter(buyer="Ram").exists()
    assert a.post(url + "harvests/", {"rows": [{**kg, "grade": "A", "notes": ""}]}, format="json").status_code == 201
    assert a.post(url + "sales/", {"rows": [sale, {**sale, "quantity_kg": "20", "paid_npr": "100"}]}, format="json").status_code == 201
    assert Sale.objects.filter(buyer="Ram").count() == 2
    for kind in ("harvests", "sales"):
        assert a.post(f"{url}{kind}/", {"rows": [{**sale, "cycle": theirs["cycles"]}]}, format="json").status_code == 400
        assert a.post(f"{url}{kind}/", {"rows": [{**sale, "cycle": None}]}, format="json").status_code == 400
    assert a.post(url + "loans/", {"rows": [sale]}, format="json").status_code == 404
    # Another farm of the same business has its own crop cycles.
    other = send(a, "/api/farms/", organization=mine["organizations"], name="Second")["id"]
    r = a.post(f"/api/farms/{other}/import/harvests/", {"rows": [kg]}, format="json")
    assert r.status_code == 400 and "another farm" in str(r.data)
