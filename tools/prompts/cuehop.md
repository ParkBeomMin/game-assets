# Cuehop / 큐홉 — Muse prompts

- Source: `/workspace/game-lab/game5`
- Live: https://parkbeommin.github.io/cuehop/
- Draw path now: 480×270 internal canvas, **16 px tiles** (`TILE = 16`), nearest-neighbour (`src/art.js`, `src/render.js`). Player **Mori** is a cardboard stagehand, 12×16 (drawn in a 16×20 box) with frames idle / run / jump / fall / squash / wave / bow. 16 rooms in 4 acts.
- Trap types in the rooms: trapdoor, pop-up spikes (`popspike`), sandbag, roller, light batten; plus a sliding exit. Every trap shows a **cue lamp** (clockwise-filling ring, r=5, not a blink) before it moves — that ring should stay code so the fill stays exact.
- Default **stage** palette: backdrop `#1C1824`, burgundy curtain, warm wood solids, cream player `#F4EEDC`, hazard `#FF4F3A`, cue `#FFD23F`, exit green, bouquet pink.
- Keep as code: cue-ring animation, trap motion, rehearsal dashed boxes, HUD band (14 px).

## On-screen graphics (current)

| Element | How it is drawn | Size / notes | Transparent? | Alignment |
|---|---|---|---|---|
| Stage backdrop / curtains | canvas fills, optional curtain colour | Room-sized | n/a | Soft |
| Solid floor / platforms | 16 px tiles, wood tones + seams | Tile grid | no | Exact 16 px grid (rooms are tile maps) |
| Props / torn paper blocks | canvas | tile-aligned | mixed | 16 px |
| Traps | unique shapes per type, tile-aligned | 5 types + exit; sizes vary in tiles | yes if isolated | Grid |
| Cue lamp | pixel ring + 5×5 icon | Must fill clockwise in % | yes | On the trap |
| Mori | 12×16 pixel character, flip X | Physics in world units (75 u/px) | yes | Feet on floor |
| Bouquet token | 3-flower  pixel icon | pickup | yes | |
| Exit door | door + star sign | — | yes | |

## Shortlist (6)

### 1. cuehop-mori
- **id:** `cuehop-mori`
- **filename:** `raw/cuehop/mori.webp`
- **prompt:**
```
Please generate an image: A single cute cardboard stagehand character, full body, idle pose, facing right: a small cream paper-cardboard figure with thin dark outline, simple limbs, no facial text, standing on nothing. Isolated on a plain white background, generous margin. Side-view platformer proportions, roughly 3:4 (shorter than a tall human). No tools in hand. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, crop, mark feet as the ground pivot. One idle pose for this batch; run/jump can stay code or reuse this silhouette. Flip in code.

### 2. cuehop-floor
- **id:** `cuehop-floor`
- **filename:** `raw/cuehop/floor.webp`
- **prompt:**
```
Please generate an image: A seamless tileable square of warm wooden theatre-stage floorboards, top-down or slight front face, even planks, no nails that look like letters, no trapdoors, no props. The pattern must repeat on all four edges. Fill the frame edge to edge (no white border). Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Test tiling. Scale to a multiple of 16 (32/64/128). Use for solid tiles. Reject busy knots or off-grid seams.

### 3. cuehop-traps
- **id:** `cuehop-traps`
- **filename:** `raw/cuehop/traps.webp`
- **prompt:**
```
Please generate an image: A set of 6 separate small theatre-prop hazards, well spaced, each isolated, on a plain white background, same cute 3D scale, no motion blur, no letters. In a clear left-to-right row: (1) a closed wooden trapdoor panel, (2) a short row of metal pop-up spikes at rest, almost flush, (3) a hanging sandbag on a short rope, (4) a stage roller-drum or barrel, (5) a hanging lighting batten with two lamps off, (6) a small sliding stage door, closed. Each object once, not a scene. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Split into 6 sprites, remove white, trim. Snap each to the 16 px grid when placing. Cue lamps stay a code overlay. Trap animation (open, rise, drop, roll, slide) stays in code using these stills or the old shapes if a still is unclear.

### 4. cuehop-bouquet
- **id:** `cuehop-bouquet`
- **filename:** `raw/cuehop/bouquet.webp`
- **prompt:**
```
Please generate an image: One tiny bouquet of exactly three flowers, pink and cream, tied simply, isolated on a plain white background, no vase, no text card. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, use as the room token.

### 5. cuehop-background
- **id:** `cuehop-background`
- **filename:** `raw/cuehop/background.webp`
- **prompt:**
```
Please generate an image: A 16:9 theatre-stage backdrop: dark burgundy curtains at the far left and right, a deep plum-brown empty stage centre, soft warm spotlight falloff, no actors, no furniture in the middle, no typography, no logos. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Crop 16:9 (or 480×270-friendly), paint behind the tile layer. Do not bake floor tiles or traps into this image.

### 6. cuehop-icon
- **id:** `cuehop-icon`
- **filename:** `raw/cuehop/icon.webp`
- **prompt:**
```
Please generate an image: A cute rounded-square game app icon: a small cream cardboard stagehand hopping on a wooden stage with a yellow cue lamp glowing, burgundy curtain edge, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** 32 / 180 PNG + webp master.
