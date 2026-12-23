"""Tests for Krishi Finance, Analytics, Vision and Copilot (offline mode)."""
import io

import pytest
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from copilot.models import Conversation, Message
from diary.models import Task
from planner import finance
from tests.test_api import farm_setup, crops, plan_payload, register  # noqa: F401 (fixtures)
from vision import classifier


@pytest.fixture(autouse=True)
def tmp_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.GEMINI_API_KEY = ""
    classifier.reset()
    yield
    classifier.reset()


@pytest.fixture
def approved(farm_setup):
    owner, fid = farm_setup["owner"], farm_setup["farm"]
    plan = owner.post("/api/plans/", plan_payload(fid), format="json").data
    r = owner.post(f"/api/plans/{plan['id']}/approve/", {}, format="json")
    assert r.status_code == 200, r.data
    return {**farm_setup, "plan": plan["id"]}


def leaf_png(size=300, color=(40, 140, 40)):
    img = Image.new("RGB", (size, size), color)
    for x in range(0, size, 7):  # add texture so it is not "blurry"
        for y in range(0, size, 5):
            img.putpixel((x, y), (200, 220, 90))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return SimpleUploadedFile("leaf.png", buf.getvalue(), content_type="image/png")


# ------------------------------------------------------------------ finance

class L:  # minimal plan line
    def __init__(self, rev, cost):
        self.crop_id, self.crop, self.area_ha, self.price, self.yield_kg_per_ha, self.cost_per_ha = 1, "X", 1, rev, 1, cost

    revenue = property(lambda s: s.price * s.yield_kg_per_ha * s.area_ha)
    cost = property(lambda s: s.cost_per_ha * s.area_ha)


def test_break_even_and_scenario():
    lines = [L(200_000, 100_000)]
    be = finance.break_even(lines)
    assert be["price_drop"] == pytest.approx(0.5)
    assert be["cost_rise"] == pytest.approx(1.0)
    s = finance.scenario(lines, price=-0.5)
    assert s["profit"] == pytest.approx(0)
    s = finance.scenario(lines, price=0.1, yld=-0.1, cost=0.2)
    assert s["profit"] == pytest.approx(200_000 * 1.1 * 0.9 - 120_000)


def test_monte_carlo_without_volatility_is_deterministic():
    mc = finance.monte_carlo([L(200_000, 150_000)], runs=500, price_vol=0, yield_vol=0, cost_vol=0)
    assert mc["p10"] == pytest.approx(50_000) and mc["p90"] == pytest.approx(50_000)
    assert mc["prob_loss"] == 0
    risky = finance.monte_carlo([L(200_000, 190_000)], runs=4000, price_vol=0.3)
    assert 0.2 < risky["prob_loss"] < 0.6
    assert sum(b["count"] for b in risky["histogram"]) == 4000


def test_finance_endpoints_and_roles(approved):
    owner, pid = approved["owner"], approved["plan"]
    r = owner.get(f"/api/plans/{pid}/finance/")
    assert r.status_code == 200
    assert r.data["budget_tracking"]["budget"] == 250000
    assert 0 < r.data["break_even"]["price_drop"] < 1
    r = owner.post(f"/api/plans/{pid}/simulate/", {"price_change": -0.2, "runs": 1000}, format="json")
    assert r.status_code == 200
    assert r.data["scenario"]["revenue"] < r.data["scenario"]["expenses"] + 10**9
    assert 0 <= r.data["monte_carlo"]["prob_loss"] <= 1
    assert approved["worker"].get(f"/api/plans/{pid}/finance/").status_code == 404
    assert register("hari", "Hari Farm").get(f"/api/plans/{pid}/finance/").status_code == 404


# ------------------------------------------------------------------ analytics

def test_analytics_and_dashboard(approved):
    owner, fid = approved["owner"], approved["farm"]
    cycle = owner.get(f"/api/cycles/?farm={fid}").data[0]
    owner.post("/api/expenses/", {"farm": fid, "cycle": cycle["id"], "date": "2026-11-01", "category": "seed", "amount_npr": "5000"}, format="json")
    owner.post("/api/harvests/", {"cycle": cycle["id"], "date": "2026-12-01", "quantity_kg": 100}, format="json")
    owner.post("/api/sales/", {"cycle": cycle["id"], "date": "2026-12-02", "quantity_kg": 100, "price_npr_per_kg": "50"}, format="json")
    r = owner.get(f"/api/farms/{fid}/analytics/")
    assert r.status_code == 200
    assert r.data["kpis"]["revenue"] == pytest.approx(5000)
    assert len(r.data["seasons"]) == 1 and r.data["crops"]
    assert approved["worker"].get(f"/api/farms/{fid}/analytics/").status_code == 403
    assert register("hari", "Hari Farm").get(f"/api/farms/{fid}/analytics/").status_code == 404

    d = owner.get("/api/dashboard/").data
    assert d["farms"][0]["revenue"] == pytest.approx(5000)
    w = approved["worker"].get("/api/dashboard/").data
    assert "revenue" not in w["farms"][0]
    s = owner.get(f"/api/farms/{fid}/summary/").data
    assert s["money"]["spent"] == pytest.approx(5000) and s["season"]["budget"] == 250000
    assert "money" not in approved["worker"].get(f"/api/farms/{fid}/summary/").data


# ------------------------------------------------------------------ vision

def test_inspection_without_model_is_honest(farm_setup, settings, tmp_path):
    # Point at an empty folder so the result does not depend on a trained model in ml_models/.
    settings.VISION_MODEL_DIR = tmp_path
    classifier.reset()
    call_command("seed_diseases", verbosity=0)
    worker, fid = farm_setup["worker"], farm_setup["farm"]
    r = worker.post("/api/inspections/", {"farm": fid, "image": leaf_png()}, format="multipart")
    assert r.status_code == 201, r.data
    assert r.data["status"] == "no_model" and r.data["predicted_label"] == ""
    iid = r.data["id"]
    assert farm_setup["owner"].get(f"/api/inspections/{iid}/image/").status_code == 200
    assert register("hari", "Hari Farm").get(f"/api/inspections/{iid}/image/").status_code == 404
    # workers cannot delete or give feedback
    assert worker.delete(f"/api/inspections/{iid}/").status_code == 403
    assert worker.post(f"/api/inspections/{iid}/feedback/", {"feedback": "wrong"}, format="json").status_code == 403


def test_inspection_uses_prediction_and_threshold(farm_setup, monkeypatch):
    call_command("seed_diseases", verbosity=0)
    owner, fid = farm_setup["owner"], farm_setup["farm"]
    monkeypatch.setattr(classifier, "predict", lambda data, crop=None: classifier.Prediction(
        status="confident", label="Tomato___Late_blight", confidence=0.93,
        top_k=[{"label": "Tomato___Late_blight", "confidence": 0.93}], quality={"ok": True}, model_version="test"))
    r = owner.post("/api/inspections/", {"farm": fid, "image": leaf_png()}, format="multipart")
    assert r.status_code == 201, r.data
    assert r.data["disease_detail"]["name"] == "Late blight" and r.data["crop_name"] == "Tomato"
    r = owner.post(f"/api/inspections/{r.data['id']}/feedback/", {"feedback": "correct"}, format="json")
    assert r.data["feedback"] == "correct"


def test_quality_checks_flag_bad_photos():
    q = classifier.quality_checks(Image.new("RGB", (100, 100), (10, 10, 10)))
    assert not q["ok"] and len(q["warnings"]) >= 2


def test_crop_of_label():
    assert classifier.crop_of("Tomato___Early_blight") == "tomato"
    assert classifier.crop_of("Potato___healthy") == "potato"


# ------------------------------------------------------------------ copilot

def test_knowledge_search_and_privacy(farm_setup):
    call_command("seed_knowledge", verbosity=0)
    owner, fid, org = farm_setup["owner"], farm_setup["farm"], farm_setup["org"]
    hits = owner.get(f"/api/copilot/search/?farm={fid}&q=late blight potato").data
    assert hits and any("blight" in h["text"].lower() for h in hits)
    r = owner.post("/api/knowledge/", {"organization": org, "title": "Our secret notes",
                                       "text": "Our buyer Krishna pays 60 rupees for grade A tomatoes."}, format="multipart")
    assert r.status_code == 201, r.data
    assert r.data["chunk_count"] == 1
    other = register("hari", "Hari Farm")
    assert all(d["title"] != "Our secret notes" for d in other.get("/api/knowledge/").data)
    # only platform admins create shared documents
    assert owner.post("/api/knowledge/", {"title": "x", "text": "y"}, format="multipart").status_code == 403
    # workers cannot add documents
    assert farm_setup["worker"].post("/api/knowledge/", {"organization": org, "title": "x", "text": "y"}, format="multipart").status_code == 403


def test_copilot_offline_answers_from_records(approved):
    owner, worker, fid = approved["owner"], approved["worker"], approved["farm"]
    conv = owner.post("/api/conversations/", {"farm": fid}, format="json").data
    r = owner.post(f"/api/conversations/{conv['id']}/ask/", {"message": "Which tasks are open this week?"}, format="json")
    assert r.status_code == 200 and r.data["mode"] == "offline"
    assert "Tasks" in r.data["content"] and r.data["tool_calls"][0]["tool"] == "list_tasks"
    # worker asking about money is refused by the tool
    wconv = worker.post("/api/conversations/", {"farm": fid}, format="json").data
    r = worker.post(f"/api/conversations/{wconv['id']}/ask/", {"message": "How much have we spent?"}, format="json")
    assert "cannot see money" in r.data["content"]
    # conversations are private to their author
    assert worker.get(f"/api/conversations/{conv['id']}/").status_code == 404
    assert register("hari", "Hari Farm").post(f"/api/conversations/", {"farm": fid}, format="json").status_code == 400


def test_proposed_actions_need_confirmation(approved):
    owner, fid = approved["owner"], approved["farm"]
    conv = Conversation.objects.get(id=owner.post("/api/conversations/", {"farm": fid}, format="json").data["id"])
    msg = Message.objects.create(conversation=conv, role="assistant", content="ok", actions=[
        {"id": 1, "type": "task", "status": "pending", "data": {"title": "Spray check", "due_date": "2026-12-20", "crop": None}, "summary": "Add task"},
        {"id": 2, "type": "expense", "status": "pending", "data": {"amount_npr": 1200, "category": "seed", "description": "", "crop": None, "date": "2026-12-10"}, "summary": "Expense"},
    ])
    before = Task.objects.count()
    r = owner.post(f"/api/conversations/{conv.id}/actions/{msg.id}/1/", {"decision": "confirm"}, format="json")
    assert r.status_code == 200 and r.data["actions"][0]["status"] == "confirmed"
    assert Task.objects.count() == before + 1
    r = owner.post(f"/api/conversations/{conv.id}/actions/{msg.id}/2/", {"decision": "reject"}, format="json")
    assert r.data["actions"][1]["status"] == "rejected"
    assert owner.post(f"/api/conversations/{conv.id}/actions/{msg.id}/1/", {"decision": "confirm"}, format="json").status_code == 400


def test_copilot_falls_back_to_backup_model():
    """An overloaded main model must not end the answer: the backup is asked,
    and later steps of the same answer go straight to the backup."""
    from copilot.agent import _generate

    asked = []

    class Models:
        def generate_content(self, model, contents, config):
            asked.append(model)
            if model == "main":
                raise RuntimeError("503 UNAVAILABLE")
            return "answer"

    class Client:
        models = Models()

    resp, left = _generate(Client(), ["main", "backup"], [], None)
    assert resp == "answer" and asked == ["main", "backup"] and left == ["backup"]
    with pytest.raises(RuntimeError):
        _generate(Client(), ["main"], [], None)


def test_copilot_accepts_nepali_crop_names(approved):
    from copilot.tools import FarmTools
    from crops.models import Crop
    from farms.models import Farm

    farm = Farm.objects.get(id=approved["farm"])
    tools = FarmTools(farm.organization.memberships.first().user, farm, "owner")
    crop = Crop.objects.exclude(name_ne="").filter(cropcycle__farm=farm).first()
    tools.run("propose_task", {"title": "x", "due_date": "2027-01-24", "crop": crop.name_ne})
    assert tools.actions[0]["data"]["crop"] == crop.name

def test_offline_copilot_finds_nepali_crop_names(approved):
    """Found in the Copilot test: offline mode gave the whole farm's spending for a Nepali question about one crop."""
    from copilot.agent import answer_offline
    from copilot.tools import FarmTools
    from crops.models import Crop
    from farms.models import Farm

    farm = Farm.objects.get(id=approved["farm"])
    crop = Crop.objects.exclude(name_ne="").first()
    text = answer_offline(None, FarmTools(None, farm, "owner"), f"मैले {crop.name_ne}मा कति खर्च गरें?")
    assert f"Spent on {crop.name}" in text


def test_copilot_sends_guide_passages_and_keeps_only_cited_sources(approved, monkeypatch):
    """Found in the Copilot test: general questions were answered from the model's memory
    without searching the guides, and unrelated sources were listed under answers."""
    from copilot import agent

    sent = []

    class Resp:
        function_calls = None
        text = "Keep a reserve of 10–20% of the budget [1]."

    class Models:
        def generate_content(self, model, contents, config):
            sent.append((contents, config))
            return Resp()

    class Client:
        models = Models()

    call_command("seed_knowledge", verbosity=0)
    monkeypatch.setattr(agent, "gemini_client", lambda: Client())
    owner, fid = approved["owner"], approved["farm"]
    conv = owner.post("/api/conversations/", {"farm": fid}, format="json").data
    r = owner.post(f"/api/conversations/{conv['id']}/ask/", {"message": "How much of my budget should I keep in reserve?"}, format="json")
    assert r.status_code == 200 and r.data["mode"] == "gemini"
    question = sent[0][0][-1].parts
    assert len(question) == 2 and "10–20%" in question[1].text  # the finance guide passage went with the question
    assert "General advice, not from the KrishiOS guides" in sent[0][1].system_instruction
    assert [c["n"] for c in r.data["citations"]] == [1]  # only the cited source is listed
    found = r.data["tool_calls"][0]["found"]
    assert r.data["tool_calls"][0]["tool"] == "search_knowledge" and len(found) > 1


def test_profit_per_season_lists_that_seasons_crops(approved):
    """Found in the Copilot test: winter crops were reported as part of the spring season."""
    from analytics.services import season_rows
    from diary.models import CropCycle
    from farms.models import Farm

    farm = Farm.objects.get(id=approved["farm"])
    for s in season_rows(farm):
        in_plan = set(CropCycle.objects.filter(plan_item__plan_id=s["plan"]).values_list("crop__name", flat=True))
        assert {c["crop"] for c in s["crops"]} == in_plan
        assert sum(c["planned_profit"] for c in s["crops"]) == pytest.approx(s["planned"]["profit"])


def test_vision_rule_compares_only_the_chosen_crop():
    """The farmer says which crop it is: only that crop's diseases compete, and a photo
    the model does not see as that crop, or a crop it does not know, gets "not sure"."""
    import numpy as np

    labels = ["Potato___Late_blight", "Tomato___Early_blight", "Tomato___Late_blight", "Tomato___healthy"]
    r = {"threshold": 0.7, "margin": 0.15, "crop_min": 0.5, "tta": False}
    # 40% potato, but among tomato diseases early blight is clearly ahead (0.48 / 0.6 = 80%)
    status, top, reasons = classifier.decide(np.array([0.4, 0.48, 0.06, 0.06]), labels, "Tomato", True, r)
    assert top[0]["label"] == "Tomato___Early_blight" and top[0]["confidence"] == pytest.approx(0.8)
    assert all(t["label"].startswith("Tomato") for t in top) and status == "confident"
    status, _, reasons = classifier.decide(np.array([0.7, 0.27, 0.02, 0.01]), labels, "Tomato", True, r)
    assert status == "uncertain" and any("does not look much like Tomato" in x for x in reasons)
    status, top, reasons = classifier.decide(np.array([0.25] * 4), labels, "Cucumber", True, r)
    assert status == "uncertain" and top == [] and "does not cover Cucumber" in reasons[0]
    status, _, reasons = classifier.decide(np.array([0.0, 0.9, 0.05, 0.05]), labels, "Tomato", False, r)
    assert status == "uncertain" and "The photo quality is poor." in reasons


def test_a_leaf_photo_sent_twice_is_checked_once_and_does_not_lock_the_database(farm_setup, monkeypatch):  # noqa: F811
    from django.db import connection

    from accounts.models import SentOnce
    from billing.models import Usage
    from vision.models import Inspection

    w, fid = farm_setup["worker"], farm_setup["farm"]
    depth, calls = len(connection.savepoint_ids), []

    def predict(data, crop=None):
        calls.append(len(connection.savepoint_ids) - depth)  # above 0: inside a transaction of ours
        if len(calls) == 2:  # the same photo is saved by another request while this one is being checked
            SentOnce.objects.create(user_id=SentOnce.objects.get(key="a").user_id, key="b")
        return classifier.Prediction(status="uncertain", label="", confidence=0.4)

    monkeypatch.setattr(classifier, "predict", predict)
    send = lambda key: w.post("/api/inspections/", {"farm": fid, "image": leaf_png()}, format="multipart",  # noqa: E731
                              headers={"Idempotency-Key": key}).status_code
    assert [send("a"), send("a")] == [201, 200]
    assert send("b") == 200
    assert calls == [0, 0] and Inspection.objects.count() == 1
    assert sum(u.count for u in Usage.objects.filter(kind="leaf_photos")) == 1  # the double is not charged
