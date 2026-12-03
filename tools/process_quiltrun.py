#!/usr/bin/env python3
"""Process Quiltrun raw images: table (inner well), cloth, 8 swatches, needle, icon."""
from __future__ import annotations
import json, subprocess, sys
from datetime import date
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from rembg import new_session

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import ROOT, OUT, WORK, remove_white_bg, crop_alpha, save_png, save_webp_under_budget, isolate_icon

RAW = ROOT / "raw" / "quiltrun"
STYLE = ("Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, "
         "high quality, no text, no logos, no watermark.")
TOOL_URL = "https://muse.ai/thread/20a213be-6b6d-4c9f-8db9-8d57cb2923d1"
CREATED = "2026-12-03"
SWATCH_IDS = [
    ("lime", "라임", "lime"),
    ("red", "빨강", "red"),
    ("sky", "하늘", "sky"),
    ("pink", "분홍", "pink"),
    ("indigo", "남색", "indigo"),
    ("cyan", "시안", "cyan"),
    ("rose", "장미", "rose"),
    ("olive", "올리브", "olive-gold"),
]


def pair(rgba, rel, budget=180_000, opaque=False):
    png = ROOT / rel
    png.parent.mkdir(parents=True, exist_ok=True)
    if opaque:
        im = Image.fromarray(rgba if rgba.ndim == 2 or rgba.shape[-1] == 3 else rgba[..., :3], "RGB")
        im.save(png, "PNG", optimize=True)
    else:
        im = Image.fromarray(rgba, "RGBA")
        save_png(png, rgba)
    save_webp_under_budget(png.with_suffix(".webp"), im, budget=budget)
    print(f"  {rel} {im.size[0]}x{im.size[1]} webp={png.with_suffix('.webp').stat().st_size}")


def table_well(im: Image.Image) -> dict:
    """Find the inner recessed tray by walking out from the centre until the brighter wood rim."""
    arr = np.array(im.convert("RGB"))
    h, w = arr.shape[:2]
    lum = arr.mean(axis=2)
    bandx = lum[int(h * 0.45):int(h * 0.55)].mean(axis=0)
    bandy = lum[:, int(w * 0.45):int(w * 0.55)].mean(axis=1)

    def walk(a, mid, step):
        v0 = a[mid]
        i = mid
        while 0 <= i + step < len(a):
            j = i + step
            if a[j] > v0 + 12 and a[j] > 70:
                return i
            i = j
        return i

    x0, x1 = walk(bandx, w // 2, -1), walk(bandx, w // 2, 1)
    y0, y1 = walk(bandy, h // 2, -1), walk(bandy, h // 2, 1)
    tw, th = x1 - x0, y1 - y0
    side = min(tw, th)
    sx = x0 + (tw - side) // 2
    sy = y0 + (th - side) // 2
    meta = {
        "width": w,
        "height": h,
        "tray": {"x": x0 / w, "y": y0 / h, "w": tw / w, "h": th / h},
        "well": {"x": sx / w, "y": sy / h, "w": side / w, "h": side / h},
    }
    print("table well", meta)
    return meta


def split_swatches(rgb: np.ndarray):
    """Eight coloured squares on white, left-to-right, top row then bottom."""
    d = 255 - rgb.astype(np.int32).min(axis=2)
    m = (d > 28).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    comps = sorted([i for i in range(1, n) if stats[i, 4] > 2000], key=lambda i: (stats[i, 1] // 80, stats[i, 0]))
    out = []
    for i in comps:
        x, y, w, h = stats[i, :4]
        mk = (lab == i).astype(np.uint8)
        cnts, _ = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(mk)
        cv2.drawContours(filled, cnts, -1, 1, -1)
        filled = cv2.erode(filled, np.ones((3, 3), np.uint8))
        alpha = cv2.GaussianBlur(filled.astype(np.float32), (0, 0), 1.0)
        alpha = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
        rgba = np.dstack([rgb, alpha])
        out.append(crop_alpha(rgba[y:y + h, x:x + w].copy(), pad=4)[0])
    return out


def add(id, ko, en, kind, tags, files, meta=None):
    cmd = [sys.executable, str(ROOT / "tools" / "add_asset.py"), "--id", id, "--name-ko", ko, "--name-en", en,
           "--kind", kind, "--tags", tags, "--style", STYLE, "--tool", "Muse", "--tool-url", TOOL_URL,
           "--created", CREATED, "--games", "quiltrun", "--replace"]
    for f in files:
        role = "raw" if f.startswith("raw/") else ("meta" if f.endswith(".meta.json") else ("master" if f.endswith(".png") else "web"))
        cmd += ["--file", f"{role}={f}"]
    subprocess.check_call(cmd)
    if meta is not None:
        mp = ROOT / "manifest.json"
        man = json.loads(mp.read_text())
        for a in man["assets"]:
            if a["id"] == id:
                a["meta"] = meta
        man["updated"] = date.today().isoformat()
        mp.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n")


def main():
    s = new_session("u2net")
    for d in ("backgrounds", "textures", "pieces", "characters", "icons"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    entries = []

    table = Image.open(RAW / "table.webp").convert("RGB")
    well = table_well(table)
    meta_path = OUT / "backgrounds" / "quiltrun-table.meta.json"
    meta_path.write_text(json.dumps(well, indent=2) + "\n")
    pair(np.array(table), "assets/backgrounds/quiltrun-table.png", budget=260_000, opaque=True)
    entries.append(("quiltrun-table", "퀼트런 재봉 테이블", "Quiltrun sewing table", "background", "table,wood,sewing",
                    ["raw/quiltrun/table.webp", "assets/backgrounds/quiltrun-table.png",
                     "assets/backgrounds/quiltrun-table.webp", "assets/backgrounds/quiltrun-table.meta.json"], well))

    cloth = Image.open(RAW / "cloth.webp").convert("RGB")
    pair(np.array(cloth), "assets/textures/quiltrun-cloth.png", budget=220_000, opaque=True)
    entries.append(("quiltrun-cloth", "퀼트런 밑천", "Quiltrun backing cloth", "other", "cloth,quilt,texture,backing",
                    ["raw/quiltrun/cloth.webp", "assets/textures/quiltrun-cloth.png", "assets/textures/quiltrun-cloth.webp"], None))

    rgb = np.array(Image.open(RAW / "swatches.webp").convert("RGB"))
    parts = split_swatches(rgb)
    print("swatches found", len(parts))
    assert len(parts) == 8, len(parts)
    sheet_files = ["raw/quiltrun/swatches.webp"]
    # also keep the sheet itself
    pair(rgb, "assets/pieces/quiltrun-swatches.png", budget=180_000, opaque=True)
    sheet_files += ["assets/pieces/quiltrun-swatches.png", "assets/pieces/quiltrun-swatches.webp"]
    entries.append(("quiltrun-swatches", "퀼트런 천 조각 모음", "Quiltrun fabric swatches", "piece", "fabric,swatch,set",
                    sheet_files, None))
    for (sid, ko, en), p in zip(SWATCH_IDS, parts):
        rel = f"assets/pieces/quiltrun-swatch-{sid}.png"
        pair(p, rel, budget=80_000)
        entries.append((f"quiltrun-swatch-{sid}", f"퀼트런 {ko} 천", f"Quiltrun {en} swatch", "piece", f"fabric,swatch,{sid}",
                        ["raw/quiltrun/swatches.webp", rel, rel.replace(".png", ".webp")], None))

    rgb = np.array(Image.open(RAW / "needle.webp").convert("RGB"))
    needle = crop_alpha(remove_white_bg(rgb, s), pad=8)[0]
    pair(needle, "assets/characters/quiltrun-needle.png", budget=160_000)
    # tip is the lowest opaque pixel; body is the thimble (upper mass)
    a = needle[..., 3] > 16
    ys, xs = np.where(a)
    hh, ww = a.shape
    tip = {"cx": float(xs[ys == ys.max()].mean() / ww), "cy": float(ys.max() / hh)}
    # thimble: opaque in the upper 70%
    body = a.copy(); body[int(hh * 0.70):] = False
    if body.any():
        by, bx = np.where(body)
        body_c = {"cx": float(bx.mean() / ww), "cy": float(by.mean() / hh)}
    else:
        body_c = {"cx": 0.5, "cy": 0.4}
    nmeta = {"tip": tip, "body": body_c, "width": ww, "height": hh}
    nmp = OUT / "characters" / "quiltrun-needle.meta.json"
    nmp.write_text(json.dumps(nmeta, indent=2) + "\n")
    print("needle", nmeta)
    entries.append(("quiltrun-needle", "퀼트런 바늘 골무", "Quiltrun needle thimble", "character", "needle,thimble,player",
                    ["raw/quiltrun/needle.webp", "assets/characters/quiltrun-needle.png",
                     "assets/characters/quiltrun-needle.webp", "assets/characters/quiltrun-needle.meta.json"], nmeta))

    rgb = np.array(Image.open(RAW / "icon.webp").convert("RGB"))
    out = isolate_icon(rgb)
    ic = out[0] if isinstance(out, tuple) else out
    pair(ic, "assets/icons/quiltrun-icon.png", budget=200_000)
    entries.append(("quiltrun-icon", "퀼트런 아이콘", "Quiltrun icon", "icon", "app,quilt,needle",
                    ["raw/quiltrun/icon.webp", "assets/icons/quiltrun-icon.png", "assets/icons/quiltrun-icon.webp"], None))

    for e in entries:
        add(*e[:-1], meta=e[-1])
    print("quiltrun done")


if __name__ == "__main__":
    main()
