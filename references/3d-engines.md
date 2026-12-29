# 3D engines: three.js (the page's stage) and Blender — which, when, and how to get each to its ceiling

Read when a shot has a 3D object, product, device, character or simulation in it. SKILL.md step 6 points here. The
bench measurements behind the kit (calibration logs, sheet verdicts, timings, the rain pass's optics) are in
`references/3d-kit-notes.md`.

## The evidence this rests on

One object, one camera, one HDRI, rendered every way (an MRI scanner modeled once in Blender, exported as GLB;
`~/code_project/film_work/three_vs_blender`, 2026-11-25). Luminance measured against Cycles in the same regions
(gantry / floor / pad):

| Render | Time a 1080p frame | Gantry · floor · pad | What it looked like |
|---|---|---|---|
| Blender Cycles, 128 spp, denoised | ~45 s | 205 · 214 · 192 | the reference: soft area shadows, contact darkening, real reflections |
| Stage3D as it was (RoomEnvironment, ACES, one hard key) | <1 s | 199 · 223 · 193 | clean but CG: flat white ground, stepped shadow edges, no grounding |
| three.js raster + rect area lights + GTAO + whole-frame bloom | <1 s | 198 · 220 · 190 | bright haze: bloom smeared the white shell over every dark part |
| **Stage3D now: `hdri` + `areaLight` + `passes: 64` + `glb({ao})`, AgX** | **~0.3 s** (64 passes, 4K internal; not reproduced 2026-12-16: the kit bench measures ~4 s, see the three.js section) | **189 · 210 · 188** | close to Cycles: soft penumbras, falloff on the wall, dark trim stays dark |
| three-gpu-pathtracer (WebGL), 64 spp, no denoiser | ~50 s | — | grainy; **clearcoat rendered black**; slower and noisier than Cycles |

So: three.js, used properly, gets within ~10 % of Cycles on an opaque product at ~1/100 of the time, and keeps what
only the page has (text, captions, screens and marks in the same frame, a camera on the voice's clock, the checks
looking inside it). Cycles still wins on inter-reflection and on materials whose look IS light transport.

## Which engine

| The shot | Engine | Why |
|---|---|---|
| An opaque product or device (plastic, paint, anodised or brushed metal) that the camera moves around, with words or marks on it | **three.js stage**, model made in Blender (`blender_clip.py --glb --ao`) | the measured case above: HDRI + area lights + passes + baked AO |
| Characters that act, panels and real screens in 3D, data or a simulation drawn from the content (a field, particles, a growing structure, a map) | **three.js stage** | it is code on the film's clock; the picture computes from the subject itself |
| A hero whose look IS the material or the light: glass seen through glass, liquid in a bottle, gems and dispersion, caustics, subsurface (skin, wax, food, marble), smoke and volumetric light, true displacement | **Blender Cycles clip** (`blender_clip.py --engine cycles`) | built-in transmission cannot see other transmissive objects; three.js SSS and caustics are approximations |
| Physics and simulation as the subject's own behaviour (cloth, fluid, rigid bodies, hair) | **Blender** (simulate and render; or bake to GLB animation for the stage) | only Blender has the solvers and grooming |
| A detailed real-world device built to look manufactured (a scanner, a camera, earbuds) | **a real model first, else Blender models it** (below); render in **three.js** when the shot also carries words or moves on the voice, in **Cycles** when the material close-up is the hero | modelling is Blender's whenever it is built; the render follows the shot |
| "It must look like a photograph" on a still or slow shot with no overlay | **Cycles** | the shortest path to photoreal: tuning three.js to match Cycles is time better spent in Blender |

Both in one film is normal: Cycles clips for the material heroes, the three.js stage for everything that moves with
the voice. Match them by lighting both with the SAME HDRI (`blender/kit/hdri/studio_small_09_1k.hdr`), both under
AgX (`Stage3D.create({toneMapping: 'agx'})`; Blender's `render.configure` sets AgX).

### No Blender, or no GPU
`scripts/doctor.py` says which is missing. Blender is free: when a hero needs it (a material whose look is light, a simulation,
a device built from nothing), ask the user to install it before the design is approved, not after. Without it the design changes,
the standard does not: a real model (`asset_fetch.py`: a museum, agency or sample GLB) or `Stage3D.craft` geometry on the
page's stage, lit by the kit's HDRI; a real photograph moved by its own depth (`photo_depth.py`) or real footage (`broll.py`)
where the shot asked for a filmed thing; never a box standing in for the object. Without a GPU ("WebGL in Chrome" missing,
or drawn in software: `REMOTION_GL=swangle`) a 3D page is many times slower: time one frame
(`film_frames.py <film_dir> --at 1`) before designing on the stage, and prefer photographs, type and 2D drawing.

### A real model first; a built one to a standard

A hero object (a real device, vehicle, instrument) comes from the first of these that has it: **the user's own CAD or
model** -> **a public-domain / CC0 museum or agency model** (`asset_fetch.py <film> smithsonian <record id>
[<file.glb>]`, CC0 only; `nasa-3d <folder>`) -> **a Poly Haven / Khronos sample** (`polyhaven`, `khronos`) -> **built
in Blender** to the standard below. asset_fetch writes each licence record; film_deliver credits it. The astra
trial's aircraft read as a toy and the MRI knee coil, modelled from one photo, as a clay block.

**The standard**, measured by `python3 scripts/model_check.py <model.glb|.gltf|.blend> [--size "W x H x D m"]
[--screen-px N]` (numbers and FINDING lines for the builder, not a gate; `--screen-px` is the model's largest
dimension on screen, default 1080):
- **scale**: the box within 10 % of the real size. This catches cm or inches read as m. Smithsonian packages are often
  in cm, and the record's `units` says so.
- **edges**: no more than 10 % of hard-edge length (a turn over 30 deg) is razor, i.e. has no bevel strip and no
  weighted normals. A bevel narrower than 1 px at the shot's size counts as razor.
- **faceting**: on smooth-shaded curves, under 5 % of the edge length may have an outline more than 1 px off the true
  curve.
- **materials**: every face has a material, and at least one material has a texture map (with no maps, every surface
  is one flat colour, which reads as clay). No single untextured material may cover over half the surface across
  3+ parts.
- **texture**: at least 1 texel per screen pixel.
- **topology**: no flipped faces of 1 px or more. Non-manifold edges, open edges and loose vertices are printed only:
  a scan has hundreds and still reads real.
- **parts inventory**: every part visible in the reference at the shot's size exists in the model — list them beside
  the reference before building (the Phase 5 scanner lacked its mattress, pillow, panel keys and toe kick); then run
  the finish pass, `blender/kit/detail.py` (`plan` from these findings: bevels at the shot's size, measured materials,
  conservative wear, the reference's panel gaps; API in its docstring), and measure again.

The standard's calibration on four real models: `references/3d-kit-notes.md`.

**Beside its reference.** Before a hero object is built into a shot, render it beside its reference photo **at the
same angle**. The builder and the critic judge that pair, not the model alone.

**What a built model can claim.** A model rebuilt from photos cannot pass as a photograph of that object: at viewing
size its silhouette and proportions give it away, whatever the finish (a scanner built from one photo, its model_check
findings at zero, was still judged CG; `references/3d-kit-notes.md`). A shot that must read as a PHOTOGRAPH of a real
object needs a real model (above) or the real photo (`imagefetch.py`, moved by `photo_depth.py`). A built model goes in
the film's designed look (a Look, a cutaway, a diagram), where it does not claim to be a photograph.

**The HDRI library** (`blender/kit/hdri/library.json`; `blender/kit/hdri.py` says what is measured and how): 13 CC0
Poly Haven HDRIs beyond that one studio (listed too, as `studio_small_09`, so a rig can name it) — soft, high-key, low-key soft and hard-key studios, clinical, modern and
industrial interiors, clear sun, overcast, golden hour, blue hour, night city, a hard sun on dark for space — so a film
is not lit by the same studio as every other. Pick by `category` and `use` (`python3 scripts/hdri.py list`; `avoid`
says when not to), and look at `~/code_project/film_work/kit_bench/hdri/library_sheet.jpg`. Files are cached in
`~/.topic-to-video/assets/polyhaven/`: Blender takes the id (`studio.world(hdri="spruit_sunrise", rotation=...)`);
`python3 scripts/hdri.py get <id> <film_dir> --key A` copies it with its licence record (credited by film_deliver)
and prints the `st.hdri(...)` line. ONE AZIMUTH for both engines: `hdri.rotation(id, A, "blender" | "three")` puts the
HDRI's measured key at world azimuth A (Blender (cos A, sin A, 0); three.js (cos A, 0, -sin A)). Measured by rendering:
both engines read the file alike, but Blender's world rotation turns it the opposite way to Stage3D's `rotation`, so
the same number never matches the two.
**An outdoor HDRI holds its own sun.** Beside a SUN lamp of yours there are two, and every object throws a second, faint
shadow another way (a ghost behind each shopping cart, found only in the finished film, 2026-12-27). Turn the HDRI to the
lamp, or cut its sun: a `Vector Math: Minimum` of about 3 between the environment texture and the Background. On a daylight
shot's still, count the shadows of one object: one.

**Named light rigs and camera moves** (`blender/kit/rigs.json`, one definition for both engines; Blender
`studio.rig(name, objs, cam, **overrides)`, the page `await st.rig(name, subject, {cam, url, room, mirrors})`): lights placed
from the subject's bounds and the camera, an HDRI from the library turned so its key sits at the rig's `key_azimuth`.
`product_soft` — `product_light`'s studio (light ground; the default for products); `product_low_key` — a raking key,
two strong rims, no fill, for drama on a dark ground; `clinical_top` — one big soft panel overhead in `hospital_room`,
for medical and lab subjects; `sci_dark` — one placed key, one rim, a weak cool fill, for dark-ground explainers;
`daylight_side` — a sun-sized hard key at the exterior HDRI's own sun elevation, its sky as the fill (the stage's
environment light is never shadowed, so its light marked `hdri_key` makes `st.rig` cut the HDRI's measured sun out of
the environment and add a shadowed directional light of the irradiance cut; the stage has no bounce off props, so the
shadows sunlit props would fill come out darker than Cycles': measured in `references/3d-kit-notes.md`). Each rig in both
engines: `python3 scripts/rig_bench.py` -> `~/code_project/film_work/kit_bench/rigs/rigs_sheet.jpg`. Moves are pure
functions of t, the same maths in `blender/kit/moves.py` (`moves.aim(cam, pose)`) and `Stage3D.moves` (`st.render(pose)`),
eased like a dolly (at rest at both ends, no speed corner): `orbit` (round the look point), `push_in` (dolly along the
line of sight), `truck` (sideways, aim moves with it), `crane` (rise, tilting to keep the look point), `reveal` (slide
out from behind a foreground edge, aim held), `rack_focus` (the focus distance).

## three.js at its ceiling (the Stage3D kit; commands in the toolbox)

Calibrated against Cycles on the kit bench (below): ColorChecker dE2000 from 11.0 to 0.4 between the engines, the 18 %
grey card within 0.1 L*. The measurements behind each item: `references/3d-kit-notes.md`. In order of what moved the
picture most:

1. **AgX is Blender's own**: `Stage3D.create({toneMapping: 'agx'})` tone-maps with Blender's AgX view and the kit's
   "Medium High Contrast" look (sampled from Blender's OCIO config by `scripts/agx_lut.py` into `stage3d/agx.js`).
   three's own AgX is another curve (mid grey 128, not 118).
2. **The room in the environment: `st.probe({at, room})`.** Cycles lights a product by the HDRI AND by the room around
   it. The probe captures the `room` (the sweep or floor: `st.glb(...)` or a mesh in the scene) lit by the lights and
   the HDRI, from `at` (the subject's centre), every frame: the lit room in every reflection and its exact (SH9)
   irradiance on every diffuse surface. Under passes 32+ it is **occluded** (each pass takes away, where a prop hides
   it, one region of the captured light as a shadowed directional light): props shadow it and darken where they meet
   the floor; below 32 passes it is off (visible steps). Metals that must mirror other props get their own capture
   (`st.probe({..., mirrors: [meshes]})`, `st.rig(..., {mirrors})`); seen from a centre, their reflections are off by
   parallax.
3. **A real HDRI** under it: `await st.hdri('studio_small_09_1k.hdr', {intensity: 0.5})`, the light where the room is
   open and what every glossy surface reflects there. `rotation` turns it the opposite way to Blender's world
   rotation: use `hdri.rotation`, above.
4. **Area lights like Blender's**: `st.areaLight({pos, aim, width, height, up, power})` (`size` for a square): the same
   watts give the same light. Diffuse light and shadow come from a spot moved over the box pass by pass
   (`Stage3D.create({passes: 64})`; Halton, so any K covers it evenly and the frame stays a pure function of the state):
   real penumbras, supersampled edges. Shadow offsets are one texel of the spot's map, refitted every frame unless the
   page sets its own. Reflections show the box's real rectangle.
5. **Cycles-baked ambient occlusion on the model** (`blender_clip.py --glb --ao 2048` -> `st.glb(url, {ao})`): contact
   darkening a raster stage cannot compute; the atlas holds the model's occlusion of itself (and of the parts exported
   with it) only. With a probe, bake it `--no-ao-ground` (the floor's light is the probe's; under the occluded probe the
   atlas stays the model's diffuse occlusion and the stage's term skips it). Without a probe keep the ground.
   Re-export models baked before 2026-12-15 (their atlas occluded itself).
6. **Depth of field by the lens**, under passes: `st.render({..., lens: 0.02, focus})` (aperture radius in metres) —
   true blur with no halo; the old `dof` (BokehPass) ghosts words and marks and cannot be mixed with passes.
7. **Materials from the model** (glTF PBR -> MeshPhysicalMaterial), exported to mean what Cycles means
   (`blender/kit/glb.py`): clearcoat for gloss plastic and paint, anisotropy for brushed metal, sheen for fabric,
   transmission + thickness + ior for glass, emissive strength for LEDs and screens. Use the kit finishes in Blender
   (`blender/kit/materials.py`) and export.

8. **The finish pass for an object the page builds** (`assets/html/stage3d/craft.js`; WHY: three bench rounds,
   2026-12, built heroes as bare boxes in `MeshStandardMaterial({color})` under a sun and every review said clay; the
   one page judged finished had hand-rolled rounded edges, textured concrete, brushed steel and an HDRI). The page's
   counterpart of `detail.py` + `lookdev.py`:
   - geometry: `Stage3D.craft.roundedBox(w, h, d, r)`; `Stage3D.craft.extrude(Stage3D.craft.profile(points, r), depth,
     r)` (corners filleted, cap edges rounded, area-weighted creased normals: Blender's Weighted Normal);
     `craft.weightedNormals(geo)` for any other; `craft.bevelWidth(extent, screenPx)` is `detail.bevel_width` (1.5 px
     at the shot, never under 0.5 mm): draw the real radius when it is larger;
   - material: `Stage3D.surface(kind, {color, roughness, seed, tile, edge, cavity})`: `concrete`, `asphalt`
     (lookdev's sourced albedos), `ballast`, `steel` (iron F0), `painted` (needs the paint's `color`), `rubber`, any
     measured kind (`stainless_steel`, `aluminium`, `plastic_pc` ...), each with seeded micro-variation of albedo and
     roughness and a bump in metres, projected on three axes from the object's own space (any geometry, any UVs; a
     second 6.7x larger sample hides the tile), edge wear on convex turns tighter than `edgeRadius` (4 mm) and
     cavity darkening in concave ones, measured from the surface's own curvature, so only where they are true
     (`edge: 0`, `cavity: 0` turn them off). A CC0 scan: `asset_fetch.py <film> ambientcg <id>`, then `await
     Stage3D.surface('scan', {maps: {color, roughness, height}, tile, depth})`;
   - ground: `st.floor({surface: 'concrete' | 'asphalt' | 'ballast' | a material, y, size})`;
   - every map is made once from its seed: frames stay a pure function of t (the determinism probe).
   Measured by `python3 scripts/surface_qa.py --stills design/keyframes` (CLAY: lit regions with no texture at their
   size; the bench numbers are in its docstring). The rail bench page re-rendered with it and the product rig: its
   breather frame 0.274 -> 0.077, the rest being the flat backdrop strip, not a part (`~/Desktop/泛化验证/做工_前后.jpg`).
9. **No Look still means a real light**: `await st.studio({subject, cam})` is the product rig (`product_soft`, AgX
   view: `create({toneMapping: 'agx'})`) over the kit's studio HDRI, embedded in the stage (nothing to copy). A bare
   `st.studio()` is the old procedural room + a directional key, kept so films made with it render the same (the r169
   golden frame): never a new film's light. A film with a Look uses its rig; an outdoor scene a library HDRI
   (`daylight_side`).

**Its limits.** Props bounce no light into one another (a bright prop's own shadow comes out darker than Cycles'); props
mirror each other only through `mirrors`; glass refracts only what the camera itself sees behind it (a solid ball shows
the card behind it inverted, a little softer), so glass behind glass is invisible; subsurface has no glTF/three form.
A hero whose look is inter-reflection, glass or subsurface is a Cycles clip (the table above).
**Its cost** (offline only: a live page cannot afford it, which is why web demos never look like this): 64 passes at
pixelRatio 2 is 64 shaded 3840x2160 frames, ~4 s a frame on the kit bench (M4); a 2.7 M-triangle film frame ~1 s at 48
passes, bound by geometry. Levers: pixelRatio 1, fewer passes (32: occlusion shows faint steps),
`st.renderer.transmissionResolutionScale = 0.5` (a softer image through the glass), lighter meshes; shadow-map size
and the probe hardly matter.

Not in the kit, and why: whole-frame bloom (see pitfalls; glow belongs to emissive parts only: the stage's selective
pass, `st.finish({bloom})`, director-toolbox "Lens and finish"); the WebGL path tracer (deprecated upstream, slower
than Cycles here); WebGPU SSGI/SSR/TRAA (three.js r17x+ WebGPU-only; the stage runs three r180 on the WebGLRenderer,
its own pin apart from Remotion's r169 — revisit when the kit moves to WebGPURenderer and headless Chrome WebGPU
capture is proven on this machine).

## Blender at its ceiling (blender/kit; references/blender-plates.md for the scene API)

Measured on the same scanner through the kit's own product path (`studio.product_light` + `sweep` +
`tune_cycles`, 1080p, M-series GPU, 2026-11-25):

| Setting | Frame time | Picture |
|---|---|---|
| 24 spp, OIDN on the CPU (the kit before) | 25.6 s | the reference look |
| 24 spp, **OIDN on the GPU** (the kit now: `render.configure`, `tune_cycles`) | 19.8 s | same (mean diff 0.33/255 vs 128 spp, as before) |
| 16 spp, OIDN on the GPU | 10-13 s | same on a still (0.39/255); between two noise seeds 0.9 % of pixels move > 3 levels, so it does not boil on clean studio surfaces |
| light tree off | 46.7 s | — keep it on (the kit asserts it) |
| first frame of a process | +30 s | Metal kernels compile once: render a clip's frames in ONE process (the runner does) |

What lifts the picture, in order (each judged on the bench or in the craft study):

- **Light is the HDRI plus shaped soft boxes** (`studio.product_light`: a broad key, two tall rim strips, a top strip,
  a weak fill, sized from the object; `turn_light` swings the studio so a highlight travels). Light linking
  (`stage.product_rig`) gives a rim to one part only. Three soft boxes alone left metal clean but empty (WorkBuddy
  2026-11-07); a single-colour world drew a horizon line, the cyclorama (`studio.sweep`) removes it.
- **The view transform follows the product's colour** (`product_light(view=)`): AgX for white, light and glossy
  products (it keeps the highlight that draws an edge; Neutral turned the white shell creamy and flat); **Khronos PBR
  Neutral for a brand colour** (a #e4572e shell: saturation 0.72 under Neutral, 0.61 under AgX and Standard, target
  0.80). The page's stage has the same pair: `toneMapping: 'agx' | 'neutral'` ('agx' is this AgX and look, exactly).
- **Every part a named manufactured finish** (`materials.finish`) and a chamfer on hard edges (`materials.chamfer`):
  one flat grey per part reads as clay. `materials.micro(m)` varies a gloss or satin finish's roughness so a large face
  mirrors the studio unevenly, like a moulded part (subtle at 1080p; leave a hero polished metal or glass clean).
- **Cycles where the look is light transport, EEVEE where it is not.** EEVEE has no anisotropy, a crude sheen, one
  refraction event, no Bevel node, no area-light spread, screen-space reflections only: brushed metal, fabric and glass
  go to Cycles; matte and satin plastics and fast motion-design moves can stay EEVEE.
- **Camera like a product photographer**: 36 mm sensor; 70-120 mm for a hero close-up (no distortion), wider for a
  dynamic move; depth of field (`cam.data.dof`, a focus EMPTY that can travel for a rack focus, f/2.8-f/8 at product
  scale) shows only on a long lens close in — at 40 mm and 6 m it changed nothing visible; true motion blur
  (`render.use_motion_blur`, shutter 0.5) for parts that move fast.
- **Over the page, not baked on a backdrop**: a clip placed over the film's own ground renders `rgba` with a shadow
  catcher floor (`obj.is_shadow_catcher = True`, the laptop scene does) so its contact shadow lands on any ground.
- **The compositor sparingly.** Blender 5's Glare node takes its type as an INPUT (`gl.inputs["Type"].default_value =
  "Fog Glow"`; the old `glare_type` property is gone, and the default is Streaks). Fog glow above the white shell's
  level left every dark part unchanged and added little; grain and vignette belong to the film's own finish, once,
  not to each render.
- **Simulation is Blender's alone** (cloth, rigid body, fluid, Geometry Nodes simulation zones): bake it to disk before
  frames are rendered in chunks; a Geometry Nodes modifier's inputs live at `modifier.properties.inputs` in 5.2.
- **Model for three.js with `--glb`**: modifiers applied, sheen fixed, AO atlas optional; build at real scale in
  metres (glTF is metres, Y-up; the exporter converts Blender's Z-up).

### Soft or sharp: a CG shot is judged at 100 %, from its keyframe on

A designed 3D picture (a cutaway, the inside of a body, a mechanism) is as sharp as a photograph of the thing would be.
The heartbeat film's first version was not, and its user saw it at once ("都存在一些虚化的感觉": it all looks slightly
out of focus), in 28 seconds of it and already in the keyframe they had approved, and no check had said so (2026-12-23). The causes, in
the order to rule them out:

1. **Depth of field.** None in an illustrated or explanatory shot: at f/6 the near tissue, which is what the eye goes
   to, was blurred, and it reads as a bad picture, not as depth. Near and far are told apart by light, size and overlap.
   A lens blur belongs to a photoreal shot's `cine` spec.
2. **The denoiser.** At few samples keep OIDN's defaults (prefilter Accurate, quality High): Fast / Balanced smeared
   the texture at 8 samples.
3. **No detail at that size.** A material whose finest feature is ~10 px on screen looks out of focus however sharp the
   lens is. Give the shot's own size to `detail.grain(m, 3 * detail.pixel_m(distance, lens), stretch=...)`: fibres or
   grain in the COLOUR. In the bump alone the denoiser smooths them away again. On a mesh that deforms, place it by the
   rest position (`rest=`), else it swims.
4. **A scan or a photograph past its own pixels.** On a sheet or a print in a 3D scene nothing else says so. Count it: the
   frame shows `distance * 36 / lens` units across its width, so the picture needs `frame width / that` pixels a unit. The Bly
   film's newspaper sheet had 850 and a close shot asked for 2,100: move back, or find a larger scan. An
   ink traced or thresholded larger looks crisp at its edges and is still enlarged.

**Measured**: `python3 scripts/surface_qa.py --stills <keyframes or frames>` prints SOFT under 0.35 of `sharp`; `film_qc`
lists the soft shots of the finished film (LOOK `soft`). It also names softness that is meant (a shadow on a curtain, an
old press photograph): look at 100 % and decide, with cause 4 ruled out by its numbers.

**A final frame of every shot is looked at before the shots are drawn** (`render_queue.py stills`, below), at 100 %, beside
a sharp one. In that film a row of saw teeth and two black slits stood in the first finals for hours, and were found
after the last one.
- **A border between two materials** is a mask in the shader, never a material switched face by face: that is the saw.
- **A lamp that reaches 0** leaves Cycles' count of lamps and the light jumps in one frame (164 to 190 of 255 there):
  keep it at a tiny power, or fade the whole light. `blender_clip.py` names such jumps.

**A frame can be wrong without a word in the log.** One long process drew an object black for 57 of 129 frames and
recovered by itself, and objects were lost three times more that day; a new process drew them right. `blender_clip.py` therefore asks a second
process about the frames after each jump of light and draws the wrong stretch again. Rendering another way (your own
loop)? Do the same: compare every repaired frame with the one it replaces.

**What it costs, said before the user approves the build**: one final frame's seconds x its frames. A 97 s film that is
Cycles from end to end was some 2,300 frames at 1080p, 8 samples, 8.6 s each on an M4: about 5.5 h for one pass, and
each repaired shot adds its own.

### The render queue (scripts/render_queue.py)
Any film with more than a shot or two of Blender, whichever way a shot is written:
1. **One file per shot**, `<film_dir>/renders/<id>.json`: a scene in the plate API, or the film's own Blender script with its
   command: `{out}`, `{frames}`, and `{width}` and `{samples}` where the script takes them, so that the queue can draw it small
   and with fewer samples (`blender -b -P work/film.py -- shot=s10 res={width} spp={samples} dir={out} frames=[{frames}]`, with
   `"samples": 24`). The builder of a shot writes it the moment the shot is blocked.
   **Many shots in one script**: one top-level function per shot, NAMED as its id, and what differs from shot to shot in a dict
   under the id. An edit there is an edit to that shot alone, and the others keep their stills, their frames and the user's yes;
   an edit to code they share asks for all of them again.
2. **`drafts`** draws every shot for the rough cut: half the width, 6 samples, every third frame (`--every N`), into
   `clips/<id>/draft/probe/`, and only what changed. The page places them while it blocks (frame `f - f % 3`) and `clips/<id>/rgba/` in the
   build. `design/drafts_*.jpg` shows each shot at its start, middle and end with the captions of those moments at their real size; one that would
   lie on print or a thing is red (CAPTION HOME). A shot that failed is NOT DRAWN and its older draft is gone, so that no old
   picture stands in for it: one film's rough cut showed old frames of two shots for that reason (2026-12-28).
3. **`stills`** draws one final-quality frame of each new shot, sets it beside its richest part at 100 % on
   `design/final_stills_*.jpg`, names SOFT (outlined in red where) and CLAY, and says how long each whole shot takes. The user sees these: a
   low-resolution animatic cannot show softness, and one film's five soft shots cost 5.8 h drawn again (2026-12-23).
   A shot of two seconds or more is then tried with half its samples, and a quarter (never under 6), and keeps the fewest that draw the same picture:
   at least 90 % of the finest texture left where it is weakest, and no boiling on plain ground. On nine shots of two films it
   agreed with the eye: paper, cloth and dark rooms went from 24 samples to 12 or 6, a shop's concrete floor needed its 24.
   The still that is shown is the one of the samples kept. When an edit asks for a new still of a shot the user approved, one
   frame is drawn first: the same picture keeps the yes.
4. **`run <ids>`** draws the shots they said yes to, one at a time, in the background, resumed where it stopped and checked
   against a second process. Start it with the first shots that are approved, not after the last one is built: it gives
   the GPU to every look between two frames, so building goes on beside it. Tell the user to leave a laptop's lid open and
   its charger in: shut, it sleeps and draws nothing (52 frames took 28 minutes instead of 2, 2026-12-28); the queue says how long it slept.
5. **`same all`** after an edit to code that shots share: six frames of each finished shot are drawn again, and shots whose
   picture did not change keep their frames.

Blender 5.2 on a Mac now and then crashes while it compiles its shaders, before the first frame; `blender_clip.py` and the queue
start it once more and say so. A script with an error is not started twice.

One heavy job at a time on the GPU: two at once took more than twice as long each, and one scene took 13 of the machine's
24 GB. `blender_clip.py` and the queue take turns by themselves; a film's own script drawing a look goes behind
`python3 scripts/gpu_turn.py -- <blender command>`, small (480x270, 2-4 samples, a few frames), never a whole shot.

**What does not make a Cycles frame faster** (one 1080p frame of a tissue interior, 8 samples, ~14 s on a busy M4, 2026-12-23):
switching the denoiser off (no difference), Cycles' scene-optimised Metal kernels ready before the frame starts (no
difference). The time goes into shading, about 1.5 s for each sample. So save on frames drawn twice and on an idle GPU.

Blender 5 API traps met or documented: the compositor is `scene.compositing_node_group` (a `CompositorNodeTree` with a
Group Output, `scene.node_tree` is gone); EEVEE's id is `BLENDER_EEVEE`; a UV-layer reference dangles after
`uv_layers.new()`; with `--factory-startup` no GPU is enabled unless set (the kit's `render.configure` enables it and
refuses to fall back to the CPU).

## Look development (blender/kit/lookdev.py, scripts/lookdev_bench.py)
**What:** parameterised Principled-BSDF recipes for the surfaces a photoreal shot is made of — `lunar_regolith`,
`desert_sand`, `granite`, `basalt`, `concrete`, `asphalt` (dry to wet, puddles, tyre polish), `painted_metal`
(panels, rivets, edge wear, crevice dirt, clearcoat), `steel` (bare to rusted), `aluminium` (brushed), `glass`,
`rubber`, `plastic`, `fabric` — each with wear/age/wetness params documented in its docstring; and `pbr_set` for a
Poly Haven texture set from `asset_fetch.py`. **When:** every surface of a `"look": "photoreal"` shot, before writing
a material from scratch (the astra trial's from-scratch regolith, wet asphalt and aircraft skin all read as CG).
**The call:**

    m = lookdev.asphalt(wetness=0.6, puddles=0.5, tyre_polish=0.4)        # lookdev.RECIPES[name](**params)
    m = lookdev.pbr_set("<film>/assets/polyhaven/asphalt_02", tile_m=3.0, disp_m=0.01)   # stochastic box tiling
    python3 scripts/lookdev_bench.py <dir> --recipes asphalt --refs <dir with asphalt_near.jpg, asphalt_far.jpg> \
        --sky <clear HDRI> --overcast <overcast HDRI> [--pbr <folder>=<tile_m>,<disp_m>,<ref key>]

**Scan first, procedural on top.** On the lookdev bench, beside real photos at 100 %, the procedural recipes read as CG
and a Poly Haven SCAN (`pbr_set`) read as its material (`references/3d-kit-notes.md`). For a photoreal surface start
from a CC0 scan of that material (`asset_fetch.py`, stochastic tiling), and use the recipes' layers for what a scan
cannot carry — wetness, puddles, dust, wear, rust spread, per-shot tint — or where no scan exists (another body's
regolith), then hold it to the bench. Bench sheets: `~/code_project/film_work/kit_bench/lookdev/`.

**Measured product materials (`materials.measured`, `materials.wear`, 2026-12-15).** For a manufactured finish start
from `materials.measured(kind)` — chrome, stainless/brushed steel, aluminium, titanium, gold, copper, brass, silver,
mercury, porcelain, glass, diamond, car paint, PC/PMMA/PP/PET/PVC, rubber, carbon fibre — whose values are vendored
with their sources in `blender/kit/measured.json` (physicallybased.info v2, CC0, srgb-linear): a metal is F0 + the F82
edge tint in Specular Tint (the v1 API's `specularColor` is the Gulbrandsen tint, not Blender's), a dielectric its
IOR, dispersion a Cycles-only second output (the glTF exporter reads the active Principled one). A finish's roughness
is not in the data: pass `roughness=` and cite it. Large faces get `materials.wear(m, "fingerprints" | "smudges" |
"dust" | "scratches", amount)` — CC0 ambientCG maps (cached by `asset_fetch.py ambientcg` in
`~/.topic-to-video/assets/ambientcg/`) raising the top layer's roughness or, for scratches, its normal, never its
colour. Amount 1 is the scan's own roughness range (fingerprints +0.18 at most), not roughness 1; the default 0.25
(picked on `wear_ladder.jpg`: chrome and gloss black at 0-1) reads pristine-but-real: smudges and specks only where a
highlight crosses them. 0.5 and up reads handled/dirty and is a choice; scratches have no default. `brushed_steel`
takes its hairlines from ambientCG Metal009 (CC0, a Substance pattern: no CC0 photo scan of brushed metal exists)
as roughness + groove bump, anisotropy along the hairlines; `porcelain` is a clear glaze coat (IOR 1.5, roughness 0,
measured) over a subsurface body (scattering distance and glaze tint hand-set). `materials.bake(ob)` bakes
procedural/scan inputs to UV maps for the GLB (the stage reads anisotropy along the UV tangent; porcelain exports its

Rules (each from the trial):
- **Multi-scale** — macro albedo patches (m), meso breakup (cm), micro grain (mm): a real surface varies at every
  distance the camera stands at; one noise reads as a CG fill at all but one.
- **No repetition** — every layer samples its own rotated, offset domain at a non-integer size ratio, with a domain
  warp; a texture set gets box projection plus a 180°-turned offset second sample blended by noise: the trial's
  regolith speckle repeated in rows.
- **Measured values** — base colour (linear luminance = albedo) and roughness inside published ranges, cited in each
  recipe (EPA pavements, Oke, Lucey, Hoffman's F0); where no table exists the code says the value came from the
  reference photos: a guessed albedo is the first thing that reads CG beside a photo.
- **References** — accept a look only on the bench sheet, beside real photos of the material at both scales (a Poly
  Haven scan for near, a licensed Commons/NASA photo for far); a sheet seen alone flatters every look.
- Heights are metres (bump by default; `displace=True` on a dense mesh); `space="world"` for ground, `"object"` +
  `units` for props. Edge wear and crevice dirt use Cycles' Bevel and AO nodes: the first frame with them compiles
  extra kernels (~5 min once on the M4), later frames are normal.

**The kit bench (cross-engine).** One fixed table-top scene (`blender/kit/scenes/kit_bench.py`: a ColorChecker and an
18 % grey card, chrome, brushed steel, gloss and satin plastic, glazed ceramic, glass over a printed card, a scan
swatch, a painted knot, a printed mark, on the sweep under `studio.product_light`) rendered by Cycles and by the stage
from the GLBs it exports (the props with their AO atlas, the sweep as the probe's room; every area light at its own
rectangle and watts), hero and macro cameras: `python3 scripts/kit_bench.py [<out>] --label <L>` writes both
engines' frames, `bench_<L>.jpg` (side by side + 100 % crops) and `metrics.json` (per-patch dE2000 engine-vs-engine
and vs X-Rite's reference, grey card, render seconds, image difference). Every kit change (HDRIs, materials, light
rigs, cross-engine calibration) is judged on it against
the latest sheet (its folder and history: `references/3d-kit-notes.md`): keep a change only if it is not worse there.
The Cycles side is the reference, not a target: its grey card reads L* 57 against the card's 49.5 (exposure and rigs
are their own package).

## Rocks, scatter, terrain (blender/kit: rocks, scatter, terrain)

Ground for a photoreal shot. Why: the astra trial's blind judge called its ground CG mainly for cone-shaped rocks with
needle shadows, ground speckle repeating in rows, and terrain built by one-off code (2026-12-13).

- `rocks.make(kind, seed)` makes one seated clast: breccia, basalt, granite or sandstone (`rocks.TYPES`). Each is a
  lumpy ellipsoid cut by fracture planes, one of them the face it rests on, then lightly displaced and rounded at the
  edges, buried 5-30 % and given a soil skirt (material 1). A draw that would read as a cone or a spike is measured and
  drawn again. `rocks.library(kind, n)` puts n variants in a collection that is not linked to the scene.
  `rocks.power_law` draws the sizes.
- `scatter.points(bbox, density, seed, camera=scatter.Camera.from_bpy(cam, scene), zfn=T, weight=, keep=)`, then
  `scatter.instance(name, pts, library)`: one point mesh and a Geometry Nodes Instance on Points, with no Python
  object per rock. Sizes follow N(>D) = density x D^-alpha per m^2. Nothing is placed behind the camera, off the frame
  (beyond the margin) or under `min_px` (1.5) pixels. `weight` comes from `near`, `along` and `steeper`. Each rock is
  tilted onto the ground's plane under it and sunk by the deepest dip below it, and none is placed above `max_slope`.
  A draw over `max_n` is refused.
- `terrain.open_tiff(url)` and `terrain.window(info, x, y, half)` read a window of any GeoTIFF DEM by HTTP range
  requests: classic or BigTIFF, strips or tiles, none / LZW / Deflate, predictors 1-3, overview levels.
  `terrain.Terrain(z, x0, y0, d, fine_cell=, fine_extent=, fine_center=)` gives the heights: bicubic, an edge-padded
  continuation, and relief below the data spacing calibrated to the DEM's own structure function. For airless bodies,
  `crater_sites` and `crater_layer` feed `T.layers`. `terrain.build(name, T, cam, r_max, radius=)` builds the
  camera-adaptive fan mesh, optionally on a sphere. Work in local coordinates (subtract the window's centre): float32
  vertices at UTM eastings are only good to about 6 cm.
  Timings for a 1 km DEM window and its boulders: `references/3d-kit-notes.md`; the sheets are in
  `~/code_project/film_work/kit_bench/rocks/`.
- Limits:
  - A bare-earth DEM drapes a boulder pile as a smooth spire with vertical streaks on its faces. Scatter big boulders
    over those cells rather than trust the drape.
  - The bench materials are placeholders: `kit.lookdev` owns the look.

## Effects (blender/kit/fx.py, scripts/fx_bench.py)

**What:** seeded, metre-scaled effects on the scene clock (GN Scene Time, `frame / fps` drivers, linear keys; the
runner's frame reuse switches itself off for them). Physics helpers are host-testable (`tests/test_fx_physics.py`).

| Call | Physics | When |
|---|---|---|
| `rain(col, cam, rate)` | Marshall-Palmer sizes at the real number density in the camera's view to `far` (beyond: `rain_extinction` into the haze), each drop at its Gunn-Kinzer/Atlas terminal speed + wind; water only, no emission; `region=(lo, hi)` fills only a box (a distant lamp's beam: a second call, large `far`, higher `d_min`) | any rain shot |
| `splashes(col, cam, rate)` | impacts at the physical drop flux; ejecta on drag-ballistic arcs (ejecta speed/size are a look choice) | wet ground near the lens |
| `puddle_surface(mat, rain_rate=)` | wet darkening + film roughness, flat puddles, rain rings at the impact rate (0.23 m/s capillary ring) | any wet surface |
| `lens_drops(cam)` | clear domes on a filter plane; needs DOF to read | rain on the lens |
| `burst`, `puff`, `dust_kickup`, `water_splash` | linear drag (tau = v_terminal / g), puff r^2 = r0^2 + 4Kt, density (r0/r)^3 | spray, mist, dust, breach |
| `haze`, `ground_fog` | beta = 3.912 / visibility (Koschmieder), g 0.7; fog beta0 exp(-z/H) | distance, god-rays (beta 0.01-0.05), low fog |
| `ocean(col, wind=)` | Ocean modifier spectrum; foam thresholded to the Monahan whitecap fraction | open water |
| `plume`, `smoke_sim` | MTT plume b = b0 + 1.2 alpha z, noise advected at the rise speed; Mantaflow bake to a cache dir | steam, smoke |

**Particles are streaks, not motion blur.** Cycles (5.2, Metal) rendered Scene-Time-driven GN points as sharp dots
with motion blur on, with or without a `velocity` attribute; each particle is therefore a segment of length
v x shutter / fps (`streak_length`), opacity D / (D + L), motion blur off on that object.

The first render of a new feature set (point clouds, curves, volumes) pays a Metal kernel compile of 2-10 min, once
per machine: bench a look on a second frame. A rain scene costs 15-22 s a frame at 960x540 (timings, and the history
of the streak drawing: `references/3d-kit-notes.md`).

**Rain is a separate opaque pass (`rain_pass(scene, [rain, splashes])`).** In the beauty render a streak is a ~1 %
see-through hair that reads as sparkle short of hundreds of spp; `rain_pass` renders the streaks opaque in their own
view layer (every solid held out, no denoiser) and lays them over the beauty layer by their true coverage:
deterministic, no extra samples, ~1.7x the beauty render's time. A streak's colour is the drop's optics (a drop is a
~165 deg wide-angle lens: Garg & Nayar, sources and the full model in `references/3d-kit-notes.md`), from a small light
probe at the camera fixed at build time (a camera that moves far needs a new pass) plus every lamp by its direction; a
lamp is followed by drivers on its evaluated world transform (keys, a parent, a constraint, a driver: whatever moves it). It moves objects
linked straight to the scene collection into `fx_solids` / `fx_lit` (a view layer can hold out only collections).
It prints `streak_report`: how many lit streaks a frame stand >= 0.02 (display) above the background per pixel (drop
optics x coverage spread by shutter AND defocus) and a WARNING under 100. A WARNING is reliable; a pass is not proof
(streaks clustered at one or two lights pass and still read as no rain). Only the stills decide; where rain can read at
all is a Photoreal rule (below).

## Photoreal shots: the cinematography spec and the realism loop
**When:** a 3D shot whose look must read as FILMED — weather, a vehicle, a generic world, a real object in its world
from a real model, terrain rebuilt from real data (a DEM, a scan; called a reconstruction where a viewer could take it
for footage). Never a stand-in for a real place's own photographs: a real place, person or event is shown by its real
pictures (SKILL.md step 5, the register). Not a diagram, a stylized look (ink, clay, paper), type or UI: those are
designed, not photographed. Mark the shot `"look": "photoreal"` in `shot_plan.json` and give it a `cine` spec (below)
before anything is modelled.

**Why:** a trial rendered in Cycles with AgX was still called CG at 85-97 % by a blind judge over three material
rounds (`references/3d-kit-notes.md`). The tells were never the engine: repeats like a stamp, a near field with no
geometry, shadows that are a black void, a frame too clean, an untextured hero, rain that reads as a post layer. Each
is something a written spec names before building and a judge on stills catches before a clip is rendered. Adapted
from a published Blender realism brief (Khazix, X, 2026-12) and the trial's judge findings.

### The spec — `cine`, every field, written from real reference photos
- `reference` — 2+ real photos of this kind of scene (paths under `input/`, licence recorded via `asset_fetch.py` or
  `imagefetch.py`) and what each one is for (material, light, composition). The shot is matched to these, never to an
  idea of "cinematic". Pick references that show the same thing in the same light (a wet asphalt runway at night, not a
  snowy grass strip).
- `scale` — real sizes in metres: the hero, the world around it, camera height, distance to the subject. Model at true
  scale: light falloff, depth of field and motion blur all follow scale; a world at the wrong scale reads as a model.
- `camera` — sensor (e.g. Super 35, 24.9 mm wide), focal length (mm), aperture (f/), focus distance (m), shutter angle
  (180° by default: motion blur over half the frame time), noise level, ONE move (dolly, crane, track, slow push,
  handheld drift with its amplitude), speed in m/s and its ease. A real rig's limits: no impossible acceleration, no swim.
- `light` — key source and direction (sun elevation/azimuth, or the practical), colour temperature in K per source,
  key:fill ratio in stops, the fill's physical source (sky, bounce off ground or walls, moonlight or a planet's light,
  wet ground), atmosphere (aerial perspective distance, volumetric density and colour), practicals in frame.
- `detail` — an inventory per depth band, each with its size range and density: near (what real GEOMETRY lies within
  ~20 m of the lens, clustered where physics puts it: on open ground rocks, their size range and density; in a street
  kerbs, litter, leaves; in a room the edges and objects that catch light), mid, far (silhouette, haze). Near-field
  relief that catches grazing light must be geometry: a normal or bump map goes flat at a low angle.
- `wear` — the traces of time and use this subject really carries (dust, water stains, scuffs, tyre marks, rust,
  fabric creases, damp edges, smoke or steam, wind), each placed where physics leaves it (dust in crevices, wear on edges
  and contact points), never uniform. Brand-new plastic is the first CG tell; a scene can be empty of people and still
  show that someone was just there.
- `variation` — how repetition is broken: power-law sizes, clustered placement, per-instance rotation, scale and
  material shifts, no tile period visible at any framing. A procedural stamp that reads as a pattern IS a repeated asset.
- `optics` — depth of field, shutter motion blur, a little lens softness, slight chromatic aberration and vignetting,
  flare only from bright sources in frame, noise by brightness, an AgX look chosen to match the references' contrast.
  No pure black and no pure white unless the references have them. Grain is measured from a reference, never guessed
  (`kit.grain.measure` / `match`: the flattest dark tiles at the delivery size, luma and chroma apart).
- `budget` — the delivery resolution and frame rate (the plan's `fps`; a 24 fps element in a 30/60 fps film stutters,
  `cadence` in film_qc), target seconds per frame on this machine, samples, preview size, and the 2-3 frames to judge
  as stills.

### Rules (each from a trial failure)
- No cartoon or game look: no smooth low-poly blocks, no copy-pasted assets, no one-angle fake perspective, no 2D
  cards standing in for 3D.
- The world holds beyond the frame: complete and explorable for the whole move, so no edge, seam, tile border or
  hollow back ever shows (the trial's Moon showed its terrain's edge on the horizon).
- Frame the shot in the regime real photographs of it are taken in. A physically true picture nobody has seen a
  photo of (a camera 4 km up staring into a permanently shadowed crater at a 1.8° sun) reads as CG however exact:
  two material rounds did not move a 93 % CG verdict; the framing did the damage. Keep the physics, move the camera.
  A view no camera has taken (inside a gem, inside a machine, inside a model) goes in a designed look, not photoreal.
- An effect made of particles (rain, snow, dust, sparks, confetti, haze) reads only where each particle is at least
  ~1 px, in focus and lit against a darker ground; beyond that it shows only through its effect on surfaces (wet
  ground, halos, a dimmed distance). Plan the framing for that, or bring the light and the particles near the lens.
- A shadow is never a void: a physical fill (sky, bounce, earthshine) keeps shadowed relief faintly readable, unless
  the references show true black.
- Reflections, refractions and volumes are rendered (Cycles), not painted on afterwards: a zoom-blur "rain" layer and
  smeared streaks read as post effects.
- The camera behaves like a real cinema camera: restrained, one purposeful move, blur from the shutter.
- Realism is the world's, not the words': captions, labels and a HUD over the shot stay crisp.

### The loop — on stills, light on tokens, never endless
1. **Blockout**: simple shapes at low resolution with the real camera move on the film's clock; settle framing and
   rhythm before any detail.
2. **Detail** to the spec: geometry, materials, wear, light, atmosphere.
3. **Judge stills only** — never re-render the clip per round: render the spec's 2-3 frames (720p-1080p), give them
   with the reference photos, shuffled, unlabeled and in one format (a PNG beside JPEGs is a tell; so are three
   near-identical framings beside three different photos: send one still per framing), to `agents/realism-judge.md` (a fresh context, images only; a
   lighter model is fine). It answers "filmed or game?" and names only the 3-5 most fatal flaws.
4. **Fix exactly those**, never by hiding the subject: a round that lowers the judge's number by making the hero
   smaller, darker or more obscured than the `cine` spec frames it does not count. Each still must still show what the
   shot is for.
   At most 3 substantive rounds; stop as soon as it passes. Each round is written to
   `design/realism/<shot>.json`: `{"rounds": [{"stills", "verdict", "confidence", "flaws", "fixes"}], "result":
   "pass" | "accepted-loss", "why"}`.
5. **Only after the stills pass, render the clip once**, and keep its scene script and params beside it (the runner
   rebuilds the scene from them; it writes no `.blend`). Still failing after 3
   rounds: keep the best round and tell the user plainly what still reads as CG (an `accepted-loss` with its why), or
   change the shot (closer, night, haze, a stylized look) — never loop on.

**A generated room behind a modelled object.** When: a still or a slow push-in on a hero object standing in a GENERIC
room or landscape (the plate states no fact — toolbox "Generated imagery"); at viewing size it reads close to a photo
where the same model on a dark stage reads as CG. `blender/kit/roomplate.py` does the mechanics (how to generate, fit,
light and composite it, with the pilot's numbers: references/blender-plates.md, "A generated room plate"); the
judgement stays yours: which edges run to which vanishing point, where the lamps are. What the plate does: it is seen,
and it is projected onto a proxy room the lens never sees, which the object reflects and which gives it a soft fill;
the key light comes from area/spot lights placed where the plate's lamps are. Generate it FOR the shot and larger than
the frame on both axes in the film's orientation. Limits: a flat plate holds only a small push (no orbit or sideways
move); what still reads CG is then the model (pristine shells, no wear, labels, vents or seams): detail it to the
reference before blaming the plate.

## Pitfalls found on the bench (each cost a wrong picture first)

- **glTF drops Sheen Weight.** Blender's exporter writes Sheen Tint (white) as sheenColorFactor: a 0.25 sheen became a
  full white one and the dark plinth and slate pad rendered light grey. `blender/kit/glb.py` folds the weight into the
  tint for the export.
- **Whole-frame bloom lifts every dark part near a white one.** A white shell is above 1.0 in linear light, so even a
  1.2 threshold bloomed it over the control panels (measured 172 vs 91 without; Cycles 120).
- **Additive blending in three.js multiplies by alpha**: averaging passes with `AdditiveBlending` came out at 1/K² (a
  black frame). The kit sums with one + one blending.
- **The WebGL path tracer renders clearcoat black** (three-gpu-pathtracer 0.0.28, three r187) and its loop must yield
  to the event loop while shaders compile (a tight loop never advances).
- **A Blender UV-layer reference dangles after `uv_layers.new()`** (the collection reallocates): set the active layer
  by index.
- **Rect area lights cast no shadows in the rasteriser**: they light, but nothing grounds the object. The kit's
  `areaLight` is a shadowing spot moved across the light's square under passes.
- **Tone mappers differ between engines** even by the same name: judge against a reference frame, not by settings.

## Sources (research 2026-11-25)

three.js manual: color management, WebGPU post-processing; Scene.js (environmentIntensity/Rotation, background
blurriness); three.js forum: "photorealistic render comparison — why does three.js look so bad", "tone mapping
overview" (Don McCurdy), lightmaps from Blender in glTF; pmndrs postprocessing README, drei AccumulativeShadows /
MeshTransmissionMaterial / Caustics docs; three-gpu-pathtracer README, API.md, releases and `example/renderVideo.js`;
Codrops case studies (Windland, Forged.build: baked lighting from Blender); Blender manual (Cycles light paths, MNEE
caustics limits, GPU rendering, EEVEE limitations, light linking, shadow catcher, Bevel node); Blender release notes
4.0-5.3 (light linking, Khronos PBR Neutral, OIDN on Apple GPUs, the 5.0 compositor and Python API changes); Poly Haven licence (CC0 HDRIs); Khronos glTF-Sample-Assets (per-model licences).
