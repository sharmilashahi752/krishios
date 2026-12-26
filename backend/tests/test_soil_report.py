"""A photo of a soil report fills in the form; units are handled in code, and what is not certain is said."""
import pytest
from farms import soil_report
from farms.models import SoilTest

from .test_ai_modules import leaf_png, tmp_media  # noqa: F401
from .test_api import crops, farm_setup, register  # noqa: F401
from .test_second_opinion import answers, used

SAMPLE = {"name": "Upper plot", "ph": 5.8, "organic_matter_percent": 2.1, "nitrogen_percent": 0.11,
          "phosphorus": 34, "phosphorus_unit": "kg_per_ha", "phosphorus_heading": "Available P₂O₅ (kg/ha)", "potassium": 180, "potassium_unit": "kg_per_ha", "potassium_heading": "पोटास K2O",
          "dose_n": 10, "dose_p": 9, "dose_k": 5, "dose_per": "ropani", "dose_crop": "Tomato"}
GOOD = {"is_report": True, "lab": "Test Soil Lab", "year": 2083, "month": 9, "day": 5, "samples": [SAMPLE], "unsure": False}


def one(**changes):
    s, = soil_report.tidy({**GOOD, "samples": [{**SAMPLE, **changes}]})["samples"]
    return s["values"], s["notes"]


def test_units_are_never_guessed():
    v, notes = one()
    assert notes == [] and v == {"ph": 5.8, "organic_matter_pct": 2.1, "nitrogen_pct": 0.11, "phosphorus_kg_ha": 34, "potash_kg_ha": 180,
                                 "dose_n_kg": 10, "dose_p_kg": 9, "dose_k_kg": 5, "dose_per": "ropani", "dose_crop": "Tomato"}
    v, notes = one(phosphorus_unit="ppm", potassium_heading="Available K (kg/ha)", potassium=100)
    assert v["phosphorus_kg_ha"] is None and v["potash_kg_ha"] == 120.5 and notes == ["phosphorus_unit", "potassium_changed"]
    v, notes = one(phosphorus_heading="Available Phosphorus", dose_per="other", ph=58, potassium=-1, potassium_unit="none")
    assert v["phosphorus_kg_ha"] == 34 and v["ph"] is None and "dose_n_kg" not in v and v["potash_kg_ha"] is None
    assert notes == ["dose_unit", "phosphorus_which", "strange"]


def test_what_is_no_report():
    empty = {**SAMPLE, **{k: -1 for k in ("ph", "organic_matter_percent", "nitrogen_percent", "phosphorus", "potassium", "dose_n", "dose_p", "dose_k")}}
    for r in ({**GOOD, "is_report": False}, {**GOOD, "samples": []}, {**GOOD, "samples": [empty]}):
        assert soil_report.tidy(r) == {"is_report": False}
    assert soil_report.tidy({**GOOD, "year": 0, "unsure": True})["warnings"] == ["unsure", "no_date"]


def test_reading(farm_setup, settings, monkeypatch):  # noqa: F811
    settings.GEMINI_API_KEY = "test"
    answers(monkeypatch, GOOD)
    read = lambda c: c.post(f"/api/farms/{farm_setup['farm']}/read-soil-report/", {"image": leaf_png()}, format="multipart")  # noqa: E731
    r = read(farm_setup["owner"])
    assert r.status_code == 200 and str(r.data["date"]) == "2026-12-20" and used() == 1 and not SoilTest.objects.exists()
    assert read(farm_setup["worker"]).status_code == 403 and read(register("hari", "Hari Farm")).status_code == 404
    for bad in (RuntimeError("503"), "not json", {**GOOD, "samples": [{"ph": "x"}]}):
        answers(monkeypatch, bad)
        assert read(farm_setup["owner"]).status_code == 503 and used() == 1


@pytest.mark.parametrize("junk", [[], None, {"samples": 3}])
def test_junk_is_not_read(junk, monkeypatch, settings):
    settings.GEMINI_API_KEY = "test"
    answers(monkeypatch, junk)
    with pytest.raises(soil_report.photo_reader.NotRead):
        soil_report.read(leaf_png().read())
