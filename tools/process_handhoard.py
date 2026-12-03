#!/usr/bin/env python3
"""Process Muse Handhoard raw images into transparent cropped masters, web WebP, and board metadata."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

ROOT = Path("/workspace/game-assets")
RAW = ROOT / "raw" / "handhoard"
OUT = ROOT / "assets"
WORK = Path("/tmp/ga-work")
MAX_WEB_BYTES = 300 * 1024

# Kalah ids from the south (bottom) player's view: pits travel counter-clockwise.
PIT_IDS_BOTTOM_LTR = [f"p{i}" for i in range(6)]  # p0..p5
PIT_IDS_TOP_LTR = [f"p{i}" for i in range(11, 5, -1)]  # p11..p6


def ensure_dirs() -> None:
    for p in [
        WORK,
        OUT / "boards",
        OUT / "pieces",
        OUT / "backgrounds",
        OUT / "icons",
    ]:
        p.mkdir(parents=True, exist_ok=True)


def load_rgb(path: Path) -> np.ndarray:
    im = Image.open(path).convert("RGB")
    return np.array(im)


def save_png(path: Path, rgba: np.ndarray) -> None:
    Image.fromarray(rgba, "RGBA").save(path, "PNG", optimize=True)


def save_webp_under_budget(path: Path, image: Image.Image, budget: int = MAX_WEB_BYTES, lossless: bool = False) -> int:
    if lossless:
        image.save(path, "WEBP", lossless=True, quality=100, method=6)
        size = path.stat().st_size
        if size <= budget:
            return size
        # fall through to lossy if lossless is too big
    lo, hi = 50, 95
    best_q = 80
    # binary search quality
    while lo <= hi:
        mid = (lo + hi) // 2
        image.save(path, "WEBP", quality=mid, method=6)
        size = path.stat().st_size
        if size <= budget:
            best_q = mid
            lo = mid + 1
        else:
            hi = mid - 1
    image.save(path, "WEBP", quality=best_q, method=6)
    # If still over budget, scale down
    size = path.stat().st_size
    if size > budget:
        img = image
        scale = 0.92
        while size > budget and min(img.size) > 256:
            w, h = img.size
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
            img.save(path, "WEBP", quality=85, method=6)
            size = path.stat().st_size
    return path.stat().st_size


def file_info(path: Path, transparent: bool | None = None) -> dict:
    im = Image.open(path)
    if transparent is None:
        transparent = im.mode in {"RGBA", "LA"} and (
            "A" in im.getbands() and np.array(im.getchannel("A")).min() < 255
        )
    return {
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "bytes": path.stat().st_size,
        "width": im.size[0],
        "height": im.size[1],
        "format": (im.format or path.suffix.lstrip(".")).lower(),
        "transparent": bool(transparent),
    }


def defringe_white(rgba: np.ndarray) -> np.ndarray:
    """Un-blend residual white fringe and drop near-white halos."""
    out = rgba.copy()
    rgb = out[..., :3].astype(np.float32)
    a = out[..., 3].astype(np.float32) / 255.0
    # Un-composite assumed white background for partial alpha
    partial = (a > 0.02) & (a < 0.999)
    unb = (rgb - 255.0 * (1.0 - a[..., None])) / np.maximum(a[..., None], 1e-4)
    unb = np.clip(unb, 0, 255)
    rgb[partial] = unb[partial]
    # Kill leftover pale halos
    luma = rgb.max(axis=2)
    pale = (luma >= 245) & (rgb.min(axis=2) >= 230)
    a = np.where(pale, np.minimum(a, (255.0 - luma) / 25.0), a)
    a = np.clip(a, 0, 1)
    # Fully transparent pixels go to zero RGB to avoid premultiply surprises
    rgb[a < 0.01] = 0
    a[a < 0.01] = 0
    out[..., :3] = rgb.astype(np.uint8)
    out[..., 3] = np.round(a * 255).astype(np.uint8)
    return out


def remove_white_bg(rgb: np.ndarray, session) -> np.ndarray:
    """rembg + white-studio cleanup for product shots on a plain white background."""
    pil = Image.fromarray(rgb, "RGB")
    cut = remove(
        pil,
        session=session,
        alpha_matting=True,
        alpha_matting_foreground_threshold=240,
        alpha_matting_background_threshold=10,
        alpha_matting_erode_size=8,
    )
    rgba = np.array(cut.convert("RGBA"))
    # Also key remaining near-white using the original image (studio is almost 255)
    orig = rgb.astype(np.int16)
    # distance from pure white
    dist = np.linalg.norm(orig.astype(np.float32) - 255.0, axis=2)
    # Soft key: 255,255,255 -> 0 alpha; keep anything clearly not white
    # Shadows under pebbles are light gray; drop very light shadows.
    key_a = np.clip((dist - 8.0) / 28.0, 0, 1)
    rem_a = rgba[..., 3].astype(np.float32) / 255.0
    # Intersection: must be kept by rembg AND not a white-key background
    a = np.minimum(rem_a, key_a)
    # Recover solid object pixels rembg may have slightly eaten, if far from white
    solid = dist > 40
    a = np.where(solid, np.maximum(a, rem_a), a)
    rgba[..., 3] = np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)
    return defringe_white(rgba)


def crop_alpha(rgba: np.ndarray, pad: int = 8, threshold: int = 8) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    a = rgba[..., 3]
    ys, xs = np.where(a > threshold)
    if len(xs) == 0:
        return rgba, (0, 0, rgba.shape[1], rgba.shape[0])
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0 = max(0, x0 - pad)
    y0 = max(0, y0 - pad)
    x1 = min(rgba.shape[1], x1 + pad)
    y1 = min(rgba.shape[0], y1 + pad)
    return rgba[y0:y1, x0:x1].copy(), (x0, y0, x1, y1)


def checkerboard(h: int, w: int, cell: int = 24) -> np.ndarray:
    yy, xx = np.indices((h, w))
    toggle = ((yy // cell) + (xx // cell)) % 2
    light = np.array([235, 235, 235], dtype=np.uint8)
    dark = np.array([200, 200, 200], dtype=np.uint8)
    out = np.empty((h, w, 3), dtype=np.uint8)
    out[:] = light
    out[toggle == 1] = dark
    return out


def composite_preview(rgba: np.ndarray, path: Path, max_side: int = 1400) -> None:
    h, w = rgba.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        img = Image.fromarray(rgba, "RGBA")
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        rgba = np.array(img)
        h, w = rgba.shape[:2]
    bg = checkerboard(h, w)
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    comp = (rgba[..., :3].astype(np.float32) * a + bg.astype(np.float32) * (1 - a)).astype(np.uint8)
    Image.fromarray(comp, "RGB").save(path, "PNG", optimize=True)


# ---------- board pits ----------

def detect_board_pockets(rgba: np.ndarray) -> dict:
    rgb = rgba[..., :3]
    a = rgba[..., 3]
    h, w = a.shape
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Only look inside the opaque board
    gray = np.where(a > 128, gray, 255)
    # Pits and stores are darker bowls
    blur = cv2.GaussianBlur(gray, (9, 9), 0)
    inv = 255 - blur
    inv = np.where(a > 128, inv, 0)

    # Estimate pit radius from board width
    ys, xs = np.where(a > 128)
    bw = int(xs.max() - xs.min())
    bh = int(ys.max() - ys.min())
    # 6 pits + 2 stores + gaps ≈ 10 pit-widths
    r_est = max(20, bw // 20)
    min_r = int(r_est * 0.7)
    max_r = int(r_est * 1.45)

    # Mask out the left/right store columns so elongated stores are not
    # mistaken for circular pits.
    ys_b, xs_b = np.where(a > 128)
    bx0, bx1 = int(xs_b.min()), int(xs_b.max())
    store_w = int((bx1 - bx0) * 0.135)
    inner = np.zeros((h, w), np.uint8)
    inner[:, bx0 + store_w : bx1 - store_w] = 255
    inner[a < 128] = 0
    inv = np.where(inner > 0, inv, 0).astype(np.uint8)

    circles = cv2.HoughCircles(
        inv,
        cv2.HOUGH_GRADIENT,
        dp=1.1,
        minDist=int(r_est * 1.55),
        param1=70,
        param2=14,
        minRadius=min_r,
        maxRadius=max_r,
    )
    found = []
    if circles is not None:
        for c in np.round(circles[0]).astype(int):
            cx, cy, r = int(c[0]), int(c[1]), int(c[2])
            if inner[min(h - 1, cy), min(w - 1, cx)] == 0:
                continue
            found.append((cx, cy, r))
    found = _dedup_circles(found, min_dist=int(r_est * 1.25))
    # Score by darkness in a disc and keep top 12
    scored = []
    for cx, cy, r in found:
        mask = _disk_mask(h, w, cx, cy, int(r * 0.7))
        if mask.sum() == 0:
            continue
        darkness = float((255 - gray)[mask].mean())
        scored.append((darkness, cx, cy, r))
    scored.sort(reverse=True)
    cands = [(cx, cy, r) for _, cx, cy, r in scored]
    if len(cands) < 8:
        raise RuntimeError(f"expected many pit candidates, found {len(cands)}")

    # 1-D 2-means on y, then keep the 6 most evenly spaced circles in each row.
    ys = np.array([p[1] for p in cands], dtype=float)
    c1, c2 = float(np.percentile(ys, 25)), float(np.percentile(ys, 75))
    for _ in range(8):
        d1, d2 = np.abs(ys - c1), np.abs(ys - c2)
        g1, g2 = ys[d1 <= d2], ys[d1 > d2]
        if len(g1) and len(g2):
            c1, c2 = float(g1.mean()), float(g2.mean())
    if c1 > c2:
        c1, c2 = c2, c1
    top = [p for p in cands if abs(p[1] - c1) <= abs(p[1] - c2)]
    bot = [p for p in cands if abs(p[1] - c1) > abs(p[1] - c2)]
    top = _pick_regular_row(top, 6)
    bot = _pick_regular_row(bot, 6)
    if len(top) < 6:
        top = _complete_row(top, bot, c1)
    if len(bot) < 6:
        bot = _complete_row(bot, top, c2)
    top.sort(key=lambda p: p[0])
    bot.sort(key=lambda p: p[0])
    if len(top) != 6 or len(bot) != 6:
        raise RuntimeError(f"could not split rows: top={len(top)} bot={len(bot)}")

    # Stores: elongated dark regions near left/right ends, outside pit circles
    pit_mask = np.zeros((h, w), np.uint8)
    for cx, cy, r in pits:
        cv2.circle(pit_mask, (cx, cy), int(r * 1.15), 255, -1)
    stores = _detect_stores(gray, a, pit_mask, top, bot)

    def nrm(cx, cy, r=None, rx=None, ry=None) -> dict:
        d = {
            "cx": round(cx / w, 6),
            "cy": round(cy / h, 6),
            "cx_px": int(cx),
            "cy_px": int(cy),
        }
        if r is not None:
            d["r"] = round(r / w, 6)  # radius relative to image width
            d["r_px"] = int(r)
        if rx is not None:
            d["rx"] = round(rx / w, 6)
            d["ry"] = round(ry / h, 6)
            d["rx_px"] = int(rx)
            d["ry_px"] = int(ry)
        return d

    pockets = []
    for i, (cx, cy, r) in enumerate(top):
        rec = {"id": PIT_IDS_TOP_LTR[i], "row": "top", "index": i, "kind": "pit", **nrm(cx, cy, r=r)}
        pockets.append(rec)
    for i, (cx, cy, r) in enumerate(bot):
        rec = {"id": PIT_IDS_BOTTOM_LTR[i], "row": "bottom", "index": i, "kind": "pit", **nrm(cx, cy, r=r)}
        pockets.append(rec)

    sl, sr = stores
    pockets.append(
        {
            "id": "store_north",
            "alias": "store_left",
            "row": "left",
            "kind": "store",
            **nrm(sl["cx"], sl["cy"], r=min(sl["rx"], sl["ry"]), rx=sl["rx"], ry=sl["ry"]),
        }
    )
    pockets.append(
        {
            "id": "store_south",
            "alias": "store_right",
            "row": "right",
            "kind": "store",
            **nrm(sr["cx"], sr["cy"], r=min(sr["rx"], sr["ry"]), rx=sr["rx"], ry=sr["ry"]),
        }
    )

    return {
        "coordSpace": "normalized-to-master",
        "origin": "top-left",
        "width": w,
        "height": h,
        "notes": (
            "cx, cy are 0–1 relative to the cropped master image. "
            "Pit r is radius / image width. Store rx is half-width / image width, ry is half-height / image height. "
            "Ids p0–p5 are the bottom (south) row left to right; p6–p11 travel right to left along the top row "
            "(standard Kalah order). store_south is the right store; store_north is the left store."
        ),
        "pockets": pockets,
    }



def _pick_regular_row(cands, n):
    from itertools import combinations
    cands = sorted(cands, key=lambda c: c[0])
    if len(cands) <= n:
        return cands
    best = None
    m = len(cands)
    if m <= 16:
        for comb in combinations(range(m), n):
            xs = np.array([cands[i][0] for i in comb], dtype=float)
            d = np.diff(xs)
            score = float(d.std() / (d.mean() + 1e-6))
            if best is None or score < best[0]:
                best = (score, [cands[i] for i in comb])
        return best[1]
    return cands[(m - n) // 2 : (m - n) // 2 + n]


def _complete_row(row, other, y):
    if len(row) >= 6:
        return sorted(row, key=lambda p: p[0])[:6]
    other_x = sorted(p[0] for p in other)
    if len(other_x) < 6:
        return row
    rr = int(np.median([p[2] for p in (row or other)]))
    have = [p[0] for p in row]
    out = list(row)
    for x in other_x:
        if any(abs(x - hx) < rr * 0.8 for hx in have):
            continue
        out.append((int(x), int(round(y)), rr))
        have.append(x)
    return sorted(out, key=lambda p: p[0])[:6]


def _disk_mask(h, w, cx, cy, r):
    yy, xx = np.ogrid[:h, :w]
    return (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r


def _dedup_circles(circles, min_dist):
    kept = []
    for cx, cy, r in sorted(circles, key=lambda c: -c[2]):
        if any((cx - kx) ** 2 + (cy - ky) ** 2 < min_dist ** 2 for kx, ky, _ in kept):
            continue
        kept.append((cx, cy, r))
    return kept


def _minima_circles(inv, a, min_r, max_r, existing):
    # Find bright peaks on inverted (dark bowls)
    blur = cv2.GaussianBlur(inv, (0, 0), 3)
    kernel = max(3, (min_r * 2) | 1)
    dil = cv2.dilate(blur, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel, kernel)))
    peaks = (blur == dil) & (a > 128) & (blur > np.percentile(blur[a > 128], 70))
    ys, xs = np.where(peaks)
    out = []
    for x, y in zip(xs, ys):
        # estimate radius from radial profile
        r = _estimate_radius(inv, int(x), int(y), min_r, max_r)
        if r:
            out.append((int(x), int(y), r))
    return out


def _estimate_radius(inv, cx, cy, min_r, max_r):
    h, w = inv.shape
    if not (0 <= cx < w and 0 <= cy < h):
        return None
    center = float(inv[cy, cx])
    if center < 20:
        return None
    best = None
    for r in range(min_r, max_r + 1):
        # mean on ring
        yy, xx = np.ogrid[:h, :w]
        ring = ((xx - cx) ** 2 + (yy - cy) ** 2 >= (r - 1) ** 2) & (
            (xx - cx) ** 2 + (yy - cy) ** 2 <= (r + 1) ** 2
        )
        if ring.sum() < 8:
            continue
        val = float(inv[ring].mean())
        if val < center * 0.45:
            best = r
            break
    return best


def _detect_stores(gray, a, pit_mask, top, bot):
    h, w = gray.shape
    # Board bbox
    ys, xs = np.where(a > 128)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    # Expected store y spans the two rows
    y_top = float(np.mean([p[1] for p in top]))
    y_bot = float(np.mean([p[1] for p in bot]))
    cy = 0.5 * (y_top + y_bot)
    pit_r = float(np.mean([p[2] for p in top + bot]))
    # Left of leftmost pits, right of rightmost pits
    left_pit_x = min(top[0][0], bot[0][0])
    right_pit_x = max(top[-1][0], bot[-1][0])

    def fit_store(x_lo, x_hi):
        roi_mask = np.zeros((h, w), np.uint8)
        roi_mask[y0:y1, max(0, x_lo) : min(w, x_hi)] = 255
        roi_mask[pit_mask > 0] = 0
        roi_mask[a < 128] = 0
        # Dark pixels in this band
        dark = (gray < np.percentile(gray[a > 128], 45)) & (roi_mask > 0)
        # Clean
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        dark_u8 = (dark.astype(np.uint8) * 255)
        dark_u8 = cv2.morphologyEx(dark_u8, cv2.MORPH_CLOSE, k)
        dark_u8 = cv2.morphologyEx(dark_u8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        cnts, _ = cv2.findContours(dark_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            # fallback geometric estimate
            if x_lo < w / 2:
                cx = x0 + pit_r * 0.95
            else:
                cx = x1 - pit_r * 0.95
            return {"cx": cx, "cy": cy, "rx": pit_r * 0.7, "ry": (y_bot - y_top) / 2 + pit_r * 0.85}
        c = max(cnts, key=cv2.contourArea)
        x, y, ww, hh = cv2.boundingRect(c)
        return {"cx": x + ww / 2, "cy": y + hh / 2, "rx": ww / 2, "ry": hh / 2}

    # Search windows
    gap = int(pit_r * 2.2)
    left = fit_store(x0, left_pit_x - int(pit_r * 0.2))
    right = fit_store(right_pit_x + int(pit_r * 0.2), x1)
    return left, right


def draw_overlay(rgba: np.ndarray, meta: dict, path: Path) -> None:
    h, w = rgba.shape[:2]
    bg = checkerboard(h, w, 20)
    a = rgba[..., 3:4].astype(np.float32) / 255.0
    comp = (rgba[..., :3].astype(np.float32) * a + bg.astype(np.float32) * (1 - a)).astype(np.uint8)
    vis = cv2.cvtColor(comp, cv2.COLOR_RGB2BGR)
    for p in meta["pockets"]:
        cx, cy = p["cx_px"], p["cy_px"]
        color = (40, 90, 220) if p["kind"] == "pit" else (30, 160, 80)
        if p["kind"] == "pit":
            r = p["r_px"]
            cv2.circle(vis, (cx, cy), r, color, 2)
            cv2.circle(vis, (cx, cy), 3, color, -1)
        else:
            rx, ry = p["rx_px"], p["ry_px"]
            cv2.ellipse(vis, (cx, cy), (rx, ry), 0, 0, 360, color, 2)
            cv2.circle(vis, (cx, cy), 3, color, -1)
        label = p["id"]
        cv2.putText(vis, label, (cx - 16, cy - (p.get("r_px") or p.get("ry_px") or 20) - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (20, 20, 20), 3, cv2.LINE_AA)
        cv2.putText(vis, label, (cx - 16, cy - (p.get("r_px") or p.get("ry_px") or 20) - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 1, cv2.LINE_AA)
    Image.fromarray(cv2.cvtColor(vis, cv2.COLOR_BGR2RGB)).save(path, "PNG")


# ---------- pebbles ----------

def split_pebbles(rgba: np.ndarray) -> list[tuple[str, np.ndarray]]:
    a = rgba[..., 3]
    # slightly erode to separate if they barely touch
    bin_u8 = (a > 20).astype(np.uint8) * 255
    n, labels, stats, cents = cv2.connectedComponentsWithStats(bin_u8, connectivity=8)
    components = []
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < 400:
            continue
        x, y, ww, hh = (int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]),
                        int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]))
        components.append((area, i, x, y, ww, hh, cents[i]))
    components.sort(reverse=True)
    if len(components) < 5:
        raise RuntimeError(f"expected 5 pebbles, found {len(components)}")
    components = components[:5]

    named = []
    for area, i, x, y, ww, hh, cent in components:
        pad = 10
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(rgba.shape[1], x + ww + pad), min(rgba.shape[0], y + hh + pad)
        crop = rgba[y0:y1, x0:x1].copy()
        # keep only this label (plus pad transparency)
        lab = labels[y0:y1, x0:x1]
        # dilate this label slightly so we don't shave the edge
        mask = (lab == i).astype(np.uint8) * 255
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        crop[..., 3] = np.minimum(crop[..., 3], mask)
        color = _classify_pebble(crop)
        named.append((color, crop, cent))

    colors = [c for c, _, _ in named]
    if len(set(colors)) != 5:
        # fallback by position if classification collided
        named = _name_by_position(named)
    else:
        named = [(c, img) for c, img, _ in named]

    # Normalize to a shared square canvas
    max_side = max(max(img.shape[0], img.shape[1]) for _, img in named)
    canvas = int(math.ceil(max_side * 1.08 / 2) * 2)  # even
    canvas = max(canvas, 512)
    out = []
    for color, img in named:
        out.append((color, _center_on_square(img, canvas)))
    return out


def _classify_pebble(rgba: np.ndarray) -> str:
    a = rgba[..., 3] > 80
    if a.sum() < 10:
        return "unknown"
    rgb = rgba[..., :3][a].astype(np.float32)
    mean = rgb.mean(axis=0)
    bgr = mean[::-1].reshape(1, 1, 3).astype(np.uint8)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_RGB2HSV)[0, 0]
    h, s, v = int(hsv[0]), int(hsv[1]), int(hsv[2])
    # OpenCV hue 0–179
    if 15 <= h <= 38:
        return "yellow" if (mean[0] + mean[1]) / 2 > mean[2] + 20 and mean[1] > mean[0] * 0.9 else "apricot"
    if 8 <= h <= 20 or (h < 15 and mean[0] > mean[2] and mean[1] > 140):
        # apricot/peach is orange-ish low hue
        if mean[0] > mean[1] and mean[1] > 140:
            return "apricot"
    if 40 <= h <= 55:
        return "yellow"
    if 70 <= h <= 100:
        return "teal"
    if 120 <= h <= 160:
        return "purple"
    if h <= 12 or h >= 150:
        # pink vs apricot: pink has higher B relative, or hue near 160–179 / 0–8 with high B
        if mean[2] > mean[1] * 0.85 or h >= 150:
            return "pink"
        return "apricot"
    # fallback by RGB
    r, g, b = mean
    if g > r + 15 and g > b:
        return "teal"
    if r > 180 and g > 160 and b < 140:
        return "yellow"
    if r > 180 and g < 160 and b > 150:
        return "pink"
    if r < 200 and b > 160:
        return "purple"
    return "apricot"


def _name_by_position(named):
    # pink left, teal top, yellow right, purple bottom-left, apricot bottom-right
    # Use centroids
    xs = [c[0] for _, _, c in named]
    ys = [c[1] for _, _, c in named]
    mid_x = (min(xs) + max(xs)) / 2
    mid_y = (min(ys) + max(ys)) / 2
    mapping = []
    for color, img, cent in named:
        x, y = cent
        if y < mid_y - 10 and abs(x - mid_x) < (max(xs) - min(xs)) * 0.25:
            mapping.append(("teal", img))
        elif x < mid_x and y < mid_y:
            mapping.append(("pink", img))
        elif x > mid_x and y < mid_y:
            mapping.append(("yellow", img))
        elif x < mid_x:
            mapping.append(("purple", img))
        else:
            mapping.append(("apricot", img))
    return mapping


def _center_on_square(rgba: np.ndarray, side: int) -> np.ndarray:
    canvas = np.zeros((side, side, 4), dtype=np.uint8)
    h, w = rgba.shape[:2]
    # trim again
    ys, xs = np.where(rgba[..., 3] > 8)
    if len(xs) == 0:
        return canvas
    x0, x1 = xs.min(), xs.max() + 1
    y0, y1 = ys.min(), ys.max() + 1
    crop = rgba[y0:y1, x0:x1]
    ch, cw = crop.shape[:2]
    # scale to fit with 6% margin
    margin = int(side * 0.08)
    fit = side - 2 * margin
    scale = min(fit / ch, fit / cw, 1.0)
    if scale < 0.999:
        nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
        crop = np.array(Image.fromarray(crop, "RGBA").resize((nw, nh), Image.Resampling.LANCZOS))
        ch, cw = crop.shape[:2]
    ox = (side - cw) // 2
    oy = (side - ch) // 2
    canvas[oy : oy + ch, ox : ox + cw] = crop
    return canvas


# ---------- icon ----------

def isolate_icon(rgb: np.ndarray) -> np.ndarray:
    h, w = rgb.shape[:2]
    # Corner / border color (pale teal background)
    border = np.concatenate(
        [
            rgb[:16, :].reshape(-1, 3),
            rgb[-16:, :].reshape(-1, 3),
            rgb[:, :16].reshape(-1, 3),
            rgb[:, -16:].reshape(-1, 3),
        ]
    )
    bg = np.median(border, axis=0).astype(np.float32)
    dist = np.linalg.norm(rgb.astype(np.float32) - bg, axis=2)
    # Strong edge of the rounded square (plate is clearly different)
    mask = (dist > 18).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k, iterations=2)
    # Drop soft shadow: keep the large solid component near the center
    n, labels, stats, cents = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), 8)
    # pick component closest to center with large area
    best = None
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        cx, cy = cents[i]
        if area < (h * w) * 0.15:
            continue
        d = (cx - w / 2) ** 2 + (cy - h / 2) ** 2
        if best is None or d < best[0]:
            best = (d, i)
    if best is None:
        # fallback: largest
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    else:
        i = best[1]
    x, y, ww, hh = (int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]),
                    int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]))
    # Tight content box, then fit a rounded square
    side = max(ww, hh)
    # Prefer a square centered on the component
    cx = int(round(cents[i][0]))
    cy = int(round(cents[i][1]))
    # Refine box from the actual opaque-ish mask of this component
    comp = (labels == i)
    ys, xs = np.where(comp)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    # The plate is a rounded square: use the larger dimension and center
    side = max(x1 - x0, y1 - y0)
    # Shrink a couple of pixels to drop residual shadow fringe
    side = side - 4
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    # Corner radius: app-icon like, measure from contour
    radius = _measure_corner_radius(comp, x0, y0, x1, y1, side)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = rgb
    alpha = _rounded_rect_alpha(h, w, cx, cy, side, side, radius, feather=1.5)
    # Also drop pixels that are almost exactly the outer bg even inside (shouldn't happen)
    rgba[..., 3] = np.round(alpha * 255).astype(np.uint8)
    cropped, box = crop_alpha(rgba, pad=4, threshold=8)
    return cropped, {"box": box, "radius_px": radius, "side_px": side, "cx": cx, "cy": cy}


def _measure_corner_radius(comp, x0, y0, x1, y1, side):
    # Walk from top-left of bbox along the top edge until the mask starts, then down.
    # Approximate: find first set pixel from the top-left corner along a 45-degree inset.
    # Use a fraction of side typical of iOS-like squircles (~22%).
    # Refine: for each of 4 corners, measure how far the contour stays away from the bbox corner.
    radii = []
    corners = [
        (x0, y0, 1, 1),
        (x1 - 1, y0, -1, 1),
        (x0, y1 - 1, 1, -1),
        (x1 - 1, y1 - 1, -1, -1),
    ]
    h, w = comp.shape
    for cx, cy, dx, dy in corners:
        # move along top/bottom until inside, count
        r = 0
        for t in range(0, side // 2):
            x = cx + dx * t
            y = cy
            if 0 <= x < w and 0 <= y < h and comp[y, x]:
                r = t
                break
        radii.append(r)
    r = int(np.median(radii)) if radii else int(side * 0.22)
    # The squircle looks quite rounded; clamp to a plausible range
    r = int(np.clip(r, int(side * 0.16), int(side * 0.28)))
    return r


def _rounded_rect_alpha(h, w, cx, cy, bw, bh, radius, feather=1.5):
    x0 = cx - bw / 2
    y0 = cy - bh / 2
    x1 = cx + bw / 2
    y1 = cy + bh / 2
    yy, xx = np.ogrid[:h, :w]
    # Distance to rounded-rect (negative inside)
    # Clamp point to the inner rect (inset by radius), then dist to that point minus radius
    ix0, iy0 = x0 + radius, y0 + radius
    ix1, iy1 = x1 - radius, y1 - radius
    px = np.clip(xx, ix0, ix1)
    py = np.clip(yy, iy0, iy1)
    dist = np.sqrt((xx - px) ** 2 + (yy - py) ** 2) - radius
    # inside: dist <= 0
    alpha = np.clip(0.5 - dist / max(feather * 2, 1e-3), 0, 1)
    return alpha.astype(np.float32)


def write_image_pair(stem: Path, rgba: np.ndarray, opaque: bool = False) -> dict:
    """Write PNG master and budgeted WebP. stem has no suffix, parent dir exists."""
    png_path = stem.with_suffix(".png")
    webp_path = stem.with_suffix(".webp")
    if opaque:
        rgb = rgba[..., :3] if rgba.ndim == 3 and rgba.shape[2] == 4 else rgba
        Image.fromarray(rgb, "RGB").save(png_path, "PNG", optimize=True)
        size = save_webp_under_budget(webp_path, Image.fromarray(rgb, "RGB"), lossless=False)
    else:
        save_png(png_path, rgba)
        size = save_webp_under_budget(webp_path, Image.fromarray(rgba, "RGBA"), lossless=False)
    return {"master": file_info(png_path, transparent=not opaque), "web": file_info(webp_path, transparent=not opaque)}


def main() -> None:
    ensure_dirs()
    print("loading rembg session…")
    session = new_session("u2net")

    # ----- board -----
    print("processing board…")
    board_rgb = load_rgb(RAW / "board.webp")
    board_rgba = remove_white_bg(board_rgb, session)
    board_rgba, board_box = crop_alpha(board_rgba, pad=12)
    board_files = write_image_pair(OUT / "boards" / "handhoard-board", board_rgba)
    composite_preview(board_rgba, WORK / "preview-board.png")
    meta = detect_board_pockets(board_rgba)
    meta["cropFromRaw"] = {"x0": board_box[0], "y0": board_box[1], "x1": board_box[2], "y1": board_box[3],
                           "rawWidth": int(board_rgb.shape[1]), "rawHeight": int(board_rgb.shape[0])}
    meta_path = OUT / "boards" / "handhoard-board.meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    draw_overlay(board_rgba, meta, WORK / "overlay-board.png")
    print("  board crop", board_rgba.shape[1], "x", board_rgba.shape[0], "pockets", len(meta["pockets"]))

    # ----- pebbles -----
    print("processing pebbles…")
    peb_rgb = load_rgb(RAW / "pebbles.webp")
    peb_rgba = remove_white_bg(peb_rgb, session)
    peb_sheet, _ = crop_alpha(peb_rgba, pad=16)
    sheet_files = write_image_pair(OUT / "pieces" / "handhoard-pebbles", peb_sheet)
    composite_preview(peb_sheet, WORK / "preview-pebbles-sheet.png")
    sprites = split_pebbles(peb_rgba)
    pebble_files = {}
    ko_color = {"pink": "분홍", "teal": "청록", "yellow": "노랑", "purple": "보라", "apricot": "살구"}
    for color, sprite in sprites:
        files = write_image_pair(OUT / "pieces" / f"handhoard-pebble-{color}", sprite)
        pebble_files[color] = files
        composite_preview(sprite, WORK / f"preview-pebble-{color}.png")
        print("  pebble", color, sprite.shape[1], "x", sprite.shape[0])
    if set(pebble_files) != set(ko_color):
        raise RuntimeError(f"pebble colors unexpected: {sorted(pebble_files)}")

    # ----- background (opaque, no keying) -----
    print("processing background…")
    bg_rgb = load_rgb(RAW / "background.webp")
    bg_files = write_image_pair(OUT / "backgrounds" / "handhoard-background", bg_rgb, opaque=True)
    Image.fromarray(bg_rgb, "RGB").resize((405, 720), Image.Resampling.LANCZOS).save(WORK / "preview-background.png")

    # ----- icon -----
    print("processing icon…")
    icon_rgb = load_rgb(RAW / "icon.webp")
    icon_rgba, icon_geom = isolate_icon(icon_rgb)
    icon_files = write_image_pair(OUT / "icons" / "handhoard-icon", icon_rgba)
    composite_preview(icon_rgba, WORK / "preview-icon.png")
    print("  icon", icon_rgba.shape[1], "x", icon_rgba.shape[0], "geom", icon_geom)

    summary = {
        "board": board_files,
        "boardMeta": str(meta_path.relative_to(ROOT)),
        "pebblesSheet": sheet_files,
        "pebbles": pebble_files,
        "background": bg_files,
        "icon": icon_files,
        "iconGeom": {k: (list(v) if isinstance(v, tuple) else v) for k, v in icon_geom.items()},
    }
    (WORK / "process-summary.json").write_text(json.dumps(summary, indent=2, default=int) + "\n")
    print("done. summaries in", WORK)


if __name__ == "__main__":
    main()
