#!/usr/bin/env python3
"""Process Muse Threadrow raw images into transparent cropped masters and web WebP.

Rack v1 is stored in raw/ only (wrong hole count) and is not processed or catalogued.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

# Reuse the Handhoard helpers (same directory).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import (  # noqa: E402
    MAX_WEB_BYTES,
    crop_alpha,
    defringe_white,
    remove_white_bg,
    save_png,
    save_webp_under_budget,
    write_image_pair,
    isolate_icon,
    _center_on_square,
    composite_preview,
)

ROOT = Path("/workspace/game-assets")
RAW = ROOT / "raw" / "threadrow"
OUT = ROOT / "assets"
WORK = Path("/tmp/ga-work-threadrow")


def ensure_dirs() -> None:
    for p in [WORK, OUT / "pieces", OUT / "backgrounds", OUT / "icons"]:
        p.mkdir(parents=True, exist_ok=True)


def load_rgb(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGB"))


def punch_center_hole(rgba: np.ndarray) -> np.ndarray:
    """If the bead still has a solid white hole, punch it transparent so a rod can show through."""
    h, w = rgba.shape[:2]
    a = rgba[..., 3]
    rgb = rgba[..., :3].astype(np.float32)
    # Work in the inner 40% box (the hole is in the middle of the donut).
    y0, y1 = int(h * 0.30), int(h * 0.70)
    x0, x1 = int(w * 0.30), int(w * 0.70)
    crop = rgb[y0:y1, x0:x1]
    acrop = a[y0:y1, x0:x1]
    # Already mostly transparent in the middle? Then rembg already punched it.
    mid_a = acrop[acrop.shape[0] // 2 - 8 : acrop.shape[0] // 2 + 8, acrop.shape[1] // 2 - 8 : acrop.shape[1] // 2 + 8]
    if mid_a.size and float(mid_a.mean()) < 40:
        return rgba
    # Find near-white, already-opaque pixels in the inner box.
    lum = crop.mean(axis=2)
    sat = crop.max(axis=2) - crop.min(axis=2)
    white = (lum > 230) & (sat < 18) & (acrop > 40)
    if white.sum() < 80:
        return rgba
    # Largest central component = the hole.
    n, labels, stats, cents = cv2.connectedComponentsWithStats(white.astype(np.uint8), 8)
    best = None
    ch, cw = acrop.shape
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        cx, cy = cents[i]
        d = (cx - cw / 2) ** 2 + (cy - ch / 2) ** 2
        if area < 80:
            continue
        if best is None or d < best[0]:
            best = (d, i, area)
    if best is None:
        return rgba
    _, idx, area = best
    hole = (labels == idx).astype(np.uint8)
    # Slightly expand and feather so the hole edge is clean.
    r_est = max(3, int(round(np.sqrt(area / np.pi))))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, r_est // 3 * 2 + 1),) * 2)
    hole = cv2.dilate(hole, k, iterations=1)
    # Feather
    dist = cv2.distanceTransform((1 - hole).astype(np.uint8), cv2.DIST_L2, 3)
    feather = np.clip(dist / 2.0, 0, 1)
    alpha = acrop.astype(np.float32)
    alpha = alpha * feather
    out = rgba.copy()
    out[y0:y1, x0:x1, 3] = np.round(alpha).astype(np.uint8)
    return out


def crop_background(rgb: np.ndarray, inset: float = 0.18) -> tuple[np.ndarray, dict]:
    """Crop the torn-fiber border, keeping a 9:16 paper centre."""
    h, w = rgb.shape[:2]
    # Measure a tighter inset if the fiber is thicker on one side, but stay 9:16
    # and never crop into the mostly-flat centre.
    mx = int(round(w * inset))
    my = int(round(h * inset))
    # Snap to exact 9:16 after the crop.
    x0, y0, x1, y1 = mx, my, w - mx, h - my
    cw, ch = x1 - x0, y1 - y0
    target_h = int(round(cw * 16 / 9))
    if target_h <= ch:
        extra = ch - target_h
        y0 += extra // 2
        y1 = y0 + target_h
    else:
        target_w = int(round(ch * 9 / 16))
        extra = cw - target_w
        x0 += extra // 2
        x1 = x0 + target_w
    crop = rgb[y0:y1, x0:x1]
    meta = {
        "cropFromRaw": {"x0": int(x0), "y0": int(y0), "x1": int(x1), "y1": int(y1),
                        "rawWidth": int(w), "rawHeight": int(h), "inset": inset},
        "reason": "trimmed torn-fiber border; kept 9:16 paper centre",
        "width": int(crop.shape[1]),
        "height": int(crop.shape[0]),
    }
    return crop, meta


def process_bead(rgb: np.ndarray, session, punch_hole: bool, side: int = 640) -> tuple[np.ndarray, dict]:
    rgba = remove_white_bg(rgb, session)
    rgba = defringe_white(rgba)
    if punch_hole:
        rgba = punch_center_hole(rgba)
        # Defringe again around the new hole edge
        rgba = defringe_white(rgba)
    cropped, box = crop_alpha(rgba, pad=10, threshold=8)
    # Keep a little even margin so the highlight/shadow is not clipped, but fill most of the square.
    square = _center_on_square(cropped, side)
    meta = {"cropFromRaw": {"x0": box[0], "y0": box[1], "x1": box[2], "y1": box[3],
                            "rawWidth": int(rgb.shape[1]), "rawHeight": int(rgb.shape[0])},
            "masterSide": side, "holePunched": bool(punch_hole)}
    return square, meta


def main() -> None:
    ensure_dirs()
    print("loading rembg session…")
    session = new_session("u2net")

    # ---- beads ----
    for stem, punch in (("bead-a", True), ("bead-b", False)):
        rgb = load_rgb(RAW / f"{stem}.webp")
        rgba, meta = process_bead(rgb, session, punch_hole=punch, side=640)
        pair = write_image_pair(OUT / "pieces" / f"threadrow-{stem}", rgba, opaque=False)
        Image.fromarray(rgba, "RGBA").save(WORK / f"{stem}.png")
        composite_preview(rgba, WORK / f"preview-{stem}.png")
        # also a tight (no-square-pad) preview
        (WORK / f"{stem}.meta.json").write_text(json.dumps(meta, indent=2) + "\n")
        # attach file sizes into a sidecar the caller can inspect
        print(f"{stem}: master {rgba.shape[1]}x{rgba.shape[0]}  png={pair['master'].get('bytes')} webp={pair['web'].get('bytes')}  hole={meta['holePunched']}")

    # ---- background ----
    bg = load_rgb(RAW / "background.webp")
    # Try 0.16 first: leave a hint of the fiber frame but drop the torn edges.
    cropped, bmeta = crop_background(bg, inset=0.16)
    # Also write comparison crops for review
    for ins in (0.12, 0.16, 0.20, 0.24):
        c, _ = crop_background(bg, inset=ins)
        Image.fromarray(c, "RGB").resize((270, 480), Image.Resampling.LANCZOS).save(WORK / f"bg-crop-{ins:.2f}.png")
    pair = write_image_pair(OUT / "backgrounds" / "threadrow-background", cropped, opaque=True)
    Image.fromarray(cropped, "RGB").save(WORK / "background.png")
    (WORK / "background.meta.json").write_text(json.dumps(bmeta, indent=2) + "\n")
    (OUT / "backgrounds" / "threadrow-background.meta.json").write_text(json.dumps(bmeta, indent=2) + "\n")
    print(f"background: {cropped.shape[1]}x{cropped.shape[0]}  png={pair['master'].get('bytes')} webp={pair['web'].get('bytes')} inset={bmeta['cropFromRaw']['inset']}")

    # ---- icon ----
    ic = load_rgb(RAW / "icon.webp")
    cropped_ic, imeta = isolate_icon(ic)
    pair = write_image_pair(OUT / "icons" / "threadrow-icon", cropped_ic, opaque=False)
    Image.fromarray(cropped_ic, "RGBA").save(WORK / "icon.png")
    composite_preview(cropped_ic, WORK / "preview-icon.png")
    (WORK / "icon.meta.json").write_text(json.dumps({k: (int(v) if isinstance(v, (np.integer, float)) and k != "box" else v)
                                                     for k, v in imeta.items()}, indent=2, default=int) + "\n")
    print(f"icon: {cropped_ic.shape[1]}x{cropped_ic.shape[0]}  png={pair['master'].get('bytes')} webp={pair['web'].get('bytes')}")
    print("done. previews in", WORK)


if __name__ == "__main__":
    main()
