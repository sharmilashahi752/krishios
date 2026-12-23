"""The second look at a leaf photo by Gemini: only on request, private data left out, honest when it fails."""
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from billing.models import Usage
from copilot import agent
from crops.models import Crop
from vision import second_opinion
from vision.models import Disease, Inspection

from .test_ai_modules import leaf_png, tmp_media  # noqa: F401
from .test_api import crops, farm_setup, register  # noqa: F401
from .test_real_use import send

GOOD = {"seen": "Brown spots with rings.", "answer": "Tomato___Early_blight", "certainty": "medium", "check": "Look for rings."}


@pytest.fixture
def photo(farm_setup, settings, tmp_path):  # noqa: F811
    settings.VISION_MODEL_DIR = tmp_path  # no own model needed here
    from vision import classifier
    classifier.reset()
    settings.GEMINI_API_KEY = "test"
    tomato = Crop.objects.get(name="Tomato")
    for name in ("Early_blight", "healthy"):
        Disease.objects.create(crop=tomato, label=f"Tomato___{name}", name=name)
    Disease.objects.create(crop=Crop.objects.get(name="Potato"), label="Potato___Late_blight", name="Late blight")
    r = farm_setup["worker"].post("/api/inspections/", {"farm": farm_setup["farm"], "crop": tomato.id, "image": leaf_png()}, format="multipart")
    assert r.data["second_opinion"] is None
    yield {**farm_setup, "id": r.data["id"], "url": f"/api/inspections/{r.data['id']}/second-opinion/"}
    classifier.reset()


def answers(monkeypatch, value, seen=None):
    def generate(client, models, contents, config):
        if seen is not None:
            seen.update(contents=contents, config=config)
        if isinstance(value, Exception):
            raise value
        return SimpleNamespace(text=value if isinstance(value, str) else json.dumps(value)), models
    monkeypatch.setattr(agent, "_generate", generate)


def used():
    return sum(Usage.objects.filter(kind="ai_questions").values_list("count", flat=True))


def test_any_member_can_ask_and_the_photo_result_stays(photo, monkeypatch):
    seen = {}
    answers(monkeypatch, GOOD, seen)
    before = Inspection.objects.get(id=photo["id"]).status
    r = send(photo["worker"], photo["url"], lang="ne")
    assert r.status_code == 200 and r.data["second_opinion"]["answer"] == "Tomato___Early_blight" and used() == 1
    assert r.data["status"] == before and r.data["disease"] is None
    prompt = seen["config"].system_instruction
    assert "Nepali" in prompt and "Potato___Late_blight" not in prompt  # only the diseases of this crop
    assert send(register("hari", "Hari Farm"), photo["url"]).status_code == 404


@pytest.mark.parametrize("bad", [RuntimeError("503"), "not json", {**GOOD, "answer": "Potato___Late_blight"}, {"answer": "other"}])
def test_a_failed_or_strange_answer_costs_nothing(photo, monkeypatch, bad):
    answers(monkeypatch, bad)
    assert send(photo["owner"], photo["url"]).status_code == 503
    assert used() == 0 and Inspection.objects.get(id=photo["id"]).second_opinion is None


def test_limit_and_missing_key(photo, monkeypatch, settings):
    from billing import services
    answers(monkeypatch, GOOD)
    monkeypatch.setattr(services, "consume", lambda *a: False)
    assert send(photo["owner"], photo["url"]).status_code == 402
    settings.GEMINI_API_KEY = ""
    assert send(photo["owner"], photo["url"]).status_code == 400
    assert photo["owner"].get("/api/vision/status/").data["second_opinion"] is False


def test_place_and_time_in_the_photo_are_not_sent():
    exif = Image.Exif()
    exif[0x010F] = "Phone"
    exif.get_ifd(0x8825)[2] = (28.0, 1.0, 2.0)
    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), "green").save(buf, "JPEG", exif=exif)
    sent = Image.open(io.BytesIO(second_opinion.small_jpeg(buf.getvalue())))
    assert max(sent.size) == 1024 and not sent.getexif()
