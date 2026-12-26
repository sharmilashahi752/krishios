"""Orders from buyers: each delivery is an ordinary sale, and the farm hears when it promised too much."""
import datetime as dt

from advisor import signals
from crops.models import Crop
from diary.models import CropCycle, Order, Sale
from django.utils import timezone

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops  # noqa: F401
from .test_buyer_page import setup
from .test_tenants import send, two  # noqa: F401


def begin(two):  # noqa: F811
    a, b, farm, cycle, harvest = setup(two)
    Order.objects.all().delete(), Sale.objects.all().delete()
    type(harvest).objects.filter(id=harvest.id).update(quantity_kg=100)
    type(cycle).objects.filter(id=cycle.id).update(planned_yield_kg=300)
    new = dict(farm=farm.id, crop=cycle.crop_id, buyer="Nepalgunj hotel", quantity_kg=80, price_npr_per_kg="50", deliver_on=str(timezone.localdate()))
    return a, b, farm, cycle, new


def test_deliveries_are_sales(two):  # noqa: F811
    a, b, farm, cycle, new = begin(two)
    o = send(a, "/api/orders/", **new)
    url, day = f"/api/orders/{o['id']}/deliver/", str(timezone.localdate())
    part = dict(cycle=cycle.id, date=day, quantity_kg=30, price_npr_per_kg="50", paid_npr="500")
    r = send(a, url, **part)
    assert r["delivered_kg"] == 30 and r["left_kg"] == 50
    sale = Sale.objects.get()
    assert (sale.buyer, sale.due_npr, sale.order_id) == ("Nepalgunj hotel", 1000, o["id"])
    send(a, url, 400, **{**part, "quantity_kg": 71})  # only 70 kg are in store
    send(a, url, 400, **{**part, "date": "2083-01-01"})
    other = Crop.objects.exclude(id=cycle.crop_id).first()
    assert a.patch(f"/api/orders/{o['id']}/", {"crop": other.id}, format="json").status_code == 400
    assert a.delete(f"/api/orders/{o['id']}/").status_code == 400
    assert a.patch(f"/api/sales/{sale.id}/", {"order": None}, format="json").data["order"] == o["id"]  # not from here
    wrong = send(a, "/api/orders/", **{**new, "crop": other.id})
    send(a, f"/api/orders/{wrong['id']}/deliver/", 400, **part)
    assert b.post(url, part, format="json").status_code == 404 and Sale.objects.count() == 1
    elsewhere = CropCycle.objects.create(farm=farm, crop=other, area_ha=1, start_date=timezone.localdate(), status="growing")
    r = a.patch(f"/api/sales/{sale.id}/", {"cycle": elsewhere.id}, format="json")
    assert r.status_code == 400 and "ordered" in str(r.data)
    a.patch(f"/api/orders/{o['id']}/", {"closed": True}, format="json")
    send(a, url, 400, **part)
    a.delete(f"/api/sales/{sale.id}/")
    assert a.get(f"/api/orders/{o['id']}/").data["left_kg"] == 80  # a removed sale was not delivered


def test_promising_more_than_there_will_be(two):  # noqa: F811
    a, _, farm, cycle, new = begin(two)
    send(a, "/api/orders/", **{**new, "deliver_on": str(timezone.localdate() + dt.timedelta(days=30))})
    row, = a.get(f"/api/farms/{farm.id}/order-stock/").data
    assert (row["promised_kg"], row["store_kg"], row["coming_kg"], row["short_kg"]) == (80, 100, 200, 0)
    codes = lambda: {s["code"] for s in signals.collect(farm)}  # noqa: E731
    assert not {"order_due", "order_late", "order_short"} & codes()
    send(a, "/api/orders/", **{**new, "quantity_kg": 270})
    assert a.get(f"/api/farms/{farm.id}/order-stock/").data[0]["short_kg"] == 50
    assert {"order_due", "order_short"} <= codes()
    Order.objects.update(deliver_on=timezone.localdate() - dt.timedelta(days=1))
    assert "order_late" in codes() and "order_due" not in codes()
    assert all(s["money"] for s in signals.collect(farm) if s["code"].startswith("order_"))  # workers do not see them


def test_mistakes(two):  # noqa: F811
    a, _, _, _, new = begin(two)
    for bad in ({"quantity_kg": 0}, {"price_npr_per_kg": "0"}, {"deliver_on": "2083-09-05"}, {"quantity_kg": 1e30}, {"buyer": ""}):
        send(a, "/api/orders/", 400, **{**new, **bad})
