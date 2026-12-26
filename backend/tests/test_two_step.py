"""Two-step sign-in: a right password alone is not enough, no code works twice, and nobody is shut out for good."""
import base64
import time

import pytest
from accounts import two_step
from accounts.models import AuditLog, TwoStep
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from .test_api import PW, crops, farm_setup  # noqa: F401

LOGIN, URL = "/api/auth/token/", "/api/auth/two-step/"


def login(**kw):
    return APIClient().post(LOGIN, {"username": "sita", "password": PW, **kw}, format="json")


def code(secret, later=0):
    return two_step.code_at(base64.b32decode(secret), int(time.time() // 30) + later)


@pytest.fixture
def sita(farm_setup):  # noqa: F811
    """Switched on, with the code of the step before, so this step's code is still unused."""
    c = farm_setup["owner"]
    assert c.post(URL, {"password": "wrong"}, format="json").status_code == 400
    r = c.post(URL, {"password": PW}, format="json").data
    assert "otpauth://totp/KrishiOS%3Asita?" in r["uri"]
    assert "access" in login().data  # not on before a code is typed
    assert c.put(URL, {"code": "000000"}, format="json").status_code == 400
    done = c.put(URL, {"code": code(r["secret"], -1)}, format="json")
    assert done.status_code == 200 and len(done.data["recovery_codes"]) == 8
    return {**farm_setup, "secret": r["secret"], "codes": done.data["recovery_codes"]}


def test_the_numbers_of_the_standard():
    secret = b"12345678901234567890"  # RFC 6238, appendix B, last six digits
    for t, want in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert two_step.code_at(secret, t // 30) == want


def test_password_alone_opens_nothing(sita):
    r = login()
    assert r.status_code == 200 and dict(r.data) == {"two_step": True} and "krishios_refresh" not in r.cookies
    assert login(password="wrong-one").status_code == 401  # and does not tell that two steps are on
    assert login(code="123456").status_code == 400
    now = code(sita["secret"])
    assert "access" in login(code=f"{now[:3]} {now[3:]}").data
    assert login(code=now).status_code == 400  # seen over a shoulder: too late
    assert sita["owner"].get(URL).data == {"on": True, "recovery_left": 8}


def test_a_recovery_code_works_once(sita):
    c = sita["codes"][3]
    assert "access" in login(code=c.lower()).data and login(code=c).status_code == 400
    assert sita["owner"].get(URL).data["recovery_left"] == 7


def test_a_long_name_still_fits_in_the_qr_code(farm_setup):  # noqa: F811
    for name in ("x" * 150, "\u0938\u0940\u0924\u093e" * 20):
        u = User.objects.create_user(name, password=PW)
        assert len(two_step.start(u)["uri"]) <= 106


def test_guessing_stops(sita):
    for _ in range(two_step.MAX_WRONG):
        assert login(code="000001").status_code == 400
    assert login(code=code(sita["secret"])).status_code == 429


def test_the_secret_is_not_readable_in_the_database(sita, settings):
    row = TwoStep.objects.get()
    assert sita["secret"] not in row.secret and not any(c.replace("-", "") in str(row.recovery) for c in sita["codes"])
    settings.SECRET_KEY = "another-secret-key-that-is-long-enough-for-this"
    assert not two_step.check(row.user, code(sita["secret"]))
    assert not two_step.check(row.user, sita["codes"][0])
    from django.core.management import CommandError, call_command
    call_command("two_step_off", "sita")  # the way out for whoever runs the server
    assert "access" in login().data
    with pytest.raises(CommandError):
        call_command("two_step_off", "nobody")


def test_a_password_reset_does_not_go_around_it(sita):
    from accounts import password_reset
    made = password_reset.make_code(User.objects.get(username="sita"))
    r = APIClient().post("/api/auth/reset-password/", {"username": "sita", "code": made["code"], "new_password": "Another-pass-77"}, format="json")
    assert dict(r.data) == {"two_step": True} and not r.cookies
    assert "access" in login(password="Another-pass-77", code=sita["codes"][0]).data


def test_switching_off(sita):
    c = sita["owner"]
    assert c.post(URL, {"password": PW}, format="json").status_code == 400  # a new secret would switch it off
    for bad in ({}, {"password": PW}, {"password": PW, "code": "000000"}, {"code": sita["codes"][0]}):
        assert c.delete(URL, bad, format="json").status_code == 400
    assert c.delete(URL, {"password": PW, "code": code(sita["secret"])}, format="json").status_code == 204
    assert "access" in login().data


def test_a_platform_admin_helps_someone_who_lost_everything(sita):
    boss = User.objects.create_user("boss", password=PW, is_staff=True)
    other = User.objects.create_user("boss2", password=PW, is_staff=True)
    c = APIClient()
    c.force_authenticate(boss)
    off = "/api/admin/two-step-off/"
    assert sita["owner"].post(off, {"username": "sita"}, format="json").status_code == 403
    two_step.start(other)
    TwoStep.objects.filter(user=other).update(confirmed_at="2026-01-01T00:00Z")
    for name in ("boss", "boss2", "nobody", "ram"):
        assert c.post(off, {"username": name}, format="json").status_code == 400, name
    assert c.post(off, {"username": "sita"}, format="json").status_code == 200
    assert "access" in login().data and AuditLog.objects.filter(summary__contains="two-step sign-in for sita").exists()


def test_the_admin_site_asks_too(sita, client):
    User.objects.filter(username="sita").update(is_staff=True)
    assert b"Code from your phone" in client.get("/admin/login/").content
    form = {"username": "sita", "password": PW, "next": "/admin/"}
    r = client.post("/admin/login/", form)
    assert r.status_code == 200 and b"The code is not right" in r.content
    assert client.post("/admin/login/", {**form, "code": code(sita["secret"])}).status_code == 302
