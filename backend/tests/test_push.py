"""Alerts on a phone while KrishiOS is closed. Nothing here goes to a real push service."""
import json
import re
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth import get_user_model

from advisor import push
from advisor.models import Notification, PushDevice
from advisor.notify import notify
from farms.models import Farm

from .test_api import crops, login  # noqa: F401
from .test_tenants import two  # noqa: F401

User = get_user_model()
P256DH = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
FCM = "https://fcm.googleapis.com/fcm/send/"


@pytest.fixture
def out(monkeypatch):
    """What would have been sent: (address, headers, message)."""
    sent, plain = [], []
    real = push.encrypt
    monkeypatch.setattr(push, "encrypt", lambda text, *a, **k: (plain.append(text), real(text, *a, **k))[1])

    class Answer:
        def __init__(self, status):
            self.status_code, self.ok = status, status < 300

    def post(url, data, headers, **kw):
        assert kw["allow_redirects"] is False
        sent.append((url, headers, json.loads(plain[-1])))
        return Answer(410 if "gone" in url else 500 if "broken" in url else 201)

    monkeypatch.setattr(push.requests, "post", post)
    return sent


def device(user, name="a", **kw):
    return PushDevice.objects.create(user=user, endpoint=FCM + name, p256dh=P256DH, auth=AUTH, **kw)


def test_encryption_matches_the_example_in_the_standard():
    # RFC 8291, appendix A
    key = ec.derive_private_key(int.from_bytes(push.unb64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
    body = push.encrypt(b"When I grow up, I want to be a watermelon", P256DH, AUTH, key, push.unb64("DGv6ra1nlYgDCS1FRnbzlw"))
    assert push.b64(body) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95b"
        "Qpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")


def test_every_message_has_a_short_text():
    ts = (Path(__file__).parents[2] / "frontend/src/lib/signals.ts").read_text(encoding="utf-8")
    codes = set(re.findall(r'case "(\w+)":', ts.split("export function taskTitle")[0]))
    assert codes - set(push.TEXTS) == {"looks_better", "water"}  # these wait for the app
    assert all(en and ne and en != ne for en, ne in push.TEXTS.values())


def test_only_known_push_services():
    assert push.allowed(FCM + "x") and push.allowed("https://wns2-pn1p.notify.windows.com/w/?token=x")
    for bad in ("http://fcm.googleapis.com/x", "https://localhost/x", "https://evilfcm.googleapis.com.example.com/x",
                "https://notfcm.googleapis.com@127.0.0.1/", "https://fcm.googleapis.com:8000/x", "https://127.0.0.1/fcm.googleapis.com"):
        assert not push.allowed(bad), bad


def test_alert_reaches_each_device_once_without_amounts(two, out, django_capture_on_commit_callbacks):  # noqa: F811
    _, mine, _, _ = two
    farm = Farm.objects.get(id=mine["farms"])
    sita, hari = User.objects.get(username="sita"), User.objects.get(username="hari")
    device(sita, "a", lang="ne"), device(sita, "b"), device(hari, "h")
    for _ in range(2):
        with django_capture_on_commit_callbacks(execute=True):
            notify([sita], "loan_due", key="k", level="amber", link=f"/farms/{farm.id}/finance", farm=farm,
                   params={"lender": "Ram Bank", "amount": 50000, "date": "2026-12-30"})
    assert [u for u, _, _ in out] == [FCM + "a", FCM + "b"]
    assert out[0][2]["title"] == push.TEXTS["loan_due"][1] and out[1][2]["title"] == "A loan is due soon"
    assert out[1][2]["body"] == farm.name and out[1][2]["link"] == f"/farms/{farm.id}/finance"
    assert "Ram" not in str(out) and "50000" not in str(out)
    assert out[0][1]["Authorization"].endswith(push.public_key())
    with django_capture_on_commit_callbacks(execute=True):
        notify([sita], "looks_better", key="g", level="green", farm=farm)
        notify([sita], "task_assigned", key="t", farm=farm)
    assert [m["title"] for _, _, m in out[2:]] == ["तपाईंलाई नयाँ काम दिइएको छ", "You have a new task"]


def test_gone_device_is_forgotten_and_a_broken_service_loses_nothing(two, out, django_capture_on_commit_callbacks):  # noqa: F811
    sita = User.objects.get(username="sita")
    device(sita, "gone"), device(sita, "broken")
    with django_capture_on_commit_callbacks(execute=True):
        notify([sita], "plan_ending", key="p", level="amber")
    assert [d.endpoint for d in PushDevice.objects.all()] == [FCM + "broken"]
    assert Notification.objects.filter(user=sita, key="p").exists()


def test_sign_up_shared_phone_and_stop(two, out):  # noqa: F811
    a, _, b, _ = two
    me = {"endpoint": FCM + "phone", "p256dh": P256DH, "auth": AUTH, "lang": "ne"}
    assert len(push.unb64(a.get("/api/push/").data["key"])) == 65
    assert a.post("/api/push/", {**me, "hello": True}, format="json").data == {"sent": True}
    assert out[0][2]["title"] == push.TEXTS["hello"][1]
    assert b.post("/api/push/", me, format="json").data == {"sent": None}  # hari signs in on the same phone
    assert PushDevice.objects.get().user.username == "hari"
    a.delete("/api/push/", {"endpoint": me["endpoint"]}, format="json")  # not sita's any more
    assert PushDevice.objects.count() == 1
    b.delete("/api/push/", {"endpoint": me["endpoint"]}, format="json")
    assert not PushDevice.objects.exists()
    for bad in ({"endpoint": "https://localhost/x"}, {"p256dh": "abc"}, {"p256dh": "é"}, {"auth": "é"}):
        assert a.post("/api/push/", {**me, **bad}, format="json").status_code == 400, bad
    for i in range(12):
        a.post("/api/push/", {**me, "endpoint": f"{FCM}{i}"}, format="json")
    assert PushDevice.objects.count() == 10


def test_new_password_stops_alerts_on_other_devices(two):  # noqa: F811
    from accounts.password_reset import set_password

    sita = User.objects.get(username="sita")
    device(sita)
    set_password(sita, "a-new-password-9")
    assert not PushDevice.objects.exists()
