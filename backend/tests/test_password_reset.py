"""Forgotten passwords: one-time codes from the farm owner or a platform admin."""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import AuditLog, ResetCode

from .test_api import PW, crops, farm_setup, login, register  # noqa: F401  (fixtures)

NEW = "Mustang-hill-77"


def reset(username, code, password=NEW):
    return APIClient().post("/api/auth/reset-password/", {"username": username, "code": code, "new_password": password}, format="json")


def ask(client, org, username):
    """The owner presses Reset password for someone on the People page."""
    rows = client.get(f"/api/organizations/{org}/members/").data
    pk = next(m["id"] for m in rows if m["user"]["username"] == username)
    return client.post(f"/api/organizations/{org}/members/{pk}/reset-code/")


@pytest.fixture
def admin(farm_setup):  # noqa: F811
    get_user_model().objects.create_user("boss", password=PW, is_staff=True)
    return login("boss")


def test_worker_gets_a_code_from_the_owner_and_uses_it_once(farm_setup):  # noqa: F811
    r = ask(farm_setup["owner"], farm_setup["org"], "ram")
    assert r.status_code == 200
    code = r.data["code"]
    assert code.replace("-", "") not in ResetCode.objects.get().code_hash
    assert reset("ram", code, "12345").status_code == 400  # too weak; the code still works
    r = reset("RAM", code.lower().replace("-", " "))
    assert r.status_code == 200
    assert farm_setup["worker"].get("/api/auth/me/").status_code == 401  # signed out elsewhere
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert c.get("/api/auth/me/").data["needs_own_password"] is False
    assert reset("ram", code).status_code == 400
    assert AuditLog.objects.filter(organization=farm_setup["org"], summary="Made a password reset code for ram").exists()


def test_wrong_old_and_unknown_get_the_same_answer(farm_setup):  # noqa: F811
    code = ask(farm_setup["owner"], farm_setup["org"], "ram").data["code"]
    wrong, nobody, never_asked = reset("ram", "AAAA-AAAA"), reset("nobody", code), reset("gita", code)
    assert wrong.status_code == 400 and wrong.data == nobody.data == never_asked.data
    ResetCode.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    assert reset("ram", code).data == wrong.data


def test_guessing_stops_after_five_tries(farm_setup):  # noqa: F811
    code = ask(farm_setup["owner"], farm_setup["org"], "ram").data["code"]
    for _ in range(5):
        assert reset("ram", "AAAA-AAAA").status_code == 400
    assert reset("ram", code).status_code == 400
    code = ask(farm_setup["owner"], farm_setup["org"], "ram").data["code"]  # a new one works
    assert reset("ram", code).status_code == 200


def test_owner_cannot_use_a_code_to_reach_another_business(farm_setup):  # noqa: F811
    owner, org = farm_setup["owner"], farm_setup["org"]
    assert ask(farm_setup["manager"], org, "ram").status_code == 403
    assert ask(owner, org, "sita").status_code == 403  # an owner
    hari = register("hari", "Hari Farm")
    horg = hari.get("/api/organizations/").data[0]["id"]
    inv = hari.post(f"/api/organizations/{horg}/members/", {"username": "gita", "role": "worker"}, format="json").data["id"]
    assert ask(owner, org, "gita").status_code == 403  # asked to join elsewhere
    gita = farm_setup["manager"]
    r = gita.post("/api/auth/password/", {"current_password": PW, "new_password": NEW}, format="json")
    gita.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert gita.post(f"/api/invitations/{inv}/accept/").status_code == 200
    assert ask(owner, org, "gita").status_code == 403  # belongs elsewhere too
    assert not ResetCode.objects.exists()


def test_platform_admin_helps_an_owner_but_not_another_admin(farm_setup, admin):  # noqa: F811
    url = "/api/admin/reset-code/"
    assert farm_setup["owner"].post(url, {"username": "ram"}, format="json").status_code == 403
    assert admin.post(url, {"username": "nobody"}, format="json").status_code == 400
    assert admin.post(url, {"username": "boss"}, format="json").status_code == 400
    code = admin.post(url, {"username": "sita"}, format="json").data["code"]
    assert AuditLog.objects.filter(organization=farm_setup["org"], user__username="boss").count() == 1
    assert reset("sita", code).status_code == 200
