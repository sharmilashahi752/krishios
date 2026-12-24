"""Waiting days after a pesticide, and the page a buyer opens from the code on a crate."""
import datetime as dt

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Membership
from advisor import signals
from diary.models import CropCycle, Harvest, InventoryItem, StockMovement
from farms.models import Farm

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops, register  # noqa: F401
from .test_tenants import send, two  # noqa: F401


def spray(farm, cycle, days_ago, wait=7, name="Mancozeb", category="pesticide"):
    item, _ = InventoryItem.objects.get_or_create(farm=farm, name=name, defaults={"category": category, "waiting_days": wait, "unit": "kg"})
    return StockMovement.objects.create(item=item, cycle=cycle, kind="out", quantity=1, date=timezone.localdate() - dt.timedelta(days=days_ago))


def setup(two):  # noqa: F811
    a, mine, b, _ = two
    farm, cycle = Farm.objects.get(id=mine["farms"]), CropCycle.objects.get(id=mine["cycles"])
    CropCycle.objects.filter(id=cycle.id).update(status="growing", start_date=timezone.localdate() - dt.timedelta(days=60),
                                                 expected_end_date=timezone.localdate())
    Harvest.objects.filter(cycle=cycle).update(date=timezone.localdate())
    return a, b, farm, CropCycle.objects.get(id=cycle.id), Harvest.objects.get(cycle=cycle)


def test_the_app_says_until_when_to_wait(two):  # noqa: F811
    a, _, farm, cycle, h = setup(two)
    Harvest.objects.all().delete()
    url = f"/api/farms/{farm.id}/waiting-days/"
    codes = lambda: {s["code"] for s in signals.collect(farm)}  # noqa: E731
    spray(farm, cycle, 7)  # the wait ended today
    spray(farm, cycle, 0, name="Urea", category="fertilizer")
    spray(farm, None, 0)
    assert a.get(url).data == [] and "harvest_due" in codes() and "harvest_wait" not in codes()
    spray(farm, cycle, 6), spray(farm, cycle, 2)
    row, = a.get(url).data
    assert row["until"] == timezone.localdate() + dt.timedelta(days=5) and row["item"] == "Mancozeb"
    assert "harvest_wait" in codes() and "harvest_due" not in codes()  # never "harvest" and "wait" together
    CropCycle.objects.filter(id=cycle.id).update(status="closed")
    assert a.get(url).data == []


def test_buyer_page_tells_the_truth_and_nothing_private(two):  # noqa: F811
    a, _, farm, cycle, h = setup(two)
    spray(farm, cycle, 10), spray(farm, cycle, 3), spray(farm, cycle, 1, wait=None, name="Neem oil"), spray(farm, None, 2)
    share, anyone = f"/api/harvests/{h.id}/share/", APIClient()
    look = a.get(share).data
    assert look["token"] is None and look["without_crop"] == 1
    assert [(s["name"], s["days"], s["ok"]) for s in look["page"]["sprays"]] == [
        ("Mancozeb", 10, True), ("Mancozeb", 3, False), ("Neem oil", 1, None)]
    assert anyone.get("/api/public/harvests/None/").status_code == 404
    token = a.post(share).data["token"]
    assert a.post(share).data["token"] == token and len(token) == 16  # a printed code keeps working
    page = anyone.get(f"/api/public/harvests/{token}/")
    assert page.status_code == 200 and set(page.data) == {"farm", "municipality", "district", "crop", "planted", "harvested", "grade", "sprays"}
    assert not any(x in str(page.data) for x in ("sita business", "quantity", "npr", "recorded"))
    # A patch cannot choose the link, and taking it away closes the page.
    a.patch(f"/api/harvests/{h.id}/", {"public_token": "abc"}, format="json")
    assert Harvest.objects.get(id=h.id).public_token == token
    a.delete(share)
    assert anyone.get(f"/api/public/harvests/{token}/").status_code == 404


def test_a_worker_cannot_publish(two):  # noqa: F811
    _, _, farm, _, h = setup(two)
    w = register("ram", "Other")
    Membership.objects.create(user=get_user_model().objects.get(username="ram"), organization=farm.organization, role="worker")
    assert w.post(f"/api/harvests/{h.id}/share/").status_code == 403


def test_waiting_days_on_an_item(two):  # noqa: F811
    a, mine, _, _ = two
    ok = send(a, "/api/inventory/", farm=mine["farms"], name="Mancozeb", category="pesticide", unit="kg", waiting_days=7)
    assert ok["waiting_days"] == 7
    send(a, "/api/inventory/", 400, farm=mine["farms"], name="X", category="pesticide", unit="kg", waiting_days=-1)
