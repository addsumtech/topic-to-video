# Blender plates

A Blender plate is a 3D render that a film's own workshop shot draws its overlay on. Blender draws what 3D physicality
*is* the content of. Remotion keeps words, captions, timing, data and layout. A plate is never a whole film, and never
carries body text. Design: `docs/superpowers/specs/2026-11-04-blender-plates-design.md`.

## When a beat may route to Blender

Write the beat's ideal picture (`shot_fit.ideal`) first. A plate is allowed only when that picture needs one of the
following. `slide.blender.why` names which, from a closed vocabulary:

| `why` | for | why Remotion cannot |
|---|---|---|
| `real-world` | a real place or object with real data or scans: the Earth and planets (NASA imagery), terrain (elevation data), museum scans (Smithsonian CC0), molecules (PDB) | 2.5D only draws a diagram of it |
| `material` | the material is the point: metal, glass, liquid, translucency, subsurface; a product hero with a known shape | CSS/SVG has no real reflection or refraction |
| `physics` | the physical process is the content: rigid bodies, cloth, fluid, smoke, particles (baked) | Remotion can only approximate the motion by hand |
| `optics` | caustics, refraction, volumetric light, macro depth of field | needs path tracing |
| `space` | moving through a 3D structure, inside a machine, an exploded view with real parts | 2.5D parallax breaks under a large camera move |
| `device` | the product's own interface ON the real device it runs on (a MacBook's screen), lit as a product: `screen` names the shot that draws the interface | a DOM window tilted a few degrees reads as "2D mostly" (the WorkBuddy film, 2026-11-07) |

Never route a beat to Blender when the picture is any of these: words or layout, charts and data (the library has data
registers), UI, diagrams, abstract ideas. The one way UI reaches a plate is `why: device`: the interface stays the
shot's (drawn by Remotion, every word a prop), and Blender draws the device it is shown on.

Rules for choosing:
- **Compare before choosing.** When a library register can say the beat, render a still of each, side by side. The
  plate must be clearly better. The first plate (a GPS satellite) only matched the 2.5D register; its real Earth is
  what won.
- **A designed object needs references** (its fidelity record, as for any object). With none, it does not go to
  Blender.
- **Budget.** At most about 30% of a film's beats, and about 40 s of plate in total.
  - `meta.blender_budget_min` (default 60) bounds the estimated render time. Over it, `blender_plate.py` exits 3 and
    prints the estimate.
  - Ask the user before re-running with `--yes`.
- **Downloads.** At the start of a film, list every asset to download once: file name, source, size and licence. Ask
  the user once, then ask again for any later addition. Every asset needs a `<file>.json` sidecar with `license` and
  `source`, or the spec is refused.

## The board contract: `slide.blender`

```json
"blender": {"id": "sat-broadcast", "scene": "blender/sat_broadcast.py", "why": "real-world",
            "mode": "rgba", "engine": "eevee", "cues": ["广播"], "anchors": ["antenna", "limb"],
            "objects": ["sat", "earth"], "assets": ["assets/earth/earth_24k.jpg"]}
```

- `id`: lower-case, digits and `-`, unique on the board. The plate is written to `media/blender/<id>/`.
- `scene`: a `.py` file under `<out_dir>/blender/`.
- `mode`:
  - `rgba` (default): a transparent plate composited over the film's own ground, so the stars and ground stay the
    film's;
  - `env`: an opaque plate, for when the world itself is the content.
- `engine`: `eevee` (default) or `cycles`. Cycles is for glass, caustics and heavy volumes only, and is GPU-only.
- `cues`: spoken phrases whose times the scene receives as `k.cue[phrase]` (seconds into the beat). A phrase the
  voice does not say is an error, never a guess.
- `anchors` / `objects`: names the scene must build. Anchors become pixels per frame. Objects get an ID colour, and
  so a box per frame.
- `assets`: files the scene reads. They are hashed into the plate's key.
- The beat's `shot` must be a workshop shot. It imports `BlenderPlate` and `usePlate` from `@runtime/blenderPlate`
  and `PLATES` from `../assets/plates` (generated).

## The scene-script API

`build(k)` returns `{"objects": {name: obj}, "anchors": {name: (obj, (x, y, z) local) | fn(k)}}`. A computed
anchor `fn(k)` returns `[x, y, depth, visible]` in frame pixels, for a point found on the picture each frame, such as
the near crossing of a sphere's limb. `pose(k, t)` sets the scene
at `t` seconds into the beat (plate time 0 is the beat's first frame, which is when its voice starts). With motion blur on
(`render.use_motion_blur`), the runner keys every transform `pose` moves (linear, one frame either side of the clip) so
the shutter sees the motion; a transform set only in Python renders unblurred.

`k` carries:
- `scene`, `camera` (made by the runner: at the origin, looking +Y; right = +X, up = +Z), `cue`, `fps`, `frames`, `w`,
  `h`, `duration`, `mode`, `engine`;
- `k.hexc('#rrggbb')`, a linear colour for nodes;
- `k.stage`:
  - `place(cam, obj, sx, sy, depth)` (screen fraction from the top-left);
  - `face_toward(obj, '-Z', target, toward_lens)`;
  - `screen_point`, `frame_at`;
- `k.anchors`: `project`, and `sphere_limb_crossing` (the near crossing of a ray toward a sphere's limb).

Ground (a DEM terrain, rocks, scattered instances) is imported by the scene script itself:
`from blender.kit import terrain, rocks, scatter` (references/3d-engines.md, "Rocks, scatter, terrain").
A runway, its markings and lights: `from blender.kit import airfield` ("A runway" below).
A generated room behind the object: `from blender.kit import roomplate` ("A generated room plate" below).

**Compose in camera space.** On the first plate, guessing in world space put the Earth off the frame and the satellite
edge-on. Placing things by where they should fall in the picture fixed both.

**Metal reflects its surroundings, and space is black.** On the first plate the gold foil came out black. Two fixes
worked:
- a reflection dome that the lens never sees (a Light Path *Is Camera Ray* mix in the world shader);
- a soft key light from the lens' left.

**A real asset can carry a defect that no gate sees.** NASA's 24k Blue Marble on Commons has a white last column. Wrapped
round a sphere, that column drew a bright meridian.
- validate WARNs on any 2:1 map whose edge column is a flat band unlike its neighbour (`asset_warnings`).
- To fix it, make a copy, record `derived_from` and `change` in the copy's sidecar, and point the scene at the copy.

**An opaque (`env`) plate must end in the shot's GROUND.** On a 9:16 film the shot is drawn in a scaled frame whose
edge dissolves into the shot's own GROUND, and the margin never copies a picture. The glass plate's stripes and lit
table ran to the plate's edge, so it read as a panel: frame_safe_qa measured steps of 171–194 levels at the left and
right edges. Keep the plate's outer tenth in the room's own colour: stop props and backdrops short of it, and light
the floor only where the subject is. The room colour also shifts under AgX: the world `#0b1220` at strength 1
rendered (1, 6, 16), so measure a still's edge against the GROUND.

**A 9:16 frame fits the sensor to its long side**, so a lens and distance chosen by eye fill a portrait frame with the
subject; the first glass plate was all glass. Size the subject from `k.stage.frame_at(cam, 1.0)` (the frame's width
and height one unit from the lens).

**A plate keeps the voice's clock.** Film's sync warp re-times a register's entrances, so the register sees fractional
frames. `usePlate` reads `PlateClock`, the beat's own frame with the time grammar applied but no warp and no stepping,
and rounds it. Its cues come from the word times, so it is on the voice already.

## Commands

- `python3 scripts/blender_plate.py <out_dir> [--only ID] [--still F] [--layout] [--skip-layout] [--preview] [--yes]`
  builds every stale plate, LAYOUT FIRST: the ID pass and anchors of every plate whose layout has not passed, the
  film judged by plate_qa, and pictures only once that is clean. A passed layout is recorded (`layout.json`) against
  the plate's key, so the same inputs are never judged twice.
  - Exit codes: `0` built or fresh · `1` failed (the Blender log tail is printed) · `2` Blender missing or older
    than 5.0 · `3` over budget · `4` the layout failed plate_qa (move the type or `stage.place` the object; no
    picture was rendered).
  - `--layout` builds only the layout pass (a plate of the objects' silhouettes; validate refuses it for delivery).
    `--skip-layout` builds pictures without it.
  - `--still F` renders one frame of each plate to look at, and writes no plate.
- `--preview` builds every stale plate at half the frame each way and 16 samples, to check motion and layout
  cheaply. validate refuses a preview plate for delivery. A full build replaces it.
- `python3 scripts/plate_qa.py <out_dir>`, a blocking delivery gate on films with a plate: neither the shot's own type
  nor the caption may sit on a plate object (an ERROR at 15% of a line's box on 2 sampled frames). The caption's place
  is fixed, so keep every object out of the bottom caption band (`captionBand`) with `stage.place`.
- `validate.py` refuses a beat whose plate is missing or stale. The key covers its scene, the kit, its assets, its
  cue times, its frame count and size, its engine and mode, and the Blender version.

## Device screens (`why: device`)

The product's interface, played on a real device in a lit studio. The interface is still drawn by a shot: the plate
build renders `screen.shot` with `screen.props` frame by frame at `screen.px` and on the beat's own clock
(`holdFrames`), and the device's screen plays those pictures. Every word stays a prop, and editing the shot rebuilds
the screen and the plate.

```json
"blender": {"id": "plan-3d", "scene": "kit:laptop_screen", "why": "device", "engine": "cycles", "mode": "env",
            "screen": {"shot": "Workspace", "props": {"state": "plan", "bare": true}, "px": [2560, 1664]},
            "params": {"focus": [0.30, 0.22], "end_d": 3.0}}
```

- `scene: "kit:laptop_screen"`: the kit's own scene (`blender/kit/scenes/`), a MacBook Air 13 built to
  `deviceSpec.json` (`blender/kit/macbook.py`) on a studio sweep lit by a CC0 HDRI (`blender/kit/studio.py`). Its
  docstring lists `params`. `focus` is where the push ends, as fractions of the screen from its top-left.
- **Name the keyboard and keep it out of the caption.** `"objects": ["keyboard"]` lets plate_qa's layout pass (the
  ID pass only, ~30 s) judge it against the caption band. Dark keys under the caption read black on black: WorkBuddy
  beat 6 pushed in from the whole machine and the keyboard crossed the band for 1.3 s (contrast 1.8:1; plate_qa: the
  caption 96% over it). The fix was the shot, not the caption: beat 4 had already shown the laptop, so beat 6 starts on
  its screen (`params.start_focus`), closer and lower (`start_d` 3.9, `start_up` 0.06), and the screen is all the
  caption ever sits on. Tune params with `--layout` + plate_qa, then render once.
- `screen.shot`: a workshop shot of the film or a library register. Give it its device frame: a shot that draws a
  window over a ground (Workspace) needs its bare state (`bare: true`), the window filling the frame.
- `screen.px`: the device's own pixels (MacBook Air 13: 2560 x 1664). **The lens must not stretch them**: the runner
  projects the screen every frame, and a build that draws one screen pixel across more than 1.25 frame pixels is
  refused, saying how many pixels it needs (or end the camera farther away, `end_d`).
- Partial-frame reuse is off (the picture changes every frame), so every frame is rendered whole. Measured on the
  WorkBuddy film's beat 6: Cycles at 24 samples, 25 s a 1920x1080 frame on an M4; 7.6 s of beat ≈ 95 minutes. Give a
  film two or three device beats, not every interface beat, and set `meta.blender_budget_min` to match.
- `mode: env` shows the sweep (its colour is `params.ground`: make it the shot's GROUND); `rgba` over the film's own
  ground keeps only the laptop and, in Cycles, its shadow (the sweep becomes a shadow catcher).
- The shot that draws the plate is still the film's workshop shot. For a device beat it usually draws nothing over the
  plate: the caption is the Film's, and the interface's own words are on the screen.
- What the spike measured (2026-11-07): three soft boxes alone left the aluminium empty, and the user read it as "not
  a real MacBook". The studio HDRI is what the metal needed. A slab laptop read as fake; the kit model has real
  keycaps, a dark keyboard well, polished bevels, a glass trackpad and the notch. Cycles beat EEVEE on that model
  (contact shadows, the metal's reflections); EEVEE is about 5x faster for a preview.

## Never pay twice

The first two acceptance films (17 s and 6.6 s) cost about 135 GPU minutes: the GPS plates were built whole three
times and the glass plate twice, the last GPS rebuild only to move the Earth out from under a title. Building a plate
whole is the one expensive step, so it happens ONCE, after everything cheap has said yes:

1. **Look at one still** (`--still F`, the beat's settled frame): composition, materials, light.
2. **Pass the layout** (automatic in a plain build): the ID pass alone, a fraction of a picture frame, is what
   plate_qa judges type against.
3. **Build the pictures**, once.

Inside a build, nothing that did not change is rendered (blender/kit/reuse.py):
- `copy`: nothing the picture depends on changed since the last frame;
- `patch`: only some objects moved under a still camera, lights and world, so only their rectangle (then and now, with a
  margin) is rendered;
- `full`: anything else.

The signature reads the camera, the lights, the view, node groups and the world (a change re-renders the whole frame).
Per object it reads the matrix, visibility, modifiers, geometry (mesh vertices, curve points) and the node values of
its own materials, so a fading material or a moving curve counts as that object changing. The ID pass is always
rendered whole, because it is cheap.
The first reused frame of each run, and every 24th after it, is rendered whole as well and compared. A mismatch
turns reuse off for the plate and re-renders the frames since the last good check, so a frame is never quietly
wrong. A scene whose pose changes something else (a mesh's vertices) sets `k.reuse = False`. Keyframes, drivers, a
Scene Time node or an image sequence turn reuse off on their own. run.json and plate.json record what each frame was
and, for a whole frame, why it was rendered whole.

Measured on orbit-gain (351 frames, EEVEE, M4, 2026-11-05):

| pass | time |
|---|---|
| picture build, before reuse | 1359 s |
| picture build, with reuse (273 frames patched, every check passed) | 860 s |
| layout pass (ID + anchors) | 36 s (Blender 32 s; the video encoded from the half-size ID pass): was 84 s while it upscaled and delivery-encoded a picture nobody watches |

A patched frame differed from a whole render of it on 61 of 2.07M pixels, at anti-aliased line edges.

Remotion side: the render and every census gate share ONE bundle per film state (scripts/bundle_cache.py). A miss
measured 8.4 s and a hit 0.17 s; a delivery bundled the same project six to seven times before.

## Costs (measured on an Apple M4 with a 10-core GPU, 2026-11-04)

| pass | per frame |
|---|---|
| EEVEE, simple scene, 1080p | 3.4 s |
| EEVEE, first plate (satellite + 24k Earth), 1080p | 4.6 s (169 frames in 783 s) |
| Cycles, GPU only, 64 spp + denoise, simple scene | 13–19 s |
| ID pass (Workbench, half size) | 0.72 s |
| acceptance plates, EEVEE: sat-broadcast 169 frames / orbit-gain 351 frames | 895 s / 1359 s (estimated 909 / 1877) |
| `--preview` Cycles (glass, 540×960, 16 spp), 199 frames | 1027 s and 702 s: 0.31 and 0.21 of the full-build estimate |

Four plates of 6 s each are about 55 min on EEVEE. Never enable the CPU device for Cycles: CPU+GPU at 128 spp
measured 67 s a frame.

## The product studio (`kit.studio.product_light` + `kit.materials`, 2026-11-11)
`k.studio.product_light(objects, k.camera)` is the studio of the craft study's product films: the CC0 studio HDRI as
what gloss and metal mirror, a broad soft key high on the lens' left, two TALL STRIP lights behind left and right (the
long gradient reflections and the rim that cut a curved product out of its ground) and an overhead strip (a highlight
along every top edge). `k.materials.finish("gloss_plastic", "#f6f6f4")` builds each part as a manufactured finish
(gloss_plastic, satin_plastic, soft_touch, silicone, anodized_alu, brushed_steel, polished_metal, copper, enamel, pcb,
ceramic, glass, fabric, wood); `k.materials.chamfer(ob, width)` bevels hard edges so they catch the strips. Call the
studio AFTER the subject is posed (it sizes and places itself from the objects' bounds). Every light hangs from one
pivot at the subject's centre: `k.studio.turn_light(lights, degrees)` swings the whole studio round the frame's up
axis (absolute, per frame from `pose`), so the highlights travel while the object and camera hold still. Measured on the ANC earbud
(2026-11-11): the same model under a flat-colour world and one key rendered as a clay model; under the studio, with
finishes named per part, as a product (references/craft-study.md P0). `tests/test_product_studio.py` pins the ramp
and the highlight on a glossy sphere. Prefer it to `product_rig` for any plate whose subject is a physical product.

## Recipe: a 2D kit object re-rendered as a REGISTERED STILL (craft study, fridge film, 2026-11-11)
When a film already draws its hero as a 2D kit (one geometry in its own units, many beats framing it through an SVG
viewBox, overlays — flow, glows, callouts — drawn on that geometry), the object can take the product studio WITHOUT a
video plate and without moving a single overlay:
1. **Export the geometry** the kit draws: a small TS file bundled with esbuild imports the kit's constants and samples
   every path with `@remotion/paths` (`getLength` / `getPointAtLength`, every 2–4 units) into `blender/geom.json`.
2. **Build it in Blender in the same units** (`S = 0.01`: X = x·S, Z = −y·S, the section plane at Y = 0): outlines as
   2D curves extruded back (`fill_mode = "BOTH"`, holes as extra splines, a small `bevel_depth` so edges catch the
   strips), lines as curve tubes (`bevel_depth` = the tube's radius), every part a `k.materials.finish`.
3. **Frame the kit's BOX exactly** with an ORTHOGRAPHIC camera looking +Y (`ortho_scale` = the box's larger side ·S,
   resolution in the box's aspect at ≥ the closest framing's px per unit), light with `k.studio.product_light`, render
   ONE still (`runner.py --frames 1`), `workshop.py media add` it.
4. **Draw it in the kit** as `<image href={staticFile(media(..).src)} x/y/width/height = BOX>` in place of the SVG parts;
   keep the MEANING layers on top: a semantic colour laid over a metal tube as `mixBlendMode: 'color'` (the tube keeps
   its highlights and takes the hue), a translucent fill for a state (cold air), the glows.
5. **Let the light travel** (optional, 2026-11-11): render N frames of ONE loop instead of one still — `pose(k, t)`
   calls `k.studio.turn_light(lights, A * sin(2 pi i / N))` with `i = round(t * k.fps)` and `k.reuse = False` (the
   studio swings round the object; object and camera stay, so every frame registers). Register each frame as media
   (`<name>_00` …), and in the kit draw the two neighbouring frames for the film's clock (`u = t / period * N mod N`)
   with the upper one at opacity `u - floor(u)`, holding the frame with `delayRender` until both `<image>`s have
   decoded (an SVG `<image>` swapped per frame is not waited for). Fridge: N = 24, A = 26°, period 10 s; 24 frames
   at 3300×4422 in ~12 min; the compressor dome's reflections and the cavity's glow drift, the overlays do not move.
   Watch EEVEE's "Shadow buffer full" at this size: check a frame for missing shadows before the whole loop.
Measured on the fridge film: every FridgeLoop beat changed from flat neon fills to a lit enamel cabinet, copper tubes
and a glossy painted-steel compressor, with the flow, labels and coverage framings untouched; one 3300×4422 EEVEE
still renders in ~30 s. Gotchas: a flat metal face square to an orthographic lens mirrors only the dark room (the
fridge's aluminium handle rendered black — give it a painted finish); a foam-coloured section wall read as cardboard
beside the film's white fridge (keep the cut in the object's own colour).

## The product light (`kit.stage.product_rig`, 2026-11-06)
`stage.product_rig(subject, cam, key_az=35, rim_strength=1.0)` lights a hero the way the craft bar describes
(references/craft-bar.md): a soft area KEY in front and to one side, a low FILL on the other, and a RIM behind the
subject, light-linked to the subject alone so it lifts the silhouette and never the floor. Positions come from the
camera, energy from each light's distance, so exposure holds at any subject size. Tuned on a rendered grey sphere: the
first fixed-watt version blew it out to flat white with no rim; the shipped values give a key pool, a rim along the
top edge and no clipping (p99 luminance 0.81). Use it for `meta.hero_moments` plates; judge one `--still` first.

## A generated room plate (`kit.roomplate`, 2026-12-18)
When and why: references/3d-engines.md, "A generated room behind a modelled object". How (moved from there; the
Phase 5 pilot, the MRI scanner in a generated exam room, `film_work/visual_system/phase5/plate_run/`):
- Generate the plate FOR the shot: level camera, stated height and lens, two-point perspective, empty floor where the
  object stands, no bright reflection in front of that spot (a plate's baked reflections and lamps cannot react to the
  object), larger than the frame on both axes in the film's orientation (2048x1152 for 16:9, 1152x2048 for 9:16).
- Match before lighting: fit the camera to the plate's vanishing points and horizon (the lens the prompt asked for is
  not the lens drawn: 28 mm asked, 19.5 mm fitted), then draw the fitted room edges back onto the plate and check they
  land on its baseboards and corner; get the lens-shift sign right (wrong, the CG horizon sat 283 px off).
- Keep the plate's pixels: take it through the inverse of the film's view transform (OCIO) to linear, composite there,
  apply the view once (round trip 0.02/255).
- The plate is seen, and projected onto a proxy room the lens never sees (its walls emit the plate from the fitted
  camera): that room is what the object reflects and a soft fill, never the key. The key is area/spot lights placed
  where the plate's lamps are; light the unseen side against a white object in the plate (1.4x the plate mean there;
  2.0x flattened it).
- Shadow catcher: the floor AND the proxy room are flagged catchers (unflagged, Cycles counted the room as inserted and
  the whole floor brightened 1.12x); the proxy floor reflects, never emits (emitting lit the plinths from below). Read
  the contact shadow's ratio to the plate floor by number (0.45-0.8x there).
- Moves: a flat plate holds a push of ~2-3 % of the subject distance (~3 px per 0.1 m at 1080p on a 4.8 m subject); a
  sideways move or orbit is ~4x worse — none. More movement: project the plate onto the proxy room and render it (2.5D).
- What still reads CG is then the model: pristine shells with no wear, labels, vents or seams. Detail it to the
  reference before blaming the plate.

The mechanics in a standalone Cycles script
(not through `runner.py`: it renders a multilayer EXR with the shadow-catcher pass and composites itself). The
fit's world: floor z = 0, camera level at (0, 0, height) looking +Y. You judge; it computes:
- `va = roomplate.vanishing_point([((x0, y0), (x1, y1)), ...])`: 2+ plate edges that run along one wall (baseboard,
  wall top, ceiling grid), long ones; again for the perpendicular wall → `vb`.
- `fit = roomplate.fit_camera((w, h), va, vb, (corner_x, corner_floor_y, corner_top_y), height, verticals=[((x0, y0), (x1, y1)), ...], walls_square=True)`: lens, vertical
  shift, wall directions, the corner and wall top in metres (`height` is the plate prompt's camera height: one picture
  has no scale). Refuses a rolled camera (vanishing points > 2 % of the height apart) and a pitched one
  (the vertical edges, one at least 10 % of the width off centre, converge past 1°). Square walls are assumed, not
  checked: pass `walls_square=True` only for a rectangular room. Plain Python, like `draw_check(plate_png, fit, out_png)`: the fitted floor and top edges in red on
  the plate — look at it; they must land on the baseboards and the corner before anything is lit.
- In Blender: `roomplate.to_linear(plate_png, plate_exr)` (returns the round-trip error /255 per channel and saturation band and WARNs over 3/255 at a
  band's 99th percentile: 0.02 on the pilot's room; saturated colours the view cannot make come back far off), `place_camera(cam, fit)`,
  `build(fit, plate_exr, lamps, ceiling, unseen=1.4, floor_roughness=0.22)` with `lamps = [{at: (x, y) plate px,
  z: m, kind: "area"|"spot", size, energy, color}]` where the plate's lamps are and `unseen` the fill on the side the
  plate does not show (calibrate it against a white object in the plate); render to an `.exr`; then
  `composite(render_exr, plate_exr, out_png)` (linear, the view once, the plate's grain on the CG pixels).
Rebuilt from the pilot's inputs (2026-12-18, 64 spp CPU): the fit and check image identical to the pilot's, the
frame within 0.16/255 mean of its `after.png` (0.58 on the scanner and shadow, sampling noise at edges);
`tests/test_roomplate.py` pins the fit on synthetic plates (incl. the shift sign and portrait), the flags and a tiny
composite. No push/card zoom yet (the pilot's `scene.py --mode push`).

## A runway (`kit.airfield`, moved from references/3d-engines.md)
A runway's paint and lights to the standard (ICAO Annex 14 as EASA CS-ADR-DSN transposes it; clause beside each number
in `PAINT` / `LIGHTS`, ASSUMED where neither document gives one). Why: the astra trial's runway was laid out by eye
and judged CG 97 % (2026-12-13). Runway along +Y, threshold y = 0, centreline x = 0.

    # runway_layout holds for >= 2400 m and the 45/60 m widths of Table L-1; it refuses anything else by clause, TDZ lights on CAT II/III only
    lay = airfield.runway_layout(45, 3000, "II")       # {"paint": [(kind, cx, cy, w, l)], "lights": [{kind, x, y, z, beams}]}
    lights = lay["lights"] + airfield.taxiway_lights(-180, 0, 2800)     # set li["ground"] = pavement z on a crowned runway
    airfield.build_paint(col, lay["paint"], airfield.paint_over(asphalt_m, wear=0.3))   # then fx.puddle_surface on both
    airfield.rubber(asphalt_m, 3000)                   # touchdown-zone rubber streaks
    airfield.build_lights(col, lights)                 # one mesh; each lens emits its beams (cd -> W/m^2)
    airfield.lamps(col, lights, cam_xy, 160)           # real spots near the lens: they light rain, ground, aircraft
    airfield.flood_masts(col, [(x, y), ...])           # apron masts (LED 4000 K / sodium 2000 K)

Beams are what make the rows read: a lens's emission falls off with the angle between the viewer and each of its two
main beams (toe-in, elevation; `beam_weight`, an elliptical Gaussian with a 5 % spill floor), so a row seen down the
runway is bright and one seen across it is dim, and its coloured halves differ by direction (yellow caution zone, the
red/white centreline code, green threshold / red end). Intensities are the standard's main-beam minima, so the rows
keep their real ratios; overall level is the exposure. Not drawn: designation numerals, approach lighting, PAPI.
