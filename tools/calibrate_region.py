from __future__ import annotations

import os
import sys
from typing import Tuple

import ctypes


def _get_cursor_pos() -> Tuple[int, int]:
    class POINT(ctypes.Structure):  # type: ignore
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    pt = POINT()  # type: ignore
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))  # type: ignore[attr-defined]
    return int(pt.x), int(pt.y)


def pick_region(name: str) -> Tuple[int, int, int, int]:
    print(f"[calibrate] Move mouse to TOP-LEFT of {name} and press ENTER")
    input()
    x1, y1 = _get_cursor_pos()
    print(f"[calibrate] Move mouse to BOTTOM-RIGHT of {name} and press ENTER")
    input()
    x2, y2 = _get_cursor_pos()
    return int(x1), int(y1), int(x2), int(y2)


def _confirm_overwrite(path: str) -> bool:
    if not os.path.exists(path):
        return True
    print(f"Config already exists at {path} — overwrite? (s/n) [n]")
    resp = input().strip().lower()
    return resp == "s"


def _write_toml(cfg_path: str, hp: Tuple[int, int, int, int], mana: Tuple[int, int, int, int], coords: Tuple[int, int, int, int] | None) -> None:
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write("[core]\n")
        f.write("fps = 1\n")
        f.write("ocr_lang = \"eng\"\n")
        f.write("thresholds_delta_percent = 2\n\n")
        f.write("[regions.hp]\n")
        f.write(f"x1 = {hp[0]}\n")
        f.write(f"y1 = {hp[1]}\n")
        f.write(f"x2 = {hp[2]}\n")
        f.write(f"y2 = {hp[3]}\n")
        f.write("threshold = 0.6\n")
        f.write("ocr = false\n\n")
        f.write("[regions.mana]\n")
        f.write(f"x1 = {mana[0]}\n")
        f.write(f"y1 = {mana[1]}\n")
        f.write(f"x2 = {mana[2]}\n")
        f.write(f"y2 = {mana[3]}\n")
        f.write("threshold = 0.6\n")
        f.write("ocr = false\n\n")
        if coords:
            f.write("[regions.coords]\n")
            f.write(f"x1 = {coords[0]}\n")
            f.write(f"y1 = {coords[1]}\n")
            f.write(f"x2 = {coords[2]}\n")
            f.write(f"y2 = {coords[3]}\n")
            f.write("ocr = true\n")
            f.write("lang = \"eng\"\n")


def main() -> None:
    base_dir = os.path.dirname(__file__)
    plugin_dir = os.path.abspath(os.path.join(base_dir, "..", "plugins", "screen_sensor_plugin"))
    os.makedirs(plugin_dir, exist_ok=True)
    cfg_path = os.path.join(plugin_dir, "config.toml")

    print("Calibrate HP bar region")
    hp = pick_region("hp_bar")
    print("Calibrate MANA bar region")
    mana = pick_region("mana_bar")
    print("Calibrate COORDS area (optional). Press ENTER to skip.")
    coords: Tuple[int, int, int, int] | None
    try:
        # If user just presses ENTER twice, it will likely repeat same point; allow Ctrl+C to skip
        coords = pick_region("coords_area")
    except Exception:
        coords = None

    if not _confirm_overwrite(cfg_path):
        print("Not overwriting existing file. Exiting.")
        return

    _write_toml(cfg_path, hp, mana, coords)
    print(f"Saved calibration to {cfg_path}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)


