# Quiltrun / 퀼트런 — Muse prompts

- Source: `/workspace/game-lab/game4`
- Live: https://parkbeommin.github.io/quiltrun/
- Draw path now: canvas. The map is a **64×64** ownership grid; each cell is **8×8 CSS px** (`ImageData` 64×64 scaled ×8) with 8 colour slots and fabric patterns (`src/art.js`, `src/render.js`). Camera follows the player, view about 40×24 (landscape) or 24×40 (portrait) cells. Tails are running stitches; heads are “needle caps” with a persona icon.
- Player slot 0 is always lime `#D5F91F`. Bots use the other 7 fills + patterns (dots, diag, checker, etc.).
- This game is the hardest to swap: the board itself changes every capture. Muse art can upgrade the **table, empty cloth, fabric swatches, and the player head**. Territory fill, stitch tails, and bot personas should stay code-tiled unless the swatches prove seamless at 8×8.

## On-screen graphics (current)

| Element | How it is drawn | Size / notes | Transparent? | Alignment |
|---|---|---|---|---|
| Dark table around the quilt | canvas margin 12 art-px | Soft | n/a | Around the 64×64 quilt |
| Unowned / wall / grid | 8×8 pattern tiles, ImageData | Must tile | no | Exact 64×64 cells |
| Territory patches | 8 slot colours + pattern overlays | 8×8 | no | Same grid |
| Tail (thread) | dashed stitch, no pattern | 1 cell wide, max 80 cells | n/a | Cell path |
| Heads |  disc + 5 persona masks (star, thimble, spool, scissors, button) | ~cell-sized | yes | On the head cell |
| Medals / HUD | canvas icons + HTML | — | — | Stay code |

## Shortlist (5)

### 1. quiltrun-table
- **id:** `quiltrun-table`
- **filename:** `raw/quiltrun/table.webp`
- **prompt:**
```
Please generate an image: A top-down view of a dark walnut sewing table, soft cloth-like vignette, faint scattered pins and thread only at the far edges, the centre a large empty rectangle of dark wood so a quilt can be placed on it later. No quilt, no people, no typography. 4:3 or 16:9, gentle lighting. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Crop, darken the centre if needed, use as the backdrop outside the 64×64 quilt. The quilt itself is still drawn in code.

### 2. quiltrun-cloth
- **id:** `quiltrun-cloth`
- **filename:** `raw/quiltrun/cloth.webp`
- **prompt:**
```
Please generate an image: A seamless tileable square of plain unclaimed quilt backing, muted charcoal-navy cotton, very subtle weave, no motif, no letters, no seams that form a strong plus sign. Straight-on top-down, the pattern must repeat on all four edges. Fill the frame edge to edge (no white border). Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Test wraparound tiling. Scale to a multiple of 8 (32 or 64). Use for neutral/unowned cells. Reject if a obvious seam or off-centre motif appears.

### 3. quiltrun-patches
- **id:** `quiltrun-patches`
- **filename:** `raw/quiltrun/patches.webp`
- **prompt:**
```
Please generate an image: A set of 8 separate square fabric swatches, well spaced, same size, top-down, on a plain white background. Each swatch is a different solid quilt colour with only a very faint weave, no embroidered pictures or letters. Colours, left to right, top row then bottom: lime, red, sky blue, pink, indigo, cyan, rose, olive-gold. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Split 8 ways, remove white, crop squares, scale to a multiple of 8. These are **tint/fill bases**; keep the current stitch and pattern overlays in code so colour-blind shape coding remains. If a swatch is busy, fall back to code fills.

### 4. quiltrun-needle
- **id:** `quiltrun-needle`
- **filename:** `raw/quiltrun/needle.webp`
- **prompt:**
```
Please generate an image: A single cute sewing-needle character head, top-down or slight three-quarter: a lime-green needle cap or thimble-like head with a tiny star cutout, metal needle tip pointing down, isolated on a plain white background. No other tools, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, use as the **player** head sprite (slot 0). Bot heads stay the current code icons for this batch so 5 personas do not explode the count.

### 5. quiltrun-icon
- **id:** `quiltrun-icon`
- **filename:** `raw/quiltrun/icon.webp`
- **prompt:**
```
Please generate an image: A cute rounded-square game app icon: a tiny patchwork quilt with a lime needle on it, warm wood table corner, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** 32 / 180 PNG + webp master.
