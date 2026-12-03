# Trayora / 트레이오라 — Muse prompts

- Source: `/workspace/game-lab/prototype` (no `game1` folder; live repo slug is block-lab)
- Live: https://parkbeommin.github.io/block-lab/
- Draw path now: canvas 2D. Code-generated 16×16 PNG tiles (`tools/gen_art.py` → `assets/art/`, loaded by `src/assets.js`, stamped in `src/render.js`). HUD/buttons are HTML/CSS, not the focus here.
- Board: **8×8** cells, origin top-left. Cell size is computed at runtime (multiples of 8 or 16 CSS px) so tiles must be **square and evenly spaced**. A tray of 3 pieces sits beside/under the board.
- Themes: default **harbor** (navy `#141A2C`, empty cell `#232B45`, 7 slot colours `#FB0000 #FFD335 #96C07A #62B2F2 #915FEF #F21E8D #00F7F5`). okabe / contrast / slate can be a later tint pass.
- Do not replace line-clear FX, ghost outlines, or UI chrome in this batch.

## On-screen graphics (current)

| Element | How it is drawn | Size / notes | Transparent? | Alignment |
|---|---|---|---|---|
| Board frame | PNG `board_frame.png` (9-slice) + canvas | Scales with cell size | yes | Must wrap an 8×8 cell field |
| Empty cells | PNG `cell_<theme>.png` or flat fill | 16×16 source, scaled to `L.cell` | no (opaque tile) | Exact 8×8 grid |
| Blocks | PNG tileset, 7 colours × theme, 16×16 | One cell = one square tile; pieces are polyominoes (13 families, no rotation) | binary alpha | Snaps to cell grid |
| Ghost / invalid | PNG ghost tileset, overlay | Same cell size | yes | Same grid |
| Tray / slot plates | PNG `slot.png`, `plate_<theme>.png` | Tray cell ≈ 0.7× board cell | yes | 3 slots, not a fixed pixel size |
| Background | CSS/canvas flat theme colour | Full view | n/a | No grid |
| Logo, banners, buttons, FX | Code-drawn PNG / canvas | UI | yes | Not gameplay-critical |

## Shortlist (5)

### 1. trayora-board
- **id:** `trayora-board`
- **filename:** `raw/trayora/board.webp`
- **prompt:**
```
Please generate an image: Perfectly straight top-down orthographic view of an empty square puzzle board, exactly 8 rows by 8 columns of identical empty square cells, even gutters, no blocks or pieces anywhere, no numbers or letters. Dark polished navy-wood or felt table around a slightly lighter empty-cell grid. Board centered, filling most of the frame, on a plain white background. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Reject if the grid is not 8×8 or cells are uneven. Crop to the board, drop the white backdrop, record normalized cell centres (8×8) in a `.meta.json` like Handhoard's pockets. Use as the empty board plate; gameplay blocks are stamped on top.

### 2. trayora-blocks
- **id:** `trayora-blocks`
- **filename:** `raw/trayora/blocks.webp`
- **prompt:**
```
Please generate an image: A set of 7 separate glossy cube-like square puzzle blocks, well spaced, one of each colour, on a plain white background. Top-down, same size, slightly rounded edges, no symbols. Colours, left to right: bright red, gold yellow, leaf green, sky blue, violet, magenta, cyan. Each block is a single solid colour with soft 3D shading only. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Split into 7 sprites, remove white, crop to a square alpha box, scale to a power-of-two (e.g. 128). Map to harbor slots 0–6 in that colour order. Recolour later for other themes if needed; do not rely on Muse for okabe/contrast/slate in this batch.

### 3. trayora-cell
- **id:** `trayora-cell`
- **filename:** `raw/trayora/cell.webp`
- **prompt:**
```
Please generate an image: A single empty square board cell, top-down, slightly recessed, dark slate-navy, soft inner shadow, no grooves that look like a plus sign or letter. One tile only, centered on a plain white background, generous margin, so it can be cut out and repeated. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, make a seamless or at least even-edged square tile. Fallback when the full 8×8 board cannot be aligned.

### 4. trayora-background
- **id:** `trayora-background`
- **filename:** `raw/trayora/background.webp`
- **prompt:**
```
Please generate an image: A soft portrait 9:16 casual-game background in deep navy and dusk purple, subtle harbor lantern bokeh and faint wood grain at the edges, the centre kept plain and darker so a puzzle board can sit on it. No furniture, no characters, no typography. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Crop to 9:16 (or a square centre crop), compress (e.g. 720×1280), no alpha needed. CSS/canvas backdrop behind the board.

### 5. trayora-icon
- **id:** `trayora-icon`
- **filename:** `raw/trayora/icon.webp`
- **prompt:**
```
Please generate an image: A cute rounded-square game app icon: a small 8×8 puzzle board with a few colorful blocks in a corner, deep navy tray, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove extra backdrop if any, export 32 and 180 PNG plus a webp master. Favicon / apple-touch only; do not put the word Trayora on the icon.
