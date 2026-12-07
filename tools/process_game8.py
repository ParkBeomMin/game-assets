#!/usr/bin/env python3
"""Process Pegpatch (game 8, dots-and-boxes) raw Muse images into the asset library.

New official files follow design-spec.md §7.2 (N1–N14, names db8-*).
Each asset also gets a PNG master and a WebP web copy, like the earlier games.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import (  # noqa: E402
    ROOT,
    OUT,
    crop_alpha,
    remove_white_bg,
    save_png,
    save_webp_under_budget,
)

RAW = ROOT / "raw" / "pegpatch"
STYLE = (
    "Bright, soft, cute 3D casual mobile game style, clean, "
    "pastel-teal and warm-wood palette, soft studio lighting, "
    "high quality, no text, no logos, no watermark."
)
TOOL_URL = "https://muse.ai/thread/20a213be-6b6d-4c9f-8db9-8d57cb2923d1"
CREATED = "2026-12-07"
GAME = "pegpatch"

PETAL_IDS = [
    ("peach", "복숭아", "peach"),
    ("pink", "분홍", "pink"),
    ("lime", "라임", "lime"),
    ("sky", "하늘", "sky"),
    ("lavender", "라벤더", "lavender"),
    ("yellow", "노랑", "yellow"),
]


def pair(rgba: np.ndarray, rel: str, budget: int = 180_000, opaque: bool = False) -> None:
    png = ROOT / rel
    png.parent.mkdir(parents=True, exist_ok=True)
    if opaque:
        rgb = rgba if rgba.ndim == 2 or rgba.shape[-1] == 3 else rgba[..., :3]
        im = Image.fromarray(rgb, "RGB")
        im.save(png, "PNG", optimize=True)
    else:
        im = Image.fromarray(rgba, "RGBA")
        save_png(png, rgba)
    save_webp_under_budget(png.with_suffix(".webp"), im, budget=budget)
    webp = png.with_suffix(".webp")
    print(f"  {rel} {im.size[0]}x{im.size[1]} png={png.stat().st_size} webp={webp.stat().st_size}")


def fit_canvas(rgba: np.ndarray, tw: int, th: int, margin: float = 0.04) -> np.ndarray:
    """Uniformly scale RGBA to fit inside tw×th with a margin, centered on a transparent canvas."""
    h, w = rgba.shape[:2]
    fit_w = max(1, int(round(tw * (1 - 2 * margin))))
    fit_h = max(1, int(round(th * (1 - 2 * margin))))
    scale = min(fit_w / w, fit_h / h)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    im = Image.fromarray(rgba, "RGBA").resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    canvas.paste(im, ((tw - nw) // 2, (th - nh) // 2), im)
    return np.array(canvas)


def pad_to_square(rgba: np.ndarray) -> np.ndarray:
    h, w = rgba.shape[:2]
    side = max(h, w)
    canvas = np.zeros((side, side, 4), dtype=np.uint8)
    oy, ox = (side - h) // 2, (side - w) // 2
    canvas[oy : oy + h, ox : ox + w] = rgba
    return canvas


def resize_rgba(rgba: np.ndarray, tw: int, th: int) -> np.ndarray:
    return np.array(Image.fromarray(rgba, "RGBA").resize((tw, th), Image.Resampling.LANCZOS))


def rembg_scene(rgb: np.ndarray, session) -> np.ndarray:
    """Background removal for objects sitting on a table or scene (not a white studio)."""
    pil = Image.fromarray(rgb, "RGB")
    cut = remove(
        pil,
        session=session,
        alpha_matting=True,
        alpha_matting_foreground_threshold=240,
        alpha_matting_background_threshold=10,
        alpha_matting_erode_size=8,
    )
    return np.array(cut.convert("RGBA"))


def isolate_round_flower(rgb: np.ndarray, session=None) -> np.ndarray:
    """N6: the flower sits on a wooden plate. rembg keeps the plate, so cut a
    soft circle around the two-layer orange head instead (spec: circular silhouette).
    """
    h, w = rgb.shape[:2]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    H, S, V = hsv[:, :, 0].astype(int), hsv[:, :, 1].astype(int), hsv[:, :, 2].astype(int)
    yy, xx = np.ogrid[:h, :w]
    dist0 = np.sqrt((yy - h / 2) ** 2 + (xx - w / 2) ** 2)
    # Brown seed-centre, near the image middle.
    core = ((H <= 20) | (H >= 170)) & (S > 140) & (V > 20) & (V < 160) & (dist0 < min(h, w) * 0.2)
    if not core.any():
        cy, cx = h / 2, w / 2
    else:
        ys, xs = np.where(core)
        cy, cx = float(ys.mean()), float(xs.mean())
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    petals = ((H <= 35) | (H >= 170)) & (S > 170) & (V > 40)
    # Last ring where the outer petal ring is still dense, then a small pad.
    radius = None
    for r0 in range(int(min(h, w) * 0.2), int(min(h, w) * 0.45), 8):
        ring = (dist >= r0) & (dist < r0 + 8)
        if int(ring.sum()) < 100:
            continue
        if petals[ring].mean() >= 0.45:
            radius = r0 + 8
    if radius is None:
        radius = int(min(h, w) * 0.33)
    radius += 8
    feather = 7.0
    alpha = np.clip((radius - dist) / feather, 0, 1)
    rgba = np.dstack([rgb, np.round(alpha * 255).astype(np.uint8)])
    print(f"  N6 flower centre=({cx:.1f},{cy:.1f}) radius={radius}")
    return crop_alpha(rgba, pad=6)[0]


def isolate_star_flower(rgb: np.ndarray) -> np.ndarray:
    """N7: rembg drops the side petals; isolate the teal star by colour instead."""
    h, w = rgb.shape[:2]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    H, S, V = (hsv[:, :, 0].astype(int), hsv[:, :, 1].astype(int), hsv[:, :, 2].astype(int))
    teal = (H >= 85) & (H <= 125) & (S > 50) & (V > 25)
    yellow = (H >= 15) & (H <= 45) & (S > 50) & (V > 100)
    mask = (teal | yellow).astype(np.uint8)
    n, lab, stats, cents = cv2.connectedComponentsWithStats(mask)
    best = None
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        cx, cy = cents[i]
        d = (cx - w / 2) ** 2 + (cy - h / 2) ** 2
        if area < 2000:
            continue
        if best is None or (d < (min(h, w) * 0.25) ** 2 and area > best[0] * 0.5) or area > best[0]:
            # prefer large components near the centre
            score = area - d * 0.05
            if best is None or score > best[1]:
                best = (area, score, i)
    if best is None:
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    else:
        i = best[2]
    keep = (lab == i).astype(np.uint8)
    # Small close to join stamens to petals; avoid a large kernel that fills the armpits.
    keep = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    cnts, _ = cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(keep)
    cv2.drawContours(filled, cnts, -1, 1, -1)
    # Drop residual warm wood in the petal junctions.
    r, g, b = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    wood = (H < 25) & (S < 160) & (V < 200) & (r > b + 30) & (~yellow)
    filled[wood] = 0
    filled = cv2.dilate(filled, np.ones((3, 3), np.uint8))
    alpha = cv2.GaussianBlur(filled.astype(np.float32) * 255, (0, 0), 1.2)
    rgba = np.dstack([rgb, np.clip(alpha, 0, 255).astype(np.uint8)])
    return crop_alpha(rgba, pad=8)[0]


def isolate_icon_plate(rgb: np.ndarray) -> np.ndarray:
    """N8: cut the white margin so only the rounded-square teal plate remains."""
    r, g, b = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    dwhite = np.linalg.norm(rgb.astype(np.float32) - 255, axis=2)
    teal = (b > r + 15) & (g > r + 10) & (dwhite > 25)
    tm = cv2.morphologyEx(
        teal.astype(np.uint8) * 255,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)),
    )
    n, lab, stats, _ = cv2.connectedComponentsWithStats((tm > 0).astype(np.uint8))
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mask = (lab == i).astype(np.uint8)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    cv2.drawContours(filled, cnts, -1, 1, -1)
    alpha = cv2.GaussianBlur(filled.astype(np.float32), (0, 0), 1.0)
    rgba = np.zeros((*rgb.shape[:2], 4), dtype=np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = np.round(np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    return crop_alpha(rgba, pad=2)[0]


def rotate_rail(rgb: np.ndarray) -> np.ndarray:
    """N4: level the slanted rail so the long side is horizontal."""
    dist = 255 - rgb.astype(np.int16).min(axis=2)
    m = cv2.morphologyEx((dist > 18).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cnt = max(cnts, key=cv2.contourArea)
    (_cx, _cy), (bw, bh), ang = cv2.minAreaRect(cnt)
    rot = (ang + 90) if bw < bh else ang
    h, w = rgb.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    M[0, 2] += nw / 2 - w / 2
    M[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(rgb, M, (nw, nh), flags=cv2.INTER_LANCZOS4, borderValue=(255, 255, 255))


def soften_soil(rgba: np.ndarray) -> np.ndarray:
    """N5: the raw soil grain is harsh next to the cute 3D set; ease contrast and detail."""
    src = rgba[..., :3].astype(np.float32)
    a = rgba[..., 3]
    blur = cv2.GaussianBlur(src, (0, 0), 3.5)
    out = src * 0.30 + blur * 0.70
    if (a > 16).any():
        mean = src[a > 16].mean(axis=0)
        out = out * 0.70 + mean * 0.30
    out = np.clip(out, 0, 255).astype(np.uint8)
    return np.dstack([out, a])


def split_petals(rgba: np.ndarray) -> list[np.ndarray]:
    """N13: six separate petals, left-to-right, top row then bottom."""
    a = (rgba[..., 3] > 32).astype(np.uint8)
    a = cv2.morphologyEx(a, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(a)
    comps = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] > 2000]
    comps = sorted(comps, key=lambda i: (stats[i, cv2.CC_STAT_TOP] // 80, stats[i, cv2.CC_STAT_LEFT]))
    out = []
    for i in comps:
        mk = (lab == i).astype(np.uint8)
        cnts, _ = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(mk)
        cv2.drawContours(filled, cnts, -1, 1, -1)
        alpha = cv2.GaussianBlur(filled.astype(np.float32) * 255, (0, 0), 0.8)
        part = rgba.copy()
        part[..., 3] = np.minimum(part[..., 3], np.clip(alpha, 0, 255).astype(np.uint8))
        x, y, ww, hh = stats[i, :4]
        pad = 8
        y0, x0 = max(0, y - pad), max(0, x - pad)
        y1, x1 = min(rgba.shape[0], y + hh + pad), min(rgba.shape[1], x + ww + pad)
        out.append(crop_alpha(part[y0:y1, x0:x1].copy(), pad=4)[0])
    return out


def make_petal_sheet(parts: list[np.ndarray], cell: int = 256, grid: int = 4) -> np.ndarray:
    """1024×1024 sheet, 256×256 cells, 3×2 petals in the top-left."""
    sheet = np.zeros((grid * cell, grid * cell, 4), dtype=np.uint8)
    for i, p in enumerate(parts):
        row, col = divmod(i, 3)
        tile = fit_canvas(p, cell, cell, margin=0.06)
        sheet[row * cell : (row + 1) * cell, col * cell : (col + 1) * cell] = tile
    return sheet


def crop_share_card(rgb: np.ndarray, tw: int = 1200, th: int = 630) -> np.ndarray:
    """N14: centre-crop to 1200:630, then resize. Keeps the empty left field."""
    h, w = rgb.shape[:2]
    target = tw / th
    src = w / h
    if src > target:
        nw = int(round(h * target))
        x0 = (w - nw) // 2
        rgb = rgb[:, x0 : x0 + nw]
    elif src < target:
        nh = int(round(w / target))
        y0 = (h - nh) // 2
        rgb = rgb[y0 : y0 + nh, :]
    return np.array(Image.fromarray(rgb, "RGB").resize((tw, th), Image.Resampling.LANCZOS))


def measure_nine_slice(rgba: np.ndarray) -> dict:
    """Border thickness for 9-slice, as fractions of the final plate size.

    The stretchable centre is the flat cream soil, inside the teal rim and
    inside the soil's own rounded corners, so neither the rim nor the
    corner rounding is stretched.
    """
    rgb = rgba[..., :3] if rgba.shape[-1] == 4 else rgba
    a = rgba[..., 3] if rgba.shape[-1] == 4 else np.full(rgb.shape[:2], 255, np.uint8)
    h, w = rgb.shape[:2]
    mid_y, mid_x = h // 2, w // 2
    px = rgb.astype(np.float32)

    def is_cream(r, g, b, alpha):
        return alpha > 128 and r > 200 and g > 180 and b > 140 and (r - b) > 20 and abs(r - g) < 50

    def walk(axis: str, sign: int) -> int:
        for t in range(0, (w if axis == "x" else h) // 2):
            x = mid_x + sign * t if axis == "x" else mid_x
            y = mid_y + sign * t if axis == "y" else mid_y
            r, g, b = px[y, x]
            if not is_cream(r, g, b, int(a[y, x])):
                return t
        return (w if axis == "x" else h) // 2

    # Pixel just inside the cream (one step back from the rim).
    left_inner = mid_x - walk("x", -1) + 1
    right_inner = mid_x + walk("x", 1) - 1
    top_inner = mid_y - walk("y", -1) + 1
    bot_inner = mid_y + walk("y", 1) - 1
    # Extra inset so the 9-slice centre sits inside the rounded soil corners.
    corner_pad = int(round(0.028 * min(w, h)))
    left = (left_inner + corner_pad) / w
    top = (top_inner + corner_pad) / h
    right = 1 - (right_inner - corner_pad) / w
    bottom = 1 - (bot_inner - corner_pad) / h
    meta = {
        "nineSlice": {
            "left": round(left, 4),
            "top": round(top, 4),
            "right": round(right, 4),
            "bottom": round(bottom, 4),
        },
        "inner": {
            "x": round(left, 4),
            "y": round(top, 4),
            "w": round(1 - left - right, 4),
            "h": round(1 - top - bottom, 4),
        },
        "width": w,
        "height": h,
        "note": "Normalized insets from each edge to the flat cream soil, inside the teal rim and the soil corner rounding. Use for 9-slice on 3×3 / 4×4 / 5×5 boards.",
    }
    return meta


def add(id: str, ko: str, en: str, kind: str, tags: str, files: list[str], meta=None) -> None:
    cmd = [
        sys.executable,
        str(ROOT / "tools" / "add_asset.py"),
        "--id", id,
        "--name-ko", ko,
        "--name-en", en,
        "--kind", kind,
        "--tags", tags,
        "--style", STYLE,
        "--tool", "Muse",
        "--tool-url", TOOL_URL,
        "--created", CREATED,
        "--games", GAME,
        "--replace",
    ]
    for f in files:
        if f.startswith("raw/"):
            role = "raw"
        elif f.endswith(".meta.json"):
            role = "meta"
        elif f.endswith(".png"):
            role = "master"
        else:
            role = "web"
        cmd += ["--file", f"{role}={f}"]
    subprocess.check_call(cmd)
    mp = ROOT / "manifest.json"
    man = json.loads(mp.read_text(encoding="utf-8"))
    for asset in man["assets"]:
        if asset["id"] == id:
            asset["used_in"] = []
            if meta is not None:
                asset["meta"] = meta
    man["updated"] = date.today().isoformat()
    mp.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    session = new_session("u2net")
    for d in ("backgrounds", "boards", "pieces", "textures", "icons", "characters", "effects", "ui"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    entries: list[tuple] = []

    # N1 meadow background — already 1152×2048, opaque
    bg = Image.open(RAW / "bg-meadow.webp").convert("RGB")
    if bg.size != (1152, 2048):
        bg = bg.resize((1152, 2048), Image.Resampling.LANCZOS)
    pair(np.array(bg), "assets/backgrounds/db8-bg-meadow.png", budget=260_000, opaque=True)
    entries.append((
        "db8-bg-meadow", "말뚝텃밭 풀밭 배경", "Pegpatch meadow background",
        "background", "meadow,garden,backdrop,9:16",
        ["raw/pegpatch/bg-meadow.webp", "assets/backgrounds/db8-bg-meadow.png",
         "assets/backgrounds/db8-bg-meadow.webp"],
        None,
    ))

    # N2 board plate + 9-slice meta
    rgb = np.array(Image.open(RAW / "board-plate.webp").convert("RGB"))
    plate = crop_alpha(remove_white_bg(rgb, session), pad=2)[0]
    # Fill 1600×1600. The cropped plate is nearly square (~3% off); a slight
    # stretch avoids a transparent margin that would confuse 9-slice.
    plate = resize_rgba(plate, 1600, 1600)
    pair(plate, "assets/boards/db8-board-plate.png", budget=220_000)
    n2_meta = measure_nine_slice(plate)
    meta_path = OUT / "boards" / "db8-board-plate.meta.json"
    meta_path.write_text(json.dumps(n2_meta, ensure_ascii=False, indent=2) + "\n")
    print("N2 nineSlice", n2_meta)
    entries.append((
        "db8-board-plate", "말뚝텃밭 판 받침", "Pegpatch board plate",
        "board", "frame,wood,garden-bed,9-slice",
        ["raw/pegpatch/board-plate.webp", "assets/boards/db8-board-plate.png",
         "assets/boards/db8-board-plate.webp", "assets/boards/db8-board-plate.meta.json"],
        n2_meta,
    ))

    # N3 post — shrink to 256×256
    rgb = np.array(Image.open(RAW / "post.webp").convert("RGB"))
    post = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    post = fit_canvas(post, 256, 256, margin=0.06)
    pair(post, "assets/pieces/db8-post.png", budget=80_000)
    entries.append((
        "db8-post", "말뚝텃밭 말뚝", "Pegpatch fence peg",
        "piece", "peg,post,dot,wood",
        ["raw/pegpatch/post.webp", "assets/pieces/db8-post.png", "assets/pieces/db8-post.webp"],
        None,
    ))

    # N4 rail — rotate level, then 512×96
    rgb = np.array(Image.open(RAW / "rail.webp").convert("RGB"))
    rail_rgb = rotate_rail(rgb)
    rail = crop_alpha(remove_white_bg(rail_rgb, session), pad=6)[0]
    rail = fit_canvas(rail, 512, 96, margin=0.04)
    pair(rail, "assets/pieces/db8-rail.png", budget=80_000)
    entries.append((
        "db8-rail", "말뚝텃밭 울타리 살", "Pegpatch fence rail",
        "piece", "rail,fence,line,wood",
        ["raw/pegpatch/rail.webp", "assets/pieces/db8-rail.png", "assets/pieces/db8-rail.webp"],
        None,
    ))

    # N5 soil — soften harsh grain, 512×512 rounded square
    rgb = np.array(Image.open(RAW / "soil.webp").convert("RGB"))
    soil = crop_alpha(remove_white_bg(rgb, session), pad=4)[0]
    soil = soften_soil(soil)
    soil = fit_canvas(soil, 512, 512, margin=0.02)
    pair(soil, "assets/textures/db8-soil.png", budget=120_000)
    entries.append((
        "db8-soil", "말뚝텃밭 빈 밭", "Pegpatch empty soil patch",
        "other", "soil,tile,texture,cell",
        ["raw/pegpatch/soil.webp", "assets/textures/db8-soil.png", "assets/textures/db8-soil.webp"],
        {"softened": True, "note": "Raw grain was harsh; mixed with a blur and flattened contrast."},
    ))

    # N6 token A (round orange flower)
    rgb = np.array(Image.open(RAW / "token-a.webp").convert("RGB"))
    tok_a = isolate_round_flower(rgb, session)
    tok_a = fit_canvas(tok_a, 512, 512, margin=0.04)
    pair(tok_a, "assets/pieces/db8-token-a.png", budget=150_000)
    entries.append((
        "db8-token-a", "말뚝텃밭 주황 꽃", "Pegpatch orange flower",
        "piece", "flower,token,player-1,orange,round",
        ["raw/pegpatch/token-a.webp", "assets/pieces/db8-token-a.png", "assets/pieces/db8-token-a.webp"],
        None,
    ))

    # N7 token B (teal star flower)
    rgb = np.array(Image.open(RAW / "token-b.webp").convert("RGB"))
    tok_b = isolate_star_flower(rgb)
    tok_b = fit_canvas(tok_b, 512, 512, margin=0.04)
    pair(tok_b, "assets/pieces/db8-token-b.png", budget=150_000)
    entries.append((
        "db8-token-b", "말뚝텃밭 청록 별 꽃", "Pegpatch teal star flower",
        "piece", "flower,token,player-2,teal,star",
        ["raw/pegpatch/token-b.webp", "assets/pieces/db8-token-b.png", "assets/pieces/db8-token-b.webp"],
        None,
    ))

    # N8 icon — rounded square, 1024×1024
    rgb = np.array(Image.open(RAW / "icon.webp").convert("RGB"))
    icon = isolate_icon_plate(rgb)
    icon = fit_canvas(icon, 1024, 1024, margin=0.0)
    # If the plate isn't exactly square, fit_canvas with 0 margin letterboxes; fill the canvas.
    if icon.shape[0] != 1024 or icon.shape[1] != 1024:
        icon = fit_canvas(icon, 1024, 1024, margin=0.0)
    pair(icon, "assets/icons/db8-icon.png", budget=200_000)
    entries.append((
        "db8-icon", "말뚝텃밭 아이콘", "Pegpatch icon",
        "icon", "app,fence,flower,rounded-square",
        ["raw/pegpatch/icon.webp", "assets/icons/db8-icon.png", "assets/icons/db8-icon.webp"],
        None,
    ))

    # N9–N11 mascots
    for stem, kid, ko, en, tags in [
        ("mascot-happy", "db8-mascot-happy", "말뚝텃밭 두더지(기쁨)", "Pegpatch mole happy", "mole,mascot,happy,win"),
        ("mascot-neutral", "db8-mascot-neutral", "말뚝텃밭 두더지(기본)", "Pegpatch mole neutral", "mole,mascot,neutral,idle"),
        ("mascot-oops", "db8-mascot-oops", "말뚝텃밭 두더지(아쉬움)", "Pegpatch mole oops", "mole,mascot,oops,lose"),
    ]:
        rgb = np.array(Image.open(RAW / f"{stem}.webp").convert("RGB"))
        mascot = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
        mascot = fit_canvas(mascot, 768, 768, margin=0.04)
        pair(mascot, f"assets/characters/{kid}.png", budget=200_000)
        entries.append((
            kid, ko, en, "character", tags,
            [f"raw/pegpatch/{stem}.webp", f"assets/characters/{kid}.png", f"assets/characters/{kid}.webp"],
            None,
        ))

    # N12 ribbon — 1024×320
    rgb = np.array(Image.open(RAW / "ribbon.webp").convert("RGB"))
    ribbon = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    ribbon = fit_canvas(ribbon, 1024, 320, margin=0.02)
    pair(ribbon, "assets/ui/db8-ribbon.png", budget=150_000)
    entries.append((
        "db8-ribbon", "말뚝텃밭 결과 리본", "Pegpatch result ribbon",
        "ui", "ribbon,banner,result",
        ["raw/pegpatch/ribbon.webp", "assets/ui/db8-ribbon.png", "assets/ui/db8-ribbon.webp"],
        None,
    ))

    # N13 petals — rembg, split into 6, 1024×1024 sheet of 256×256 cells
    rgb = np.array(Image.open(RAW / "petals.webp").convert("RGB"))
    petals_rgba = rembg_scene(rgb, session)
    parts = split_petals(petals_rgba)
    print("petals found", len(parts))
    if len(parts) != 6:
        raise SystemExit(f"expected 6 petals, got {len(parts)}")
    sheet = make_petal_sheet(parts)
    pair(sheet, "assets/effects/db8-petals.png", budget=180_000)
    sheet_meta = {
        "cell": 256,
        "cols": 4,
        "rows": 4,
        "count": 6,
        "layout": "row-major, 3 columns in the top two rows, remaining cells empty",
        "order": [p[0] for p in PETAL_IDS],
    }
    (OUT / "effects" / "db8-petals.meta.json").write_text(
        json.dumps(sheet_meta, ensure_ascii=False, indent=2) + "\n"
    )
    entries.append((
        "db8-petals", "말뚝텃밭 꽃잎 모음", "Pegpatch petal sheet",
        "effect", "petals,confetti,sheet",
        ["raw/pegpatch/petals.webp", "assets/effects/db8-petals.png",
         "assets/effects/db8-petals.webp", "assets/effects/db8-petals.meta.json"],
        sheet_meta,
    ))
    for (sid, ko, en), part in zip(PETAL_IDS, parts):
        tile = fit_canvas(part, 256, 256, margin=0.06)
        rel = f"assets/effects/db8-petal-{sid}.png"
        pair(tile, rel, budget=60_000)
        entries.append((
            f"db8-petal-{sid}", f"말뚝텃밭 {ko} 꽃잎", f"Pegpatch {en} petal",
            "effect", f"petal,confetti,{sid}",
            ["raw/pegpatch/petals.webp", rel, rel.replace(".png", ".webp")],
            None,
        ))

    # N14 share card — 1200×630 opaque
    rgb = np.array(Image.open(RAW / "share-card.webp").convert("RGB"))
    share = crop_share_card(rgb, 1200, 630)
    pair(share, "assets/ui/db8-share-card.png", budget=200_000, opaque=True)
    entries.append((
        "db8-share-card", "말뚝텃밭 공유 카드", "Pegpatch share card",
        "ui", "share,og,preview,landscape",
        ["raw/pegpatch/share-card.webp", "assets/ui/db8-share-card.png", "assets/ui/db8-share-card.webp"],
        None,
    ))

    for e in entries:
        add(*e[:-1], meta=e[-1])
    print("pegpatch / game8 done,", len(entries), "entries")


if __name__ == "__main__":
    main()
