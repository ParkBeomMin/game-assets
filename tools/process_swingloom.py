#!/usr/bin/env python3
"""Process Swingloom raw images into transparent masters, webp, and sprite anchors."""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
from rembg import new_session

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_handhoard import (  # type: ignore
    ROOT, OUT, WORK, defringe_white, remove_white_bg, crop_alpha,
    save_png, save_webp_under_budget, file_info, isolate_icon,
)

RAW = ROOT / "raw" / "swingloom"
STYLE = (
    "Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, "
    "high quality, no text, no logos, no watermark."
)
TOOL_URL = "https://muse.ai/thread/20a213be-6b6d-4c9f-8db9-8d57cb2923d1"
CREATED = "2026-12-03"


def isolate_icon_safe(rgba: np.ndarray) -> np.ndarray:
    """Prefer process_handhoard.isolate_icon; fall back to bbox crop."""
    try:
        from process_handhoard import isolate_icon as iso
        return iso(rgba)
    except Exception:
        cropped, _ = crop_alpha(rgba, pad=4)
        return cropped


def write_pair(rgba: np.ndarray, rel_png: str, budget: int = 180_000) -> None:
    png = ROOT / rel_png
    webp = png.with_suffix(".webp")
    png.parent.mkdir(parents=True, exist_ok=True)
    save_png(png, rgba)
    save_webp_under_budget(webp, Image.fromarray(rgba, "RGBA"), budget=budget)
    print(f"  {rel_png} {rgba.shape[1]}x{rgba.shape[0]} png={png.stat().st_size} webp={webp.stat().st_size}")


def hook_and_body(rgba: np.ndarray) -> dict:
    """Anchors as fractions of cropped sprite: hook (top ring) and body center."""
    a = rgba[..., 3] > 16
    h, w = a.shape
    ys, xs = np.where(a)
    # hook: top 8% of opaque bbox
    y_min, y_max = ys.min(), ys.max()
    x_min, x_max = xs.min(), xs.max()
    top = y_min + max(2, int((y_max - y_min) * 0.10))
    hook_mask = a.copy(); hook_mask[top:] = False
    if hook_mask.any():
        hy, hx = np.where(hook_mask)
        hook = (float(hx.mean() / w), float(hy.mean() / h))
    else:
        hook = (0.5, 0.08)
    # body: opaque pixels between 15% and 78% of height (exclude hook + feet)
    y0 = y_min + int((y_max - y_min) * 0.15)
    y1 = y_min + int((y_max - y_min) * 0.78)
    body = a.copy()
    body[:y0] = False
    body[y1:] = False
    if body.any():
        by, bx = np.where(body)
        body_c = (float(bx.mean() / w), float(by.mean() / h))
    else:
        body_c = (0.5, 0.48)
    return {"hook": {"cx": hook[0], "cy": hook[1]}, "body": {"cx": body_c[0], "cy": body_c[1]}}


def pin_hole_center(rgba: np.ndarray) -> dict:
    """Center of the inner transparent hole (attach point), plus top loop."""
    a = rgba[..., 3]
    h, w = a.shape
    solid = a > 16
    # flood-fill background from corners, remaining transparent is the hole
    from collections import deque
    bg = np.zeros((h, w), dtype=bool)
    q = deque()
    for y, x in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        if a[y, x] <= 16:
            q.append((y, x)); bg[y, x] = True
    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and not bg[ny, nx] and a[ny, nx] <= 16:
                bg[ny, nx] = True
                q.append((ny, nx))
    hole = (~solid) & (~bg)
    if hole.any():
        hy, hx = np.where(hole)
        hole_c = (float(hx.mean() / w), float(hy.mean() / h))
    else:
        # fallback: centroid of the lower 80% (the ring, not the top loop)
        ys, xs = np.where(solid)
        y_cut = ys.min() + int((ys.max() - ys.min()) * 0.22)
        m = solid.copy(); m[:y_cut] = False
        yy, xx = np.where(m)
        hole_c = (float(xx.mean() / w), float(yy.mean() / h))
    ys, xs = np.where(solid)
    loop_cut = ys.min() + int((ys.max() - ys.min()) * 0.18)
    loop = solid.copy(); loop[loop_cut:] = False
    if loop.any():
        ly, lx = np.where(loop)
        loop_c = (float(lx.mean() / w), float(ly.mean() / h))
    else:
        loop_c = (0.5, 0.08)
    return {"hole": {"cx": hole_c[0], "cy": hole_c[1]}, "loop": {"cx": loop_c[0], "cy": loop_c[1]}}


def spark_center(rgba: np.ndarray) -> dict:
    a = rgba[..., 3] > 16
    ys, xs = np.where(a)
    h, w = a.shape
    return {"cx": float(xs.mean() / w), "cy": float(ys.mean() / h)}


def process_bg(im: Image.Image) -> Image.Image:
    """Center-weight the open water and gently darken the dock edges."""
    w, h = im.size
    # crop 8% from each side (busy docks) but keep some lantern posts
    x0, x1 = int(w * 0.08), int(w * 0.92)
    y0, y1 = int(h * 0.02), int(h * 0.98)
    im = im.crop((x0, y0, x1, y1)).convert("RGB")
    # slightly darken so a bright lantern character reads on top
    im = ImageEnhance.Brightness(im).enhance(0.78)
    im = ImageEnhance.Contrast(im).enhance(1.08)
    arr = np.array(im).astype(np.float32)
    hh, ww = arr.shape[:2]
    xx = np.linspace(-1, 1, ww)
    yy = np.linspace(-1, 1, hh)
    X, Y = np.meshgrid(xx, yy)
    # darken lower-left and lower-right docks more
    dock = np.clip((np.abs(X) - 0.35) / 0.55, 0, 1) * np.clip((Y - 0.05) / 0.7, 0, 1)
    shade = 1.0 - 0.45 * dock[..., None]
    # mild overall vignette
    vig = 1.0 - 0.18 * np.clip((X * X + (Y * 0.7) ** 2) ** 0.9, 0, 1)[..., None]
    arr = np.clip(arr * shade * vig, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def add(id: str, name_ko: str, name_en: str, kind: str, tags: str, files: list[str], meta=None, prompt=""):
    import subprocess
    cmd = [
        sys.executable, str(ROOT / "tools" / "add_asset.py"),
        "--id", id, "--name-ko", name_ko, "--name-en", name_en,
        "--kind", kind, "--tags", tags, "--style", STYLE,
        "--tool", "Muse", "--tool-url", TOOL_URL,
        "--created", CREATED, "--games", "swingloom", "--replace",
    ]
    if prompt:
        pf = WORK / f"{id}.txt"
        WORK.mkdir(parents=True, exist_ok=True)
        pf.write_text(prompt)
        cmd += ["--prompt-file", str(pf)]
    for f in files:
        # add_asset wants --file role=rel
        role = "raw"
        if f.startswith("assets/") and f.endswith(".png"):
            role = "master"
        elif f.startswith("assets/") and f.endswith(".webp"):
            role = "web"
        elif f.endswith(".meta.json"):
            role = "meta"
        elif f.startswith("raw/"):
            role = "raw"
        cmd += ["--file", f"{role}={f}"]
    if meta is not None:
        mp = WORK / f"{id}.meta.json"
        mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
        # add_asset --meta? check
    subprocess.check_call(cmd)
    if meta is not None:
        # attach meta onto the entry if CLI has no --meta-json
        man_path = ROOT / "manifest.json"
        man = json.loads(man_path.read_text())
        for a in man["assets"]:
            if a["id"] == id:
                a["meta"] = meta
        man["updated"] = date.today().isoformat()
        man_path.write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    session = new_session("u2net")
    (OUT / "characters").mkdir(parents=True, exist_ok=True)
    (OUT / "pieces").mkdir(parents=True, exist_ok=True)
    (OUT / "backgrounds").mkdir(parents=True, exist_ok=True)
    (OUT / "icons").mkdir(parents=True, exist_ok=True)
    (OUT / "effects").mkdir(parents=True, exist_ok=True)

    # pip
    rgb = np.array(Image.open(RAW / "pip.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=10)[0]
    write_pair(rgba, "assets/characters/swingloom-pip.png")
    pip_meta = hook_and_body(rgba)
    pip_meta.update({"width": int(rgba.shape[1]), "height": int(rgba.shape[0])})
    (OUT / "characters" / "swingloom-pip.meta.json").write_text(json.dumps(pip_meta, indent=2) + "\n")
    print("pip anchors", pip_meta)

    # pin
    rgb = np.array(Image.open(RAW / "pin.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    write_pair(rgba, "assets/pieces/swingloom-pin.png")
    pin_meta = pin_hole_center(rgba)
    pin_meta.update({"width": int(rgba.shape[1]), "height": int(rgba.shape[0])})
    (OUT / "pieces" / "swingloom-pin.meta.json").write_text(json.dumps(pin_meta, indent=2) + "\n")
    print("pin anchors", pin_meta)

    # goal
    rgb = np.array(Image.open(RAW / "goal.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    write_pair(rgba, "assets/pieces/swingloom-goal.png", budget=220_000)
    gh, gw = rgba.shape[0], rgba.shape[1]
    goal_meta = {"width": gw, "height": gh, "apex": {"cx": 0.5, "cy": 0.08}}
    # find lamp at top
    a = rgba[..., 3] > 16
    ys, xs = np.where(a)
    top = ys.min() + int((ys.max() - ys.min()) * 0.12)
    topm = a.copy(); topm[top:] = False
    if topm.any():
        ty, tx = np.where(topm)
        goal_meta["apex"] = {"cx": float(tx.mean() / gw), "cy": float(ty.mean() / gh)}
    (OUT / "pieces" / "swingloom-goal.meta.json").write_text(json.dumps(goal_meta, indent=2) + "\n")
    print("goal", goal_meta)

    # spark
    rgb = np.array(Image.open(RAW / "spark.webp").convert("RGB"))
    rgba = crop_alpha(remove_white_bg(rgb, session), pad=8)[0]
    write_pair(rgba, "assets/effects/swingloom-spark.png")
    spark_meta = spark_center(rgba)
    spark_meta.update({"width": int(rgba.shape[1]), "height": int(rgba.shape[0])})
    (OUT / "effects" / "swingloom-spark.meta.json").write_text(json.dumps(spark_meta, indent=2) + "\n")
    print("spark", spark_meta)

    # background
    bg = process_bg(Image.open(RAW / "background.webp"))
    bg_png = OUT / "backgrounds" / "swingloom-background.png"
    bg_png.parent.mkdir(parents=True, exist_ok=True)
    bg.save(bg_png, "PNG", optimize=True)
    save_webp_under_budget(bg_png.with_suffix(".webp"), bg, budget=220_000)
    print("bg", bg.size, bg_png.stat().st_size, bg_png.with_suffix('.webp').stat().st_size)

    # icon (rounded-square plate: isolate by plate edge, not rembg)
    rgb = np.array(Image.open(RAW / "icon.webp").convert("RGB"))
    try:
        from process_handhoard import isolate_icon
        out = isolate_icon(rgb)
        rgba = out[0] if isinstance(out, tuple) else out
    except Exception as e:
        print("isolate_icon fallback", e)
        rgba = isolate_icon_safe(remove_white_bg(rgb, session))
    write_pair(rgba, "assets/icons/swingloom-icon.png", budget=200_000)

    # register
    entries = [
        ("swingloom-pip", "스윙룸 핍", "Swingloom Pip", "character", "lantern,player,hook",
         ["raw/swingloom/pip.webp", "assets/characters/swingloom-pip.png", "assets/characters/swingloom-pip.webp", "assets/characters/swingloom-pip.meta.json"], pip_meta),
        ("swingloom-pin", "스윙룸 핀", "Swingloom pin", "piece", "ring,anchor",
         ["raw/swingloom/pin.webp", "assets/pieces/swingloom-pin.png", "assets/pieces/swingloom-pin.webp", "assets/pieces/swingloom-pin.meta.json"], pin_meta),
        ("swingloom-goal", "스윙룸 골 아치", "Swingloom goal arch", "piece", "arch,goal",
         ["raw/swingloom/goal.webp", "assets/pieces/swingloom-goal.png", "assets/pieces/swingloom-goal.webp", "assets/pieces/swingloom-goal.meta.json"], goal_meta),
        ("swingloom-spark", "스윙룸 스파크", "Swingloom spark", "effect", "star,collectible",
         ["raw/swingloom/spark.webp", "assets/effects/swingloom-spark.png", "assets/effects/swingloom-spark.webp", "assets/effects/swingloom-spark.meta.json"], spark_meta),
        ("swingloom-background", "스윙룸 배경", "Swingloom background", "background", "harbor,dusk,16:9",
         ["raw/swingloom/background.webp", "assets/backgrounds/swingloom-background.png", "assets/backgrounds/swingloom-background.webp"], None),
        ("swingloom-icon", "스윙룸 아이콘", "Swingloom icon", "icon", "app,lantern",
         ["raw/swingloom/icon.webp", "assets/icons/swingloom-icon.png", "assets/icons/swingloom-icon.webp"], None),
    ]
    for e in entries:
        add(*e[:-1], meta=e[-1])
    print("done")


if __name__ == "__main__":
    main()
