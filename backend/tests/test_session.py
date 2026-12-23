"""Staying signed in with a cookie the page cannot read."""
import pytest
from rest_framework.test import APIClient

from .test_api import PW, crops, farm_setup  # noqa: F401

LOGIN, REFRESH, OUT, ME = "/api/auth/token/", "/api/auth/token/refresh/", "/api/auth/logout/", "/api/auth/me/"


def browser(username="sita", **kw):
    c = APIClient()
    r = c.post(LOGIN, {"username": username, "password": PW}, format="json", **kw)
    return c, r


def test_the_long_key_is_only_in_a_protected_cookie(farm_setup, settings):  # noqa: F811
    for debug in (True, False):
        settings.DEBUG = debug
        _, r = browser()
        assert set(r.data) == {"access"}
        cookie = r.cookies["krishios_refresh"]
        assert cookie["httponly"] and cookie["samesite"] == "Strict" and cookie["path"] == "/api/auth/"
        assert bool(cookie["secure"]) is not debug
    r = APIClient().post("/api/auth/register/", {"username": "new", "password": PW, "organization_name": "N"}, format="json")
    assert "refresh" not in r.data and r.cookies["krishios_refresh"]["httponly"]


def test_refresh_needs_the_cookie(farm_setup):  # noqa: F811
    c, r = browser()
    access = c.post(REFRESH).data["access"]
    assert APIClient().get(ME, headers={"Authorization": f"Bearer {access}"}).data["username"] == "sita"
    key = r.cookies["krishios_refresh"].value
    assert APIClient().post(REFRESH, {"refresh": key}, format="json").status_code == 401
    assert c.get(ME).status_code == 401  # the cookie alone opens nothing


def test_sign_out_cancels_the_key_on_the_server(farm_setup):  # noqa: F811
    c, r = browser()
    other, _ = browser()
    copied = APIClient()
    copied.cookies["krishios_refresh"] = r.cookies["krishios_refresh"].value
    assert copied.post(REFRESH).status_code == 200
    assert c.post(OUT).status_code == 204 and c.post(OUT).status_code == 204
    assert copied.post(REFRESH).status_code == 401 and c.post(REFRESH).status_code == 401
    assert other.post(REFRESH).status_code == 200  # another device stays signed in


def test_new_password_ends_other_sessions_but_not_this_one(farm_setup):  # noqa: F811
    c, r = browser()
    other, _ = browser()
    done = c.post("/api/auth/password/", {"current_password": PW, "new_password": "Another-pass-77"}, format="json",
                  headers={"Authorization": f"Bearer {r.data['access']}"})
    assert done.status_code == 200 and "refresh" not in done.data
    assert c.get(ME, headers={"Authorization": f"Bearer {c.post(REFRESH).data['access']}"}).status_code == 200
    old = other.post(REFRESH)
    assert old.status_code == 401 or other.get(ME, headers={"Authorization": f"Bearer {old.data['access']}"}).status_code == 401


def test_deleting_the_account_ends_the_session(farm_setup):  # noqa: F811
    c, r = browser("ram")
    assert c.delete(ME, {"password": PW}, format="json", headers={"Authorization": f"Bearer {r.data['access']}"}).status_code == 204
    assert c.post(REFRESH).status_code == 401


@pytest.mark.parametrize("origin, ok", [(None, True), ("http://localhost:3100", True), ("http://testserver", True),
                                        ("https://evil.example", False), ("null", False), ("http://localhost.evil.example", False)])
def test_other_websites_cannot_sign_anyone_in_or_out(farm_setup, settings, origin, ok):  # noqa: F811
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:3100"]
    settings.CORS_ALLOWED_ORIGIN_REGEXES = []
    kw = {"headers": {"Origin": origin}} if origin else {}
    c, r = browser(**kw)
    assert (r.status_code == 200) is ok and ("krishios_refresh" in r.cookies) is ok
    c, _ = browser()
    for url in (REFRESH, OUT):
        assert (c.post(url, **kw).status_code < 300) is ok


def test_a_record_sent_twice_is_saved_once(farm_setup):  # noqa: F811
    from diary.models import Activity

    o, w, farm = farm_setup["owner"], farm_setup["worker"], farm_setup["farm"]
    body = {"farm": farm, "date": "2026-12-20", "description": "Weeding"}
    kw = {"format": "json", "headers": {"Idempotency-Key": "abc"}}
    assert o.post("/api/activities/", {**body, "date": "never"}, **kw).status_code == 400  # refused, so not used up
    assert [o.post("/api/activities/", body, **kw).status_code for _ in range(3)] == [201, 200, 200]
    assert w.post("/api/activities/", body, **kw).status_code == 201  # someone else's number
    assert Activity.objects.count() == 2
    assert o.post("/api/activities/", body, format="json").status_code == 201
    r = APIClient().options("/api/activities/", headers={"Origin": "http://localhost:3100", "Access-Control-Request-Method": "POST",
                                                         "Access-Control-Request-Headers": "idempotency-key"})
    assert "idempotency-key" in r.headers["access-control-allow-headers"]
