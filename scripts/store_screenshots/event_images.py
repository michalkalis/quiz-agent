"""Compose the In-App Event card (1920x1080) and details image (1080x1920) for "Play together over the
holidays" (#265 — version 1.4 to the App Store) from the raw 1.4 captures of render.py's pipeline.

Usage: python3 scripts/store_screenshots/event_images.py <raw_dir> [--locales en,sk,cs]
Reads <raw_dir>/<locale>/{home,together}-light.png (StoreScreenshotCaptureTests) and writes
apps/ios-app/Hangs/fastlane/app_event/together/<locale>/{card,details}.png, flattened without alpha.

Two real screens per language: Home with the Together button and the host's lobby with the QR code
and the players. No caption, logo or event name in the picture: the App Store lays the event name and
description over the lower part of both images (Apple: avoid text and logos in event media), so the
Together button and the QR code sit in the upper part. Flat cobalt page, ink phone bezels (visual-style.md).
"""

from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image
from render import ROOT, chrome_bin, with_island

OUT = ROOT / "apps/ios-app/Hangs/fastlane/app_event/together"
BG, INK = "#2C45F5", "#111216"  # Palette.cobalt, Palette.ink (Theme.swift)

# Per image: canvas size and each phone as (scene, left, top, screen width); later phones sit on top.
LAYOUTS = {
    "card": ((1920, 1080), [("home", 380, -950, 560), ("together", 1020, 70, 560)]),
    "details": ((1080, 1920), [("home", 400, -1082, 640), ("together", 60, 440, 640)]),
}


def phone(shot: Path, left: int, top: int, width: int) -> str:
    bezel = round(width * 0.035)
    radius = round(width * 0.135)
    return (f'<img src="{shot.as_uri()}" style="position:absolute; left:{left}px; top:{top}px; width:{width}px; '
            f'border-radius:{radius}px; outline:{bezel}px solid {INK}; outline-offset:0">')


def render(size: tuple[int, int], phones: list[tuple[Path, int, int, int]], out: Path) -> None:
    w, h = size
    body = "".join(phone(*p) for p in phones)
    doc = (f'<!doctype html><html><head><meta charset="utf-8"><style>html, body {{ margin: 0; width: {w}px; height: {h}px; '
           f'overflow: hidden; background: {BG}; }}</style></head><body>{body}</body></html>')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        src, png = Path(tmp) / "event.html", Path(tmp) / "event.png"
        src.write_text(doc)
        subprocess.run([chrome_bin(), "--hide-scrollbars", "--force-device-scale-factor=1", "--allow-file-access-from-files",
                        f"--window-size={w},{h}", f"--screenshot={png}", src.as_uri()], check=True, capture_output=True)
        Image.open(png).convert("RGB").crop((0, 0, w, h)).save(out, optimize=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw_dir", type=Path)
    ap.add_argument("--locales", default="en,sk,cs")
    args = ap.parse_args()
    island_dir = Path(tempfile.mkdtemp())
    for loc in args.locales.split(","):
        shots = {s: with_island(args.raw_dir / loc / f"{s}-light.png", island_dir) for s in ("home", "together")}
        for name, (size, layout) in LAYOUTS.items():
            out = OUT / loc / f"{name}.png"
            render(size, [(shots[s], x, y, w) for s, x, y, w in layout], out)
            print(out)


if __name__ == "__main__":
    main()
