"""Image quality gate for manual sewer review. Thresholds are declared a priori (no sewer imagery was used to set
them); an image that fails any check is ABSTAIN_QUALITY and must not be used as a basis for a finding."""
from __future__ import annotations

import base64
import binascii
import io

import numpy as np
from PIL import Image, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 40_000_000
THRESHOLDS = {"min_side_px": 64, "min_brightness": 25.0, "max_brightness": 230.0, "min_contrast": 12.0,
              "min_sharpness": 20.0}
NOTE = "Declared thresholds, not calibrated on sewer imagery. Human review required."


class QualityInputError(ValueError):
    pass


def _decode(image_base64: str) -> Image.Image:
    data = image_base64.split(",", 1)[1] if image_base64.startswith("data:") else image_base64
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise QualityInputError("image_base64 is not valid base64") from e
    if not raw:
        raise QualityInputError("empty image")
    if len(raw) > MAX_BYTES:
        raise QualityInputError(f"image larger than {MAX_BYTES // (1024 * 1024)} MB")
    try:
        img = Image.open(io.BytesIO(raw))
        if img.width * img.height > MAX_PIXELS:
            raise QualityInputError("image has too many pixels")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise QualityInputError("not a readable image") from e
    return img


def assess(image_base64: str) -> dict:
    img = _decode(image_base64)
    w, h = img.size
    g = img.convert("L")
    g.thumbnail((512, 512))
    a = np.asarray(g, dtype=float)
    lap = (a[1:-1, :-2] + a[1:-1, 2:] + a[:-2, 1:-1] + a[2:, 1:-1] - 4 * a[1:-1, 1:-1]) if min(a.shape) >= 3 else np.zeros(1)
    m = {"width_px": w, "height_px": h, "brightness": round(float(a.mean()), 2), "contrast": round(float(a.std()), 2),
         "sharpness": round(float(lap.var()), 2)}
    t, reasons = THRESHOLDS, []
    if min(w, h) < t["min_side_px"]:
        reasons.append(f"image too small ({w}x{h} px)")
    if m["brightness"] < t["min_brightness"]:
        reasons.append("too dark")
    if m["brightness"] > t["max_brightness"]:
        reasons.append("over-exposed")
    if m["contrast"] < t["min_contrast"]:
        reasons.append("too little contrast")
    if m["sharpness"] < t["min_sharpness"]:
        reasons.append("blurred")
    return {"status": "ABSTAIN_QUALITY" if reasons else "OK", "image_quality": "abstain_quality" if reasons else "ok",
            "reasons": reasons, "metrics": m, "thresholds": t, "note": NOTE}
