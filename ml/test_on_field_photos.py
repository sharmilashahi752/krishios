"""Test the installed disease model on PlantDoc field photos.

PlantDoc (Singh et al. 2020, CC BY 4.0, github.com/pratikkayal/PlantDoc-Dataset)
has leaf photos taken in fields and gardens, unlike the PlantVillage lab photos
the model was trained on. The model never saw any PlantDoc photo, so both its
train and test folders are used.

    cd backend
    .venv/Scripts/python.exe ../ml/test_on_field_photos.py D:/path/to/PlantDoc-Dataset [MODEL_DIR] [OUT.json]

MODEL_DIR defaults to backend/ml_models (the installed model).

Each photo goes through the same check as the app (classifier.predict), with the
crop given, so the result also shows how often the app would answer "confident".
"""
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from vision import classifier  # noqa: E402

# PlantDoc folder -> model class. Spider mites is left out: the model has no such class.
MAP = {
    "Potato leaf early blight": "Potato___Early_blight",
    "Potato leaf late blight": "Potato___Late_blight",
    "Tomato Early blight leaf": "Tomato___Early_blight",
    "Tomato Septoria leaf spot": "Tomato___Septoria_leaf_spot",
    "Tomato leaf bacterial spot": "Tomato___Bacterial_spot",
    "Tomato leaf late blight": "Tomato___Late_blight",
    "Tomato leaf mosaic virus": "Tomato___Tomato_mosaic_virus",
    "Tomato leaf yellow virus": "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "Tomato leaf": "Tomato___healthy",
    "Tomato mold leaf": "Tomato___Leaf_Mold",
}


def main(root, model_dir=None, out_name="field_photo_results.json"):
    root = Path(root)
    if model_dir:
        from django.conf import settings
        settings.VISION_MODEL_DIR = Path(model_dir)
        classifier.reset()
    rows = []
    for split in ("train", "test"):
        for folder, label in MAP.items():
            d = root / split / folder
            for f in sorted(d.glob("*")) if d.exists() else []:
                if f.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                    continue
                p = classifier.predict(f.read_bytes(), crop_name=label.split("___")[0])
                if p.status == "failed":
                    continue
                rows.append({"file": f"{split}/{folder}/{f.name}", "truth": label, "pred": p.label,
                             "confidence": p.confidence, "status": p.status, "photo_ok": p.quality.get("ok")})
    if not rows:
        sys.exit("No photos found. Is the path right, and is the model installed?")
    n = len(rows)
    right = [r for r in rows if r["pred"] == r["truth"]]
    conf = [r for r in rows if r["status"] == "confident"]
    per = defaultdict(lambda: [0, 0])
    for r in rows:
        per[r["truth"]][1] += 1
        per[r["truth"]][0] += r["pred"] == r["truth"]
    mistakes = Counter((r["truth"], r["pred"]) for r in rows if r["pred"] != r["truth"])
    summary = {
        "photos": n, "model": classifier.status()["version"],
        "accuracy": len(right) / n,
        "confident_share": len(conf) / n,
        "accuracy_when_confident": (sum(r["pred"] == r["truth"] for r in conf) / len(conf)) if conf else None,
        "crop_right": sum(r["pred"].split("___")[0] == r["truth"].split("___")[0] for r in rows) / n,
        "per_class": {k: {"photos": v[1], "right": v[0], "accuracy": v[0] / v[1]} for k, v in sorted(per.items())},
        "top_mistakes": [{"truth": t, "predicted": p, "count": c} for (t, p), c in mistakes.most_common(10)],
    }
    out = Path(__file__).with_name(out_name)
    out.write_text(json.dumps({"summary": summary, "photos": rows}, indent=1))
    print(json.dumps(summary, indent=1))
    print("Saved", out)


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["PlantDoc-Dataset"]))
