# Rattlecart / 덜컹카트 — Muse prompts

- Source: `/workspace/game-lab/game3`
- Live: https://parkbeommin.github.io/rattlecart/
- Draw path now: canvas pixel art in `src/art.js` + `src/render.js`. The car is a **side-view hull** rotated with the chassis; **two wheels** are separate sprites that spin and compress on suspension. Terrain (road, ice, mud, boost, ceiling) is a **changing polyline** with shape codes — not a still image.
- Physics hull is fixed: body about x[−1, 1] m, y[−0.25, 0.35] m, helmet/head sensor at (−0.15, 0.62). 8 cosmetic bodies share that hull; this batch is the default **lamp_cart** only.
- 3 worlds, 18 courses. Default lantern palette: car gold `#FFD335`, bg `#141A2C`.
- Keep as code: terrain fills, boost chevrons, mud blobs, ceiling lanterns, pedal widgets, crash particles.

## On-screen graphics (current)

| Element | How it is drawn | Size / notes | Transparent? | Alignment |
|---|---|---|---|---|
| Sky / far hills | canvas fills `WORLD_BG` | Side-scroll | n/a | Soft |
| Terrain | filled polygon along the course | Variable | n/a | Must follow physics polyline |
| Car body | generated canvas sprite, then `rotate` | ~2.7 m wide in sim; drawn around chassis origin | yes | Pivot = chassis centre; faces right in the sprite, rotation in code |
| Wheels | 8 rotation frames of a circle + spokes | 2 wheels, independent phase | yes | Circular; centre = wheel hub |
| Token | hex “bolt” 7 px | Point pickup | yes | |
| Goal | checker arch | Width/height from course | stretch risk | |
| Pedals / HUD | canvas + HTML | — | — | Stay code |

## Shortlist (6)

### 1. rattlecart-car
- **id:** `rattlecart-car`
- **filename:** `raw/rattlecart/car.webp`
- **prompt:**
```
Please generate an image: A cute small side-view toy cart, facing RIGHT, gold-yellow body with a tiny roof lantern and a short dark cab, soft 3D, no wheels (axles may show as small stubs only). Isolated on a plain white background, generous margin, no ground shadow bar. The chassis sits level. No driver figure, no text, no logos. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white. Record the chassis-centre pivot (mid-axle, not the lantern). Do not bake wheels into the body. One default body only; the other 7 cosmetics stay code or a later pack.

### 2. rattlecart-wheel
- **id:** `rattlecart-wheel`
- **filename:** `raw/rattlecart/wheel.webp`
- **prompt:**
```
Please generate an image: A single perfectly circular toy-cart wheel, front-or-side hub facing the camera so it looks round, dark tire, light spokes, centered on a plain white background. No blur, no motion lines, no car attached. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, force a circular alpha, centre the hub. Code can rotate this one frame instead of 8 baked angles.

### 3. rattlecart-token
- **id:** `rattlecart-token`
- **filename:** `raw/rattlecart/token.webp`
- **prompt:**
```
Please generate an image: One small shiny hexagonal bolt or coin pickup, magenta-pink metal, three-quarter view, isolated on a plain white background. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white, square sprite, place at course token points.

### 4. rattlecart-goal
- **id:** `rattlecart-goal`
- **filename:** `raw/rattlecart/goal.webp`
- **prompt:**
```
Please generate an image: A small finish-line arch for a toy racetrack, side-on so a cart could drive through it to the right, cyan-teal and cream checker pattern on the arch, two posts, no numbers, no letters, no flags with words. Isolated on a plain white background. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Remove white. If course widths vary, prefer using the art as a mid ornament and keeping posts in code, or scale uniformly.

### 5. rattlecart-background
- **id:** `rattlecart-background`
- **filename:** `raw/rattlecart/background.webp`
- **prompt:**
```
Please generate an image: A wide 16:9 side-scrolling game sky: deep navy to indigo, soft distant hills and tiny lantern dots, the lower third kept simple and empty so a bumpy track can be drawn in front. No vehicles, no typography. Mood is a night toy-garage hillside. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** Crop 16:9, compress, scroll or hold as the far layer. Worlds 2–3 stay code tints for now.

### 6. rattlecart-icon
- **id:** `rattlecart-icon`
- **filename:** `raw/rattlecart/icon.webp`
- **prompt:**
```
Please generate an image: A cute rounded-square game app icon: a gold toy cart with two wheels mid-jump over a little hill, navy night sky, no text. Bright, soft, cute 3D casual mobile game style, clean, soft studio lighting, high quality, no text, no logos, no watermark.
```
- **After receipt:** 32 / 180 PNG + webp master.
