"""Plans, limits, payments and what each person may do with them."""
import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import Organization
from advisor.models import Notification
from billing import services
from billing.models import Payment, PlanTier, Subscription, Usage

from .test_ai_modules import leaf_png, tmp_media  # noqa: F401
from .test_api import PW, crops, farm_setup, login, register  # noqa: F401
from .test_tenants import send


@pytest.fixture
def admin(db):
    get_user_model().objects.create_user("boss", password=PW, is_staff=True)
    return login("boss")


@pytest.fixture
def sita(crops):  # noqa: F811
    c = register("sita", "Sita Farm")
    return c, c.get("/api/organizations/").data[0]["id"]


def free(org):
    Subscription.objects.filter(organization_id=org).delete()


def pay(c, org, expect=201, **kw):
    return send(c, f"/api/billing/{org}/payments/", expect,
                **{"tier": "grower", "period": "month", "method": "esewa", "reference": "TX1", **kw})


def test_price_list_is_public(client, db):
    d = client.get("/api/billing/tiers/").json()
    assert [t["code"] for t in d["tiers"]] == ["free", "grower", "business"] and d["trial_days"] == 30


def test_sign_up_gives_a_trial_that_ends_on_the_free_plan(sita):
    c, org = sita
    d = c.get(f"/api/billing/{org}/").data
    assert (d["tier"], d["source"], d["days_left"]) == ("grower", "trial", 30)
    Subscription.objects.update(ends_on=timezone.localdate())
    assert c.get(f"/api/billing/{org}/").data["tier"] == "grower"  # the last day still counts
    Subscription.objects.update(ends_on=timezone.localdate() - dt.timedelta(days=1))
    d = c.get(f"/api/billing/{org}/").data
    assert d["tier"] == "free" and d["ended"]["tier_name"] == "Grower"
    # A second business gets no second trial, and free ones are limited.
    for n in range(2):
        two = send(c, "/api/organizations/", name=f"More {n}")["id"]
        assert c.get(f"/api/billing/{two}/").data["tier"] == "free"
    assert "Free plan" in str(send(c, "/api/organizations/", 400, name="Too many"))


def test_limits_stop_adding_but_never_hide_records(sita):
    c, org = sita
    farms = [send(c, "/api/farms/", organization=org, name=f"Farm {i}")["id"] for i in range(3)]
    r = c.post("/api/farms/", {"organization": org, "name": "Farm 4"}, format="json")
    assert r.status_code == 402 and "3 farms" in r.data["detail"]
    free(org)
    assert len(c.get("/api/farms/").data) == 3
    send(c, "/api/fields/", farm=farms[2], name="Upper", area_ha=1)  # still usable
    url = f"/api/organizations/{org}/members/"
    register("hari", "Hari Farm")
    send(c, url, username="ram", role="worker", password=PW)
    send(c, url, username="hari", role="worker")  # an open invitation takes a place too
    send(c, url, 402, username="gita", role="worker", password=PW)
    assert not get_user_model().objects.filter(username="gita").exists()
    for i in range(2):
        send(c, "/api/knowledge/", organization=org, title=f"Doc {i}", text="Pay on Friday please.")
    send(c, "/api/knowledge/", 402, organization=org, title="Doc 3", text="Pay on Friday please.")


def test_use_is_counted_per_month_and_never_passes_the_limit(sita):
    _, org = sita
    PlanTier.objects.filter(code="grower").update(ai_questions=2)
    assert [services.consume(org, "ai_questions") for _ in range(4)] == [True, True, False, False]
    services.refund(org, "ai_questions")
    assert services.usage(org)["ai_questions"] == 1
    Usage.objects.update(month=dt.date(2020, 1, 1))
    assert services.usage(org)["ai_questions"] == 0 and services.consume(org, "ai_questions")
    PlanTier.objects.filter(code="grower").update(ai_questions=None)
    assert all(services.consume(org, "ai_questions") for _ in range(5))


def test_copilot_answers_from_records_when_the_questions_are_used_up(farm_setup, settings, monkeypatch):  # noqa: F811
    from copilot import agent

    settings.GEMINI_API_KEY = "x"
    calls = []
    monkeypatch.setattr(agent, "gemini_client", lambda: object())
    monkeypatch.setattr("copilot.rag.gemini_client", lambda: None)
    monkeypatch.setattr(agent, "answer_gemini", lambda *a: calls.append(1) or "From Gemini")
    PlanTier.objects.filter(code="grower").update(ai_questions=1)
    c, org = farm_setup["owner"], farm_setup["org"]
    chat = send(c, "/api/conversations/", farm=farm_setup["farm"])["id"]
    ask = f"/api/conversations/{chat}/ask/"
    assert send(c, ask, 200, message="Which tasks are open?")["mode"] == "gemini"
    second = send(c, ask, 200, message="Which tasks are open?")
    assert second["mode"] == "offline" and "AI questions for this month" in second["content"] and len(calls) == 1
    # A failed call is not charged.
    Usage.objects.all().delete()
    monkeypatch.setattr(agent, "answer_gemini", lambda *a: 1 / 0)
    assert send(c, ask, 200, message="Which tasks are open?")["mode"] == "offline"
    assert services.usage(org)["ai_questions"] == 0


def test_leaf_photos_are_limited_but_an_unanswered_one_is_free(farm_setup, monkeypatch):  # noqa: F811
    from vision import classifier

    c, org, farm = farm_setup["worker"], farm_setup["org"], farm_setup["farm"]
    PlanTier.objects.filter(code="grower").update(leaf_photos=1)

    def photo():
        return c.post("/api/inspections/", {"farm": farm, "image": leaf_png()}, format="multipart").status_code

    real = classifier.predict

    def fake(status):
        def predict(data, crop=None):
            p = real(data, crop)
            p.status = status
            return p
        return predict

    monkeypatch.setattr(classifier, "predict", fake("no_model"))
    assert photo() == 201 and services.usage(org)["leaf_photos"] == 0
    monkeypatch.setattr(classifier, "predict", fake("uncertain"))
    assert photo() == 201 and services.usage(org)["leaf_photos"] == 1
    assert photo() == 402


def test_payment_from_farmer_to_active_plan(sita, admin):
    c, org = sita
    p = pay(c, org, amount_npr=1, status="approved")  # neither can be set by the farmer
    assert p["amount_npr"] == 499 and p["status"] == "pending"
    pay(c, org, 400, reference="TX2")  # one at a time
    assert admin.get("/api/notifications/").data[0]["code"] == "payment_sent"
    url = f"/api/admin/billing/payments/{p['id']}/"
    assert c.post(url, {"decision": "approve"}, format="json").status_code == 403
    assert send(admin, url, 200, decision="approve")["status"] == "approved"
    send(admin, url, 400, decision="approve")  # not twice
    d = c.get(f"/api/billing/{org}/").data
    assert (d["tier"], d["source"], d["days_left"]) == ("grower", "paid", 60)  # today and the 30 free days after it are kept
    assert c.get("/api/notifications/").data[0]["code"] == "payment_approved"
    # Paying again early adds the days; a transaction code cannot be used again.
    pay(c, org, 400, reference="tx1")
    p = pay(c, org, reference="TX2")
    send(admin, f"/api/admin/billing/payments/{p['id']}/", 200, decision="approve")
    assert c.get(f"/api/billing/{org}/").data["days_left"] == 90
    stats = admin.get("/api/admin/billing/").data
    assert (stats["paying"], stats["monthly_npr"], stats["received_30_days_npr"]) == (1, round(998 / 91 * 30), 998)  # spread over all 91 days


def test_changing_plan_carries_the_unused_money(sita, admin):
    c, org = sita
    for tier, ref in (("grower", "A"), ("business", "B")):
        p = pay(c, org, tier=tier, reference=ref)
        send(admin, f"/api/admin/billing/payments/{p['id']}/", 200, decision="approve")
    d = c.get(f"/api/billing/{org}/").data
    assert d["tier"] == "business" and d["days_left"] == 29 + 9  # the free days have no value, Rs 499 buys 9 whole days at Rs 1,499 a month


def test_rejected_and_cancelled_payments(sita, admin):
    c, org = sita
    p = pay(c, org)
    url = f"/api/admin/billing/payments/{p['id']}/"
    send(admin, url, 400, decision="reject")  # needs a reason
    send(admin, url, 200, decision="reject", reason="No such transfer")
    d = c.get(f"/api/billing/{org}/").data
    assert d["source"] == "trial" and d["payments"][0]["reason"] == "No such transfer"
    p = pay(c, org)  # the code may be sent again after a rejection
    assert c.delete(f"/api/billing/{org}/payments/{p['id']}/").status_code == 204
    assert c.delete(f"/api/billing/{org}/payments/{d['payments'][0]['id']}/").status_code == 400
    assert Payment.objects.count() == 1


def test_who_may_see_and_do_what(farm_setup, admin):  # noqa: F811
    org = farm_setup["org"]
    hari = register("hari", "Hari Farm")
    for call in (hari.get(f"/api/billing/{org}/"), hari.post(f"/api/billing/{org}/payments/", {}, format="json"),
                 hari.delete(f"/api/billing/{org}/payments/1/")):
        assert call.status_code == 404
    assert farm_setup["worker"].get(f"/api/billing/{org}/").status_code == 403
    d = farm_setup["manager"].get(f"/api/billing/{org}/").data
    assert "usage" in d and "payments" not in d and "pay" not in d
    assert farm_setup["manager"].post(f"/api/billing/{org}/payments/", {}, format="json").status_code == 403
    tier = PlanTier.objects.get(code="grower").id
    for method, url in (("get", ""), ("patch", "settings/"), ("patch", f"tiers/{tier}/"), ("post", f"organizations/{org}/")):
        assert getattr(farm_setup["owner"], method)(f"/api/admin/billing/{url}", {}, format="json").status_code == 403, url


def test_platform_admin_changes_plans(sita, admin):
    c, org = sita
    url = f"/api/admin/billing/organizations/{org}/"
    send(admin, url, 400, tier="business", days=0)
    d = send(admin, url, 200, tier="business", days=10)
    assert (d["tier"], d["source"], d["days_left"]) == ("business", "gift", 9)
    assert send(admin, url, 200, tier="free")["tier"] == "free"
    tier = PlanTier.objects.get(code="grower").id
    r = admin.patch(f"/api/admin/billing/tiers/{tier}/", {"price_month_npr": 600, "max_farms": None, "code": "x"}, format="json")
    assert r.data["price_month_npr"] == 600 and r.data["max_farms"] is None and r.data["code"] == "grower"
    f = PlanTier.objects.get(code="free").id
    assert admin.patch(f"/api/admin/billing/tiers/{f}/", {"price_month_npr": 5}, format="json").status_code == 400
    admin.patch("/api/admin/billing/settings/", {"payment_instructions": "Ask Boss"}, format="json")
    assert c.get(f"/api/billing/{org}/").data["pay"]["payment_instructions"] == "Ask Boss"


def test_a_business_without_a_subscription_row_is_on_the_free_plan(db):
    org = Organization.objects.create(name="Old")
    assert services.overview(org)["tier"] == "free"


def test_owner_hears_before_the_plan_ends(sita):
    from django.core.management import call_command

    c, _ = sita
    call_command("send_alerts")
    assert not Notification.objects.exists()
    Subscription.objects.update(ends_on=timezone.localdate() + dt.timedelta(days=5))
    call_command("send_alerts")
    call_command("send_alerts")
    assert [n["code"] for n in c.get("/api/notifications/").data] == ["plan_ending"]


def test_too_many_wrong_passwords_are_slowed_down(sita, monkeypatch):
    from config.throttles import LoginThrottle

    monkeypatch.setattr(LoginThrottle, "rate", "3/min", raising=False)
    from rest_framework.test import APIClient

    codes = [APIClient().post("/api/auth/token/", {"username": "sita", "password": "no"}, format="json").status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_the_end_date_shown_before_paying_is_the_one_you_get(sita, admin):
    c, org = sita
    for tier, period, ref in (("grower", "month", "A"), ("grower", "year", "B"), ("business", "year", "C"), ("grower", "month", "D")):
        told = c.get(f"/api/billing/{org}/").data["if_paid"][tier][period]
        p = pay(c, org, tier=tier, period=period, reference=ref)
        got = send(admin, f"/api/admin/billing/payments/{p['id']}/", 200, decision="approve")
        assert str(told) == str(got["paid_until"]) and Subscription.objects.get().ends_on == told, ref


def test_owner_and_managers_hear_before_the_month_is_used_up(farm_setup):  # noqa: F811
    org = farm_setup["org"]
    PlanTier.objects.filter(code="grower").update(leaf_photos=10)
    Subscription.objects.update_or_create(organization_id=org, defaults={
        "tier": PlanTier.objects.get(code="grower"), "source": "trial", "ends_on": timezone.localdate() + dt.timedelta(days=9)})
    codes = lambda who: [n["code"] for n in farm_setup[who].get("/api/notifications/").data]  # noqa: E731
    for _ in range(7):
        assert services.consume(org, "leaf_photos")
    assert codes("owner") == []
    for _ in range(3):
        assert services.consume(org, "leaf_photos")
    assert codes("owner") == codes("manager") == ["usage_low"]  # once, at 8 of 10
    assert not services.consume(org, "leaf_photos") and not services.consume(org, "leaf_photos")
    assert codes("owner") == ["usage_full", "usage_low"] and codes("worker") == []
    services.consume(org, "ai_questions")
    d = farm_setup["worker"].get(f"/api/billing/{org}/allowance/").data
    assert d["leaf_photos"] == {"used": 10, "limit": 10} and d["ai_questions"]["used"] == 1
    assert d["resets_on"].day == 1 and d["resets_on"] > timezone.localdate()
    assert register("hari", "Hari Farm").get(f"/api/billing/{org}/allowance/").status_code == 404


def test_past_months_are_shown_from_the_first_use(sita):
    c, org = sita
    now = services.month()
    assert c.get(f"/api/billing/{org}/").data["history"] == [{"month": now, "ai_questions": 0, "leaf_photos": 0}]
    before = services.month(services.month(now - dt.timedelta(days=1)) - dt.timedelta(days=1))
    Usage.objects.create(organization_id=org, month=before, kind="ai_questions", count=12)
    rows = c.get(f"/api/billing/{org}/").data["history"]
    assert [r["ai_questions"] for r in rows] == [0, 0, 12] and rows[-1]["month"] == before


@pytest.mark.parametrize("code", ["free", "grower", "business"])
def test_every_limit_of_every_plan_from_the_first_to_the_last(crops, code):  # noqa: F811
    """Fills the plan up to each number on the price list; the next one is refused."""
    c = register("sita", "Sita Farm")
    org = c.get("/api/organizations/").data[0]["id"]
    tier = PlanTier.objects.get(code=code)
    Subscription.objects.update_or_create(organization_id=org, defaults={
        "tier": tier, "source": "paid", "ends_on": timezone.localdate() + dt.timedelta(days=9)})
    unlimited = 12  # as many as we try when there is no limit
    farms = [c.post("/api/farms/", {"organization": org, "name": f"F{n}"}, format="json").status_code for n in range((tier.max_farms or unlimited) + 1)]
    assert farms == [201] * (tier.max_farms or unlimited) + [402 if tier.max_farms else 201]
    people = [c.post(f"/api/organizations/{org}/members/", {"username": f"p{n}", "password": PW, "role": "worker"}, format="json").status_code
              for n in range((tier.max_members or unlimited) - 1 + 1)]
    assert people == [201] * ((tier.max_members or unlimited) - 1) + [402 if tier.max_members else 201]  # the owner counts too
    for kind in ("ai_questions", "leaf_photos"):
        assert [services.consume(org, kind) for _ in range(getattr(tier, kind) + 1)] == [True] * getattr(tier, kind) + [False]
    from copilot.models import KnowledgeDocument
    KnowledgeDocument.objects.bulk_create([KnowledgeDocument(organization_id=org, title=f"D{n}") for n in range(tier.max_documents - 1)])
    from django.db import transaction
    with transaction.atomic():
        services.check_room(org, "max_documents")
    KnowledgeDocument.objects.create(organization_id=org, title="last")
    with pytest.raises(services.LimitReached), transaction.atomic():
        services.check_room(org, "max_documents")


def test_admin_finds_businesses_by_name_and_by_when_the_plan_ends(crops, admin, monkeypatch):  # noqa: F811
    from billing import views

    today, grower = timezone.localdate(), PlanTier.objects.get(code="grower")
    for name, source, days in (("Asha", "paid", 3), ("Bina", "trial", 14), ("Chet", "paid", 15), ("Dev", "trial", -1), ("Old", "paid", -90), ("Free", None, 0)):
        o = Organization.objects.create(name=f"{name} Farm")
        if source:
            Subscription.objects.create(organization=o, tier=grower, source=source, ends_on=today + dt.timedelta(days=days))
    names = lambda query: [b["name"].split()[0] for b in admin.get(f"/api/admin/billing/?{query}").data["businesses"]]  # noqa: E731
    assert names("show=ending") == ["Asha", "Bina"] and names("show=ended") == ["Dev"]
    assert names("show=trial") == ["Bina"] and names("show=paid") == ["Chet", "Asha"]
    assert names("q=bin") == ["Bina"] and names("q=bin&show=paid") == [] and len(names("")) == 6
    monkeypatch.setattr(views, "SHOWN", 2)
    d = admin.get("/api/admin/billing/").data
    assert len(d["businesses"]) == 2 and d["found"] == 6  # the page says that there are more


def test_growth_counts_who_joined_paid_and_went_quiet(admin, farm_setup):  # noqa: F811
    from accounts.models import AuditLog
    now, today = timezone.now(), timezone.localdate()
    tier = PlanTier.objects.get(code="grower")

    def business(name, days_ago, pays):
        o = Organization.objects.create(name=name)
        Organization.objects.filter(id=o.id).update(created_at=now - dt.timedelta(days=days_ago))
        if pays:
            Payment.objects.create(organization=o, organization_name=name, tier=tier, period="month", amount_npr=499, method="cash", reference="x", status="approved", reviewed_at=now)
            Subscription.objects.update_or_create(organization=o, defaults={"tier": tier, "source": "paid", "ends_on": today + dt.timedelta(days=5)})
        return o
    before = admin.get("/api/admin/growth/").data
    busy, quiet = business("Busy", 45, True), business("Quiet", 45, True)
    business("Left", 45, False), business("New", 0, False), business("Old", 800, False)
    AuditLog.objects.create(organization=busy, user=get_user_model().objects.filter(is_staff=False).first(), action="create", model="Expense", object_id="1")
    AuditLog.objects.create(organization=quiet, user=get_user_model().objects.get(username="boss"), action="approve", model="Payment", object_id="1")
    d = admin.get("/api/admin/growth/").data
    assert len(d["months"]) == 12 and len({m["month"] for m in d["months"]}) == 12 and d["months"][0]["month"] == today.replace(day=1)
    assert (d["trials_over"] - before["trials_over"], d["trials_paid"] - before["trials_paid"]) == (4, 2)
    assert d["months"][0]["received_npr"] - before["months"][0]["received_npr"] == 998
    assert sum(m["joined"] for m in d["months"]) - sum(m["joined"] for m in before["months"]) == 4  # "Old" joined earlier
    assert [q["name"] for q in d["quiet"]] == ["Quiet"]
    assert farm_setup["owner"].get("/api/admin/growth/").status_code == 403
