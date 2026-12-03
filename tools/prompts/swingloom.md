# Swingloom / 스윙룸 — Muse prompts

- Source: `/workspace/game-lab/game2`
- Live: https://parkbeommin.github.io/swingloom/
- Draw path now: low-res canvas (“Hibit” pixel look) in `src/render.js` — fillRect/circles only, no image files. `src/ui-art.js` is pixel masks for result-screen icons. HTML/CSS is menus/HUD.
- Playfield: 24 levels in 4 worlds (Harbor Dusk, Tide Hollow, Sky Loom, Ember Clock). Pins, pads, hazards and the goal are **placed from level data** and change size, so they must be sprites or stay code-drawn, not a baked scene.
- Default palette **lantern**: player gold `#FFD335`, pin blue `#62B2F2`, fixed pin violet, pad green, hazard red, goal cyan, collectible magenta, bg `#141A2C`.
- Keep as code this batch: the rope (a line), moving-pin tracks, variable-size pads/hazard boxes, zone hatching (water, low-g, updraft, current).

## On-screen graphics (current)

| Element | How it is drawn | Size / notes | Transparent? | Alignment |
|---|---|---|---|---|
| World background | canvas flat fill + 2 looping pixel layers (`WORLD_BG`) | Parallax, camera follows Pip | n/a | Soft; not grid-aligned |
| Pip (player) | canvas disc ~10 px, 2-dot eyes, cosmetic skins | Physics body is a point; sprite can be larger if the pivot is the centre | yes | Pivot = body centre; flips with velocity |
| Pins / anchors | 9 px ring (fixed pins add a dotted length circle) | 2–10 pins per level, some slide on a track | yes | Anchored at level coordinates |
| Pads | Filled boxes with chevrons | Variable AABB | hard to replace with one sprite | Stretchable |
| Hazards | Box + saw teeth, or spinning 8-point star | Variable size | star can be a sprite; boxes harder | |
| Goal | Checker-band arch + lamp | Variable width | maybe a unit ornament | Width varies |
| Spark collectible | 4-point spark ~3–4 px | One per some levels | yes | Point position |
| Rope / FX / HUD | lines, particles, HTML | — | — | Stay code |

## Shortlist (6)

### 1. swingloom-pip
- **id:** `swingloom-pip`
- **filename:** `raw/swingloom/pip.webp`
- **prompt:**
```
Please generate an image: A single cute lantern-spirit character named only in the picture, not in text: a small round glowing gold-yellow spirit with two tiny dark eyes, a soft warm body like a paper lantern, facing right, three-quarter view, standing still. Full figure, no ground shadow that touches other objects, centered on a plain white background. No scarf, cap, or extra costume — the base look only. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, crop tight, mark the visual centre as the physics pivot. One idle pose is enough; flip in code for left/right. Costumes stay code tints later.

### 2. swingloom-pin
- **id:** `swingloom-pin`
- **filename:** `raw/swingloom/pin.webp`
- **prompt:**
```
Please generate an image: A single small circular hanging hook or mooring ring, sky-blue metal with a soft glow, front view, a hole in the centre so a rope could pass through, no rope present. Isolated on a plain white background, generous margin. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, circular crop. Place at each anchor. Fixed vs moving pins can use a violet tint in code; do not generate a second colour unless the first pin comes out badly.

### 3. swingloom-goal
- **id:** `swingloom-goal`
- **filename:** `raw/swingloom/goal.webp`
- **prompt:**
```
Please generate an image: A small cute finish beacon: two short posts and a low arch, cyan-teal with a checker pattern on the lintel and a tiny warm lamp on top, no words, no flags with letters. Front view, isolated on a plain white background. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white. Level goals have variable width; use this as the ornament and still draw the posts in code if the span must stretch, or scale uniformly if it stays readable.

### 4. swingloom-spark
- **id:** `swingloom-spark`
- **filename:** `raw/swingloom/spark.webp`
- **prompt:**
```
Please generate an image: One small four-point spark or jewel collectible, glossy magenta-pink, centered on a plain white background, no trail, no sparkles around it. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, keep a square sprite, place at the collectible point.

### 5. swingloom-background
- **id:** `swingloom-background`
- **filename:** `raw/swingloom/background.webp`
- **prompt:**
```
Please generate an image: A wide 16:9 dusk-harbor game background: deep indigo water and lantern lights far away, soft fog, the middle horizontal band kept simple and uncluttered so a swinging character can be read. No people, no large ships in the centre, no typography. World mood is Harbor Dusk. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Crop 16:9, compress, use as a camera-following or slow-parallax backdrop for world 1. Other worlds (tide / sky / clock) stay code gradients until a later batch.

### 6. swingloom-icon
- **id:** `swingloom-icon`
- **filename:** `raw/swingloom/icon.webp`
- **prompt:**
```
Please generate an image: A cute rounded-square game app icon: a tiny gold lantern spirit swinging from a blue ring on a dusk-indigo sky, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** 32 / 180 PNG + webp master.
