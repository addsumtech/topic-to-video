# 3D kit notes: the bench measurements behind references/3d-engines.md

Moved out of `references/3d-engines.md` (2026-12-18) so the engine guide reads as rules and calls; nothing here is
needed to choose an engine or build a shot. Each block is the original text, under the heading of the part it backs.
Read it when a kit change has to be judged against what was measured, or a number in the guide is in doubt.

## A real model first: the standard's calibration (`scripts/model_check.py`)

Measured at 1080 px (2026-12-16):
- the knee coil gets the clay finding only;
- Poly Haven Camera_01 and Khronos WaterBottle get none;
- the Smithsonian Apollo 11 CM scan gets cm units (x100) and 300 fold-over faces;
- NASA's X-57 gets no material, clay, and bevels under 1 px.

## What a built model can claim (Phase 4)

**What a built model can claim** (Phase 4, 2026-12-18): the MRI scanner, built in Blender from one photo, went
through the detail pass (`kit.detail`: parts inventory, bevels, measured materials, wear, seams) and its model_check
findings went to zero; a blind judge still called it CG 94 % in a room (real MRI photos: 1-3 %). At viewing size it
is the silhouette and the proportions that give away a model built from one photo, not the finish. So a shot
that must read as a PHOTOGRAPH of a real object needs a real model (above) or the real photo (`imagefetch.py`, moved by
`photo_depth.py`). A model built from one photo goes in the film's designed look (a Look, a cutaway, a diagram), where
it does not claim to be a photograph.

## Light rigs: `daylight_side` measured

`daylight_side` — a sun-sized hard key at the exterior HDRI's own sun elevation, its sky as the fill (the stage's
environment light is never shadowed, so its light marked `hdri_key` makes `st.rig` cut the HDRI's measured sun out of
the environment and add a shadowed directional light of the irradiance cut: shadow L* 65 -> 51 where Cycles has 42, the
lit floor unchanged; with the environment occluded (three.js item 2) the props' shadows read stand 40, ball 29,
cylinder 27, knot 27, egg 28 against Cycles' 41, 33, 27, 28, 36, from ~50 each; the coral cube's 27 against 50 and the
egg's are darker than Cycles', which fills them with the light the sunlit props bounce: the stage has no bounce off
props). Each rig in both

## three.js at its ceiling: the calibration, item by item (2026-12-15/16)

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

## Look development

**Scan first, procedural on top (measured, 2026-12-13).** On the lookdev bench, beside real photos at 100 %, 13 of
the 14 looks were procedural recipes and read as CG; the one that read as its material was a Poly Haven SCAN
(`pbr_set`, asphalt). For a photoreal surface start from a CC0 scan of that material (`asset_fetch.py`, stochastic
tiling), and use the recipes' layers for what a scan cannot carry — wetness, puddles, dust, wear, rust spread, per-shot
tint — or where no scan exists (another body's regolith), then hold it to the bench. Bench sheets:
`~/code_project/film_work/kit_bench/lookdev/`.

Measured product materials, the sheet's verdicts: On the sheet (`~/code_project/film_work/kit_bench/materials/`), beside CC0/PD photos:
polished chrome and gold read as the metal and the default-worn boxes as new products; brushed steel shows its grain,
coarser and more scratched than a fine satin hairline (the map carries scratches); porcelain's glaze reads, but on a
thick box its translucency does not show and it is hard to tell from gloss white plastic.

The kit bench's sheets: every kit change (HDRIs, materials, light rigs, cross-engine calibration) is judged against
the latest sheet,
`~/code_project/film_work/kit_bench/bench/envocc/` (2026-12-16: the probe's environment occluded, the glass buffer
every 8th pass; rigs in `../rigs_envocc/`, before/after crops `envocc_before_after.jpg`; `rigfix/`: probe mirrors,
anisotropic reflections, texel shadow offsets; crops chrome, steel, glass, swatch, mark; `calib_4/` is the calibration of 2026-12-15; the first sheet,
`baseline_24b93c74/`, is the uncalibrated stage): keep a change only if it is not worse there. The Cycles side is the
reference, not a target: its grey card reads L* 57 against the card's 49.5 (exposure and rigs are their own package).

## Rocks, scatter, terrain: timings and a reader note

- Measured on the M4 (2026-12-13, 1080p, 64 spp, Cycles on the GPU) over 1 km of USGS 3DEP 1 m lidar at Hidden
  Valley, Joshua Tree (`USGS_one_meter_x57y377_CA_SE_Fault_Zone_2017`, public domain):
  - reading the window (25 LZW tiles): 16 s;
  - the fan mesh (1.9 M vertices): 3 s;
  - the boulder instances (121 k): 11 s;
  - rendering: 19 s a frame, or 36-61 s with 320-840 k instances facing a slope;
  - no seam showed at the window's edge.
  The sheets are in `~/code_project/film_work/kit_bench/rocks/`.
- That tile's overview levels read as all nodata (the cause was not traced). Read level 0.

## Effects: timings, the streak history and the rain pass in full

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

## Airfields: what moved a runway shot's verdict

Measured on the Phase 4 runway (X-57 low pass, 2026-12-18, `film_work/visual_system/phase4/runway/`; blind judge CG
v1 97 % -> 87 -> 79 -> 87 %): what moved the verdict was the 85 mm spotter framing (pan 5 deg/s, not 27: a 50 mm
pan smeared every lamp into identical dashes) and fewer, varied lamps; what did not: window grids (read as stamps), a
heterogeneous rain-shaft volume (OIDN blotches at 48 spp), stronger grain. Rain beyond ~30 m is sub-pixel at 1080p:
three judges said "no rain"; rain only reads lit within a few metres of the lens. Grain is measured from a reference,
never guessed (`kit.grain.measure` / `match`: flattest dark tiles at the delivery size, luma and chroma apart): the
guessed v2 finish was 0.016 luma / 0.0063 chroma against the night references' 0.0011-0.0027 / 0.0000-0.0011. The rain pass was 2/3 of the frame
(127 s vs 43 s without, 1080p 16 spp): budget it first (d_min 1.8 mm, rain layer 4 spp: 31 s a frame in a clip).

## Photoreal shots: the trial behind the spec, and a loop round that did not count

**Why (measured):** the Astra trial (2026-12-13, `~/code_project/film_work/astra_trial/NOTES.md`) already rendered in
Cycles with AgX, and still three material rounds were called CG at 85-97 % by a blind judge. The tells were never the
engine: craters that repeat like a stamp, a near field with no geometry, shadows that are a black void, a frame too
clean, an untextured hero, rain that reads as a post layer. Each is something a written spec names before building
and a judge on stills catches before a clip is rendered. Adapted from a published Blender realism brief (Khazix, X,
2026-12) and the trial's judge findings.

A round that hid the subject (the loop's step 4): Phase 4 runway, 97 -> 79 % CG, with the aircraft shrunk to a dark
speck the viewer cannot read.
