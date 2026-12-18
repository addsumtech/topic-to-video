# 3D engines: three.js (the page's stage) and Blender — which, when, and how to get each to its ceiling

Read when a shot has a 3D object, product, device, character or simulation in it. SKILL.md step 6 points here.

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

Measured at 1080 px (2026-12-16):
- the knee coil gets the clay finding only;
- Poly Haven Camera_01 and Khronos WaterBottle get none;
- the Smithsonian Apollo 11 CM scan gets cm units (x100) and 300 fold-over faces;
- NASA's X-57 gets no material, clay, and bevels under 1 px.

**Beside its reference.** Before a hero object is built into a shot, render it beside its reference photo **at the
same angle**. The builder and the critic judge that pair, not the model alone.

**What a built model can claim** (Phase 4, 2026-12-18): the MRI scanner, built in Blender from one photo, went
through the detail pass (`kit.detail`: parts inventory, bevels, measured materials, wear, seams) and its model_check
findings went to zero; a blind judge still called it CG 94 % in a room (real MRI photos: 1-3 %). At viewing size it
is the silhouette and the proportions that give away a model built from one photo, not the finish. So a shot
that must read as a PHOTOGRAPH of a real object needs a real model (above) or the real photo (`imagefetch.py`, moved by
`photo_depth.py`). A model built from one photo goes in the film's designed look (a Look, a cutaway, a diagram), where
it does not claim to be a photograph.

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

**Named light rigs and camera moves** (`blender/kit/rigs.json`, one definition for both engines; Blender
`studio.rig(name, objs, cam, **overrides)`, the page `await st.rig(name, subject, {cam, url, room, mirrors})`): lights placed
from the subject's bounds and the camera, an HDRI from the library turned so its key sits at the rig's `key_azimuth`.
`product_soft` — `product_light`'s studio (light ground; the default for products); `product_low_key` — a raking key,
two strong rims, no fill, for drama on a dark ground; `clinical_top` — one big soft panel overhead in `hospital_room`,
for medical and lab subjects; `sci_dark` — one placed key, one rim, a weak cool fill, for dark-ground explainers;
`daylight_side` — a sun-sized hard key at the exterior HDRI's own sun elevation, its sky as the fill (the stage's
environment light is never shadowed, so its light marked `hdri_key` makes `st.rig` cut the HDRI's measured sun out of
the environment and add a shadowed directional light of the irradiance cut: shadow L* 65 -> 51 where Cycles has 42, the
lit floor unchanged; with the environment occluded (three.js item 2) the props' shadows read stand 40, ball 29,
cylinder 27, knot 27, egg 28 against Cycles' 41, 33, 27, 28, 36, from ~50 each; the coral cube's 27 against 50 and the
egg's are darker than Cycles', which fills them with the light the sunlit props bounce: the stage has no bounce off
props). Each rig in both
engines: `python3 scripts/rig_bench.py` -> `~/code_project/film_work/kit_bench/rigs/rigs_sheet.jpg`. Moves are pure
functions of t, the same maths in `blender/kit/moves.py` (`moves.aim(cam, pose)`) and `Stage3D.moves` (`st.render(pose)`),
eased like a dolly (at rest at both ends, no speed corner): `orbit` (round the look point), `push_in` (dolly along the
line of sight), `truck` (sideways, aim moves with it), `crane` (rise, tilting to keep the look point), `reveal` (slide
out from behind a foreground edge, aim held), `rack_focus` (the focus distance).

## three.js at its ceiling (the Stage3D kit; commands in the toolbox)

Calibrated against Cycles on the kit bench (below, "Look development"; 2026-12-15): from ColorChecker dE2000 11.0 between
the engines and 60 % of pixels more than 10 levels apart, to dE 0.4 (max 0.7), the 18 % grey card within 0.1 L* of
Cycles and 8 % (hero) / 14 % (macro) of pixels apart (`calib_4`). In order of what moved the picture most there:

1. **AgX is Blender's own.** `Stage3D.create({toneMapping: 'agx'})` tone-maps with Blender's AgX view and the
   "Medium High Contrast" look the kit's Blender side sets (`render.configure`, `product_light`), sampled from
   Blender's OCIO config into a table (`scripts/agx_lut.py` -> `stage3d/agx.js`; within 1-2 levels of Blender). three's
   own AgX is another curve: mid grey 128 instead of 118, colours greyer (on the calibrated bench it alone puts the
   ColorChecker back at dE 4.4, max 7.8).
2. **The room in the environment: `st.probe({at, room})`.** Cycles lights a product by the HDRI AND by the room around
   it: the white sweep, lit by the soft boxes, bounces light onto everything and is what chrome mirrors. The probe
   captures the `room` (the sweep or floor: `st.glb(...)` or a mesh in the scene) lit by the lights and the HDRI,
   over the HDRI, from `at` (the subject's centre), three bounces, every frame: the lit room in every reflection and
   its exact (SH9) irradiance on every diffuse surface (three's own diffuse lookup is a narrower lobe: 20 % less
   light). The grey card's light went from 0.143 to 0.244 (Cycles 0.243); without the probe the calibrated bench falls
   back to dE 8.1 and the grey card to L* 46.6 (Cycles 57.2). **Occluded** (passes 32+): the SH lights a surface as if
   nothing stood between it and the room, so props cast no shadow in it and nothing darkens where they meet the floor.
   Each pass takes away, where a prop hides it, one region of the captured environment (median cut by luminance, 3/4 of
   the passes above the horizon, 1/4 below) as a shadowed directional light, adding (shadow - 1) x its light to the
   diffuse only (the room and glass cast nothing in it; a model with an atlas keeps the atlas instead): an open
   surface keeps the exact SH, and the passes average to the occluded light (256 passes agree). daylight_side's
   shadows L* ~50 -> 27-40 (Cycles 27-41), product_soft's ball/knot contact crops |diff| 14.5/12.7 -> 9.7/7.6, the
   ColorChecker and grey card unchanged; +0.8 s a kit-bench frame. At 32 passes faint steps in long soft shadows, at
   16 visible ones (so below 32 it is off and the picture is as before); props bounce no light into it, so a bright
   prop's own shadow comes out darker than Cycles'. Everything else is hidden from the probe, so
   props do not mirror each other; give the metals that must (`st.probe({..., mirrors: [meshes]})`, `st.rig(...,
   {mirrors})`) their own capture of the stage but themselves, from their centre (six more 128 px views each): the
   bench's brushed-steel cylinder showed a pale even tube where Cycles shows the stand, the chrome ball, the knot and
   their shadows in it (crop |diff| 13.9 -> 10.4, chrome 13.5 -> 12.0, 2026-12-16). Seen from a centre, a mirror's
   reflections are off by parallax; a hero whose look is inter-reflection is still a Cycles clip.
3. **A real HDRI** under it. `await st.hdri('studio_small_09_1k.hdr', {intensity: 0.5})`: the light where the room
   is open and what every glossy surface reflects there. `rotation` turns it (the opposite way to Blender's world
   rotation: use `hdri.rotation`, above).
4. **Area lights like Blender's.** `st.areaLight({pos, aim, width, height, up, power})` (`size` for a square): the
   same watts give the same light (direct light on the grey card 0.083 here, 0.081 in Cycles). Diffuse light and
   shadow come from a spot moved over the box pass by pass (`Stage3D.create({passes: 64})`; Halton, so any K covers
   it evenly and the frame stays a pure function of the state): real penumbras, supersampled edges. Shadow offsets are
   one texel of the spot's map at its aim (1.5 along the normal), refitted every frame unless the page sets its own:
   the fixed 1 cm and depth bias 0.0002 (13 cm along the ray from daylight_side's sun at 8 m) erased the 11 mm knot's
   and the chrome ball's shadows and detached the rest from their bases. Reflections show
   the box's real rectangle (an LTC rect light, exact GGX over the rectangle): chrome mirrored 64 dotted points before.
   Cost, measured warm on an M4, 64 passes at pixelRatio 2 = 64 shaded 3840x2160 frames: the kit bench (146k
   triangles, five area lights, the probe, glass) 4.1-4.3 s a frame (2026-12-16; 7.7 s before, 9.2 s with the
   environment occluded and the glass buffer drawn every pass). three draws every opaque thing again into a full-size
   buffer for glass at every render; the stage draws it at every 8th pass only (its Halton indices a prefix, so those
   passes still cover the lights evenly): the glass crop within 0.3 levels on average, p99 5, of drawing it every pass,
   the rest of the frame within 1 level. The MRI film's frame at 57.40 s (48 passes, 2.7 M triangles drawn by the
   camera and three shadow maps every pass: 650 M triangles, 24 k draw calls a frame) ~1.1 s before and after: no
   glass, and it is bound by geometry (the shadow maps ~30 %). Levers: pixelRatio 1, fewer passes (32: env occlusion
   shows faint steps), `st.renderer.transmissionResolutionScale = 0.5` (a softer image through the glass), lighter
   meshes; shadow-map size and the probe hardly matter. Offline only: a live page cannot afford this, which is why
   web demos never look like this.
5. **Cycles-baked ambient occlusion on the model** (`blender_clip.py --glb --ao 2048` -> `st.glb(url, {ao})`): contact
   darkening a raster stage cannot compute (screen-space GTAO changed the bench frame by under 1 %). The atlas holds
   the model's occlusion of itself (and of the parts exported with it) only. With a probe, bake it `--no-ao-ground`:
   the floor's light is the probe's, and a floor (or the sweep) in the bake darkens it a second time (bench, probe
   without SH: dE 2.5 baked without, 5.0 with).
   Under the probe's occluded environment (item 2) the atlas stays the model's diffuse occlusion and the stage's term
   skips it: both together darkened the bench's ColorChecker twice over (dE 0.39 -> 0.85, grey card -0.6 L*).
   Without a probe keep the ground (contact darkening under the HDRI). Re-export models baked before 2026-12-15:
   their atlas occluded itself on the originals it was copied from (a lone ball at median 102/255; the knee coil 57).
6. **Depth of field by the lens**, under passes: `st.render({..., lens: 0.02, focus})` (aperture radius in metres)
   — every pass sees from another point of the lens, aimed at the focus plane. True blur with no halo around edges;
   the old `dof` (BokehPass) ghosts words and marks and cannot be mixed with passes.
7. **Materials from the model** (glTF PBR -> MeshPhysicalMaterial), exported to mean what Cycles means
   (`blender/kit/glb.py`): clearcoat for gloss plastic and paint, anisotropy for brushed metal (strength and roughness
   mapped to Cycles' two alphas: copied 1:1 the steel was 7x rougher along the brushing; the stage reflects the
   environment off it as 8 lookups spread along the tangent, where three's one bent normal flattened the cylinder's
   reflection towards what is behind the camera), sheen for fabric (weight
   folded into the tint), transmission + thickness + ior for glass (thickness from the part's own size), emissive
   strength for LEDs and screens. Use the kit finishes in Blender (`blender/kit/materials.py`) and export.
   Glass: the stage refracts in at the near surface and out at the far one (the part's own curvature) and samples
   the frame behind it half a thickness further on (the frame has no depth: a guess calibrated on the bench), so a
   solid ball shows the card behind it inverted, as Cycles does, a little softer and only what the camera itself
   sees behind the glass; glass behind glass is invisible. Subsurface (gloss plastic's 0.04) has no glTF/three form.
   A hero whose look is the glass is a Cycles clip (the table above).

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

**Scan first, procedural on top (measured, 2026-12-13).** On the lookdev bench, beside real photos at 100 %, 13 of
the 14 looks were procedural recipes and read as CG; the one that read as its material was a Poly Haven SCAN
(`pbr_set`, asphalt). For a photoreal surface start from a CC0 scan of that material (`asset_fetch.py`, stochastic
tiling), and use the recipes' layers for what a scan cannot carry — wetness, puddles, dust, wear, rust spread, per-shot
tint — or where no scan exists (another body's regolith), then hold it to the bench. Bench sheets:
`~/code_project/film_work/kit_bench/lookdev/`.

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
coat, not its subsurface). On the sheet (`~/code_project/film_work/kit_bench/materials/`), beside CC0/PD photos:
polished chrome and gold read as the metal and the default-worn boxes as new products; brushed steel shows its grain,
coarser and more scratched than a fine satin hairline (the map carries scratches); porcelain's glaze reads, but on a
thick box its translucency does not show and it is hard to tell from gloss white plastic.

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
rigs, cross-engine calibration) is judged on it against the latest sheet,
`~/code_project/film_work/kit_bench/bench/envocc/` (2026-12-16: the probe's environment occluded, the glass buffer
every 8th pass; rigs in `../rigs_envocc/`, before/after crops `envocc_before_after.jpg`; `rigfix/`: probe mirrors,
anisotropic reflections, texel shadow offsets; crops chrome, steel, glass, swatch, mark; `calib_4/` is the calibration of 2026-12-15; the first sheet,
`baseline_24b93c74/`, is the uncalibrated stage): keep a change only if it is not worse there. The Cycles side is the
reference, not a target: its grey card reads L* 57 against the card's 49.5 (exposure and rigs are their own package).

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
- Measured on the M4 (2026-12-13, 1080p, 64 spp, Cycles on the GPU) over 1 km of USGS 3DEP 1 m lidar at Hidden
  Valley, Joshua Tree (`USGS_one_meter_x57y377_CA_SE_Fault_Zone_2017`, public domain):
  - reading the window (25 LZW tiles): 16 s;
  - the fan mesh (1.9 M vertices): 3 s;
  - the boulder instances (121 k): 11 s;
  - rendering: 19 s a frame, or 36-61 s with 320-840 k instances facing a slope;
  - no seam showed at the window's edge.
  The sheets are in `~/code_project/film_work/kit_bench/rocks/`.
- Limits:
  - A bare-earth DEM drapes a boulder pile as a smooth spire with vertical streaks on its faces. Scatter big boulders
    over those cells rather than trust the drape.
  - That tile's overview levels read as all nodata (the cause was not traced). Read level 0.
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

**Measured (M4, 960x540, 64 spp, GPU shared with two other renders, 2026-12-13):** rain scene (1.0 M drops, 34 k
impacts / 271 k ejecta, puddles + rings, haze) 15-22 s a frame, build 5-27 s. The first render of a new feature set
(point clouds, curves, volumes) pays a Metal kernel compile of 2-10 min, once per machine: bench a look on a second
frame. Other panels: `bench.json` / `sheet.jpg` in `~/code_project/film_work/kit_bench/fx/` when the bench has run.

**Fixed (2026-12-13; was: no streak in any render):** the streaks were curves made by a Mesh object's GN modifier,
which Cycles drops (a bevel-less legacy CURVE instance: opaque 1 cm streaks changed 0 px); they are a hair Curves
object now. Each is drawn >= 1 px wide at its distance (opacity x true / drawn width: same energy) and shaded with a
random sphere normal (the shutter-averaged round drop, roughness 0.1) so it catches the lamps. Rain reads as lit dashes
and sparkles near lamps; OIDN erases them as noise, and at ~1 % coverage a pixel they
read as sparkle at 100 % short of hundreds of spp: superseded by the rain pass below. Splash ejecta share the drawing.

**Rain is a separate opaque pass (`rain_pass(scene, [rain, splashes])`, 2026-12-13).** In the beauty render a
streak is a ~1 % see-through hair and Cycles' stochastic transparency needs hundreds of spp before it stops reading as
sparkle. `rain_pass` renders the streaks OPAQUE in their own view layer (coverage converges through pixel filtering
at normal spp), every solid held out, no world in camera rays, no denoiser; the compositor lays them over the beauty
layer (which keeps OIDN and no longer sees the rain) premultiplied: out = A x L_drop + (1 - A) x beauty, A = coverage
x D / (D + L) x true / drawn width (AOVs `fx_cov`, `fx_opac`): deterministic, no extra samples. It moves objects linked
straight to the scene collection into `fx_solids` / `fx_lit` (a view layer can hold out only collections).
**The streak's colour L_drop is the drop optics of Garg & Nayar** ("Vision and Rain", IJCV 2007,
doi:10.1007/s11263-006-0028-6, sec. 4.2; "Photorealistic Rendering of Rain Streaks", SIGGRAPH 2006): a drop is a
~165 deg wide-angle lens, its radiance a weighted average of the environment (refraction (1-k)^2 turned 2(i-r), surface
reflection k, 1-2 internal reflections; `drop_phase` gives the kernel K(theta) in 1/sr, `drop_radiance` applies it),
so it is usually brighter than the background it hides. `rain_pass` renders one small equirect light probe at the
camera (rain hidden, lamps not seen directly; 128x64, 32 spp, ~3 s), convolves it with K into a map looked up along
each camera ray, and adds every lamp analytically by its direction from each drop (K(angle) x irradiance, Cycles units
measured: point/spot P/4pi d^2 in the cone, area P cos/pi d^2, sun = strength; no lamp shadowing). Splash ejecta
share it. The emission shading replaced lit hair (rain came out within ~1 code value of the haze: the refractive hair,
and a compositor Set Alpha "Apply Mask" that made the rain A^2 x L, now "Replace Alpha"). Measured (bench street,
1080p, 64 spp beauty + 8 spp rain, M4, 2026-12-13): 58 s a frame vs 34 s beauty alone (1.7x); thin streaks clearly
visible against the dark sky and lamp-lit haze, faint over the lit asphalt (frame mean +1.8 code values, 20 % of
pixels > +3). The probe is fixed at build time (a camera that moves far needs a new pass); a lamp that moves (animated or
parented: a landing light) is followed by drivers on its world transform.
It prints `streak_report`: how many lit streaks a frame stand >= 0.02 (display) above the background per pixel
(drop optics x coverage spread by shutter AND defocus; 0.02 measured on the car-headlight rain photo) and a WARNING
under 100. Length is not enough: v2's lit streaks were 31 px, out of focus at f/2.8, ~1 code value: seen as noise.
A WARNING is reliable (v2, v3 flagged); a pass is not proof: runway v4 passed with 5 000-13 000 visible streaks clustered at
one or two ground lights and the judge still saw almost no rain. Only the stills decide. Real night rain reads where a strong
light sits within a few metres of in-focus drops across the frame (the car-headlight photo); at a runway framing with the
aircraft 100 m+ out it shows only as wet ground and halos, so plan that or bring the light near the lens.

## Airfields (blender/kit/airfield.py)

A runway's paint and lights to the standard (ICAO Annex 14 as EASA CS-ADR-DSN transposes it; clause beside each number
in `PAINT` / `LIGHTS`, ASSUMED where neither document gives one). Why: the astra trial's runway was laid out by eye
and judged CG 97 % (2026-12-13). Runway along +Y, threshold y = 0, centreline x = 0.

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

Measured on the Phase 4 runway (X-57 low pass, 2026-12-18, `film_work/visual_system/phase4/runway/`; blind judge CG
v1 97 % -> 87 -> 79 -> 87 %): what moved the verdict was the 85 mm spotter framing (pan 5 deg/s, not 27: a 50 mm
pan smeared every lamp into identical dashes) and fewer, varied lamps; what did not: window grids (read as stamps), a
heterogeneous rain-shaft volume (OIDN blotches at 48 spp), stronger grain. Rain beyond ~30 m is sub-pixel at 1080p:
three judges said "no rain"; rain only reads lit within a few metres of the lens. Grain is measured from a reference,
never guessed (`kit.grain.measure` / `match`: flattest dark tiles at the delivery size, luma and chroma apart): the
guessed v2 finish was 0.016 luma / 0.0063 chroma against the night references' 0.0011-0.0027 / 0.0000-0.0011. The rain pass was 2/3 of the frame
(127 s vs 43 s without, 1080p 16 spp): budget it first (d_min 1.8 mm, rain layer 4 spp: 31 s a frame in a clip).

## Photoreal shots: the cinematography spec and the realism loop
**When:** a 3D shot whose look must read as FILMED — a real place, terrain, weather, a vehicle, a real object in its
world. Not a diagram, a stylized look (ink, clay, paper), type or UI: those are designed, not photographed. Mark the shot
`"look": "photoreal"` in `shot_plan.json` and give it a `cine` spec (below) before anything is modelled.

**Why (measured):** the Astra trial (2026-12-13, `~/code_project/film_work/astra_trial/NOTES.md`) already rendered in
Cycles with AgX, and still three material rounds were called CG at 85-97 % by a blind judge. The tells were never the
engine: craters that repeat like a stamp, a near field with no geometry, shadows that are a black void, a frame too
clean, an untextured hero, rain that reads as a post layer. Each is something a written spec names before building
and a judge on stills catches before a clip is rendered. Adapted from a published Blender realism brief (Khazix, X,
2026-12) and the trial's judge findings.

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
  key:fill ratio in stops, the fill's physical source (sky, bounce, earthshine, wet ground), atmosphere (aerial
  perspective distance, volumetric density and colour), practicals in frame.
- `detail` — an inventory per depth band, each with its size range and density: near (what real GEOMETRY lies within
  ~20 m of the lens: rocks 5-50 cm, 3 per m², clustered where physics puts them), mid, far (silhouette, haze). Near-field
  relief that catches grazing light must be geometry: a normal or bump map goes flat at a low angle (the trial's Moon
  foreground).
- `wear` — the traces of time and use this subject really carries (dust, water stains, scuffs, tyre marks, rust,
  fabric creases, damp edges, smoke or steam, wind), each placed where physics leaves it (dust in crevices, wear on edges
  and contact points), never uniform. Brand-new plastic is the first CG tell; a scene can be empty of people and still
  show that someone was just there.
- `variation` — how repetition is broken: power-law sizes, clustered placement, per-instance rotation, scale and
  material shifts, no tile period visible at any framing. A procedural stamp that reads as a pattern IS a repeated asset.
- `optics` — depth of field, shutter motion blur, a little lens softness, slight chromatic aberration and vignetting,
  flare only from bright sources in frame, noise by brightness, an AgX look chosen to match the references' contrast.
  No pure black and no pure white unless the references have them.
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
   smaller, darker or more obscured than the `cine` spec frames it does not count (Phase 4 runway: 97 -> 79 % CG,
   with the aircraft shrunk to a dark speck the viewer cannot read). Each still must still show what the shot is for.
   At most 3 substantive rounds; stop as soon as it passes. Each round is written to
   `design/realism/<shot>.json`: `{"rounds": [{"stills", "verdict", "confidence", "flaws", "fixes"}], "result":
   "pass" | "accepted-loss", "why"}`.
5. **Only after the stills pass, render the clip once**, and keep its scene script and params beside it (the runner
   rebuilds the scene from them; it writes no `.blend`). Still failing after 3
   rounds: keep the best round and tell the user plainly what still reads as CG (an `accepted-loss` with its why), or
   change the shot (closer, night, haze, a stylized look) — never loop on.

**A generated room behind a modelled object** (Phase 5, 2026-12-18: the MRI scanner on a dark stage → the same model in
a generated exam room read close to a photo at viewing size; `film_work/visual_system/phase5/plate_run/`). When: a still
or a slow push-in on a hero object standing in a GENERIC room or landscape (the plate states no fact — toolbox
"Generated imagery"). `blender/kit/roomplate.py` does the mechanics below (API: references/blender-plates.md, "A
generated room plate"); the judgment stays yours: which edges run to which vanishing point, where the lamps are. How:
- Generate the plate FOR the shot: level camera, stated height and lens, two-point perspective, empty floor where the
  object stands, no bright reflection in front of that spot (a plate's baked reflections and lamps cannot react to the
  object), 2048x1152 so it is wider than the frame.
- Match before lighting: fit the camera to the plate's vanishing points and horizon (the lens the prompt asked for is
  not the lens drawn: 28 mm asked, 19.5 mm fitted), then draw the fitted room edges back onto the plate and check they
  land on its baseboards and corner; get the lens-shift sign right (wrong, the CG horizon sat 283 px off).
- Keep the plate's pixels: take it through the inverse of the film's view transform (OCIO) to linear, composite there,
  apply the view once (round trip 0.02/255).
- The plate shows AND lights: project it onto a proxy room the lens never sees, place area/spot lights where the plate's
  lamps are, light the unseen side against a white object in the plate (1.4x the plate mean there; 2.0x flattened it).
- Shadow catcher: the floor AND the proxy room are flagged catchers (unflagged, Cycles counted the room as inserted and
  the whole floor brightened 1.12x); the proxy floor reflects, never emits (emitting lit the plinths from below). Read
  the contact shadow's ratio to the plate floor by number (0.45-0.8x there).
- Moves: a flat plate holds a push of ~2-3 % of the subject distance (~3 px per 0.1 m at 1080p on a 4.8 m subject); a
  sideways move or orbit is ~4x worse — none. More movement: project the plate onto the proxy room and render it (2.5D).
- What still reads CG is then the model: pristine shells with no wear, labels, vents or seams. Detail it to the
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
