# Looks

A **Look** is a finish layer a film can wear: light, materials, lens, grade, type pair, motion timing and caption
ink, plus (for some Looks) a small kit of computed components. It makes a good finish the default: the subject
stands on a ground with its contact shadow, metal reads as metal, one ground colour holds for the whole film, type is
set at the caption home with lining figures.

A Look is **not** a world, a stage set, a layout or a story. It never says what to draw, where things stand, how a
shot is composed or what happens: the film designer still invents all of that from the film's own subject. Two films
in the same Look should share their finish and nothing else; a Look used as a staging system re-skinned across
films is the thing the taste ledger forbids.

## What is in a Look (`assets/looks/<id>/`)

| file | what | edit? |
|---|---|---|
| `look.json` | the single source: name, purpose, visual language, use_when / best_for / avoid_when (by register), palette (measured), type pair (en + zh, coverage), formats (16:9 and 9:16: type sizes, caption home, sensor), caption, light (rig, flags, reflection cards), ground (cyclorama, pool, wash), material roles, lens, grade, engine(s), assets (models, textures, HDRI, fonts, sfx), components, moves, presets with tunable params, motion, reference frames, preview, quality checks, an example prompt line | yes |
| `look.css` | type, caption home and ink, palette variables (generated) | no |
| `look.js` | the stage preset: `Look.create`, `Look.applyLook`, `Look.material`, `Look.camera` (generated) | no |
| `look_blender.py` | the Blender preset: `apply_look`, `material`, `lens` (generated) | no |
| `sci.js`, `product.js` | the Look's components, if it has any (hand-written, tested; install copies every `.js` but `look.js`) | yes |

`python3 scripts/look.py build <id>` regenerates the three files and measures the palette (WCAG contrast on the
ground, colour-blind separation when it has a signal pair) into `look.json`; `look.py check <id>` fails when they are
stale. A Look's `presets` (named partial look.jsons, e.g. `low_key`) are checked and measured at build and
chosen per film at install: `look.py install <id> <film_dir> --preset low_key` writes the merged files. The tests:
`python3 -m pytest tests -q -k look`.

## Using one in a film

1. Name it in the craft plan: `"look_kit": {"id": "sci_viz", "presets": []}` in `shot_plan.json`, and read its
   `look.json` (`use_when`, `avoid_when`, `quality_checks`).
2. `python3 scripts/look.py install sci_viz <film_dir>`: copies `look/` (css, js, components, fonts), `stage3d.js`
   and the rig's HDRI into the film.
3. In `film.html`:

   ```html
   <link rel="stylesheet" href="look/look.css">
   <canvas id="c" width="1920" height="1080"></canvas>
   <div class="look-caption" data-caption id="cap"></div>
   <script src="stage3d.js"></script><script src="look/look.js"></script><script src="look/sci.js"></script>
   ```
   ```js
   const st = Stage3D.create({canvas, ...Look.create});            // the Look's tone mapping, passes, ground
   part.material = Look.material('instrument_metal');               // every material by role (measured kinds)
   await Look.applyLook(st, {subject, cam: MASTER_CAMERA_POS});     // once: ground cyclorama, light rig + HDRI + probe, grade
   const lens = Look.camera('close', {metresPerUnit: 0.01});        // {fov, lens}: a real focal length and f-number
                                                                    // ({format: '9:16'}: the same lens turned upright)
   st.render({pos, look, fov: lens.fov, lens: lens.lens, focus});
   ```
   `subject` is what the film is about (it stands on the ground at its lowest vertex, instances included, and the
   light is placed round it); the light is placed once from the master camera and never re-placed per shot. The
   ground is a closed cyclorama: no camera inside it sees a floor edge or the clear colour, and `st.render` refuses
   a camera outside it. Captions go in the one
   `.look-caption` element (with `data-caption`) (bottom centre, on the frame's own ground; on a 9:16 page look.css moves
   it above the platform's bands, `formats['9:16']`); readouts in `.look-readout` elements.
4. A Cycles hero shot uses the same Look: `look_blender.apply_look(objs, cam)`, `look_blender.material(role)`,
   `look_blender.lens(cam, framing)`.

### Known edges (moved from agents/film-designer.md)

- sci_viz stands the subject on a floor: where air or space is the world, drop the floor below it with
  `applyLook({bounds})`, a `min` under the subject.
- cinematic_product's linear-light output alters see-through overlays: bake or compensate them.
- Either Look: `st.motion` is refused under passes > 1; a slide may be printed as card (`materials.print`).

## sci_viz (Scientific Visualization, 0.3.1)

For an invisible physical mechanism shown as real lit objects on a calm dark ground. Its components (`sci.js`,
`window.SciKit`) take SI quantities and are computed, lit and seek-pure (`set(t)` depends on t alone). They need no Look: a
film in any finish (or none) copies `sci.js` beside its page, loads it after `stage3d.js`, and passes `Stage3D.THREE` and
its own materials (director-toolbox "Writing your own"):

- `SciKit.field.{magnet, loop, dipole, uniform, sum}` — B(p) in tesla from the physical source (a uniformly
  magnetised rod, an exact current loop, a dipole).
- `SciKit.trace(field, seed, {step, maxLength, stop})`, `SciKit.fluxRadii(...)`, `SciKit.fieldLines(THREE, {lines,
  metresPerUnit, radius, material, flow, emission})` — field lines by RK4, seeded by equal flux, drawn as lit tubes
  that grow (`set(t, {grow})`) and carry a band travelling along B.
- `SciKit.spin.align({omega0, zeta, theta0, thetaField, t0})` (a needle's damped swing into a field),
  `SciKit.spin.precess({omega, tilt, axis, T1, T2})` (precession with Bloch relaxation), `SciKit.spin.orient`.
- `SciKit.waveTube(THREE, {components, dispersion, x0, x1, ...})` — a sum of travelling, standing or damped
  components as a lit tube.
- `SciKit.readout(el)` + `SciKit.fmt(v, digits, unit)` — a value beside a 3D point in the Look's type.
- `SciKit.flow.{uniform, source, cylinder, sphere, sum}` — v(p) in m/s (potential flow, exact); `SciKit.streamlines`
  (traced, lit tubes, `set(t, {grow})`) and `SciKit.tracers` (lit beads on trajectories integrated once by RK4 in time:
  they move at the real velocity; `set(t)` pure).
- `SciKit.membrane({a, b, c, init, modes, gamma})` — the wave equation on a rectangle with fixed edges, exact modes;
  `SciKit.waveSurface(THREE, {grid | u, ..., thickness, scale, material})` draws it as a lit slab (`set(t)` pure).
- `SciKit.moves.explode(parts, {dirs | axis, distance(s), stagger})`, `SciKit.moves.cutaway(THREE, {parts, normal,
  point, capMaterial, st})` (a section plane with every closed part's cut face capped, exactly, in `section`),
  `SciKit.moves.layers(parts outer -> inner, {lift, dir, leave})` (a layered reveal) — each `set(p)`, p 0..1, a pure
  function of p. A move takes the film's own parts and parameters; it brings no composition.

### The finish (0.3.0)

- **Reflection cards** (`light.cards`): soft white cards round the subject, placed once from the master camera, that
  only reflections see (Stage3D probe `reflect`; Cycles: glossy + transmission ray visibility only). Polished steel,
  chrome and brass mirror them; the camera, the diffuse light and the shadows never do, and the flocked ground does not
  mirror them, so 0.2.0's no-glare-edge floor holds. A floor card lies flat in front of the subject: what an upright part, seen from above, mirrors.
- **The ground's pool and wash** (`ground.pool`, `ground.wash`): the floor's light is a pool that hugs the subject's
  bounds and falls smoothly to the cyclorama's even wash: one ground tone to the frame's edges and top, no black void,
  no light spilling onto the cove as a smear.
  Inside the pool the floor has only its own, shadowed light x `ground.pool_gain` (the wash would fill the contact shadows), set so the pool keeps the brightness the wash gave it.
- **Dither** (`engine.stage.dither`, Stage3D.create({dither})): a 3-level TPDF dither at the output, a hash of the
  pixel and the camera's pose (seek-pure; still on a held shot, moving like grain under a moving camera), so the dark
  ground's gradients survive the JPEG frames and an H.264 encode (CAMBI <= 5).

### Data, signals and real pictures

In this Look a signal or a data series is never a 2D stroke, a glow or a chart pasted over the 3D: it is a lit
solid that stands in the scene and casts its shadow. A signal is a function `y(x, t)` (seek-pure) or an array of
samples; `length` and `scale` place it in scene units.

- `SciKit.signalTube(THREE, {signal, x0, x1, length, scale, origin, along, up, radius | ribbon: {width, thickness},
  material})` — one signal as a tube or a ribbon; `set(t, {grow})`.
- `SciKit.ridgeline(THREE, {signals, x0, x1, length, scale, base, rowStep, thickness, edge, material, body})` — N
  signals as standing rows (a thin slab each, its round top in `material`); nearer rows hide farther ones, as a cut
  sculpture would. `SciKit.signal.sum(signals, weights)` combines them; `SciKit.signal.sample` band-limits one.
- `SciKit.ramp(THREE, {quantity, x0, x1, length, scale, depth, material, body})` — a quantity over x (a gradient, a
  delay) as a standing block whose top is the quantity.
- `SciKit.plate(THREE, st, {image, width, frame, light})` + `SciKit.loadImage(url)` — a real scan or photograph as a
  lightbox or a print, at its own pixels. It refuses (throws on render) a frame that would draw it past its own
  pixels or defocus it; show the part that fits, or move the camera.

Each solid keeps a fixed number of samples set by its own thickness, so its outline holds still from frame to frame.
A curve that bends tighter than the solid's radius is refused, with the way out. Take the colours from the roles:
`signal` / `secondary` for the quantity, `data_body` for a slab's or a ramp's body.

The designer decides which quantity the film explains (it alone takes the signal colour), what object carries it,
and every shot; the Look only finishes it.

## cinematic_product (Cinematic Product, 0.2.0)

For a real product (hardware, or software through its real UI) finished as commercial studio photography: a neutral
seamless sweep (light by default, with its pool and wash; `--preset low_key` for the dark studio; 9:16 through `formats`),
`product_soft` placed once with reflection cards for metal and glass, measured materials, real lenses (hero 85 mm, macro 100 mm), Inter + Noto Sans SC. Its palette is
neutrals only: the film brings the product's brand colour and uses it only as signal (`ProductKit.brand(hex, Look)`
refuses one under 3:1 on the ground). It refuses a world or a set, 3D logo extrusion, wireframe or particle tech-demo
3D, invented UI, a caption band, dissolves between product shots (look.json `dont`).

Its moves (`product.js`, `window.ProductKit`) are parameters, seek-pure; composition stays the designer's:

- `ProductKit.moves.reveal` (dolly + the whole light rising: `ProductKit.light(st).set(k)`), `.macroPass` and `.orbit` /
  `.spin` (constant speed between eased ends: `ProductKit.glide`), `ProductKit.explode(parts, {axis, anchor, fixed})`
  (the model's real parts apart in stacking order; `ProductKit.split(mesh)` gives a merged mesh's real pieces, e.g. a
  lens's glass elements from one "glass" primitive).
- Software: a real screenshot on `st.laptop` / `st.phone` at the display's aspect; `ProductKit.screen(image, layout,
  rects)` + `Stage3D.emit.elements/card/fromScreen/swarm` lift a real UI element off the screen as a thin lit card.
- Promo timing: `ProductKit.beats.grid(beats.json's grid)`, `.cuts(starts, beats)` (each cut on the frame at or one
  before its beat), `.shot(t, cuts)`.
