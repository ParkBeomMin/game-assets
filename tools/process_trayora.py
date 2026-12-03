#!/usr/bin/env python3
"""Process Muse Trayora raw images: 8x8 board + 7 blocks + cell + background + icon."""
from __future__ import annotations
import json, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from rembg import new_session

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import (
    remove_white_bg, defringe_white, crop_alpha, write_image_pair,
    composite_preview, isolate_icon, _center_on_square,
)

ROOT = Path("/workspace/game-assets")
RAW = ROOT / "raw" / "trayora"
OUT = ROOT / "assets"
WORK = Path("/tmp/ga-work-trayora")
COLORS = ["red", "gold", "green", "sky", "violet", "magenta", "cyan"]


def load_rgb(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGB"))


def detect_grid(rgba: np.ndarray, n: int = 8) -> dict:
    h, w = rgba.shape[:2]
    a = rgba[..., 3]
    rgb = rgba[..., :3].astype(np.float32)
    lum = rgb.mean(2)
    # inner recesses are lighter grey-blue than the navy frame
    opaque = a > 128
    # find the board body
    ys, xs = np.where(opaque)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    # Recesses: mid-lum, not the dark navy frame
    rec = opaque & (lum > 90) & (lum < 175)
    # morphological close to fill rounded cells
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    rec_u = cv2.morphologyEx(rec.astype(np.uint8) * 255, cv2.MORPH_OPEN, k)
    # horizontal / vertical profiles of recesses
    # Use a tighter interior
    pad = 8
    band = rec_u[y0 + pad:y1 - pad, x0 + pad:x1 - pad]
    colp = band.sum(0).astype(np.float64)
    rowp = band.sum(1).astype(np.float64)
    # smooth
    def smooth(v, win):
        k = np.ones(win) / win
        return np.convolve(v, k, mode="same")
    cs, rs = smooth(colp, max(3, w // 200)), smooth(rowp, max(3, h // 200))
    # find n peaks in a periodic way: split into n equal parts by clustering 1D
    def n_centers(profile, offset, n):
        # threshold mid
        thr = profile.max() * 0.35
        mask = profile > thr
        # connected runs
        runs = []
        i = 0
        while i < len(mask):
            if mask[i]:
                j = i
                while j < len(mask) and mask[j]:
                    j += 1
                seg = profile[i:j]
                if j - i > 4:
                    cx = i + float(np.average(np.arange(j - i), weights=seg + 1e-6))
                    runs.append((cx, j - i, float(seg.sum())))
                i = j
            else:
                i += 1
        if len(runs) >= n:
            # pick n largest by mass, sort by position
            runs = sorted(runs, key=lambda r: -r[2])[:n]
            runs = sorted(runs, key=lambda r: r[0])
        elif len(runs) < n:
            # fall back to even split of the span of detections or of the body
            lo, hi = (runs[0][0], runs[-1][0]) if runs else (0, len(profile) - 1)
            step = (hi - lo) / max(1, n - 1) if len(runs) != 1 else len(profile) / n
            if not runs:
                lo, hi = 0, len(profile) - 1
                step = (hi - lo) / n
                return [offset + lo + (i + 0.5) * step for i in range(n)]
            # interpolate missing? just even from first to last if we have at least 2
            if len(runs) >= 2:
                lo, hi = runs[0][0], runs[-1][0]
                return [offset + lo + i * (hi - lo) / (n - 1) for i in range(n)]
        return [offset + r[0] for r in runs]

    cxs = n_centers(cs, x0 + pad, n)
    cys = n_centers(rs, y0 + pad, n)
    # pitch
    pitch_x = float(np.mean(np.diff(cxs))) if n > 1 else w / n
    pitch_y = float(np.mean(np.diff(cys))) if n > 1 else h / n
    cells = []
    for r in range(n):
        for c in range(n):
            cells.append({"id": f"r{r}c{c}", "r": r, "c": c, "cx": cxs[c] / w, "cy": cys[r] / h})
    meta = {
        "width": int(w), "height": int(h), "aspect": w / h, "rows": n, "cols": n,
        "pitchX": pitch_x / w, "pitchY": pitch_y / h,
        "origin": {"cx": cxs[0] / w, "cy": cys[0] / h},
        "cells": cells,
        "note": "cx, cy are 0-1 on the cropped master. r0c0 is the top-left cell.",
    }
    return meta, cxs, cys, pitch_x, pitch_y


def split_blocks(rgba: np.ndarray) -> list[tuple[str, np.ndarray]]:
    a = rgba[..., 3]
    mask = (a > 12).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
    n, lab, st, cents = cv2.connectedComponentsWithStats(mask, 8)
    comps = []
    for i in range(1, n):
        area = int(st[i, cv2.CC_STAT_AREA])
        if area < 500:
            continue
        x, y, ww, hh = (int(st[i, cv2.CC_STAT_LEFT]), int(st[i, cv2.CC_STAT_TOP]),
                         int(st[i, cv2.CC_STAT_WIDTH]), int(st[i, cv2.CC_STAT_HEIGHT]))
        pad = 6
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(rgba.shape[1], x + ww + pad), min(rgba.shape[0], y + hh + pad)
        crop = rgba[y0:y1, x0:x1].copy()
        # keep only this component
        local = (lab[y0:y1, x0:x1] == i).astype(np.uint8) * 255
        local = cv2.dilate(local, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        crop[..., 3] = np.minimum(crop[..., 3], local)
        comps.append((cents[i][0], crop))
    comps.sort(key=lambda t: t[0])
    if len(comps) != 7:
        raise RuntimeError(f"expected 7 blocks, found {len(comps)}")
    out = []
    for name, (_, crop) in zip(COLORS, comps):
        # square with margin
        cropped, _ = crop_alpha(crop, pad=6, threshold=8)
        sq = _center_on_square(cropped, 512)
        out.append((name, sq))
    return out


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    for p in [OUT / "boards", OUT / "pieces", OUT / "backgrounds", OUT / "icons"]:
        p.mkdir(parents=True, exist_ok=True)
    print("loading rembg session…")
    session = new_session("u2net")

    # board
    rgb = load_rgb(RAW / "board.webp")
    rgba = defringe_white(remove_white_bg(rgb, session))
    cropped, box = crop_alpha(rgba, pad=10, threshold=8)
    meta, cxs, cys, px, py = detect_grid(cropped, 8)
    meta["cropFromRaw"] = {"x0": int(box[0]), "y0": int(box[1]), "x1": int(box[2]), "y1": int(box[3]),
                           "rawWidth": int(rgb.shape[1]), "rawHeight": int(rgb.shape[0])}
    pair = write_image_pair(OUT / "boards" / "trayora-board", cropped, opaque=False)
    (OUT / "boards" / "trayora-board.meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    Image.fromarray(cropped).save(WORK / "board.png")
    # overlay
    vis = cropped[..., :3].copy()
    h, w = cropped.shape[:2]
    for cx, cy in ((cxs[c], cys[r]) for r in range(8) for c in range(8)):
        cv2.circle(vis, (int(cx), int(cy)), int(min(px, py) * 0.35), (255, 80, 40), 2)
    Image.fromarray(vis).resize((800, 800), Image.Resampling.LANCZOS).save("/tmp/tray-preview/board-grid.png")
    print("board", cropped.shape, pair["web"]["bytes"], "pitch", px, py, "n cells", len(meta["cells"]))

    # blocks
    brgb = load_rgb(RAW / "blocks.webp")
    brgba = defringe_white(remove_white_bg(brgb, session))
    Image.fromarray(brgba).save(WORK / "blocks-sheet.png")
    blocks = split_blocks(brgba)
    preview = Image.new("RGBA", (512 * 7, 512), (0, 0, 0, 0))
    for i, (name, sq) in enumerate(blocks):
        pair = write_image_pair(OUT / "pieces" / f"trayora-block-{name}", sq, opaque=False)
        Image.fromarray(sq).save(WORK / f"block-{name}.png")
        composite_preview(sq, WORK / f"preview-block-{name}.png")
        preview.paste(Image.fromarray(sq), (i * 512, 0))
        print("block", name, sq.shape, pair["web"]["bytes"])
    preview.resize((840, 120), Image.Resampling.LANCZOS).save("/tmp/tray-preview/blocks-split.png")

    # cell
    crgb = load_rgb(RAW / "cell.webp")
    crgba = defringe_white(remove_white_bg(crgb, session))
    cc, _ = crop_alpha(crgba, pad=8, threshold=8)
    cs = _center_on_square(cc, 512)
    pair = write_image_pair(OUT / "pieces" / "trayora-cell", cs, opaque=False)
    Image.fromarray(cs).save(WORK / "cell.png")
    composite_preview(cs, WORK / "preview-cell.png")
    Image.fromarray(cs).resize((400, 400), Image.Resampling.LANCZOS).save("/tmp/tray-preview/cell-proc.png")
    print("cell", cs.shape, pair["web"]["bytes"])

    # background (already 9:16, keep)
    bg = load_rgb(RAW / "background.webp")
    pair = write_image_pair(OUT / "backgrounds" / "trayora-background", bg, opaque=True)
    print("background", bg.shape, pair["web"]["bytes"])

    # icon
    ic = load_rgb(RAW / "icon.webp")
    cropped_ic, _ = isolate_icon(ic)
    pair = write_image_pair(OUT / "icons" / "trayora-icon", cropped_ic, opaque=False)
    Image.fromarray(cropped_ic).save(WORK / "icon.png")
    composite_preview(cropped_ic, WORK / "preview-icon.png")
    Image.fromarray(cropped_ic).resize((500, 500), Image.Resampling.LANCZOS).save("/tmp/tray-preview/icon-proc.png")
    print("icon", cropped_ic.shape, pair["web"]["bytes"])
    print("done")


if __name__ == "__main__":
    main()
