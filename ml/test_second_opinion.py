"""Does a second look by Gemini help on field photos? Compares it with our own model on the PlantDoc test photos.

Run from backend/:  .venv/Scripts/python.exe ../ml/test_second_opinion.py <folder with class folders> <photos per class> <result.json>
Uses one Gemini request per photo. Only for public photos: they are sent to Google.
Running it again continues where the result file stops. PlantDoc is public, so Gemini may have seen these photos in training."""
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402

from crops.models import Crop  # noqa: E402
from vision import classifier, second_opinion  # noqa: E402

folder, n, out = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
rows = json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
done = {r["photo"] for r in rows}
crops = {c.name.lower(): c for c in Crop.objects.all()}
for d in sorted(p for p in folder.iterdir() if p.is_dir()):
    photos = sorted(d.glob("plantdoc_*"))
    for f in random.Random(7).sample(photos, min(n, len(photos))):
        name = f"{d.name}/{f.name}"
        if name in done:
            continue
        data, crop = f.read_bytes(), crops[classifier.crop_of(d.name)]
        p = classifier.predict(data, crop.name)
        try:
            o = second_opinion.ask(data, crop, models=[settings.GEMINI_FALLBACK_MODEL])
        except second_opinion.OpinionFailed as e:
            print("failed", name, e, flush=True)
            time.sleep(20)
            continue
        rows.append({"photo": name, "true": d.name, "own": p.label, "own_status": p.status, **o})
        out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        time.sleep(4)


def share(name, part, key):
    ok = sum(r[key] == r["true"] for r in part)
    print(f"{name}: {ok}/{len(part)} right" + (f" ({ok / len(part):.0%})" if part else ""))


unsure = [r for r in rows if r["own_status"] == "uncertain"]
both = [r for r in rows if r["own"] == r["answer"]]
for title, part in (("ALL PHOTOS", rows), ("WHERE OUR MODEL IS NOT SURE", unsure)):
    print(title)
    share("  our model", part, "own")
    share("  Gemini", part, "answer")
    share("  when both give the same answer", [r for r in part if r in both], "own")
    share("  when they differ: ours", [r for r in part if r not in both], "own")
    share("  when they differ: Gemini", [r for r in part if r not in both], "answer")
    for c in second_opinion.CERTAINTY:
        share(f"  Gemini says {c}", [r for r in part if r["certainty"] == c], "answer")
    print("  Gemini other/cannot tell:", sum(r["answer"] in ("other", "cannot_tell") for r in part))
