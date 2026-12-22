"""Build a training folder of lab photos (PlantVillage) plus part of the PlantDoc
field photos, and keep the rest of the field photos for testing.

    python ml/make_field_split.py PLANTVILLAGE_DIR PLANTDOC_DIR OUT_DIR

Writes OUT_DIR/train/<class>/ (lab photos linked, field photos resized to 512 px
and repeated --repeat times so they are not swamped by the lab photos) and
OUT_DIR/field_test/<PlantDoc folder>/ (field photos the model must never see).
Exact duplicate photos are removed first so one photo cannot be on both sides."""
import hashlib
import os
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).parent))
from test_on_field_photos import MAP  # noqa: E402


def main(pv, pd, out, test_share=0.4, repeat=3, seed=0):
    pv, pd, out = Path(pv), Path(pd), Path(out)
    if out.exists():
        shutil.rmtree(out)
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
    rng = random.Random(seed)
    n_train = n_test = 0
    for folder, files in by_class.items():
        rng.shuffle(files)
        k = round(len(files) * test_share)
        for i, f in enumerate(files):
            if i < k:
                d = out / "field_test" / "test" / folder
                d.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, d / f"{i:04d}{f.suffix.lower()}")
                n_test += 1
            else:
                d = out / "train" / MAP[folder]
                d.mkdir(parents=True, exist_ok=True)
                img = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
                img.thumbnail((512, 512))
                for r in range(repeat):
                    img.save(d / f"plantdoc_{i:04d}_{r}.jpg", quality=92)
                n_train += 1
    for c in sorted(p for p in pv.iterdir() if p.is_dir()):
        d = out / "train" / c.name
        d.mkdir(parents=True, exist_ok=True)
        for f in c.iterdir():
            os.link(f, d / f.name)
    print(f"field photos: {n_train} for training (x{repeat}), {n_test} kept for testing")


if __name__ == "__main__":
    main(*sys.argv[1:4])
