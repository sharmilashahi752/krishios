"""Build the training data for the 5-crop disease model, with three separate parts:

    train/<class>/  photos the model learns from
    cal/<class>/    field photos kept aside ONLY to choose the "not sure" rule
    test/<class>/   field photos used once, at the end, to report the result

    python ml/make_dataset_v3.py PV_DIR PLANTDOC_DIR CABBAGE_ZIP PLD_DIR OUT_DIR

Sources (all CC BY 4.0):
  - PlantVillage tomato and potato lab photos (PV_DIR, one folder per class)
  - PlantDoc field photos of tomato and potato (Singh et al. 2020). The same 40%
    as before stays the test set (make_field_split.py, seed 0), so results compare
    with the earlier models. A quarter of the other 60% becomes the "cal" set.
  - Cabbage: "Image dataset of Cabbage Crop diseases", Sunyani Technical University,
    Mendeley Data doi:10.17632/sjmgzhwrxv.1 (only the original photos, not the
    augmented copies), copy at huggingface.co/datasets/Arko007/cabbage-disease-detection-v2
  - Cauliflower and cucumber: Rashid et al. 2024, "Plant Leaf Freshness and Disease
    Detection Dataset From Bangladesh", Mendeley Data doi:10.17632/n67gctmjyj.3,
    copy at huggingface.co/datasets/Project-AgML/plant_leaf_disease_classification
    (PLD_DIR holds its two parquet files; needs pyarrow)

Exact and near-duplicate photos (same 8x8 difference hash) are grouped, and a
group always goes to one part only, so no photo is in two parts.
"""
import hashlib
import io
import os
import random
import shutil
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
from test_on_field_photos import MAP  # noqa: E402

CABBAGE = {  # folder in ORIGINAL_ALL_COMBINE_CABBAGE_DISEASES -> class
    "Cabbage - Black_rot": "Cabbage___Black_rot",
    "Cabbage - Healthy": "Cabbage___healthy",
    "Cabbage downy mildew - Original": "Cabbage___Downy_mildew",
    "Cabbage_Altenaria_spot": "Cabbage___Alternaria_leaf_spot",
}
# (plant_type, label) names in the PLD parquet -> class
PLD = {
    ("Cauliflower", "Black Rot"): "Cauliflower___Black_rot",
    ("Cauliflower", "Downy mildew"): "Cauliflower___Downy_mildew",
    ("Cauliflower", "Downey mildew"): "Cauliflower___Downy_mildew",
    ("Cauliflower", "Fresh leaf"): "Cauliflower___healthy",
    ("Cucumber", "Anthracnose lesions"): "Cucumber___Anthracnose",
    ("Cucumber", "Anthracnose"): "Cucumber___Anthracnose",
    ("Cucumber", "Downy mildew"): "Cucumber___Downy_mildew",
    ("Cucumber", "Downey mildew"): "Cucumber___Downy_mildew",
    ("Cucumber", "Fresh leaf"): "Cucumber___healthy",
}
SHARES = (0.60, 0.15, 0.25)  # train, cal, test for the new crops


def dhash(img):
    g = img.convert("L").resize((9, 8))
    px = list(g.getdata())
    return sum(1 << i for i in range(64) if px[i // 8 * 9 + i % 8] > px[i // 8 * 9 + i % 8 + 1])


def groups(items):
    """items: list of (key, bytes). Returns lists of keys; duplicates share a list."""
    by = {}
    for key, data in items:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        sig = (hashlib.md5(data).hexdigest(), dhash(img))
        by.setdefault(sig[1], []).append(key)
    return list(by.values())


def save(data, path):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((512, 512))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, quality=92)


def plantdoc(pd, out, report):
    """Same 60/40 split as make_field_split.py (seed 0), then a quarter of the 60% to cal."""
    seen, by_class = set(), defaultdict(list)
    for split in ("train", "test"):
        for folder in MAP:
            for f in sorted((pd / split / folder).glob("*")):
                try:
                    data = f.read_bytes()
                    Image.open(f).verify()
                except Exception:
                    continue
                h = hashlib.md5(data).hexdigest()
                if h not in seen:
                    seen.add(h)
                    by_class[folder].append(f)
    rng, rng_cal = random.Random(0), random.Random(1)
    for folder, files in by_class.items():
        rng.shuffle(files)
        k = round(len(files) * 0.4)
        test, rest = files[:k], files[k:]
        rng_cal.shuffle(rest)
        n_cal = round(len(rest) * 0.25)
        label = MAP[folder]
        for i, f in enumerate(test):
            d = out / "test" / label
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, d / f"plantdoc_{i:04d}{f.suffix.lower()}")
        for i, f in enumerate(rest):
            data = f.read_bytes()
            if i < n_cal:
                save(data, out / "cal" / label / f"plantdoc_{i:04d}.jpg")
            else:
                for r in range(3):  # field photos repeated so the lab photos do not swamp them
                    save(data, out / "train" / label / f"plantdoc_{i:04d}_{r}.jpg")
        report[label] = report.get(label, [0, 0, 0])
        report[label] = [report[label][0] + len(rest) - n_cal, report[label][1] + n_cal, report[label][2] + len(test)]


def split_new(by_class, out, report, prefix):
    rng = random.Random(2)
    for label, items in sorted(by_class.items()):
        gs = groups(items)
        rng.shuffle(gs)
        data = dict(items)
        n = sum(len(g) for g in gs)
        counts, part_of = [0, 0, 0], []
        for g in gs:  # fill test, then cal, then train, by photo count
            if counts[2] < SHARES[2] * n:
                p = 2
            elif counts[1] < SHARES[1] * n:
                p = 1
            else:
                p = 0
            counts[p] += len(g)
            part_of += [(k, p) for k in g]
        for i, (k, p) in enumerate(part_of):
            save(data[k], out / ("train", "cal", "test")[p] / label / f"{prefix}_{i:04d}.jpg")
        report[label] = counts


def main(pv, pd, cabbage_zip, pld_dir, out):
    pv, pd, pld_dir, out = Path(pv), Path(pd), Path(pld_dir), Path(out)
    if out.exists():
        shutil.rmtree(out)
    report = {}
    plantdoc(pd, out, report)

    z = zipfile.ZipFile(cabbage_zip)
    inner = next(n for n in z.namelist() if n.endswith("ORIGINAL_ALL_COMBINE_CABBAGE_DISEASES.zip"))
    iz = zipfile.ZipFile(io.BytesIO(z.read(inner)))
    cab = defaultdict(list)
    for n in iz.namelist():
        parts = n.split("/")
        if len(parts) >= 3 and parts[-2] in CABBAGE and not n.endswith("/"):
            cab[CABBAGE[parts[-2]]].append((n, iz.read(n)))
    split_new(cab, out, report, "cabbage")

    import pyarrow.parquet as pq

    pld = defaultdict(list)
    for f in sorted(pld_dir.glob("*.parquet")):
        meta = pq.read_schema(f).metadata[b"huggingface"]
        import json

        feats = json.loads(meta)["info"]["features"]
        names, plants = feats["label"]["names"], feats["plant_type"]["names"]
        t = pq.read_table(f)
        for i, (img, lab, pl) in enumerate(zip(t["image"].to_pylist(), t["label"].to_pylist(), t["plant_type"].to_pylist())):
            cls = PLD.get((plants[pl], names[lab]))
            if cls:
                pld[cls].append((f"{f.stem}_{i}", img["bytes"]))
    split_new(pld, out, report, "pld")

    for c in sorted(p for p in pv.iterdir() if p.is_dir()):
        d = out / "train" / c.name
        d.mkdir(parents=True, exist_ok=True)
        for f in c.iterdir():
            os.link(f, d / f.name)

    print(f"{'class':<38} {'train':>6} {'cal':>5} {'test':>5}   (field photos; PlantDoc train photos are repeated x3)")
    for k in sorted(report):
        print(f"{k:<38} {report[k][0]:>6} {report[k][1]:>5} {report[k][2]:>5}")


if __name__ == "__main__":
    main(*sys.argv[1:6])
