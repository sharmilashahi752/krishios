"""Errors reach the platform admin, and what people typed does not."""
import logging

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from accounts.models import Problem

from .test_api import crops, farm_setup  # noqa: F401


@pytest.fixture
def staff(db):
    c = APIClient()
    c.force_authenticate(User.objects.create_user("chief", is_staff=True))
    return c


def test_a_server_error_is_listed_once_solved_and_comes_back(farm_setup, staff, monkeypatch):  # noqa: F811
    from farms import views

    def broken(*a, **k):
        raise KeyError("secret buyer Hari 9800000000")

    monkeypatch.setattr(views.FarmViewSet, "list", broken)
    o = farm_setup["owner"]
    o.raise_request_exception = False
    assert [o.get("/api/farms/").status_code for _ in range(3)] == [500] * 3
    (p,) = staff.get("/api/admin/problems/").data
    assert (p["source"], p["place"], p["count"]) == ("server", "GET /api/farms/", 3)
    assert p["error"].startswith("KeyError at test_problems.py:") and p["error"].endswith(" broken")
    assert "Hari" not in str(p)
    assert staff.post(f"/api/admin/problems/{p['id']}/solved/").status_code == 204
    assert staff.get("/api/admin/problems/").data == []
    o.get("/api/farms/")
    assert staff.get("/api/admin/problems/").data[0]["count"] == 4


def test_a_job_that_fails_is_listed_too(staff):
    try:
        raise ValueError("x")
    except ValueError:
        logging.getLogger("advisor").exception("Alerts for farm %s failed", 1)
    assert staff.get("/api/admin/problems/").data[0]["place"] == "advisor"


def test_page_errors_lose_numbers_names_and_addresses(farm_setup, staff):  # noqa: F811
    w = farm_setup["worker"]
    send = lambda **b: w.post("/api/problems/", b, format="json").status_code  # noqa: E731
    for farm in (7, 81):
        assert send(page=f"/farms/{farm}/tasks?q=hari", error=f"TypeError: no 'Hari Rai' in {farm} for hari@example.com") == 204
    (p,) = staff.get("/api/admin/problems/").data
    assert (p["place"], p["count"]) == ("/farms/0/tasks", 2)
    assert p["error"] == "TypeError: no “…” in 0 for …"
    assert send(page="", error="x") == 400
    assert APIClient().post("/api/problems/", {"page": "/", "error": "x"}).status_code == 401


def test_only_platform_admins_see_them_and_they_cannot_fill_the_database(farm_setup, staff, monkeypatch):  # noqa: F811
    from accounts import problems

    monkeypatch.setattr(problems, "MAX_DIFFERENT", 2)
    o = farm_setup["owner"]
    for word in ("a", "b", "c", "d", "a"):
        o.post("/api/problems/", {"page": "/", "error": word}, format="json")
    assert Problem.objects.count() == 2 and Problem.objects.get(error="a").count == 2
    assert o.get("/api/admin/problems/").status_code == 403
    assert o.post(f"/api/admin/problems/{Problem.objects.first().id}/solved/").status_code == 403
