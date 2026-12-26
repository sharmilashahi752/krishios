"""How well does KrishiOS read a photo of a bill? Uses the made-up bills of make_test_bills.cjs.

Run from backend/:  .venv/Scripts/python.exe ../ml/test_bill_reading.py <folder> <result.json>
One Gemini request per bill. Only for made-up bills: they are sent to Google. Running it again continues."""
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
from diary import bill  # noqa: E402

folder, out = Path(sys.argv[1]), Path(sys.argv[2])
truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
for name, t in truth.items():
    if name in rows:
        continue
    for _ in range(4):
        try:
            r = bill.read((folder / name).read_bytes(), models=[settings.GEMINI_FALLBACK_MODEL])
            break
        except photo_reader.NotRead as e:
            print("again", name, str(e)[:100], flush=True)
            time.sleep(25)
    else:
        break
    rows[name] = json.loads(json.dumps(r, default=str))
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(4)

ok = {"shop": 0, "date": 0, "total": 0, "paid": 0, "lines": 0, "categories": 0, "all numbers": 0}
wrong_and_silent = 0
for name, r in rows.items():
    t = truth[name]
    want = str(bill.bill_date(*t["date"])[0]) if t["date"] else None
    listed = sum(x["amount"] for x in t["lines"])
    amounts = [round(x["amount"] * t["total"] / listed, 2) for x in t["lines"]]
    lines = r.get("lines", [])
    c = {"shop": r.get("shop") == t["shop"], "date": r.get("date") == want, "total": r.get("total") == t["total"], "paid": r.get("paid") == t["paid"],
         "lines": len(lines) == len(amounts) and all(abs(a["amount"] - b) < 0.1 for a, b in zip(lines, amounts)),
         "categories": [x["category"] for x in lines] == [x["category"] for x in t["lines"]]}
    c["all numbers"] = c["date"] and c["total"] and c["paid"] and c["lines"]
    for k, v in c.items():
        ok[k] += v
    if not all(c.values()):
        print(name, t["kind"], "look", t["look"], [k for k, v in c.items() if not v], r.get("warnings"), r.get("shop"), r.get("date"), "want", want,
              r.get("total"), "want", t["total"], [(x["what"], x["category"], x["amount"]) for x in lines] if not (c["lines"] and c["categories"]) else "")
    wrong_and_silent += not c["all numbers"] and not r.get("warnings")
print(len(rows), "bills", ok, "wrong without a warning:", wrong_and_silent)
