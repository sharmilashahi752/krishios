"""Many farm businesses share one KrishiOS. These tests walk through every API address,
so a new one that forgets the tenant check makes them fail."""
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.relations import PrimaryKeyRelatedField

from crops.models import Crop
from accounts.models import AuditLog, Invitation, Membership
from advisor.models import Notification
from advisor.notify import notify
from config.urls import router
from diary.models import Task
from farms.models import Farm
from vision.models import Inspection

from .test_ai_modules import leaf_png, tmp_media  # noqa: F401  (fixtures)
from .test_api import PW, crops, login, plan_payload, register  # noqa: F401

User = get_user_model()
DAY = "2026-12-20"
# The same for every business, so everyone signed in may read them.
SHARED = {"crops", "task-templates", "market-prices", "diseases"}


def send(client, url, expect=201, **body):
    r = client.post(url, body, format="json")
    assert r.status_code == expect, (url, r.data)
    return r.data


def business(username):
    """A business with at least one record behind every private API address."""
    c = register(username, f"{username} business")
    org = c.get("/api/organizations/").data[0]["id"]
    farm = send(c, "/api/farms/", organization=org, name=f"{username} farm", district="Banke")["id"]
    ids = {"organizations": org, "farms": farm,
           "fields": send(c, "/api/fields/", farm=farm, name="Upper", area_ha=0.8)["id"]}
    plan = send(c, "/api/plans/", **plan_payload(farm))["id"]
    send(c, f"/api/plans/{plan}/approve/", 200)
    cycle = c.get(f"/api/cycles/?farm={farm}").data[0]["id"]
    ids |= {"plans": plan, "cycles": cycle}
    ids["tasks"] = send(c, "/api/tasks/", farm=farm, title=f"{username} secret task")["id"]
    ids["activities"] = send(c, "/api/activities/", farm=farm, date=DAY, description="Weeding")["id"]
    ids["expenses"] = send(c, "/api/expenses/", farm=farm, date=DAY, category="seed", amount_npr="100")["id"]
    ids["labourers"] = send(c, "/api/labourers/", farm=farm, name="Hired", day_wage_npr="800")["id"]
    ids["work-days"] = send(c, f"/api/farms/{farm}/work/", date=DAY, rows=[{"labourer": ids["labourers"], "days": 1}])[0]["id"]
    ids["soil-tests"] = send(c, "/api/soil-tests/", field=ids["fields"], date=DAY, ph=6.1)["id"]
    ids["sensors"] = send(c, "/api/sensors/", field=ids["fields"], name="Middle")["id"]
    ids["price-alerts"] = send(c, "/api/price-alerts/", farm=farm, crop=Crop.objects.first().id, below=False, price_npr_per_kg="60")["id"]
    ids["orders"] = send(c, "/api/orders/", farm=farm, crop=Crop.objects.first().id, buyer="Shop", quantity_kg=10, deliver_on=DAY)["id"]
    ids["inventory"] = send(c, "/api/inventory/", farm=farm, name="Urea", unit="kg", category="fertilizer")["id"]
    ids["stock-movements"] = send(c, "/api/stock-movements/", item=ids["inventory"], date=DAY, kind="in", quantity=5)["id"]
    ids["harvests"] = send(c, "/api/harvests/", cycle=cycle, date=DAY, quantity_kg=50)["id"]
    ids["sales"] = send(c, "/api/sales/", cycle=cycle, date=DAY, quantity_kg=10, price_npr_per_kg="40")["id"]
    ids["loans"] = send(c, "/api/loans/", farm=farm, lender="Bank", source="bank", amount_npr="5000",
                        interest_rate_pct=10, date="2026-11-01")["id"]
    ids["loan-repayments"] = send(c, "/api/loan-repayments/", loan=ids["loans"], date=DAY, amount_npr="100")["id"]
    ids["other-income"] = send(c, "/api/other-income/", farm=farm, date=DAY, kind="subsidy", source="Palika",
                               amount_npr="500")["id"]
    r = c.post("/api/inspections/", {"farm": farm, "image": leaf_png()}, format="multipart")
    assert r.status_code == 201, r.data
    ids["inspections"] = r.data["id"]
    ids["knowledge"] = send(c, "/api/knowledge/", organization=org, title=f"{username} notes",
                            text=f"The {username} buyer pays on Friday for zucchini.")["id"]
    ids["conversations"] = send(c, "/api/conversations/", farm=farm)["id"]
    register(f"{username}-friend", "Friend")
    ids["invitations"] = send(c, f"/api/organizations/{org}/members/", username=f"{username}-friend", role="worker")["id"]
    me = c.get("/api/auth/me/").data["id"]
    notify([User.objects.get(id=me)], "low_stock", key="x", farm=Farm.objects.get(id=farm))
    ids["notifications"] = Notification.objects.get(user_id=me, key="x").id
    return c, ids


@pytest.fixture
def two(crops):  # noqa: F811
    (a, mine), (b, theirs) = business("sita"), business("hari")
    return a, mine, b, theirs


PRIVATE = [p for p, _, _ in router.registry if p not in SHARED]


def test_no_record_of_another_business_can_be_listed_opened_changed_or_deleted(two):
    a, mine, b, _ = two
    assert set(mine) == set(PRIVATE), "New API address: add a record for it in business(), or list it as SHARED."
    for name in PRIVATE:
        pk = mine[name]
        rows = b.get(f"/api/{name}/")
        assert rows.status_code == 200 and pk not in [r["id"] for r in rows.data], name
        for call in (b.get, b.patch, b.put, b.delete):
            assert call(f"/api/{name}/{pk}/", {}, format="json").status_code in (404, 405), (name, call.__name__)
    for name in PRIVATE:  # and nothing was lost
        if name != "invitations":
            assert a.get(f"/api/{name}/{mine[name]}/").status_code == 200, name


def test_every_extra_action_is_closed_to_another_business(two):
    _, mine, b, _ = two
    checked = 0
    for name, viewset, _ in router.registry:
        if name in SHARED:
            continue
        for act in viewset.get_extra_actions():
            if not act.detail:
                continue
            path = act.url_path
            for group in (r"(?P<member_id>\d+)", r"(?P<invitation_id>\d+)", r"(?P<message_id>\d+)", r"(?P<action_id>\d+)"):
                path = path.replace(group, "1")
            for method in act.mapping:
                r = getattr(b, method)(f"/api/{name}/{mine[name]}/{path}/", {}, format="json")
                assert r.status_code == 404, (name, path, method, r.status_code)
                checked += 1
    assert checked >= 20
    for page in ("analytics", "weather", "market", "advisor", "nearby-diseases", "waiting-days", "forecast", "order-stock", "statement"):
        assert b.get(f"/api/farms/{mine['farms']}/{page}/").status_code == 404
    assert b.get(f"/api/copilot/search/?farm={mine['farms']}&q=x").status_code == 404
    assert b.get(f"/api/copilot/status/?farm={mine['farms']}").status_code == 404
    assert [f["name"] for f in b.get("/api/dashboard/").data["farms"]] == ["hari farm"]


def test_no_link_can_point_into_another_business_or_tell_that_it_exists(two):
    """Every link field on every private record, tried with the other business's record and with a made-up number."""
    a, mine, b, theirs = two
    by_model = {v.queryset.model if getattr(v, "queryset", None) is not None else None: p for p, v, _ in router.registry}
    from accounts.models import Organization
    from django.contrib.auth import get_user_model
    from django.test import RequestFactory

    by_model[Organization] = "organizations"
    other = {**mine, "users": a.get("/api/auth/me/").data["id"]}
    by_model[get_user_model()] = "users"
    request = RequestFactory().get("/")
    request.user = get_user_model().objects.get(username="hari")
    tried = set()
    for name, viewset, _ in router.registry:
        if name in SHARED or not getattr(viewset, "serializer_class", None):
            continue
        for field, f in viewset.serializer_class(context={"request": request}).fields.items():
            if not isinstance(f, PrimaryKeyRelatedField) or f.read_only:
                continue
            target = by_model[f.get_queryset().model]
            if target in SHARED:
                continue
            answers = []
            for pk in (other[target], 999_999):
                r = b.post(f"/api/{name}/", {field: pk}, format="json")
                assert r.status_code == 400, (name, field)
                answers.append(str(r.data[field]).replace(str(pk), "N"))
            assert answers[0] == answers[1], (name, field)
            if name not in ("knowledge", "conversations", "inspections"):  # these cannot be edited
                assert b.patch(f"/api/{name}/{theirs[name]}/", {field: other[target]}, format="json").status_code == 400, (name, field)
            tried.add((name, field))
    assert len(tried) >= 20, tried


def test_list_filters_do_not_tell_whether_a_record_exists(two):
    _, mine, b, _ = two
    for name, field, target in (("expenses", "farm", "farms"), ("stock-movements", "item__farm", "farms"),
                                ("tasks", "cycle", "cycles"), ("loan-repayments", "loan", "loans"),
                                ("farms", "organization", "organizations")):
        for pk in (mine[target], 999_999):
            r = b.get(f"/api/{name}/?{field}={pk}")
            assert (r.status_code, r.data) == (200, []), (name, field, pk)
    assert len(b.get("/api/expenses/").data) >= 1


def test_someone_in_two_businesses_has_a_separate_role_in_each(two):
    a, mine, b, theirs = two
    inv = send(a, f"/api/organizations/{mine['organizations']}/members/", username="hari", role="worker")["id"]
    send(b, f"/api/invitations/{inv}/accept/", 200)
    assert {f["name"]: f["my_role"] for f in b.get("/api/farms/").data} == {"hari farm": "owner", "sita farm": "worker"}
    # Being an owner at home gives no money or plans here.
    for name in ("expenses", "sales", "loans", "loan-repayments", "other-income", "plans"):
        assert mine[name] not in [r["id"] for r in b.get(f"/api/{name}/").data], name
    assert b.get(f"/api/farms/{mine['farms']}/report/").status_code == 403
    # Records of the two businesses cannot be mixed.
    r = b.post("/api/expenses/", {"farm": theirs["farms"], "cycle": mine["cycles"], "date": DAY, "category": "seed",
                                  "amount_npr": "5"}, format="json")
    assert r.status_code == 400 and "cycle" in r.data
    r = b.patch(f"/api/tasks/{theirs['tasks']}/", {"assigned_to": a.get("/api/auth/me/").data["id"]}, format="json")
    assert r.status_code == 400  # sita is a colleague there, not here
    # One business's documents at a time, also in the document count and in Copilot's search.
    titles = {d["title"] for d in b.get(f"/api/knowledge/?scope=mine&organization={theirs['organizations']}").data}
    assert titles == {"hari notes"}
    assert b.get(f"/api/copilot/status/?farm={theirs['farms']}").data["documents"] == 1
    found = b.get(f"/api/copilot/search/?farm={theirs['farms']}&q=zucchini buyer").data
    assert {h["title"] for h in found} == {"hari notes"}


# ------------------------------------------------------------------ joining and leaving


@pytest.fixture
def sita(crops):  # noqa: F811
    c = register("sita", "Sita Farm")
    org = c.get("/api/organizations/").data[0]["id"]
    return c, org, f"/api/organizations/{org}/"


def test_joining_a_second_business_needs_a_yes(sita):
    owner, org, url = sita
    hari, stranger = register("hari", "Hari Farm"), register("nabin", "Nabin Farm")
    r = send(owner, url + "members/", username="HARI", role="manager")
    assert r["invited"] and "email" not in str(r) and "first_name" not in r
    assert [m["user"]["username"] for m in owner.get(url + "members/").data] == ["sita"]
    assert hari.get(url).status_code == 404  # not in yet
    assert owner.post(url + "members/", {"username": "hari", "role": "worker"}, format="json").status_code == 400  # already asked
    row = hari.get("/api/invitations/").data[0]
    assert (row["organization_name"], row["role"], row["invited_by_name"]) == ("Sita Farm", "manager", "sita")
    assert stranger.get("/api/invitations/").data == []
    assert stranger.post(f"/api/invitations/{row['id']}/accept/").status_code == 404
    assert owner.post(f"/api/invitations/{row['id']}/accept/").status_code == 404  # not even the one who asked
    send(hari, f"/api/invitations/{row['id']}/accept/", 200)
    assert hari.get(url).data["my_role"] == "manager"
    assert hari.get("/api/invitations/").data == [] and owner.get(url + "invitations/").data == []
    assert hari.post(url + "members/", {"username": "nabin", "role": "owner"}, format="json").status_code == 403


def test_declined_and_cancelled_invitations_let_nobody_in(sita):
    owner, org, url = sita
    hari = register("hari", "Hari Farm")
    one = send(owner, url + "members/", username="hari", role="worker")["id"]
    assert hari.post(f"/api/invitations/{one}/decline/").status_code == 204
    two_ = send(owner, url + "members/", username="hari", role="worker")["id"]
    assert owner.delete(f"{url}invitations/{two_}/").status_code == 204
    assert hari.post(f"/api/invitations/{two_}/accept/").status_code == 404
    assert Membership.objects.filter(organization=org).count() == 1 and not Invitation.objects.exists()


def test_first_password_must_be_replaced_before_joining_another_business(sita):
    """Sita chose Ram's password, so she could otherwise sign in as Ram and see Hari's farm."""
    owner, _, url = sita
    send(owner, url + "members/", username="ram", role="worker", password=PW)
    hari = register("hari", "Hari Farm")
    horg = hari.get("/api/organizations/").data[0]["id"]
    inv = send(hari, f"/api/organizations/{horg}/members/", username="ram", role="worker")["id"]
    ram, elsewhere = login("ram"), login("ram")
    assert ram.get("/api/auth/me/").data["needs_own_password"] is True
    assert ram.post(f"/api/invitations/{inv}/accept/").status_code == 400
    url_pw = "/api/auth/password/"
    assert "current_password" in send(ram, url_pw, 400, current_password="wrong", new_password="Mustang-hill-77")
    assert "new_password" in send(ram, url_pw, 400, current_password=PW, new_password="12345")
    assert "new_password" in send(ram, url_pw, 400, current_password=PW, new_password=PW)
    tokens = send(ram, url_pw, 200, current_password=PW, new_password="Mustang-hill-77")
    assert elsewhere.get("/api/auth/me/").status_code == 401  # signed out everywhere else
    ram.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert ram.get("/api/auth/me/").data["needs_own_password"] is False
    send(ram, f"/api/invitations/{inv}/accept/", 200)


def test_leaving_and_removing(sita):
    owner, org, url = sita
    farm = send(owner, "/api/farms/", organization=org, name="Main")["id"]
    send(owner, url + "members/", username="ram", role="worker", password=PW)
    ram = login("ram")
    ram_id = ram.get("/api/auth/me/").data["id"]
    todo = send(owner, "/api/tasks/", farm=farm, title="Weed", assigned_to=ram_id)["id"]
    done = send(owner, "/api/tasks/", farm=farm, title="Sow", assigned_to=ram_id, status="done")["id"]
    assert owner.post(url + "leave/").status_code == 400  # the only owner
    assert ram.post(url + "leave/").status_code == 204
    assert ram.get(url).status_code == 404 and ram.get("/api/farms/").data == [] and ram.get("/api/tasks/").data == []
    assert Task.objects.get(id=todo).assigned_to_id is None and Task.objects.get(id=done).assigned_to_id == ram_id
    # With a second owner the first may go, and the business still has one.
    send(owner, url + "members/", username="gita", role="owner", password=PW)
    assert owner.post(url + "leave/").status_code == 204
    assert login("gita").post(url + "leave/").status_code == 400
    assert AuditLog.objects.filter(organization=org, summary="sita left").exists()


def test_second_business_and_new_name(sita):
    owner, org, url = sita
    new = send(owner, "/api/organizations/", name="Sita Nursery")
    assert new["my_role"] == "owner" and new["members"] == 1
    assert owner.patch(url, {"name": "Sita and Sons"}, format="json").data["name"] == "Sita and Sons"
    assert AuditLog.objects.filter(organization=org, summary="Renamed from Sita Farm to Sita and Sons").exists()
    assert not AuditLog.objects.filter(organization=new["id"], summary__contains="Sons").exists()


def test_deleting_a_farm_or_document_removes_the_private_files(sita, django_capture_on_commit_callbacks):
    owner, org, _ = sita
    farm = send(owner, "/api/farms/", organization=org, name="Main")["id"]
    photo = owner.post("/api/inspections/", {"farm": farm, "image": leaf_png()}, format="multipart").data["id"]
    image = Inspection.objects.get(id=photo).image
    doc = owner.post("/api/knowledge/", {"organization": org, "title": "Terms", "file": SimpleUploadedFile("t.txt", b"Pay on Friday.")},
                     format="multipart")
    assert doc.status_code == 201, doc.data
    from copilot.models import KnowledgeDocument
    stored = KnowledgeDocument.objects.get(id=doc.data["id"]).file
    assert image.storage.exists(image.name) and stored.storage.exists(stored.name)
    with django_capture_on_commit_callbacks(execute=True):
        assert owner.delete(f"/api/farms/{farm}/").status_code == 204
        assert owner.delete(f"/api/knowledge/{doc.data['id']}/").status_code == 204
    assert not image.storage.exists(image.name) and not stored.storage.exists(stored.name)
