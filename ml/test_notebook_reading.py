"""How well does KrishiOS read a photo of a notebook page? Uses the made-up pages of make_test_notebooks.cjs.

Run from backend/:  .venv/Scripts/python.exe ../ml/test_notebook_reading.py <folder> <result.json>
One Gemini request per page. Only for made-up pages: they are sent to Google. Running it again continues."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402

from copilot import photo_reader  # noqa: E402
from diary import bill, notebook  # noqa: E402

folder, out = Path(sys.argv[1]), Path(sys.argv[2])
truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
for name in truth:
    if name in rows:
        continue
    for _ in range(4):
        try:
            r = notebook.read((folder / name).read_bytes(), models=[settings.GEMINI_FALLBACK_MODEL])
            break
        except photo_reader.NotRead as e:
            print("again", name, str(e)[:100], flush=True)
            time.sleep(25)
    else:
        break
    rows[name] = json.loads(json.dumps(r, default=str))
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(5)

pages = right = silent = 0
ok = dict.fromkeys(["lines", "amount", "date", "direction", "category", "crop"], 0)
asked = dict.fromkeys(ok, 0)
for name, r in rows.items():
    want, got = truth[name]["lines"], r.get("lines", [])
    bad = [] if len(got) == len(want) else [f"{len(got)} lines, not {len(want)}"]
    numbers = not bad
    for i, (w, g) in enumerate(zip(want, got) if not bad else [], 1):
        asked["lines"] += 1
        ok["lines"] += 1
        date = str(bill.bill_date(*w["date"])[0]) if w["date"] else None
        for k, v in {"amount": g["amount"] == w["amount"], "date": g["date"] == date, "direction": g["direction"] == w["direction"],
                     "category": g["category"] == w["category"], "crop": g["crop"].lower() == w["crop"].lower()}.items():
            if k == "category" and not w["category"]:
                continue  # more than one category would do
            asked[k] += 1
            ok[k] += v
            if not v:
                bad.append(f"line {i} {k}: {g[k]}")
                numbers = numbers and k not in ("amount", "date", "direction")
    pages += 1
    right += numbers
    silent += not numbers and not r.get("warnings") and not any(x["hard"] for x in got)
    if bad:
        print(name, truth[name]["kind"], truth[name]["how"], "look", truth[name]["look"], bad, r.get("warnings"))
print(pages, "pages; every amount, date and direction right on", right, {k: f"{ok[k]}/{asked[k]}" for k in ok}, "wrong without a warning:", silent)
