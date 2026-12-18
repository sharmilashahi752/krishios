"""Krishi Vision inference.

The model is a MobileNetV3 (or any image classifier) exported as TorchScript to
ml_models/disease_model.pt, with its class names in ml_models/labels.json
(see ml/train_disease_model.py). PyTorch is optional: without it, or without
the model file, photos are still stored and checked for quality, and the
result says the model is not installed instead of guessing.

A result is only "confident" when the top class is above the threshold, clearly
ahead of the second class, matches the crop the farmer selected, and the photo
passed the quality checks. Otherwise the farmer is told to inspect further.
"""
import io
import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from django.conf import settings
from PIL import Image, ImageOps

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

_lock = threading.Lock()
_model = None
_labels: list[str] | None = None
_meta: dict = {}
_load_error: str | None = None


def model_dir() -> Path:
    return Path(getattr(settings, "VISION_MODEL_DIR", settings.BASE_DIR / "ml_models"))


def _load():
    global _model, _labels, _meta, _load_error
    if _model is not None or _load_error is not None:
        return
    with _lock:
        if _model is not None or _load_error is not None:
            return
        path, labels = model_dir() / "disease_model.pt", model_dir() / "labels.json"
        if not path.exists() or not labels.exists():
            _load_error = "No trained model found in ml_models/ (disease_model.pt and labels.json)."
            return
        try:
            import torch  # noqa: WPS433 (optional dependency)
        except ImportError:
            _load_error = "PyTorch is not installed. Run: pip install -r requirements-ai.txt"
            return
        try:
            m = torch.jit.load(str(path), map_location="cpu")
            m.eval()
            data = json.loads(labels.read_text(encoding="utf-8"))
            _labels = data["classes"] if isinstance(data, dict) else list(data)
            _meta = data if isinstance(data, dict) else {}
            _model = m
        except Exception as e:  # corrupted file etc.
            _load_error = f"Model could not be loaded: {e}"


def reset():
    """Forget the loaded model (used by tests and after uploading a new model)."""
    global _model, _labels, _meta, _load_error
    _model, _labels, _meta, _load_error = None, None, {}, None


def status():
    _load()
    return {
        "available": _model is not None,
        "error": _load_error,
        "classes": len(_labels or []),
        "version": _meta.get("version", "custom") if _model is not None else None,
        "threshold": settings.VISION_CONFIDENCE_THRESHOLD,
    }


def quality_checks(img: Image.Image) -> dict:
    """Cheap checks that catch photos the model should not be trusted on."""
    w, h = img.size
    gray = np.asarray(img.convert("L").resize((256, 256)), dtype=np.float32)
    brightness = float(gray.mean())
    # Variance of a Laplacian filter: low = blurry.
    lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:])
    sharpness = float(lap.var())
    # Leaf tissue: green, yellow or brown pixels with some colour. A diseased leaf
    # can be mostly brown or yellow, so counting only green pixels would wrongly
    # call a badly infected leaf "not visible". Grey, white or black backgrounds
    # have little saturation and are not counted. PIL hue runs 0-255 (0 = red).
    hsv = np.asarray(img.convert("RGB").resize((128, 128)).convert("HSV"), dtype=np.float32)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    green_share = float(((hue >= 10) & (hue <= 125) & (sat >= 45) & (val >= 35)).mean())
    warnings = []
    if min(w, h) < 160:
        warnings.append("The photo is very small. Take it closer, at full resolution.")
    if brightness < 45:
        warnings.append("The photo is too dark. Take it in daylight.")
    elif brightness > 225:
        warnings.append("The photo is over-exposed. Avoid direct sun or flash.")
    if sharpness < 40:
        warnings.append("The photo looks blurry. Hold the phone steady and tap to focus on the leaf.")
    if green_share < 0.08:
        warnings.append("Little leaf area is visible. Fill the frame with one affected leaf.")
    return {"width": w, "height": h, "brightness": round(brightness, 1), "sharpness": round(sharpness, 1),
            "leaf_share": round(green_share, 3), "warnings": warnings, "ok": not warnings}


def _preprocess(img: Image.Image) -> np.ndarray:
    img = img.convert("RGB")
    s = 256 / min(img.size)
    img = img.resize((max(224, round(img.width * s)), max(224, round(img.height * s))), Image.BILINEAR)
    left, top = (img.width - 224) // 2, (img.height - 224) // 2
    img = img.crop((left, top, left + 224, top + 224))
    arr = (np.asarray(img, dtype=np.float32) / 255.0 - MEAN) / STD
    return arr.transpose(2, 0, 1)[None]


def crop_of(label: str) -> str:
    """'Tomato___Early_blight' -> 'tomato'."""
    return label.split("___")[0].split("_")[0].strip().lower()


@dataclass
class Prediction:
    status: str
    label: str = ""
    confidence: float | None = None
    top_k: list = field(default_factory=list)
    quality: dict = field(default_factory=dict)
    reasons: list = field(default_factory=list)
    model_version: str = ""


def predict(image_bytes: bytes, crop_name: str | None = None, k: int = 3) -> Prediction:
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes)))
        img.load()
    except Exception:
        return Prediction(status="failed", reasons=["The file is not a readable image."])
    q = quality_checks(img)
    _load()
    if _model is None:
        return Prediction(status="no_model", quality=q, reasons=[_load_error or "Model not available."])

    import torch

    with torch.no_grad():
        logits = _model(torch.from_numpy(_preprocess(img)))
        probs = torch.softmax(logits, dim=1)[0].numpy()
    order = np.argsort(-probs)[:k]
    top = [{"label": _labels[i], "confidence": float(probs[i])} for i in order]
    best = top[0]
    reasons = []
    threshold = settings.VISION_CONFIDENCE_THRESHOLD
    if best["confidence"] < threshold:
        reasons.append(f"The model is only {best['confidence']:.0%} sure (needs {threshold:.0%}).")
    if len(top) > 1 and best["confidence"] - top[1]["confidence"] < settings.VISION_MIN_MARGIN:
        reasons.append("Two diagnoses are almost equally likely.")
    if crop_name and crop_of(best["label"]) != crop_name.strip().lower():
        reasons.append(f"The model thinks this is {crop_of(best['label'])}, but you selected {crop_name}.")
    if not q["ok"]:
        reasons.append("The photo quality is poor.")
    return Prediction(
        status="uncertain" if reasons else "confident",
        label=best["label"], confidence=best["confidence"], top_k=top, quality=q, reasons=reasons,
        model_version=str(_meta.get("version", "custom")),
    )
