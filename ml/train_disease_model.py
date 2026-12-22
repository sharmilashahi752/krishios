"""Train the Krishi Vision leaf disease classifier.

Transfer learning with MobileNetV3-Large (ImageNet weights) on a folder of
leaf photos, one sub-folder per class, named like the disease library labels:

    data/
      Tomato___Early_blight/      *.jpg
      Tomato___Late_blight/       *.jpg
      Tomato___healthy/           *.jpg
      Potato___Late_blight/       *.jpg
      ...

PlantVillage (Kaggle: "abdallahalidev/plantvillage-dataset", colour folder)
already uses this naming for tomato and potato. Add field photos from PlantDoc
or your own farms for cucumber, cabbage and cauliflower using the labels in
the disease library.

Outputs, copied into backend/ml_models/ for the Django app:
    disease_model.pt   TorchScript model (includes temperature scaling)
    labels.json        class names, version, metrics, calibration temperature
    metrics.json       per-class precision/recall/F1 and confusion matrix

Run on Google Colab or Kaggle with a GPU (about 15–30 minutes):
    pip install torch torchvision scikit-learn
    python train_disease_model.py --data data --out out --epochs 12
"""
import argparse
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Subset, WeightedRandomSampler
from torchvision import datasets, models, transforms

# Keep the downloaded ImageNet weights next to this script, not in the user folder.
os.environ.setdefault("TORCH_HOME", str(Path(__file__).resolve().parent / ".torch"))

MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]


def parse():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True, help="Folder with one sub-folder per class")
    p.add_argument("--out", default="out")
    p.add_argument("--include", default="", help="Comma-separated crop prefixes to keep, e.g. Tomato,Potato")
    p.add_argument("--epochs", type=int, default=12)
    p.add_argument("--freeze-epochs", type=int, default=3, help="Epochs training only the new head")
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--val", type=float, default=0.15)
    p.add_argument("--test", type=float, default=0.10)
    p.add_argument("--max-per-class", type=int, default=0, help="Cap images per class (0 = all)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--version", default=time.strftime("mnv3-%Y%m%d"))
    p.add_argument("--resume", action="store_true", help="Continue from OUT/checkpoint.pt (saved after every epoch)")
    return p.parse_args()


def stratified_split(targets, val, test, cap, seed):
    rng = random.Random(seed)
    by_class = {}
    for i, t in enumerate(targets):
        by_class.setdefault(t, []).append(i)
    tr, va, te = [], [], []
    for idx in by_class.values():
        rng.shuffle(idx)
        if cap:
            idx = idx[:cap]
        n_te, n_va = int(len(idx) * test), int(len(idx) * val)
        te += idx[:n_te]
        va += idx[n_te:n_te + n_va]
        tr += idx[n_te + n_va:]
    return tr, va, te


class Calibrated(nn.Module):
    """Divides logits by a fitted temperature so softmax confidences are honest."""

    def __init__(self, model, temperature):
        super().__init__()
        self.model = model
        self.register_buffer("t", torch.tensor([temperature]))

    def forward(self, x):
        return self.model(x) / self.t


def fit_temperature(logits, labels):
    t = torch.ones(1, requires_grad=True)
    opt = torch.optim.LBFGS([t], lr=0.05, max_iter=200)
    nll = nn.CrossEntropyLoss()

    def step():
        opt.zero_grad()
        loss = nll(logits / t.clamp(min=0.05), labels)
        loss.backward()
        return loss

    opt.step(step)
    return float(t.clamp(min=0.05).item())


@torch.no_grad()
def predict(model, loader, device):
    model.eval()
    out, ys = [], []
    for x, y in loader:
        out.append(model(x.to(device)).float().cpu())
        ys.append(y)
    return torch.cat(out), torch.cat(ys)


def main():
    a = parse()
    torch.manual_seed(a.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print("Device:", device)

    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.6, 1.0)),
        transforms.RandomHorizontalFlip(), transforms.RandomVerticalFlip(),
        transforms.RandomRotation(20),
        transforms.ColorJitter(0.3, 0.3, 0.3, 0.03),  # field light varies a lot
        transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize(256), transforms.CenterCrop(224), transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])

    base = datasets.ImageFolder(a.data)
    keep = [p.strip().lower() for p in a.include.split(",") if p.strip()]
    classes = [c for c in base.classes if not keep or c.split("___")[0].lower() in keep]
    keep_idx = {base.class_to_idx[c] for c in classes}
    samples = [(p, t) for p, t in base.samples if t in keep_idx]
    remap = {base.class_to_idx[c]: i for i, c in enumerate(classes)}
    samples = [(p, remap[t]) for p, t in samples]
    targets = [t for _, t in samples]
    print(f"{len(classes)} classes, {len(samples)} images")
    for c, n in sorted(Counter(targets).items()):
        print(f"  {classes[c]:<50} {n}")

    def ds(tf):
        d = datasets.ImageFolder(a.data, transform=tf)
        d.samples, d.targets, d.classes = samples, targets, classes
        d.imgs = samples
        return d

    tr, va, te = stratified_split(targets, a.val, a.test, a.max_per_class, a.seed)
    train_ds, val_ds, test_ds = Subset(ds(train_tf), tr), Subset(ds(eval_tf), va), Subset(ds(eval_tf), te)

    # Balance classes so rare diseases are not ignored.
    counts = Counter(targets[i] for i in tr)
    weights = [1.0 / counts[targets[i]] for i in tr]
    sampler = WeightedRandomSampler(weights, num_samples=len(tr), replacement=True)
    kw = dict(batch_size=a.batch, num_workers=2, pin_memory=device == "cuda")
    train_dl = DataLoader(train_ds, sampler=sampler, **kw)
    val_dl, test_dl = DataLoader(val_ds, **kw), DataLoader(test_ds, **kw)

    model = models.mobilenet_v3_large(weights=models.MobileNet_V3_Large_Weights.IMAGENET1K_V2)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, len(classes))
    model.to(device)
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.05)
    scaler = torch.amp.GradScaler(enabled=device == "cuda")

    best, best_state, start = -1.0, None, 0
    ckpt = Path(a.out) / "checkpoint.pt"
    saved = torch.load(ckpt, map_location=device, weights_only=False) if a.resume and ckpt.exists() else None
    if saved:
        model.load_state_dict(saved["model"])
        best, best_state, start = saved["best"], saved["best_state"], saved["epoch"] + 1
        print(f"Resuming after epoch {start}")
    for epoch in range(start, a.epochs):
        frozen = epoch < a.freeze_epochs
        for p in model.features.parameters():
            p.requires_grad = not frozen
        if epoch in (0, a.freeze_epochs) or epoch == start:
            params = [p for p in model.parameters() if p.requires_grad]
            lr = a.lr if frozen else a.lr / 10
            opt = torch.optim.AdamW(params, lr=lr, weight_decay=1e-4)
            sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, (a.freeze_epochs if frozen else a.epochs - a.freeze_epochs)))
            if saved and epoch == start and epoch not in (0, a.freeze_epochs):
                opt.load_state_dict(saved["opt"])
                sched.load_state_dict(saved["sched"])
        model.train()
        t0, total, correct, running = time.time(), 0, 0, 0.0
        for x, y in train_dl:
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            with torch.autocast(device_type=device, enabled=device == "cuda"):
                out = model(x)
                loss = loss_fn(out, y)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            running += loss.item() * len(y)
            total += len(y)
            correct += (out.argmax(1) == y).sum().item()
        sched.step()
        vl, vy = predict(model, val_dl, device)
        vacc = (vl.argmax(1) == vy).float().mean().item()
        print(f"epoch {epoch + 1}/{a.epochs} {'(head only) ' if frozen else ''}loss {running / total:.3f} "
              f"train acc {correct / total:.3f} val acc {vacc:.3f} ({time.time() - t0:.0f}s)")
        if vacc > best:
            best, best_state = vacc, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        # A laptop may sleep or lose power during a long CPU run: keep every epoch.
        ckpt.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"epoch": epoch, "model": model.state_dict(), "opt": opt.state_dict(), "sched": sched.state_dict(),
                    "best": best, "best_state": best_state}, ckpt)

    model.load_state_dict(best_state)
    vl, vy = predict(model, val_dl, device)
    temperature = fit_temperature(vl, vy)
    print(f"Calibration temperature: {temperature:.3f}")

    tl, ty = predict(model, test_dl, device)
    probs = torch.softmax(tl / temperature, 1)
    pred, conf = probs.argmax(1), probs.max(1).values
    acc = (pred == ty).float().mean().item()
    print(f"Test accuracy: {acc:.4f} on {len(ty)} images")

    # How the confidence threshold trades coverage for accuracy (helps pick VISION_CONFIDENCE_THRESHOLD).
    thresholds = []
    for th in (0.5, 0.6, 0.7, 0.8, 0.9):
        m = conf >= th
        thresholds.append({"threshold": th, "coverage": m.float().mean().item(),
                           "accuracy_when_confident": (pred[m] == ty[m]).float().mean().item() if m.any() else None})
        print(f"  threshold {th:.1f}: answers {thresholds[-1]['coverage']:.1%} of photos, "
              f"accuracy {thresholds[-1]['accuracy_when_confident'] or 0:.2%}")

    from sklearn.metrics import classification_report, confusion_matrix

    report = classification_report(ty, pred, target_names=classes, output_dict=True, zero_division=0)
    cm = confusion_matrix(ty, pred).tolist()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    final = Calibrated(model.cpu().eval(), temperature).eval()
    scripted = torch.jit.trace(final, torch.randn(1, 3, 224, 224))
    scripted.save(str(out / "disease_model.pt"))
    meta = {"classes": classes, "version": a.version, "architecture": "mobilenet_v3_large", "input_size": 224,
            "mean": MEAN, "std": STD, "temperature": temperature, "test_accuracy": acc, "val_accuracy": best,
            "images": len(samples), "thresholds": thresholds}
    (out / "labels.json").write_text(json.dumps(meta, indent=2))
    (out / "metrics.json").write_text(json.dumps({"report": report, "confusion_matrix": cm, "classes": classes}, indent=2))
    print(f"Saved to {out}/. Copy disease_model.pt and labels.json into backend/ml_models/.")


if __name__ == "__main__":
    main()
