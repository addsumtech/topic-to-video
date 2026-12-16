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
| `look.json` | the single source: purpose, when to use and avoid, palette (measured), type, caption, light, ground, material roles, lens, grade, engine, motion, quality checks, an example prompt line | yes |
| `look.css` | type, caption home and ink, palette variables (generated) | no |
| `look.js` | the stage preset: `Look.create`, `Look.applyLook`, `Look.material`, `Look.camera` (generated) | no |
| `look_blender.py` | the Blender preset: `apply_look`, `material`, `lens` (generated) | no |
| `sci.js` | the Look's components, if it has any (hand-written, tested) | yes |

`python3 scripts/look.py build <id>` regenerates the three files and measures the palette (WCAG contrast on the
ground, colour-blind separation) into `look.json`; `look.py check <id>` fails when they are stale. The tests:
`python3 -m pytest tests -q -k look`.

## Using one in a film

1. Name it in the craft plan: `"look_kit": {"id": "sci_viz", "version": "0.1.0"}` in `shot_plan.json`, and read its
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
   await Look.applyLook(st, {subject, cam: MASTER_CAMERA_POS});     // once: ground sweep, light rig + HDRI + probe, grade
   const lens = Look.camera('close', {metresPerUnit: 0.01});        // {fov, lens}: a real focal length and f-number
   st.render({pos, look, fov: lens.fov, lens: lens.lens, focus});
   ```
   `subject` is what the film is about (it stands on the ground at its lowest point and the light is placed round
   it); the light is placed once from the master camera and never re-placed per shot. Captions go in the one
   `.look-caption` element (with `data-caption`) (bottom centre, on the frame's own ground); readouts in `.look-readout` elements.
4. A Cycles hero shot uses the same Look: `look_blender.apply_look(objs, cam)`, `look_blender.material(role)`,
   `look_blender.lens(cam, framing)`.

## sci_viz (Scientific Visualization, 0.1.0)

For an invisible physical mechanism shown as real lit objects on a calm dark ground. Its components (`sci.js`,
`window.SciKit`) take SI quantities and are computed, lit and seek-pure (`set(t)` depends on t alone):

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

The designer decides which quantity the film explains (it alone takes the signal colour), what object carries it,
and every shot; the Look only finishes it.
