"""Records filled in by Copilot: checked before they are shown, saved only after Confirm."""
import pytest
from django.utils import timezone

from accounts.models import Membership
from copilot.agent import _proposals
from copilot.models import Conversation
from copilot.tools import FarmTools
from diary.models import Activity, CropCycle, Expense, Harvest, InventoryItem, Sale, StockMovement
from farms.models import Farm

from .test_ai_modules import approved  # noqa: F401  (fixtures)
from .test_api import crops, farm_setup  # noqa: F401
from .test_real_use import farm, send, urea  # noqa: F401


@pytest.fixture
def chat(farm):
    f = Farm.objects.get(id=farm["fid"])
    conv = Conversation.objects.get(id=send(farm["o"], "/api/conversations/", farm=f.id).data["id"])
    owner = Membership.objects.get(organization=f.organization, role="owner").user
    cycle = CropCycle.objects.select_related("crop").get(id=farm["cycle"])
    return {"farm": f, "conv": conv, "tools": FarmTools(owner, f, "owner"), "crop": cycle.crop.name, "cycle": cycle, "o": farm["o"]}


def confirm(c, *ids, client=None):
    msg = c["conv"].messages.create(role="assistant", content="", actions=c["tools"].actions)
    return [send(client or c["o"], f"/api/conversations/{c['conv'].id}/actions/{msg.id}/{n}/", decision="confirm") for n in ids]


def test_harvest_and_sale_from_one_sentence(chat):
    t, crop = chat["tools"], chat["crop"]
    assert "Record the harvest first" in t.run("propose_sale", {"crop": crop, "quantity_kg": 40, "price_npr_per_kg": 60})["error"]
    assert t.run("propose_harvest", {"crop": crop, "quantity_kg": 50})["proposed"]
    assert t.run("propose_sale", {"crop": crop, "quantity_kg": 40, "price_npr_per_kg": 60, "buyer": "Ram", "paid_npr": 1000})["proposed"]
    assert not Harvest.objects.exists() and not Sale.objects.exists()
    sale_first, harvest, again, sale = confirm(chat, 2, 1, 1, 2)
    assert [r.status_code for r in (sale_first, harvest, again, sale)] == [400, 200, 400, 200]
    assert Harvest.objects.get().quantity_kg == 50 and Harvest.objects.get().recorded_by.username
    s = Sale.objects.get()
    assert (s.buyer, s.due_npr, s.date) == ("Ram", 1400, timezone.localdate())
    assert "saved" in _proposals(chat["conv"])[0]


def test_daily_work_and_stock(chat, urea):
    t = chat["tools"]
    assert "Urea" in t.run("propose_stock", {"item": "DAP", "kind": "in", "quantity": 5, "quantity_unit": "kg"})["error"]
    assert "counted in kg" in t.run("propose_stock", {"item": "urea", "kind": "in", "quantity": 2, "quantity_unit": "bags"})["error"]
    assert "Only 0 kg" in t.run("propose_stock", {"item": "urea", "kind": "out", "quantity": 5, "quantity_unit": "kg"})["error"]
    t.run("propose_stock", {"item": "urea", "kind": "in", "quantity": 20, "quantity_unit": "KG", "total_cost_npr": 800})
    t.run("propose_daily_work", {"description": "Weeding", "labour_hours": 6, "crop": chat["crop"]})
    before = Expense.objects.count()
    assert [r.status_code for r in confirm(chat, 1, 2)] == [200, 200]
    assert InventoryItem.objects.get(id=urea).quantity == 20 and StockMovement.objects.get().expense.amount_npr == 800
    assert Expense.objects.count() == before + 1
    assert Activity.objects.get(description="Weeding").labour_hours == 6


def test_unclear_or_bad_records_are_sent_back_to_the_model(chat):
    t, c = chat["tools"], chat["cycle"]
    assert "no running crop cycle" in t.run("propose_harvest", {"crop": "Mango", "quantity_kg": 5})["error"]
    assert "future" in t.run("propose_harvest", {"crop": chat["crop"], "quantity_kg": 5, "date": "2083-09-08"})["error"]
    for bad in ("nan", "lots", -3):
        assert "error" in t.run("propose_harvest", {"crop": chat["crop"], "quantity_kg": bad})
    CropCycle.objects.filter(farm=chat["farm"], crop=c.crop).update(status="growing")
    other = CropCycle.objects.create(farm=chat["farm"], crop=c.crop, area_ha=0.1, start_date=c.start_date, status="growing")
    assert f"cycle_id {other.id}" in t.run("propose_harvest", {"crop": chat["crop"], "quantity_kg": 5})["error"]
    assert t.run("propose_harvest", {"crop": chat["crop"], "quantity_kg": 5, "cycle_id": other.id})["proposed"]
    assert t.actions[0]["data"]["cycle"] == other.id and len(t.actions) == 1


def test_worker_records_work_but_not_money(farm, chat):
    w = farm["worker"]
    chat["conv"] = Conversation.objects.get(id=send(w, "/api/conversations/", farm=farm["fid"]).data["id"])
    owner_tools = chat["tools"]
    user = Membership.objects.filter(organization=chat["farm"].organization, role="worker").first().user
    chat["tools"] = t = FarmTools(user, chat["farm"], "worker")
    assert "Only owners" in t.run("propose_expense", {"amount_npr": 100, "category": "seed"})["error"]
    assert t.run("propose_harvest", {"crop": chat["crop"], "quantity_kg": 5})["proposed"]
    owner_tools.run("propose_expense", {"amount_npr": 100, "category": "seed"})
    t.actions.append({**owner_tools.actions[0], "id": 2})  # demoted between the answer and Confirm
    assert [r.status_code for r in confirm(chat, 1, 2, client=w)] == [200, 403]
