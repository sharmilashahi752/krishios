import datetime as dt
import json
import re
from pathlib import Path

import pytest
from django.conf import settings

from config import bikram_sambat as bs
from copilot import agent


@pytest.mark.parametrize("ad, expected", [
    # First days of years and other dates, as shown by the Hamro Patro calendar
    ("2022-04-14", (2079, 1, 1)), ("2023-04-14", (2080, 1, 1)), ("2024-04-13", (2081, 1, 1)),
    ("2025-04-14", (2082, 1, 1)), ("2026-04-14", (2083, 1, 1)), ("2027-04-14", (2084, 1, 1)),
    ("2028-04-13", (2085, 1, 1)), ("2029-04-14", (2086, 1, 1)), ("2030-04-14", (2087, 1, 1)),
    ("2026-12-20", (2083, 9, 5)), ("2026-04-13", (2082, 12, 30)),
])
def test_known_dates(ad, expected):
    assert bs.to_bs(dt.date.fromisoformat(ad)) == expected


def test_dates_outside_the_table_stay_in_ad():
    assert bs.to_bs(dt.date(2000, 1, 1)) is None
    assert bs.label(dt.date(2050, 1, 1)) == "2050-01-01"
    assert bs.month_key(dt.date(2050, 1, 1)) == "2050-01"


def test_month_starts():
    starts = bs.month_starts(dt.date(2026, 12, 20), before=0, after=1)
    assert starts == [(dt.date(2026, 12, 16), "पुस 2083"), (dt.date(2027, 1, 15), "माघ 2083")]


def test_frontend_uses_the_same_table():
    ts = (Path(settings.BASE_DIR).parent / "frontend/src/lib/bs.ts").read_text(encoding="utf8")
    rows = [json.loads(r) for r in re.findall(r"^  (\[[\d, ]+\]), // \d{4}$", ts, re.M)]
    assert rows == bs.MONTH_DAYS
    assert all(m in ts for m in bs.MONTHS)


def test_copilot_adds_bs_dates_only_for_nepali():
    result = {"due": dt.date(2026, 12, 20), "note": "2026-13-45"}
    assert agent._json(result, nepali=True) == {"due": "2026-12-20 (5 पुस 2083)", "note": "2026-13-45"}
    assert agent._json(result)["due"] == "2026-12-20"
    assert agent._nepali("आज के काम छ?") and not agent._nepali("What is due today?")
