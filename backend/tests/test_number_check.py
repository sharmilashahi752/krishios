"""A number in a Copilot answer that is nowhere in its data is written again, and marked if it stays."""
from types import SimpleNamespace

import pytest
from copilot import agent, number_check
from copilot.models import Conversation
from copilot.tools import FarmTools
from django.contrib.auth import get_user_model
from farms.models import Farm
from google.genai import types

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops  # noqa: F401
from .test_tenants import DAY, send, two  # noqa: F401


def test_numbers():
    known = [13627.52, 278518.36, 12665, 45]
    ok = "Profit Rs 13,627.52 (about 13,628), sales Rs 2,78,518, 12,700 kg, 45 cm, on 2026-12-26 or in 2083 BS, रु १३,६२८ [3]"
    assert number_check.strange(ok, known) == []
    assert number_check.strange("Rs 1,36,275.20 and 12,765 kg and रु १३६", known) == ["1,36,275.20", "12,765", "136"]
    assert number_check.tidy({"a": [13627.520000000019, 0.08486373], "b": "x", "c": 3}) == {"a": [13627.52, 0.0849], "b": "x", "c": 3}
    assert sorted(number_check.with_texts({"a": "60 cm x 45 cm", "b": [7, True]})) == [7, 45, 60]


@pytest.fixture
def ask(two, monkeypatch):  # noqa: F811
    a, mine, _, _ = two
    send(a, "/api/expenses/", farm=mine["farms"], date=DAY, category="equipment", amount_npr="13627.52", description="Pump")
    farm, sita = Farm.objects.get(id=mine["farms"]), get_user_model().objects.get(username="sita")
    monkeypatch.setattr("copilot.rag.gemini_client", lambda: None)
    monkeypatch.setattr(agent, "gemini_client", lambda: object())
    seen = []

    def run(question, *answers):
        steps = iter([None, *answers])

        def generate(client, models, contents, config):
            seen.append(contents[-1].parts[0].text)
            step = next(steps)
            text = step if isinstance(step, str) else None
            call = types.FunctionCall(name="expenses", args={}) if step is None else step
            parts = [types.Part.from_text(text=text)] if text else [types.Part(function_call=call)]
            return SimpleNamespace(text=text, function_calls=None if text else [call], candidates=[SimpleNamespace(content=types.Content(role="model", parts=parts))]), models

        monkeypatch.setattr(agent, "_generate", generate)
        seen.clear()
        run.tools = FarmTools(sita, farm, "owner")
        return agent.answer_gemini(Conversation.objects.create(farm=farm, user=sita), run.tools, question), seen

    return run


def test_the_second_look_does_not_make_a_second_card(ask):
    pump = types.FunctionCall(name="propose_expense", args={"amount_npr": 500, "category": "equipment", "description": "Pipe"})
    text, _ = ask("I bought a pipe", pump, "Pipe for Rs 5,123. Press Confirm.", pump, "Pipe for Rs 500. Press Confirm.")
    assert text == "Pipe for Rs 500. Press Confirm." and len(ask.tools.actions) == 1


def test_a_right_answer_is_not_asked_again(ask):
    text, seen = ask("What did the pump cost? I planned Rs 9,000.", "It cost Rs 13,627.52, more than your Rs 9,000.")
    assert text == "It cost Rs 13,627.52, more than your Rs 9,000." and len(seen) == 2


def test_a_wrong_number_is_corrected_or_marked(ask):
    text, seen = ask("What did the pump cost?", "It cost Rs 1,36,275.20.", "It cost Rs 13,627.52.")
    assert text == "It cost Rs 13,627.52." and len(seen) == 3 and "1,36,275.20" in seen[2]
    text, seen = ask("What did the pump cost?", "It cost Rs 1,36,275.20.", "It cost Rs 1,36,275.20.")
    assert text.endswith("check them: 1,36,275.20*") and len(seen) == 3  # asked again only once
    text, seen = ask("What did the pump cost?", "It cost Rs 1,36,275.20.")  # the second look fails
    assert "check them" in text
    text, _ = ask("पम्पको कति पर्‍यो?", "रु १,३६,२७५", "रु १,३६,२७५")
    assert text.endswith("जाँच्नुहोस्: 1,36,275*")


def test_plants_and_land_are_worked_out_in_code(two):  # noqa: F811
    _, mine, _, _ = two
    t = FarmTools(get_user_model().objects.get(username="sita"), Farm.objects.get(id=mine["farms"]), "worker")
    r = t.run("plants_for_area", {"row_cm": 60, "plant_cm": 45})
    assert r["plants_per"]["ropani"] == 1884 and r["plants_per"]["ha"] == 37037
    assert "error" in t.run("plants_for_area", {"row_cm": 0, "plant_cm": 45})
    land = t.run("farm_overview", {})
    assert land["total_area_in"]["ropani"] == pytest.approx(land["total_area_ha"] / 0.050872, abs=0.01)


def test_every_tool_has_a_label():
    from copilot.tools import TOOL_LABELS, TOOL_NAMES
    assert TOOL_NAMES == set(TOOL_LABELS)


def test_a_worker_hears_at_once_that_sales_are_not_theirs(two):  # noqa: F811
    from copilot import records
    from copilot.tools import RECORDS, TOOL_NAMES
    _, mine, _, _ = two
    t = FarmTools(get_user_model().objects.get(username="sita"), Farm.objects.get(id=mine["farms"]), "worker")
    r = t.run("propose_sale", {"quantity_kg": 40, "price_npr_per_kg": 60, "crop": "No such crop"})
    assert "Only owners and managers" in r["error"]  # not "no running crop cycle"
    assert {n for n in TOOL_NAMES if n.startswith("propose_")} == set(RECORDS) and set(RECORDS.values()) == set(records.KINDS)
