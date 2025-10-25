from __future__ import annotations

import os
from pathlib import Path

import pytest

import tools.calibrate_region as cal


def test_write_toml(tmp_path, monkeypatch):
    cfg = tmp_path / "config.toml"

    # Patch confirm overwrite to True
    monkeypatch.setattr(cal, "_confirm_overwrite", lambda p: True)
    # Patch pick_region to deterministic coords
    seq = [(10, 20, 110, 40), (15, 60, 115, 80), (200, 300, 260, 320)]
    it = iter(seq)
    monkeypatch.setattr(cal, "pick_region", lambda name: next(it))

    # Run main with patched paths
    base_dir = Path(cal.__file__).parent
    plugin_dir = tmp_path / "plugins" / "screen_sensor_plugin"
    os.makedirs(plugin_dir, exist_ok=True)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))

    # Patch paths inside module
    monkeypatch.setattr(os.path, "dirname", lambda _: str(base_dir))
    monkeypatch.setattr(os.path, "abspath", lambda p: str(plugin_dir))
    monkeypatch.setattr(os.path, "join", lambda *a: str(cfg))

    cal._write_toml(str(cfg), (10, 20, 110, 40), (15, 60, 115, 80), (200, 300, 260, 320))
    text = cfg.read_text(encoding="utf-8")
    assert "[regions.hp]" in text and "[regions.mana]" in text
    assert "[regions.coords]" in text
    assert "threshold = 0.6" in text

