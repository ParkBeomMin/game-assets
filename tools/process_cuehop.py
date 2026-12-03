#!/usr/bin/env python3
"""Process Cuehop raw images: stagehand, floor, 6 trap props (split), bouquet, stage background, icon."""
from __future__ import annotations
import json, subprocess, sys
from datetime import date
from pathlib import Path
import numpy as np
from PIL import Image, ImageEnhance
from rembg import new_session

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import ROOT, OUT, WORK, remove_white_bg, crop_alpha, save_png, save_webp_under_budget, isolate_icon

RAW = ROOT / "raw" / "cuehop"
STYLE = ("Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, "
         "high quality, no text, no logos, no watermark.")
TOOL_URL = "https://muse.ai/thread/20a213be-6b6d-4c9f-8db9-8d57cb2923d1"
CREATED = "2026-12-03"
PROPS = ["trapdoor", "spikes", "sandbag", "barrel", "bells", "door"]  # left -> right in traps.webp


def pair(rgba, rel, budget=180_000, opaque=False):
    png = ROOT / rel; png.parent.mkdir(parents=True, exist_ok=True)
    if opaque:
        im = Image.fromarray(rgba, "RGB"); im.save(png, "PNG", optimize=True)
    else:
        im = Image.fromarray(rgba, "RGBA"); save_png(png, rgba)
    save_webp_under_budget(png.with_suffix(".webp"), im, budget=budget)
    print(f"  {rel} {im.size[0]}x{im.size[1]} webp={png.with_suffix('.webp').stat().st_size}")


def split_props(rgb):
    """Threshold matte (distance from white) + connected components, ordered left->right.
    rembg drops the grey spike strip, so a plain white-distance matte is used for this sheet."""
    import cv2
    d = 255 - rgb.astype(np.int32).min(axis=2)
    m = (d > 28).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    comps = sorted([i for i in range(1, n) if stats[i, 4] > 2000], key=lambda i: stats[i, 0])
    out = []
    for i in comps:
        x, y, w, h = stats[i, :4]
        mk = (lab == i).astype(np.uint8)
        cnts, _ = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        filled = np.zeros_like(mk); cv2.drawContours(filled, cnts, -1, 1, -1)
        filled = cv2.erode(filled, np.ones((3, 3), np.uint8))
        alpha = cv2.GaussianBlur(filled.astype(np.float32), (0, 0), 1.0)
        alpha = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
        rgba = np.dstack([rgb, alpha])
        out.append(crop_alpha(rgba[y:y + h, x:x + w].copy(), pad=6)[0])
    return out


def process_floor(im):
    return im.convert("RGB")


def process_bg(im):
    im = im.convert("RGB")
    return im


def add(id, ko, en, kind, tags, files, meta=None):
    cmd = [sys.executable, str(ROOT / "tools" / "add_asset.py"), "--id", id, "--name-ko", ko, "--name-en", en,
           "--kind", kind, "--tags", tags, "--style", STYLE, "--tool", "Muse", "--tool-url", TOOL_URL,
           "--created", CREATED, "--games", "cuehop", "--replace"]
    for f in files:
        role = "raw" if f.startswith("raw/") else ("meta" if f.endswith(".meta.json") else ("master" if f.endswith(".png") else "web"))
        cmd += ["--file", f"{role}={f}"]
    subprocess.check_call(cmd)
    if meta is not None:
        mp = ROOT / "manifest.json"; man = json.loads(mp.read_text())
        for a in man["assets"]:
            if a["id"] == id: a["meta"] = meta
        man["updated"] = date.today().isoformat()
        mp.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n")


def main():
    s = new_session("u2net")
    for d in ("characters", "pieces", "backgrounds", "icons", "textures"): (OUT / d).mkdir(parents=True, exist_ok=True)
    entries = []
    rgb = np.array(Image.open(RAW / "stagehand.webp").convert("RGB"))
    sh = crop_alpha(remove_white_bg(rgb, s), pad=8)[0]
    pair(sh, "assets/characters/cuehop-stagehand.png", budget=200_000)
    entries.append(("cuehop-stagehand", "큐홉 무대 도우미", "Cuehop stagehand", "character", "player,cardboard,stagehand",
                    ["raw/cuehop/stagehand.webp", "assets/characters/cuehop-stagehand.png", "assets/characters/cuehop-stagehand.webp"], None))

    fl = Image.open(RAW / "floor.webp").convert("RGB"); pair(np.array(fl), "assets/textures/cuehop-floor.png", budget=220_000, opaque=True)
    entries.append(("cuehop-floor", "큐홉 무대 바닥", "Cuehop stage floor", "other", "wood,floor,planks,texture",
                    ["raw/cuehop/floor.webp", "assets/textures/cuehop-floor.png", "assets/textures/cuehop-floor.webp"], None))

    rgb = np.array(Image.open(RAW / "traps.webp").convert("RGB"))
    parts = split_props(rgb)
    print("props found", len(parts))
    assert len(parts) == 6, len(parts)
    names_ko = {"trapdoor": "트랩도어", "spikes": "가시 판", "sandbag": "모래주머니", "barrel": "굴러가는 통", "bells": "종 막대", "door": "출구 문"}
    for nm, p in zip(PROPS, parts):
        pair(p, f"assets/pieces/cuehop-{nm}.png", budget=120_000)
        entries.append((f"cuehop-{nm}", f"큐홉 {names_ko[nm]}", f"Cuehop {nm}", "piece", f"trap,prop,{nm}",
                        ["raw/cuehop/traps.webp", f"assets/pieces/cuehop-{nm}.png", f"assets/pieces/cuehop-{nm}.webp"], None))

    rgb = np.array(Image.open(RAW / "bouquet.webp").convert("RGB"))
    bq = crop_alpha(remove_white_bg(rgb, s), pad=8)[0]
    pair(bq, "assets/pieces/cuehop-bouquet.png", budget=150_000)
    entries.append(("cuehop-bouquet", "큐홉 꽃다발", "Cuehop bouquet", "piece", "pickup,flowers",
                    ["raw/cuehop/bouquet.webp", "assets/pieces/cuehop-bouquet.png", "assets/pieces/cuehop-bouquet.webp"], None))

    bg = Image.open(RAW / "background.webp").convert("RGB")
    bgp = OUT / "backgrounds" / "cuehop-background.png"; bg.save(bgp, "PNG", optimize=True)
    save_webp_under_budget(bgp.with_suffix(".webp"), bg, budget=260_000)
    entries.append(("cuehop-background", "큐홉 무대 배경", "Cuehop stage background", "background", "theatre,curtain,16:9",
                    ["raw/cuehop/background.webp", "assets/backgrounds/cuehop-background.png", "assets/backgrounds/cuehop-background.webp"], None))

    rgb = np.array(Image.open(RAW / "icon.webp").convert("RGB"))
    out = isolate_icon(rgb); ic = out[0] if isinstance(out, tuple) else out
    pair(ic, "assets/icons/cuehop-icon.png", budget=200_000)
    entries.append(("cuehop-icon", "큐홉 아이콘", "Cuehop icon", "icon", "app,stagehand",
                    ["raw/cuehop/icon.webp", "assets/icons/cuehop-icon.png", "assets/icons/cuehop-icon.webp"], None))
    for e in entries: add(*e[:-1], meta=e[-1])
    print("cuehop done")


if __name__ == "__main__":
    main()
