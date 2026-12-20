# TD Realtime Camera Effects

Three real-time camera effects for TouchDesigner (2025, non-commercial license friendly): a water **Ripple** you disturb by moving, a **Matrix Rain** portrait built from falling glyphs, and a **Crayon Light** filter with hand-drawn "line boil".

| Ripple | Matrix Rain | Crayon Light |
|---|---|---|
| ![Ripple](media/ripple.gif) | ![Matrix Rain](media/matrix-rain.gif) | ![Crayon Light](media/crayon-light.gif) |

> The demo clips use an animated Mona Lisa (public-domain painting) fed in through a Movie File In TOP instead of the webcam - no real person is shown. 10-second 1280x720 MP4s: [ripple](media/ripple.mp4) · [matrix rain](media/matrix-rain.mp4) · [crayon light](media/crayon-light.mp4).
> Demo settings: Ripple = the plugin-free build (motion only, no blink / mouth); Matrix Rain = default parameters; Crayon Light = `Source: camera` (no segmentation mask) with `Highlightcut 0.7`, `Edgethreshold 0.22`, `Contourpasses 2`.

All three started as p5.js sketches by the author (OpenProcessing) and were ported to TouchDesigner so they run on the GPU at 1280x720 / 60 FPS on a laptop RTX 3050 (4 GB VRAM).

---

## 1. Ripple - `ripple/`

**What it does.** The camera image is seen through a water surface. Anything that moves pushes the water up, waves spread and bounce, and the picture is refracted with a colour fringe and specular highlights. In the MediaPipe build, a blink drops a water drop on each eye, an open mouth becomes a "fountain" of rings, and a face-contour line is drawn on top.

**How it works.**

```
camera ─ fit 1280x720 ─ mirror ─ cam ─ cam_small (640x360)
                                        │        └─ cam_prev (Feedback = previous frame)
wave_init (0.5 grey) ─ wave_fb (Feedback, rgba32float) ⇄ wave_sim (GLSL)
cam + wave_sim ─ wave_render (GLSL: refraction + RGB fringe + specular) ─ face_overlay (GLSL) ─ final
MediaPipe ─ face_tracking ─ face_sig (Script CHOP: eye / mouth position, blink, mouth open) ─ uniforms
```

- **One Feedback TOP replaces the usual ping-pong buffers**: R stores the height *u(t)*, G stores *u(t-1)*.
- `wave_sim` solves the discrete 2D wave equation: `u(t+1) = (left + right + up + down) / 2 - u(t-1)`, multiplied by `Damping` (0.955).
- Motion injection: `|frame - previous frame|` in RGB; where it exceeds `Motionth` (0.22) the water is pushed up by `Motiongain` (1.3).
- `wave_render` offsets the lookup along the wave slope; R / G / B are pushed 1.12 / 1.0 / 0.88 times -> chromatic fringe. Specular from a fixed light `L = (0.7, -0.7, 1)`.
- Face (MediaPipe build only): blink from eye aspect ratio (auto-calibrated) and MediaPipe `face_features`; mouth from mouth aspect ratio; blink adds a Gaussian drop at each eye, mouth adds a `sin(18t)` oscillating source.
- Fallbacks: if the camera is missing or black (mean luminance < 0.02) it switches to a demo (coloured noise + a moving white circle).

**How to run.**
- `ripple_webcam.toe` - no plugin needed. Open it, pick your camera in `/project1/webcam` (Video Device In), view `/project1/ripple_view`. Face features are off in this build (motion only).
- Face build: install [torinmb/mediapipe-touchdesigner](https://github.com/torinmb/mediapipe-touchdesigner) into your TouchDesigner Palette, then in the Textport:
  ```python
  RP_MEDIAPIPE_DIR = r'C:/path/to/Palette/MediaPipe'   # folder with MediaPipe.tox, face_tracking.tox, face_features.tox
  exec(open(r'path/to/ripple/ripple_build.py', encoding='utf-8').read())
  ```
  It builds `/project1/ripple` (re-runnable). Optional globals: `RP_ROOT`, `RP_CAM_FROM` (share an existing camera TOP, disables MediaPipe), `RP_NO_FINISH`, `RP_NO_KEEPALIVE`.

**Parameters** (custom page `Ripple` on the `ripple` COMP): `Damping` 0.955, `Motionth` 0.22, `Motiongain` 1.3, `Refract` 0.13, `Specpow` 28, `Specamt` 0.35, `Blinkgain` 1.5, `Mouthgain` 1.2, `Overlay` 0.85, `Source`, `Demo`, `Flipy`, `Reset` (calm the water).

---

## 2. Matrix Rain - `matrix-rain/`

**What it does.** The camera image becomes a portrait made of green falling characters (half-width katakana). Bright parts of the face are drawn with bright, dense glyphs; a light-analysis pass splits the face into soft tonal bands and adds Sobel edges, so eyes, nose and mouth stay readable inside the rain. Background rain keeps falling in the dark areas.

**How it works.**

```
camera ─ mirror ─ fit 1280x720 ┬─ luma (mono) ─ luma_soft ─ grid (one pixel per glyph cell)
(demo head if no camera)       ├─ light_big (large blur)  ┐
                               └─ light_avg (analyze 1x1) ┴─ face_light (GLSL)
grid + glyphs_a + glyphs_b (Text TOP glyph atlas, 32x64 px per glyph, MS Gothic) + face_light
   ─ matrix_rain (GLSL Multi TOP) ─ glow_blur ─ finish (GLSL: glow + vignette) ─ final
```

- `face_light` (GLSL): auto-exposure from the 1x1 average (gain up to 4x) -> local contrast ("relief", like Lightroom Clarity: `lum + (lum - bigBlur) * Relief`) -> gamma -> N soft tonal bands -> Sobel edges. Output R = bands, G = tone, B = edges.
- `matrix_rain` (GLSL): per column, two hashed rain streams with random speed (4-14 cells/s) and length (6-24 cells); glyph choice and brightness come from the cell tone, bands and edges; colour via HSL (`Hue` 128 = green).
- A GLSL Multi TOP is used because the non-commercial GLSL TOP accepts only 3 inputs.
- This version is luminance-driven (no landmarks). The original p5.js sketch used ml5 FaceMesh; the face-light pass replaces it with a cheaper image analysis.
- `Stage` parameter (0-8) shows each step for teaching: cells, portrait, rain, glyphs, brightness, bands, edges, after auto-exposure.

**How to run.** Open `matrix_rain.toe`. It uses the camera in `/project1/cam` (Video Device In - choose your device). With no camera, or with `Demo` on, a moving fake "head" is used. Everything is inside the toe; the scripts `matrix_simple_build.py` and `face_light_upgrade.py` are the build scripts that generated it.

**Parameters** (custom pages on `/project1`): Matrix - `Cellsize` 14, `Speed` 1, `Facebright` 1.5, `Darkfloor` 0.3, `Contrast` 1.6, `Bgdensity` 0.25, `Bgbright` 0.25, `Gap` 0.3, `Hue` 128, `Glow` 0.35, `Vignette` 0.75, `Demo`, `Stage`. Light - `Autoexpose` 0.8, `Relief` 1.4, `Gamma` 0.75, `Bands` 5, `Bandsoft` 0.35, `Edge` 0.9, `Detail` 0.6, `Highlight` 0.55, `Shadowkeep` 0.08.

---

## 3. Crayon Light - `crayon-light/`

**What it does.** Turns the camera into a hand-drawn crayon animation on off-white paper: warm colour patches in parallel hatching, blue/grey in the shadows, a dark-blue contour drawn 2-3 times with gaps and overshoot, and an atmospheric background layer. The drawing is redrawn only every 5th frame (12 fps at 60 fps) with fresh stroke jitter - the classic animation **line boil**.

**How it works.**

```
source (MediaPipe video + selfie segmentation | test figure | plain camera)
  ─ src_pack ─ expo (auto-exposure) ─ analysis (GLSL: tone bands, Sobel edges, stroke direction, motion)
  ─ hold (sample & hold every Boilhold frames)
  ─ strokes (GLSL: per-instance stroke data) ─ geo_fill / geo_line / geo_bg (instanced quads,
       GLSL MAT stroke_vert + stroke_frag, up to 32768 instances) ─ render
  ─ paper (procedural paper grain) ─ composite (GLSL) ─ null_out (1280x720)
```

- Everything is procedural: crayon texture and paper grain are generated in GLSL (`stroke_frag.glsl`, `paper.glsl`), no image files.
- Strokes are GPU instances of a Geometry COMP (`TDInstanceID()` in the GLSL MAT), blended with `one` / `one minus src alpha`.
- Fixed 8-colour palette: paper `#F4F1EC`, yellow `#F6D21E`, orange `#F08A1C`, red-orange `#E2452A`, blue `#2F5DA8`, grey `#8A8F98`, dark navy `#1E2A6B`, cyan `#3FA7C8`.
- MediaPipe is used only for segmentation (Selfie Multiclass: background / person / face skin) - background gets a cooler, lighter "aerial perspective" layer; face skin gets finer strokes.
- Measured headless: 60 FPS at 32768 instances; boil frames are pixel-identical between redraws.

**How to run.** Open `crayon_lineboil.toe` (keep the `glsl/` folder next to it - the shaders are loaded from `glsl/*.glsl`). On `crayon_v2` -> `Source` page:
- `test` - built-in fake figure, no camera needed;
- `camera` - plain Video Device In, no mask;
- `mediapipe` - needs [torinmb/mediapipe-touchdesigner](https://github.com/torinmb/mediapipe-touchdesigner); press `Installmp` (it looks in `~/Documents/Derivative/Palette/MediaPipe` or `CRAYON_MEDIAPIPE_DIR`).

Rebuild from scratch: `CRAYON_V2_DIR = r'path/to/crayon-light'` then `exec(open(r'path/to/crayon-light/build_crayon.py', encoding='utf-8').read())`.

**Parameters** (11 custom pages on `crayon_v2`, selection): Timing - `Boilhold` 5, `Boilseed`, `Onionskin` 0; Tone - `Tonelevels` 5, `Tonenoise` 0.35, `Highlightcut` 0.82, `Autoexpose` 0.8, `Contrast` 1.2; Stroke - `Strokecount` 1, `Strokelength` 0.045, `Strokewidth` 0.007, `Patchsize` 10, `Anglejitter` 0.2, `Grain` 0.6; Contour - `Edgethreshold` 0.12, `Contourpasses` 3, `Overshoot` 0.3, `Contourbreak` 0.35; Jitter - `Jitterbase`, `Motiongain`, `Darkgain`, `Jittermax`, `Motionstreak`; Color - `Palette`, `Shadowblue` 0.35, `Graymix` 0.4; Background - `Bgenable`, `Bgdensity`, `Bgopacity`, `Aerialfade`, `Bgcoolshift`; Performance - `Analysisres` 320, `Maxinstances` 16384, `Outputw`/`Outputh` 1280x720; Debug - `Debugview` (final / tone / edge / motion / mask / grid).

---

## Requirements

- TouchDesigner 2025 (built and tested on 2025.33230, non-commercial). The non-commercial license caps textures at 1280 px, so all outputs are 1280x720.
- A webcam (or any TOP as input).
- Optional, for face / segmentation features: [MediaPipe TouchDesigner plugin by Torin Blankensmith (torinmb/mediapipe-touchdesigner)](https://github.com/torinmb/mediapipe-touchdesigner). It is not bundled here - please get it from the original repository.

Note: comments inside the build scripts and some parameter labels are in Traditional Chinese (they double as the author's teaching notes); parameter names are English.

## Credits

- Made by **Tsai Tsung-Ho**.
- Face landmarks and segmentation: [MediaPipe](https://developers.google.com/mediapipe) via [torinmb/mediapipe-touchdesigner](https://github.com/torinmb/mediapipe-touchdesigner).
- Demo input: *Mona Lisa* by Leonardo da Vinci (public domain), animated.
- Built with help from AI coding assistants.

## License

[MIT](LICENSE)
