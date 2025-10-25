#!/usr/bin/env python
# capabilities: ["status_probe"]

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, Dict, Optional, Tuple

from PIL import Image

try:
    import mss  # type: ignore
except Exception:  # pragma: no cover
    mss = None  # type: ignore

from bot.plugin_api import PluginHandlers, PluginRuntime
from plugins.screen_sensor_utils import (
    SensorConfig,
    preprocess_for_ocr,
    ocr_digits,
    build_status_payload,
    build_status_from_regions,
)


runtime: PluginRuntime
CONFIG: SensorConfig = SensorConfig()
LAST_SENT: Dict[str, Any] = {}
LICENSE_OK: bool = True
LICENSE_KEY: Optional[str] = None


def load_sensor_config() -> Optional[Dict[str, Dict[str, Any]]]:
    """Load screen sensor configuration (new and legacy formats).

    New format (preferred):

    [regions.hp]
    x1=...
    y1=...
    x2=...
    y2=...
    threshold=...

    [regions.mana]
    ...

    [regions.coords]
    ...

    Legacy fallback: arrays under [regions] like HP=[l,t,w,h], Mana=[...], Position=[...].
    Returns a standardized dict with keys 'hp', 'mana', 'coords'. Each maps to
    a dict containing x1,y1,x2,y2 and optional threshold/ocr/lang fields.
    Logs warnings when sections are missing. If file missing, returns None.
    """
    cfg_path = os.path.join(os.path.dirname(__file__), "screen_sensor_plugin", "config.toml")
    if not os.path.exists(cfg_path):
        return None
    try:
        import tomli  # type: ignore

        with open(cfg_path, "rb") as f:
            data = tomli.load(f)
    except Exception:
        return None

    std: Dict[str, Dict[str, Any]] = {}
    regions = data.get("regions")
    # Preferred nested sections
    if isinstance(regions, dict) and (
        isinstance(regions.get("hp"), dict)
        or isinstance(regions.get("mana"), dict)
        or isinstance(regions.get("coords"), dict)
    ):
        for key in ("hp", "mana", "coords"):
            section = regions.get(key)
            if isinstance(section, dict):
                entry: Dict[str, Any] = {
                    "x1": int(section.get("x1", 0)),
                    "y1": int(section.get("y1", 0)),
                    "x2": int(section.get("x2", 0)),
                    "y2": int(section.get("y2", 0)),
                }
                if "threshold" in section:
                    entry["threshold"] = float(section.get("threshold"))
                if key == "coords":
                    entry["ocr"] = bool(section.get("ocr", True))
                    if "lang" in section:
                        entry["lang"] = str(section.get("lang"))
                std[key] = entry
            else:
                sys.stderr.write(f"[screen_sensor] warning: missing regions.{key}\n")
                asyncio.get_event_loop().run_in_executor(None, sys.stderr.flush)
        return std

    # Legacy fallback: flat arrays under [regions]
    if isinstance(regions, dict):
        # Expect arrays [l,t,w,h]
        legacy_map = {
            "hp": regions.get("HP") or regions.get("hp"),
            "mana": regions.get("Mana") or regions.get("mana"),
            "coords": regions.get("Position") or regions.get("position") or regions.get("coords"),
        }
        for key, arr in legacy_map.items():
            if isinstance(arr, (list, tuple)) and len(arr) == 4:
                l, t, w, h = [int(x) for x in arr]
                std[key] = {"x1": l, "y1": t, "x2": l + w, "y2": t + h}
            else:
                sys.stderr.write(f"[screen_sensor] warning: missing legacy region {key}\n")
                asyncio.get_event_loop().run_in_executor(None, sys.stderr.flush)
        return std if std else None

    # No recognizable regions
    return None


def _load_config() -> None:
    std = load_sensor_config()
    if std is None:
        sys.stderr.write("[screen_sensor] missing or unreadable config.toml - run calibrate_region.py\n")
        asyncio.get_event_loop().run_in_executor(None, sys.stderr.flush)
        return
    # Map standardized dict -> SensorConfig rectangles (l,t,w,h)
    def to_rect(section: Optional[Dict[str, Any]]) -> Optional[Tuple[int, int, int, int]]:
        if not section:
            return None
        x1, y1, x2, y2 = int(section.get("x1", 0)), int(section.get("y1", 0)), int(section.get("x2", 0)), int(section.get("y2", 0))
        return (x1, y1, max(0, x2 - x1), max(0, y2 - y1))

    CONFIG.hp_region = to_rect(std.get("hp"))
    CONFIG.mana_region = to_rect(std.get("mana"))
    CONFIG.position_region = to_rect(std.get("coords"))
    # Core settings remain optional
    cfg_path = os.path.join(os.path.dirname(__file__), "screen_sensor_plugin", "config.toml")
    try:
        import tomli  # type: ignore

        with open(cfg_path, "rb") as f:
            data = tomli.load(f)
        core = data.get("core", {})
        CONFIG.fps = int(core.get("fps", CONFIG.fps))
        CONFIG.ocr_lang = str(core.get("ocr_lang", CONFIG.ocr_lang))
        CONFIG.thresholds_delta_percent = int(
            core.get("thresholds_delta_percent", CONFIG.thresholds_delta_percent)
        )
    except Exception:
        pass


async def _capture_region(region: Tuple[int, int, int, int]) -> Optional[Image.Image]:
    if mss is None:
        return None
    x, y, w, h = region
    with mss.mss() as sct:  # type: ignore
        bbox = {"left": x, "top": y, "width": w, "height": h}
        raw = sct.grab(bbox)  # type: ignore
        img = Image.frombytes("RGB", raw.size, raw.rgb)  # type: ignore
        return img


def _significant_change(key: str, value: Any, delta_threshold: int) -> bool:
    prev = LAST_SENT.get(key)
    if prev is None:
        return True
    if isinstance(value, int) and isinstance(prev, int):
        return abs(value - prev) >= delta_threshold
    return value != prev


async def on_start() -> None:
    _load_config()
    global LICENSE_KEY
    LICENSE_KEY = os.getenv("BOT_LICENSE_KEY")
    if LICENSE_KEY:
        masked = LICENSE_KEY[:4] + "****"
        sys.stderr.write(f"[screen_sensor] license_key={masked}\n")
        await asyncio.get_event_loop().run_in_executor(None, sys.stderr.flush)


async def on_tick() -> None:
    # Build payload from configured regions; robust to missing config
    payload = build_status_from_regions(CONFIG)

    # Debounce: only send if significant change or after 5s since last
    now = time.time()
    must_send = False
    for key in ("hp_percent", "mana_percent", "position"):
        if payload.get(key) is not None and _significant_change(
            key, int(payload[key]) if key != "position" else payload[key], CONFIG.thresholds_delta_percent
        ):
            must_send = True
    last_ts = LAST_SENT.get("_ts")
    if last_ts is None or (now - float(last_ts)) >= 5.0:
        must_send = True

    if must_send:
        LAST_SENT["hp_percent"] = payload.get("hp_percent")
        LAST_SENT["mana_percent"] = payload.get("mana_percent")
        LAST_SENT["_ts"] = now
        await runtime.send({"type": "event", "name": "status", "payload": payload})


async def on_stop() -> None:
    pass


handlers = PluginHandlers(
    on_start=on_start,
    on_tick=on_tick,
    on_stop=on_stop,
)


async def main() -> None:
    global runtime
    runtime = PluginRuntime(handlers)
    await runtime.run()


if __name__ == "__main__":
    asyncio.run(main())


