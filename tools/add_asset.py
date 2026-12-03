#!/usr/bin/env python3
"""Add or update an entry in manifest.json.

Example:
  python tools/add_asset.py \\
    --id handhoard-board \\
    --name-ko "한줌모아 보드" --name-en "Handhoard board" \\
    --kind board --tags mancala,wood,kalah \\
    --style "Bright, soft, cute 3D ..." \\
    --tool Muse --tool-url https://muse.ai/thread/... \\
    --prompt-file prompts/board.txt --created 2026-12-03 \\
    --games handhoard \\
    --file raw=raw/handhoard/board.webp \\
    --file master=assets/boards/handhoard-board.png \\
    --file web=assets/boards/handhoard-board.webp \\
    --file meta=assets/boards/handhoard-board.meta.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "manifest.json"
KINDS = ("board", "piece", "background", "icon", "ui", "character", "effect", "other")


def file_info(rel: str) -> dict:
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"file not found: {rel}")
    info = {
        "path": rel.replace("\\", "/"),
        "bytes": path.stat().st_size,
        "format": path.suffix.lstrip(".").lower(),
    }
    try:
        from PIL import Image
        im = Image.open(path)
        info["width"] = im.size[0]
        info["height"] = im.size[1]
        trans = False
        if im.mode in {"RGBA", "LA"} or (im.mode == "P" and "transparency" in im.info):
            if "A" in im.getbands():
                extrema = im.getchannel("A").getextrema()
                trans = bool(extrema and extrema[0] < 255)
            else:
                trans = "transparency" in im.info
        info["transparent"] = trans
    except Exception:
        pass
    return info


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {
        "version": 1,
        "title": {"ko": "에셋 모음", "en": "Asset library"},
        "updated": date.today().isoformat(),
        "styleDefault": "",
        "assets": [],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Add or update a manifest.json asset entry.")
    ap.add_argument("--id", required=True)
    ap.add_argument("--name-ko", required=True)
    ap.add_argument("--name-en", required=True)
    ap.add_argument("--kind", required=True, choices=KINDS)
    ap.add_argument("--tags", default="", help="comma-separated")
    ap.add_argument("--style", default="")
    ap.add_argument("--tool", default="Muse")
    ap.add_argument("--tool-url", default="")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--prompt-file", default="")
    ap.add_argument("--created", default=date.today().isoformat())
    ap.add_argument("--games", default="", help="comma-separated game ids")
    ap.add_argument("--file", action="append", default=[], metavar="ROLE=PATH",
                    help="repeatable, e.g. web=assets/boards/foo.webp")
    ap.add_argument("--meta-file", default="", help="JSON merged into the entry's meta field")
    ap.add_argument("--replace", action="store_true", help="replace an existing id instead of erroring")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
        if prompt.startswith("\ufeff"):
            prompt = prompt.lstrip("\ufeff")

    files = {}
    for spec in args.file:
        if "=" not in spec:
            raise SystemExit(f"--file must be role=path, got {spec!r}")
        role, rel = spec.split("=", 1)
        rel = rel.lstrip("./")
        files[role] = file_info(rel)

    meta = None
    if args.meta_file:
        meta_path = Path(args.meta_file)
        if not meta_path.is_absolute():
            meta_path = ROOT / meta_path
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    entry = {
        "id": args.id,
        "name": {"ko": args.name_ko, "en": args.name_en},
        "kind": args.kind,
        "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
        "style": args.style,
        "tool": args.tool,
        "toolUrl": args.tool_url,
        "prompt": prompt,
        "created": args.created,
        "games": [g.strip() for g in args.games.split(",") if g.strip()],
        "files": files,
    }
    if meta is not None:
        entry["meta"] = meta

    man = load_manifest()
    ids = [a.get("id") for a in man["assets"]]
    if args.id in ids:
        if not args.replace:
            raise SystemExit(f"id already exists: {args.id} (pass --replace to overwrite)")
        man["assets"] = [entry if a.get("id") == args.id else a for a in man["assets"]]
        action = "updated"
    else:
        man["assets"].append(entry)
        action = "added"
    man["updated"] = date.today().isoformat()

    blob = json.dumps(man, ensure_ascii=False, indent=2) + "\n"
    if args.dry_run:
        print(blob)
        print(f"dry-run: would have {action} {args.id}", file=sys.stderr)
        return
    MANIFEST.write_text(blob, encoding="utf-8")
    print(f"{action} {args.id} → {MANIFEST.relative_to(ROOT)} ({len(man['assets'])} assets)")


if __name__ == "__main__":
    main()
