"""Choose the "confident" rule of a disease model, then test it once.

    cd backend
    # 1. on the cal photos only (field photos the model never trained on):
    .venv/Scripts/python.exe ../ml/choose_rule.py choose D:/pv_data/v3/cal D:/pv_data/out_v3
    # 2. once, at the end, on the test photos:
    .venv/Scripts/python.exe ../ml/choose_rule.py test D:/pv_data/v3/test D:/pv_data/out_v3 ../ml/field_test_v3.json

Folders hold one sub-folder per class (e.g. Tomato___Early_blight). Each photo goes
through the same steps as the app (vision/classifier.py): quality checks, the crop
the folder belongs to is given as the farmer's choice, and classifier.decide.

"choose" picks one cut-off per crop: the lowest at which the confident answers on
the cal photos are right at least TARGET (90%) of the time, or, if none gets there,
the most accurate cut-off that still answers a fifth of the photos. It also tries
mirrored-photo averaging, a margin and the crop check. The rule is written into
labels.json, so the app uses it.
"""
import io
import itertools
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

from vision import classifier  # noqa: E402

TARGET = 0.90
OLD = {"tomato", "potato"}


def load(model_dir):
    settings.VISION_MODEL_DIR = Path(model_dir)
    classifier.reset()
    classifier._load()
    if classifier._model is None:
        sys.exit(classifier._load_error)


def photos(folder):
    rows = []
    for d in sorted(p for p in Path(folder).iterdir() if p.is_dir()):
        for f in sorted(d.iterdir()):
            if f.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                continue
            img = ImageOps.exif_transpose(Image.open(io.BytesIO(f.read_bytes())))
            img.load()
            rows.append({"file": f"{d.name}/{f.name}", "truth": d.name, "crop": classifier.crop_of(d.name),
                         "ok": classifier.quality_checks(img)["ok"],
                         "p": classifier.scores(img, False), "p_tta": classifier.scores(img, True)})
    return rows


def evaluate(rows, r):
    out = defaultdict(lambda: Counter())
    for x in rows:
        status, top, _ = classifier.decide(x["p_tta"] if r["tta"] else x["p"], classifier._labels, x["crop"], x["ok"], r)
        right = bool(top) and top[0]["label"] == x["truth"]
        g = "tomato_potato" if x["crop"] in OLD else "new_crops"
        for key in (g, "all", x["truth"]):
            c = out[key]
            c["photos"] += 1
            c["right"] += right
            c["confident"] += status == "confident"
            c["confident_right"] += status == "confident" and right
    return {k: {"photos": c["photos"], "accuracy": c["right"] / c["photos"],
                "confident_share": c["confident"] / c["photos"],
                "accuracy_when_confident": c["confident_right"] / c["confident"] if c["confident"] else None,
                "confident_wrong_share": (c["confident"] - c["confident_right"]) / c["photos"]}
            for k, c in out.items()}


GRID = [x / 100 for x in range(50, 100, 5)] + [0.97, 0.98, 0.99]
MIN_ANSWERED = 0.20  # if no cut-off reaches TARGET, the most accurate one that still answers a fifth


def pick(rows, base):
    """Lowest cut-off whose confident answers are right at least TARGET of the time."""
    tried = [(th, evaluate(rows, {**base, "threshold": th})["all"]) for th in GRID]
    ok = [t for t in tried if (t[1]["accuracy_when_confident"] or 0) >= TARGET]
    if ok:
        return max(ok, key=lambda t: t[1]["confident_share"]) + (True,)
    usable = [t for t in tried if t[1]["confident_share"] >= MIN_ANSWERED] or tried
    return max(usable, key=lambda t: t[1]["accuracy_when_confident"] or 0) + (False,)


def choose(cal, model_dir):
    """One cut-off per crop (the farmer always says which crop it is), with
    mirrored-photo averaging and the crop check if they help on the cal photos."""
    load(model_dir)
    rows = photos(cal)
    print(f"{len(rows)} cal photos")
    old = {"threshold": settings.VISION_CONFIDENCE_THRESHOLD, "margin": settings.VISION_MIN_MARGIN, "crop_min": 0.0, "tta": False}
    print("old rule", json.dumps(evaluate(rows, old)["all"]))
    best = None
    for tta, cm, m in itertools.product((False, True), (0.0, 0.3, 0.5), (0.0, 0.15)):
        base = {"margin": m, "crop_min": cm, "tta": tta}
        per = {crop: pick([x for x in rows if x["crop"] == crop], base) for crop in sorted({x["crop"] for x in rows})}
        r = {**base, "threshold": max(v[0] for v in per.values()), "crop_thresholds": {k: v[0] for k, v in per.items()}}
        e = evaluate(rows, r)
        key = (sum(v[2] for v in per.values()), e["all"]["accuracy_when_confident"] or 0, e["all"]["confident_share"])
        if best is None or key > best[0]:
            best = (key, r, e, per)
    _, r, e, per = best
    print("chosen", json.dumps(r))
    for crop, (th, ev, reached) in per.items():
        print(f"  {crop:<12} cut-off {th:.2f} {'' if reached else '(target not reached) '}{json.dumps(ev)}")
    for g in ("tomato_potato", "new_crops", "all"):
        print(f"  {g:<14} {json.dumps(e[g])}")
    labels = Path(model_dir) / "labels.json"
    meta = json.loads(labels.read_text())
    meta["rule"] = {**r, "chosen_on": f"{len(rows)} cal field photos", "target": TARGET,
                    "target_reached": {k: v[2] for k, v in per.items()},
                    "cal": {g: e[g] for g in ("tomato_potato", "new_crops", "all")}}
    labels.write_text(json.dumps(meta, indent=2))
    print("written to", labels)


def test(folder, model_dir, out):
    load(model_dir)
    rows = photos(folder)
    r = classifier.rule()
    e = evaluate(rows, r)
    mistakes = Counter()
    for x in rows:
        _, top, _ = classifier.decide(x["p_tta"] if r["tta"] else x["p"], classifier._labels, x["crop"], x["ok"], r)
        if top and top[0]["label"] != x["truth"]:
            mistakes[(x["truth"], top[0]["label"])] += 1
    res = {"model": classifier._meta.get("version"), "rule": r, "photos": len(rows),
           **{g: e[g] for g in ("all", "tomato_potato", "new_crops")},
           "per_class": {k: v for k, v in sorted(e.items()) if "___" in k},
           "top_mistakes": [{"truth": t, "predicted": p, "count": c} for (t, p), c in mistakes.most_common(10)]}
    Path(out).write_text(json.dumps(res, indent=1))
    for g in ("tomato_potato", "new_crops", "all"):
        print(f"{g:<14} {json.dumps(e.get(g))}")


if __name__ == "__main__":
    {"choose": choose, "test": test}[sys.argv[1]](*sys.argv[2:])
