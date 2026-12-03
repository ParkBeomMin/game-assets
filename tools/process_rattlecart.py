#!/usr/bin/env python3
"""Process Rattlecart raw images; record axle nub and wheel hub anchors in hull metres."""
from __future__ import annotations
import json, sys
from datetime import date
from pathlib import Path
import numpy as np
from PIL import Image, ImageEnhance
from rembg import new_session

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import (
    ROOT, OUT, WORK, remove_white_bg, crop_alpha, save_png, save_webp_under_budget, isolate_icon,
)

RAW = ROOT / "raw" / "rattlecart"
STYLE = (
    "Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, "
    "high quality, no text, no logos, no watermark."
)
TOOL_URL = "https://muse.ai/thread/20a213be-6b6d-4c9f-8db9-8d57cb2923d1"
CREATED = "2026-12-03"
# Physics anchors (metres, hull-local) — metadata only, never changed
WHEEL_ANCHORS = [(-0.75, -0.25), (0.75, -0.25)]
WHEEL_RADIUS = 0.42


def write_pair(rgba, rel, budget=180_000, opaque=False):
    png = ROOT / rel
    png.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(rgba if not opaque else (rgba[..., :3] if rgba.ndim == 3 and rgba.shape[-1] == 4 else rgba),
                         "RGBA" if not opaque else "RGB")
    if opaque:
        im.save(png, "PNG", optimize=True)
    else:
        save_png(png, rgba)
    save_webp_under_budget(png.with_suffix(".webp"), im, budget=budget)
    print(f"  {rel} {im.size[0]}x{im.size[1]} png={png.stat().st_size} webp={png.with_suffix('.webp').stat().st_size}")


def axle_nubs(rgba: np.ndarray) -> dict:
    """Find two downward stubs under the body; return pixel fractions and derived hull mapping."""
    a = rgba[..., 3] > 20
    h, w = a.shape
    ys, xs = np.where(a)
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    # bottom 18% of the opaque bbox is where the nubs live
    band0 = y0 + int((y1 - y0) * 0.82)
    band = a.copy()
    band[:band0] = False
    # project to x histogram
    col = band.sum(axis=0).astype(np.float64)
    # two peaks
    # smooth
    k = max(3, w // 80)
    ker = np.ones(k) / k
    sm = np.convolve(col, ker, mode="same")
    # find peaks separated by at least 0.25 of body width
    min_sep = max(8, int(0.25 * (x1 - x0)))
    peaks = []
    for i in range(1, w - 1):
        if sm[i] >= sm[i - 1] and sm[i] > sm[i + 1] and sm[i] > 0:
            peaks.append((sm[i], i))
    peaks.sort(reverse=True)
    chosen = []
    for _, i in peaks:
        if all(abs(i - j) >= min_sep for j in chosen):
            chosen.append(i)
        if len(chosen) == 2:
            break
    if len(chosen) < 2:
        # fallback: 25% and 75% of bbox width at bottom
        chosen = [x0 + int((x1 - x0) * 0.28), x0 + int((x1 - x0) * 0.72)]
    chosen.sort()
    nubs = []
    for cx in chosen:
        sl = band[:, max(0, cx - min_sep // 2): min(w, cx + min_sep // 2)]
        yy, xx = np.where(sl)
        if len(xx):
            px = (max(0, cx - min_sep // 2) + xx.mean()) / w
            py = yy.mean() / h if True else 0
            # use global y of those pixels
            ys2, xs2 = np.where(band[:, max(0, cx - min_sep // 2): min(w, cx + min_sep // 2)])
            py = float((ys2.mean()) / h)
            px = float((max(0, cx - min_sep // 2) + xs2.mean()) / w)
        else:
            px, py = cx / w, (band0 + (h - band0) / 2) / h
        nubs.append({"cx": float(px), "cy": float(py)})
    # Map: nubs[0] -> (-0.75,-0.25), nubs[1] -> (0.75,-0.25)
    # scale_x such that (nubs[1].cx-nubs[0].cx)*width_px corresponds to 1.5 m
    # We'll store fractions; the game computes metres.
    # Also estimate chassis origin (0,0) in sprite fractions:
    # midpoint x of nubs is x=0; y = nub_y + 0.25m, and 1.5m = dx_frac, so 1m = dx_frac/1.5
    dx = nubs[1]["cx"] - nubs[0]["cx"]  # fraction of sprite width = 1.5 m
    metres_per_width = 1.5 / max(dx, 1e-6)
    metres_per_height = metres_per_width * (h / w)
    origin = {
        "cx": (nubs[0]["cx"] + nubs[1]["cx"]) / 2,
        "cy": (nubs[0]["cy"] + nubs[1]["cy"]) / 2 - 0.25 / metres_per_height,
    }
    return {"nubs": nubs, "origin": origin, "metresPerWidth": metres_per_width, "width": w, "height": h}


def wheel_hub(rgba: np.ndarray) -> dict:
    a = rgba[..., 3] > 16
    ys, xs = np.where(a)
    h, w = a.shape
    # hub = centroid; radius = max distance of opaque from center, in fractions of width
    cx, cy = float(xs.mean() / w), float(ys.mean() / h)
    # visual radius in sprite-width fractions
    # use mean of bbox half-size
    rw = (xs.max() - xs.min()) / 2 / w
    rh = (ys.max() - ys.min()) / 2 / h
    r = float((rw + rh * (h / w)) / 2)
    return {"cx": cx, "cy": cy, "r": r, "width": w, "height": h}


def process_bg(im: Image.Image) -> Image.Image:
    """Keep mostly sky; crop away the lower hill/garage so it won't fight the code terrain."""
    w, h = im.size
    # keep the top 58% (sky + distant hills), drop sand dune / garage in the lower third+
    im = im.crop((0, 0, w, int(h * 0.58))).convert("RGB")
    im = ImageEnhance.Brightness(im).enhance(0.9)
    return im


def add(id, name_ko, name_en, kind, tags, files, meta=None):
    import subprocess
    cmd = [sys.executable, str(ROOT / "tools" / "add_asset.py"),
           "--id", id, "--name-ko", name_ko, "--name-en", name_en,
           "--kind", kind, "--tags", tags, "--style", STYLE,
           "--tool", "Muse", "--tool-url", TOOL_URL,
           "--created", CREATED, "--games", "rattlecart", "--replace"]
    for f in files:
        role = "raw" if f.startswith("raw/") else ("meta" if f.endswith(".meta.json") else ("master" if f.endswith(".png") else "web"))
        cmd += ["--file", f"{role}={f}"]
    subprocess.check_call(cmd)
    if meta is not None:
        man_path = ROOT / "manifest.json"
        man = json.loads(man_path.read_text())
        for a in man["assets"]:
            if a["id"] == id:
                a["meta"] = meta
        man["updated"] = date.today().isoformat()
        man_path.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n")


def main():
    session = new_session("u2net")
    (OUT / "characters").mkdir(parents=True, exist_ok=True)
    (OUT / "pieces").mkdir(parents=True, exist_ok=True)
    (OUT / "backgrounds").mkdir(parents=True, exist_ok=True)
    (OUT / "icons").mkdir(parents=True, exist_ok=True)

    rgb = np.array(Image.open(RAW / "body.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    write_pair(rgba, "assets/characters/rattlecart-body.png")
    body_meta = axle_nubs(rgba)
    (OUT / "characters" / "rattlecart-body.meta.json").write_text(json.dumps(body_meta, indent=2) + "\n")
    print("body", body_meta)

    rgb = np.array(Image.open(RAW / "wheel.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=6)[0]
    write_pair(rgba, "assets/pieces/rattlecart-wheel.png")
    wheel_meta = wheel_hub(rgba)
    (OUT / "pieces" / "rattlecart-wheel.meta.json").write_text(json.dumps(wheel_meta, indent=2) + "\n")
    print("wheel", wheel_meta)

    rgb = np.array(Image.open(RAW / "token.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=6)[0]
    write_pair(rgba, "assets/pieces/rattlecart-token.png")

    rgb = np.array(Image.open(RAW / "goal.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    write_pair(rgba, "assets/pieces/rattlecart-goal.png", budget=220_000)

    bg = process_bg(Image.open(RAW / "background.webp"))
    bg_png = OUT / "backgrounds" / "rattlecart-background.png"
    bg.save(bg_png, "PNG", optimize=True)
    save_webp_under_budget(bg_png.with_suffix(".webp"), bg, budget=200_000)
    print("bg", bg.size, bg_png.stat().st_size, bg_png.with_suffix(".webp").stat().st_size)

    rgb = np.array(Image.open(RAW / "icon.webp").convert("RGB"))
    out = isolate_icon(rgb)
    rgba = out[0] if isinstance(out, tuple) else out
    write_pair(rgba, "assets/icons/rattlecart-icon.png", budget=200_000)

    entries = [
        ("rattlecart-body", "덜컹카트 차체", "Rattlecart body", "character", "cart,axle,vehicle",
         ["raw/rattlecart/body.webp", "assets/characters/rattlecart-body.png", "assets/characters/rattlecart-body.webp", "assets/characters/rattlecart-body.meta.json"], body_meta),
        ("rattlecart-wheel", "덜컹카트 바퀴", "Rattlecart wheel", "piece", "wheel,hub",
         ["raw/rattlecart/wheel.webp", "assets/pieces/rattlecart-wheel.png", "assets/pieces/rattlecart-wheel.webp", "assets/pieces/rattlecart-wheel.meta.json"], wheel_meta),
        ("rattlecart-token", "덜컹카트 토큰", "Rattlecart token", "piece", "nut,collectible",
         ["raw/rattlecart/token.webp", "assets/pieces/rattlecart-token.png", "assets/pieces/rattlecart-token.webp"], None),
        ("rattlecart-goal", "덜컹카트 골 아치", "Rattlecart goal arch", "piece", "arch,goal",
         ["raw/rattlecart/goal.webp", "assets/pieces/rattlecart-goal.png", "assets/pieces/rattlecart-goal.webp"], None),
        ("rattlecart-background", "덜컹카트 배경", "Rattlecart background", "background", "sky,desert,16:9",
         ["raw/rattlecart/background.webp", "assets/backgrounds/rattlecart-background.png", "assets/backgrounds/rattlecart-background.webp"], None),
        ("rattlecart-icon", "덜컹카트 아이콘", "Rattlecart icon", "icon", "app,cart",
         ["raw/rattlecart/icon.webp", "assets/icons/rattlecart-icon.png", "assets/icons/rattlecart-icon.webp"], None),
    ]
    for e in entries:
        add(*e[:-1], meta=e[-1])
    print("rattlecart done")


if __name__ == "__main__":
    main()
