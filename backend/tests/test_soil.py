"""Soil tests keep the laboratory's own numbers; only owners and managers may add them."""
from copilot.tools import FarmTools
from django.contrib.auth import get_user_model
from farms.models import Farm, SoilTest

from .test_ai_modules import tmp_media  # noqa: F401
from .test_api import crops  # noqa: F401
from .test_tenants import DAY, send, two  # noqa: F401


def test_soil_test(two):  # noqa: F811
    a, mine, _, _ = two
    n = SoilTest.objects.count()
    for bad in ({}, {"ph": 61}, {"ph": 6.1, "date": "2083-09-05"}, {"nitrogen_pct": 45}, {"dose_n_kg": -1}, {"ph": 6, "dose_per": "acre"}):
        send(a, "/api/soil-tests/", 400, **{"field": mine["fields"], "date": DAY, **bad})
    assert SoilTest.objects.count() == n
    t = send(a, "/api/soil-tests/", field=mine["fields"], date="2026-12-21", ph=5.8, dose_n_kg=10, dose_p_kg=9, dose_per="ropani", dose_crop="Tomato")
    assert a.patch(f"/api/soil-tests/{t['id']}/", {"lab": "Khajura"}, format="json").status_code == 200
    farm = Farm.objects.get(id=mine["farms"])
    out = FarmTools(get_user_model().objects.get(username="sita"), farm, "owner").run("farm_overview", {})
    soil = out["fields"][0]["soil_test"]
    assert soil == {"date": "2026-12-21", "ph": 5.8, "dose_advised_by_the_laboratory_kg_per_ropani": {"n": 10.0, "p": 9.0, "crop": "Tomato"}}
