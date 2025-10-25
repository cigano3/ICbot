from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from plugins.screen_sensor_utils import (
    preprocess_for_ocr,
    ocr_digits,
    build_status_payload,
    compute_bar_percentage,
)


@pytest.mark.parametrize("digits", ["100", "87", "42"]) 
def test_ocr_digits_basic(monkeypatch, digits):
    # Create synthetic image with digits using PIL
    img = Image.new("L", (60, 20), color=255)
    # Skipping actual draw to avoid font dependency; patch pytesseract image_to_string
    monkeypatch.setattr(
        "plugins.screen_sensor_utils.pytesseract.image_to_string",
        lambda *a, **k: digits,
        raising=False,
    )
    val = ocr_digits(img, "eng")
    assert val == int(digits)


def test_build_status_payload_minimal():
    p = build_status_payload(72, 45, {"x": 1, "y": 2, "z": 3}, None, 30, 0.9)
    assert p["hp_percent"] == 72 and p["mana_percent"] == 45
    assert p["position"]["z"] == 3
    assert p["client_fps"] == 30
    assert p["confidence"] == 0.9
    assert isinstance(p["timestamp"], int)


def test_compute_bar_percentage_synthetic():
    # Synthetic red-filled bar (full) and nearly empty
    from PIL import Image
    import numpy as np

    # full red bar 100x10
    full = np.zeros((10, 100, 3), dtype=np.uint8)
    full[..., 0] = 0   # B
    full[..., 1] = 0   # G
    full[..., 2] = 255 # R
    full_img = Image.fromarray(full, mode="RGB")
    frac_full = compute_bar_percentage(full_img, channel="red", hue_tolerance=10)
    assert frac_full is not None and 0.8 <= frac_full <= 1.0

    # nearly empty: only first 10 columns red
    empty = np.zeros((10, 100, 3), dtype=np.uint8)
    empty[..., :] = 0
    empty[:, :10, 2] = 255
    empty_img = Image.fromarray(empty, mode="RGB")
    frac_empty = compute_bar_percentage(empty_img, channel="red", hue_tolerance=10)
    assert frac_empty is not None and 0.05 <= frac_empty <= 0.2


