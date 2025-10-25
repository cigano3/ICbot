from __future__ import annotations

import io
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps, ImageFilter

try:  # optional import; tests can mock
    import pytesseract  # type: ignore
except Exception:  # pragma: no cover
    pytesseract = None  # type: ignore

try:
    import cv2  # type: ignore
except Exception:  # pragma: no cover
    cv2 = None  # type: ignore


@dataclass(slots=True)
class SensorConfig:
    hp_region: Tuple[int, int, int, int] | None = None
    mana_region: Tuple[int, int, int, int] | None = None
    position_region: Tuple[int, int, int, int] | None = None
    battle_region: Tuple[int, int, int, int] | None = None
    scale: float = 1.0
    fps: int = 1
    thresholds_delta_percent: int = 2
    ocr_lang: str = "eng"
    hp_threshold: Optional[float] = None  # hue tolerance degrees (OpenCV scale approx)
    mana_threshold: Optional[float] = None


def preprocess_for_ocr(img: Image.Image) -> Image.Image:
    gray = ImageOps.grayscale(img)
    # simple contrast/threshold pipeline
    gray = ImageOps.autocontrast(gray)
    gray = gray.filter(ImageFilter.MedianFilter(size=3))
    return gray


def ocr_digits(img: Image.Image, lang: str = "eng") -> Optional[int]:
    if pytesseract is None:
        return None
    text = pytesseract.image_to_string(img, lang=lang, config="--psm 7 digits")  # type: ignore
    digits = "".join(ch for ch in text if ch.isdigit())
    return int(digits) if digits else None


def template_match(source: np.ndarray, tmpl: np.ndarray, method: int | None = None) -> float:
    if cv2 is None:
        return 0.0
    if method is None:
        method = cv2.TM_CCOEFF_NORMED  # type: ignore
    res = cv2.matchTemplate(source, tmpl, method)  # type: ignore
    _, max_val, _, _ = cv2.minMaxLoc(res)  # type: ignore
    return float(max_val)


def build_status_payload(
    hp_percent: Optional[int],
    mana_percent: Optional[int],
    position: Optional[Dict[str, int]] = None,
    target: Optional[Dict[str, Any]] = None,
    client_fps: Optional[int] = None,
    confidence: Optional[float] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "hp_percent": int(hp_percent) if hp_percent is not None else None,
        "mana_percent": int(mana_percent) if mana_percent is not None else None,
        "position": position or None,
        "target": target or None,
        "client_fps": int(client_fps) if client_fps is not None else None,
        "confidence": float(confidence) if confidence is not None else None,
        "timestamp": int(time.time()),
    }
    return payload


def capture_region_mss(region: Tuple[int, int, int, int]) -> Optional[Image.Image]:
    try:
        import mss  # type: ignore
    except Exception:  # pragma: no cover
        return None
    x, y, w, h = region
    with mss.mss() as sct:  # type: ignore
        bbox = {"left": x, "top": y, "width": w, "height": h}
        raw = sct.grab(bbox)  # type: ignore
        img = Image.frombytes("RGB", raw.size, raw.rgb)  # type: ignore
        return img


def compute_bar_percentage(
    img: Image.Image,
    channel: str = "red",
    hue_tolerance: Optional[float] = None,
    s_min: int = 50,
    v_min: int = 50,
) -> Optional[float]:
    """Estimate filled ratio of a horizontal bar using HSV color thresholding.

    - Converts the subimage to HSV (OpenCV scale H in [0..179]).
    - Builds a mask of "active" pixels by hue range:
      - red: H near 0 (wrap) with tolerance (default ~10 if not provided)
      - blue: H near ~120 with tolerance (default ~10 if not provided)
    - Requires S >= s_min and V >= v_min to avoid counting dark/gray pixels.
    - Computes active columns (>=50% active pixels in the column) over total width.
      Returns fraction in [0.0, 1.0].

    Falls back to simple mean-channel heuristic if OpenCV is unavailable.
    Returns None if image is empty or invalid.
    """
    arr = np.asarray(img)
    if arr.size == 0:
        return None
    h, w = arr.shape[0], arr.shape[1]
    if w <= 0 or h <= 0:
        return None
    if cv2 is None:
        # Fallback: approximate by channel mean
        ch_idx = 0 if channel == "red" else 2 if channel == "blue" else 1
        ch = arr[..., ch_idx].astype(np.float32)
        ratio = float(ch.mean() / 255.0)
        return max(0.0, min(1.0, ratio))

    # Convert RGB -> BGR -> HSV
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)  # type: ignore
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)  # type: ignore
    H = hsv[..., 0]
    S = hsv[..., 1]
    V = hsv[..., 2]

    tol = int(hue_tolerance) if hue_tolerance is not None else 10
    s_min_val = int(s_min)
    v_min_val = int(v_min)

    # Build hue masks
    if channel == "red":
        # Red wraps around 0: combine two ranges [0, tol] and [180-tol, 179]
        lower1 = (H <= tol)
        lower2 = (H >= (180 - tol))
        hue_mask = (lower1 | lower2)
    else:
        # Blue/purple ~ 120 in OpenCV H scale (180 == 360 deg)
        center = 120
        hue_mask = (H >= (center - tol)) & (H <= (center + tol))

    sat_mask = S >= s_min_val
    val_mask = V >= v_min_val
    mask = hue_mask & sat_mask & val_mask

    # Fallback: if HSV mask found nothing, try simple RGB thresholds per channel.
    if not mask.any():
        R = arr[..., 0]
        G = arr[..., 1]
        B = arr[..., 2]
        if channel == "red":
            # Consider either convention (R could be at index 0 or 2 in synthetic data)
            mask_rgb = ((R >= 200) & (G <= 30) & (B <= 30)) | ((B >= 200) & (G <= 30) & (R <= 30))
        else:
            # blue: B high, R and G low; also consider swapped convention
            mask_rgb = ((B >= 200) & (R <= 30) & (G <= 30)) | ((R >= 200) & (B <= 30) & (G <= 30))
        mask = mask_rgb

    # Count columns with majority active pixels
    col_active = (mask.sum(axis=0) >= (h * 0.5)).astype(np.uint8)
    filled_cols = int(col_active.sum())
    ratio = filled_cols / float(w)
    return max(0.0, min(1.0, ratio))


def ocr_coords(img: Image.Image, lang: str = "eng") -> Optional[Dict[str, int]]:
    if pytesseract is None:
        return None
    text = pytesseract.image_to_string(preprocess_for_ocr(img), lang=lang)  # type: ignore
    import re

    m = re.search(r"(\d+)\D+(\d+)\D+(\d+)", text)
    if not m:
        return None
    x, y, z = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return {"x": x, "y": y, "z": z}


def changed_since(last: Dict[str, Any], current: Dict[str, Any], keys: Tuple[str, ...]) -> bool:
    for k in keys:
        if last.get(k) != current.get(k):
            return True
    return False


def build_status_from_regions(
    config: SensorConfig,
    grabber: Callable[[Tuple[int, int, int, int]], Optional[Image.Image]] = capture_region_mss,
    ocr_digits_fn: Callable[[Image.Image, str], Optional[int]] = ocr_digits,
    ocr_coords_fn: Callable[[Image.Image, str], Optional[Dict[str, int]]] = ocr_coords,
    hp_channel: str = "red",
    mana_channel: str = "blue",
) -> Dict[str, Any]:
    hp_val: Optional[int] = None
    mana_val: Optional[int] = None
    pos_val: Optional[Dict[str, int]] = None
    if config.hp_region:
        img = grabber(config.hp_region)
        if img is not None:
            frac = compute_bar_percentage(img, hp_channel, hue_tolerance=(config.hp_threshold or None))
            if frac is not None:
                hp_val = int(round(frac * 100))
    if config.mana_region:
        img = grabber(config.mana_region)
        if img is not None:
            frac = compute_bar_percentage(img, mana_channel, hue_tolerance=(config.mana_threshold or None))
            if frac is not None:
                mana_val = int(round(frac * 100))
    if config.position_region:
        img = grabber(config.position_region)
        if img is not None:
            pos_val = ocr_coords_fn(img, config.ocr_lang)
    return build_status_payload(hp_val, mana_val, pos_val, None, config.fps, None)


