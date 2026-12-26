"""How well does KrishiOS read a photo of a soil report? Uses the made-up reports of make_test_soil_reports.cjs.

Run from backend/:  .venv/Scripts/python.exe ../ml/test_soil_reading.py <folder> <result.json>
One Gemini request per report. Only for made-up reports: they are sent to Google. Running it again continues."""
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

from copilot.photo_reader import NotRead  # noqa: E402
from diary.bill import bill_date  # noqa: E402
from farms import soil_report  # noqa: E402

folder, out = Path(sys.argv[1]), Path(sys.argv[2])
truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
for name in truth:
    if name in rows:
        continue
    for _ in range(4):
        try:
            r = soil_report.read((folder / name).read_bytes(), models=[settings.GEMINI_FALLBACK_MODEL])
            break
        except NotRead as e:
            print("again", name, str(e)[:100], flush=True)
            time.sleep(25)
    else:
        break
    rows[name] = json.loads(json.dumps(r, default=str))
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    time.sleep(4)


def expected(t, s):
    e = {"ph": s["ph"], "organic_matter_pct": s["om"], "nitrogen_pct": s["n"]}
    for key, v, unit, kind, element in (("phosphorus_kg_ha", s["p"], t["pu"], t["pis"], "P"), ("potash_kg_ha", s["k"], t["ku"], t["kis"], "K")):
        e[key] = None if v is None or unit != "kg/ha" else round(v * soil_report.OXIDE[element], 1) if kind == element else v
    if s["dose"]:
        e |= dict(zip(("dose_n_kg", "dose_p_kg", "dose_k_kg", "dose_per"), s["dose"]))
    return e


numbers = right = silent = whole = 0
for name, r in rows.items():
    t, bad = truth[name], []
    want = str(bill_date(*t["date"])[0]) if t["date"] else None
    got = r.get("samples", [])
    if r.get("date") != want:
        bad.append(("date", r.get("date"), want))
    if len(got) != len(t["samples"]):
        bad.append(("samples", len(got), len(t["samples"])))
    for s, g in zip(t["samples"], got):
        e, v = expected(t, s), g["values"]
        for k in set(e) | {k for k in v if k != "dose_crop" and v[k] is not None}:
            numbers += 1
            ok = v.get(k) == e.get(k)
            right += ok
            if not ok:
                bad.append((k, v.get(k), e.get(k)))
    whole += not bad
    if bad:
        warned = r.get("warnings", []) + [n for g in got for n in g["notes"]]
        silent += not warned
        print(name, "look", t["look"], bad, "warnings", warned)
print(len(rows), "reports,", whole, "completely right,", right, "of", numbers, "numbers right, wrong without a warning:", silent)
