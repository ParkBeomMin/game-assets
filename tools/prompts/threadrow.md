# Threadrow / 알꿰기 — Muse prompts

- Source: `/workspace/game-lab/game6`
- Live: https://parkbeommin.github.io/threadrow/
- Draw path now: vector canvas in `src/render.js` (closest to Handhoard). Board is **7 rods × 6 bead rows**. Unit size `u` fits a 7.6×6.6 board; rod X = `x0 + (c+0.5)*u`, row Y uses pitch 0.78 u from the base. Beads drop down a rod (gravity connect-four).
- Two bead shapes: **A** round with a centre hole (persimmon `#D4481A` on the default 한지 palette), **B** bicone/abacus with two grooves (indigo `#1E4C8A`). A press move draws a small square knot on the bead — keep that mark in code.
- Backdrop is 한지 paper `#EFE6D2` with a wooden frame `#6B4428` and rods `#8C6A3C`. Night palette is a later tint.
- This is the easiest swap after Handhoard, but the rack **must** come back with exactly 7 rods and 6 slots. Plan to measure slot coordinates like the mancala board.

## On-screen graphics (current)

| Element | How it is drawn | Size / notes | Transparent? | Alignment |
|---|---|---|---|---|
| Paper backdrop | canvas wash + fiber tint | Full view | n/a | Soft |
| Wooden frame / rack | vector rounded frame | 7.6×6.6 units | n/a | Board rect |
| 7 rods | vertical strokes | Even pitch `u` | n/a | Exact 7 columns |
| Beads | vector paths, 2 kinds | One bead per cell, 6 rows | no (drawn on rod) | Exact 7×6 |
| Press knot, last-move ring, ghost | vector overlays | — | yes | On a bead / empty slot |
| Win thread | two-tone polyline | Through the winning 4 | n/a | Cell centres |
| HUD | HTML/CSS | — | — | Stay code |

## Shortlist (5)

### 1. threadrow-rack
- **id:** `threadrow-rack`
- **filename:** `raw/threadrow/rack.webp`
- **prompt:**
```
Please generate an image: A perfectly straight front view of an empty wooden bead rack, slightly recessed like a table-top frame. Exactly 7 vertical rods, evenly spaced, same thickness, and exactly 6 empty bead positions implied along each rod (room for 6 beads to stack from the bottom). No beads, no rings, no thread, no numbers. Warm walnut wood, paper-colored inside the frame. Rack centered, filling most of the width, on a plain white background. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Reject if there are not 7 rods or the slot count is clearly not 6. Crop, remove white, record normalized centres for 7×6 slots (and rod X) in a `.meta.json`. Same workflow as the Handhoard board.

### 2. threadrow-bead-a
- **id:** `threadrow-bead-a`
- **filename:** `raw/threadrow/bead-a.webp`
- **prompt:**
```
Please generate an image: A single round glossy wooden bead with a clean circular hole through the centre, persimmon or warm vermilion colour, front view, isolated on a plain white background. No string, no extra decorations, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, crop to a square, keep the hole in the alpha or as a dark disc. Player A / first colour.

### 3. threadrow-bead-b
- **id:** `threadrow-bead-b`
- **filename:** `raw/threadrow/bead-b.webp`
- **prompt:**
```
Please generate an image: A single bicone abacus-style bead, flattened hexagonal silhouette, two shallow horizontal grooves, glossy indigo-blue, front view, isolated on a plain white background. No hole required, no string, no text. Same overall size as a round bead would be. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, crop to a square, match the pixel size of bead A. Player B / second colour.

### 4. threadrow-background
- **id:** `threadrow-background`
- **filename:** `raw/threadrow/background.webp`
- **prompt:**
```
Please generate an image: A soft portrait 9:16 background of handmade cream-beige Korean paper (hanji), gentle fiber and warm light, the centre kept plain so a wooden bead rack can sit on it. No objects, no typography, no ink marks that look like letters. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Crop 9:16, compress (e.g. 720×1280), opaque backdrop.

### 5. threadrow-icon
- **id:** `threadrow-icon`
- **filename:** `raw/threadrow/icon.webp`
- **prompt:**
```
Please generate an image: A cute rounded-square game app icon: a small wooden 7-rod bead rack with a few persimmon and indigo beads at the bottom, cream paper behind it, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** 32 / 180 PNG + webp master. If Muse draws the wrong rod count on the tiny icon, that is acceptable; the play rack must still be exact.
