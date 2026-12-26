"""Taking your records with you, and deleting a business or an account."""
import csv
import io
import zipfile

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model

from accounts.export import NOT_EXPORTED, TABLES
from accounts.models import Membership, Organization
from billing.models import Payment
from diary.models import Expense, Task
from vision.models import Inspection

from farms.models import SensorReading
from django.utils import timezone
from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import PW, crops, login  # noqa: F401
from .test_tenants import send, two  # noqa: F401

User = get_user_model()


def download(c, org):
    r = c.get(f"/api/organizations/{org}/export/")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content)))
    return z, {n[:-4]: list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8-sig")))) for n in z.namelist() if n.endswith(".csv")}


def test_every_kind_of_farm_record_is_in_the_download_or_left_out_on_purpose():
    tenant, grew = {Organization}, True
    while grew:  # every model that leads to a business, through any number of links
        more = {m for m in apps.get_models() if m not in tenant and any(
            f.many_to_one or f.one_to_one for f in m._meta.concrete_fields if f.is_relation and f.related_model in tenant)}
        tenant |= more
        grew = bool(more)
    names = {m._meta.label for m in tenant} - {"accounts.Organization"}
    assert names == {label for label, _ in TABLES.values()} | NOT_EXPORTED


def test_download_holds_all_own_records_and_nothing_of_another_business(two):  # noqa: F811
    a, mine, b, theirs = two
    Expense.objects.filter(farm=mine["farms"]).update(supplier="=HYPERLINK(1)")
    SensorReading.objects.create(sensor_id=mine["sensors"], at=timezone.now(), moisture_pct=40)
    z, t = download(a, mine["organizations"])
    for name in set(TABLES) - {"advisor plans", "season reviews", "payments"}:
        assert t[name], f"{name} is empty"
    assert t["tasks"][-1]["title"] == "sita secret task" and t["expenses"][0]["supplier"] == "'=HYPERLINK(1)"
    assert len([n for n in z.namelist() if n.startswith("files/inspections/")]) == 1
    text = " ".join(z.read(n).decode("utf-8-sig") for n in z.namelist() if n.endswith(".csv"))
    assert "hari" not in text and "pbkdf2" not in text and "md5$" not in text
    assert b.get(f"/api/organizations/{mine['organizations']}/export/").status_code == 404
    Membership.objects.filter(organization=mine["organizations"]).update(role="manager")
    assert a.get(f"/api/organizations/{mine['organizations']}/export/").status_code == 403


def test_deleting_a_business_removes_its_records_but_not_the_other_or_the_payment(two, django_capture_on_commit_callbacks):  # noqa: F811
    a, mine, b, theirs = two
    org = mine["organizations"]
    photo = Inspection.objects.get(id=mine["inspections"]).image.path
    kept = Task.objects.filter(farm=theirs["farms"]).count()
    url = f"/api/organizations/{org}/"
    assert a.delete(url, {"name": "wrong"}, format="json").status_code == 400
    pay = send(a, f"/api/billing/{org}/payments/", tier="grower", period="month", method="esewa", reference="T1")["id"]
    assert "waiting" in str(a.delete(url, {"name": "sita business"}, format="json").data)
    Payment.objects.filter(id=pay).update(status="approved")
    Membership.objects.filter(organization=org).update(role="manager")
    assert a.delete(url, {"name": "sita business"}, format="json").status_code == 403
    Membership.objects.filter(organization=org).update(role="owner")
    with django_capture_on_commit_callbacks(execute=True):
        assert a.delete(url, {"name": "sita business"}, format="json").status_code == 204
    import os

    assert not os.path.exists(photo) and not Task.objects.filter(farm=mine["farms"]).exists()
    assert Task.objects.filter(farm=theirs["farms"]).count() == kept
    p = Payment.objects.get(id=pay)
    assert p.organization is None and p.organization_name == "sita business"
    User.objects.create_user("boss", password=PW, is_staff=True)
    assert login("boss").get("/api/admin/billing/").data["payments"][0]["organization_name"] == "sita business"


def test_deleting_an_account_keeps_the_work_and_needs_another_owner(two):  # noqa: F811
    a, mine, b, _ = two
    org = mine["organizations"]
    gone = lambda pw=PW: a.delete("/api/auth/me/", {"password": pw}, format="json")
    assert gone("wrong").status_code == 400
    assert "only owner" in str(gone().data)
    assert User.objects.filter(username="sita").exists() and Membership.objects.filter(user__username="sita").exists()
    Membership.objects.create(user=User.objects.get(username="hari"), organization_id=org, role="owner")
    assert gone().status_code == 204
    assert not User.objects.filter(username="sita").exists()
    assert Expense.objects.get(id=mine["expenses"]).recorded_by is None
    assert a.get("/api/farms/").status_code == 401
