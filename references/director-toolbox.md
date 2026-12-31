# Director toolbox — the commands and kit behind SKILL.md's director path

SKILL.md says WHAT to do at each step; this file says HOW, with the exact commands. Everything here works in a
director-path film folder (no storyboard) and was verified there on 2026-11-17. None of it is required: it is the
vocabulary SKILL.md's "Design is judgement" refers to. The classic version's other tools are in
`pipeline-scripts.md` (any that takes a film folder or an mp4 is usable here too).

## Material (step 2)
- **A deck, PDF or image folder as source material:** `python3 scripts/ingest.py <deck> <film_dir>/deck` renders every
  page to `deck/frames/` and pulls its text and speaker notes into `deck/storyboard.json` (reading material only).
  Its figures and screenshots can appear in the film. A folder may hold phone photos (HEIC on macOS); every file it does
  not read is named, `NOT READ`: deal with each.
- **The user's own clips:** `python3 scripts/broll.py add <film_dir> <clip>...` copies each into `broll/`, declares it
  theirs (no credit line), and draws `broll/<name>.sheet.jpg`: look at it before designing. Then `broll.py conform` makes
  the frames a page draws, as for any b-roll; a clip held upright, an uneven phone frame rate and an iPhone's HDR colours
  are taken care of. Their footage can be the film's spine. Its sound is not carried: cut what the film uses with
  ffmpeg into `audio/`, and time words spoken in it with `scripts/word_align.py`.
- **Real geography (a place, a route, a city growing):** `python3 scripts/geo.py place "Shenzhen"` (lat, lon, box);
  `geo.py ne <film_dir> admin_1_states_provinces --scale 10m --bbox W,S,E,N` (Natural Earth, public domain: countries,
  provinces, coastline, rivers_lake_centerlines, populated_places; a 10m layer downloads once per machine, minutes);
  `geo.py osm <film_dir> coast --what coast|roads|water|rail|admin|parks --bbox W,S,E,N` (OpenStreetMap through
  Overpass, several servers with backoff, ~1 min; roads within 0.6 degrees a side). Each writes `geo/<name>.geojson`
  and its record. Draw with `assets/html/geo.js` (copy it beside the page): `P = Geo.fit([W,S,E,N], 1920, 1080)`,
  `Geo.svg([{data, cls}], P)` (Web Mercator SVG paths, sharp under any zoom, `pathLength=1` so a line draws on with
  stroke-dashoffset), `P.xy([lon, lat])` to place a marker or a label, `Geo.inside([lon, lat], land)` before anything
  stands on a place (a land, district or coast-closed layer; null = water or outside it). The credits (© OpenStreetMap contributors,
  ODbL; Natural Earth) go into `<stem>.credits.txt` through film_deliver.
- **A real product page:** `python3 scripts/promo_capture.py <film_dir> <url> --name=<n>` and
  `python3 scripts/capture_page.py <page.html|url> --name <n>` capture at 2x.
- **A signed-in web app** (the user's own account: AI Studio, a dashboard): in the user's Chrome through Claude in
  Chrome, in a tab of its own (the user's windows untouched; a background tab captures fine). The extension's `zoom`
  on a region returns a PNG at ~1.8-2.5x the CSS pixels (`save_to_disk`; a plain screenshot is 1x JPEG, too soft
  for 1080p). Capture every state the film shows (a menu open, the option chosen, the run waiting, the answer), and a
  wait with its result from ONE run; time the run with a MutationObserver on the page's text length (`performance.now`
  from just before Run) and keep that log beside the captures as the clock of the reveal. Keep the account's name
  and email out of every region. Record the captures in `sources.py` (`--kind image`, the strings they show).
- **A real, licensed image of a named subject:** `python3 scripts/imagefetch.py "<query>" img/<name>.jpg` (Wikimedia
  Commons, or `--source nasa`; the record beside it, `<file>.json`, carries the credit). For a real person, place or
  event, look first: `--candidates 12` lists the relevant ones and draws them on `img/<name>.candidates.jpg`; then
  `--pick K`. To go through many searches quickly, write `-` for the file: `imagefetch.py "<query>" - --candidates 12` prints
  licence, size, date and name and downloads nothing. A picture you know by name is `imagefetch.py "File:<its name>" <out>`.
  A small script of your own has no licence record, so the film cannot credit what it fetched. Nothing relevant and licence-clean found prints the refused candidates and why (rephrase the query the
  way Commons names the subject, or `--require` the terms that ARE the subject); a `FetchError` (the CLI's exit 2) is
  not that case: Commons did not answer (a rate limit, a server error, the network), so run it again after a minute when the error says so (a refused request such as
  `badvalue` says to fix the query instead), never give up the picture on it. A crop or treatment of a fetched picture is declared in `<film_dir>/images_ok.json`
  (`{"img/x.png": {"from": "design/refs/x.jpg"}}`; `{"own": why}` for a picture the film computed, `{"generated":
  why}` for atmosphere); `film_qc` ("images") holds every picture the page names to a record, and `film_deliver`
  writes the credits beside the film.
  Pixels: Commons is asked for 3840 px (its largest standard width; at the old 1600 a 4861 px original arrived 1920
  wide, no room for a push), so a full-bleed 1080p picture can push to ~2x. A generated plate is whatever Codex
  returns (~1672 x 941, whatever size was asked; the paid API: 2048x1152): imagegen records the real pixels and says when a plate is narrower
  than the frame — frame it smaller or move it less. Licence: the record keeps the licence URL and Commons'
  `Restrictions` (personality rights, trademarks: printed as a NOTE, not cleared by the licence); a NASA item whose
  description credits someone else (ESO, a photographer) is refused, since only NASA's own media are public domain.
- **B-roll: real moving footage** for a context shot between designed ones (a city, an office at work, hands on a
  keyboard), an accent, never the film's spine. The source follows what the picture stands for:
  - **a specific real place, person or event** ("Shenzhen in 1980", "Apollo 11"): real sources only —
    `python3 scripts/broll.py fetch --kind specific "<subject>" broll/<name>.webm` (Wikimedia Commons video, judged
    like imagefetch's stills), else Commons / NASA stills through imagefetch + `photo_depth.py` for motion. Never a
    stock clip or a generated picture standing in for it.
  - **a generic scene**: `python3 scripts/broll.py fetch --kind generic "<scene in lower case>" broll/<name>.mp4`
    (Mixkit stock video, no key; a capital or a year is refused as naming a specific subject). Nothing fits: a generated
    still (`imagegen --prompt`) moved by its depth (`photo_depth.py`), declared `{"generated": why}`: atmosphere,
    never a fact.

  `--candidates 8` draws two early frames of each usable clip on `broll/<name>.candidates.jpg`; look (people
  shown in a bad light, a brand, the wrong place), then `--pick K`. Only files that fill the frame unmagnified
  (`--size`, default 1920x1080; orientation follows it) are kept, fps a multiple of the film's first, the smallest
  such file downloaded; `<clip>.json` is imagefetch's record shape (contributor, page, licence, restrictions).
  Mixkit has no query search: the query is asked as listing slugs (whole query hyphenated, then shorter runs of its
  words), cards ranked by the query words their title + description attest; each examined card's page gives its
  licence and files, and ffprobe reads the file's size and fps over the network before anything is downloaded.
  Mixkit terms (read 2026-12-10): only the Stock Video Free License is used (commercial use, modify, broadcast;
  attribution optional, the credit line gives it through film_deliver's credits); a Restricted License clip
  (personal projects only, never in a film) is refused; no redistributing a clip unaltered; a brand in a clip is not
  cleared by the licence. A card whose words name a place or brand ("… in Tokyo") ranks last with a NOTE on the sheet
  (a heuristic: a name that starts the title escapes it, so look).
  `python3 scripts/broll.py conform <film_dir> broll/<name>.mp4 --from 3 --dur 4 [--size 2112x1188] [--grade
  '{"gain": [1.03, 1, 0.96], "saturation": 0.9}']` extracts the span at the clip's NATIVE fps into
  `broll/<name>/0001.jpg …`, cover-scaled and centre-cropped to `--size` (larger than the frame for a push; refused
  past the clip's pixels), graded with the film's one grade (st.finish's dict, same formula), each frame declared
  `{"from": "broll/<name>.mp4"}` in images_ok.json, so film_qc "images" holds it to the clip's record and the credits
  name it once. The page draws it by time, like a placed clip, and its seek waits for the decode:

      let pend = [];
      function frameSrc(img, src) { if (img.dataset.src !== src) { img.dataset.src = src; img.src = src; pend.push(img.decode().catch(() => {})); } }
      window.seek = (t) => { pend = []; /* … */
        frameSrc(img, `broll/city/${String(Math.min(N, Math.floor((t - t0) * FPS) + 1)).padStart(4, '0')}.jpg`);
        return Promise.all(pend); };

  24/25 fps footage on a 30 fps film repeats a source frame every 4th/5th film frame: under a camera move or a pan in
  the footage picture_glide_qa can read that as steps (conform prints a NOTE). Prefer a 30/60 fps file, or hold the
  camera still over it.

## Writing (step 3)
- `agents/scriptwriter.md` can draft the narration from the plan; one round of `agents/critic-narrative.md` on the draft
  catches what the ear misses. `references/narration-writing.md`, `references/anti-ai-voice.md`.
- `python3 scripts/pace.py --budget <seconds> --lang <lang>`: how much narration a span holds, its pause included (`--deck`
  for a slide of a voiced deck, whose pause is longer).
- The fact check (SKILL.md step 3): `agents/fact-checker.md` writes `fact_check.json`; `python3 scripts/fact_qa.py
  <film_dir> [--texts post_texts.txt]` gates it (and runs in film_qc as `facts`). Any later change to a line, a label
  or the post copy goes back to the checker, changed items only, before it is voiced or shipped.

## Voice (step 4)
`python3 scripts/say.py --lines <film_dir>/script.json --out-dir <film_dir>/voice [--speed 1.08]` voices each line as
`voice/<line id>.mp3`, the clip `voice_assemble.py` reads, in the voice the audition played (`tts.film_voice`: the
script's `voice`, else its language's default; `--voice` only for a voice the user picked) with the film's
`lexicon.json` (`--only l03,l07`: just those lines; one line: `say.py "…" --out <film_dir>/voice/l01.mp3`). It runs the skill's voice layer (`tts.speak`):
- per-word timings in `<clip>.words.json`, in the WRITTEN words (the caption's spelling);
- a pronunciation lexicon `{written: spoken}` applied for the voice only (多音字, brand names, a misread term);
- initialisms spelled for a Chinese voice (AI as A-I);
- engines: `voxcpm` (VoxCPM2, local and offline, the default when installed: `voxcpm_setup.py status|install|reference`,
  one voice per film, the user's own reference clip and an edge comparison in `references/tts-voices.md`), `edge:<id>` (free), `minimax:<id>` / `openai:<id>` only
  with the user's own key, `say:<name>` offline;
- a transient edge failure retried; any other failure stops with its reason (never a silent different voice).

**The audition and the voice pick (checkpoint 1).** `python3 scripts/script_audition.py <film_dir> [--voice <spec>]
[--allow-paid]` reads `script.json` (hook, the payoff sequence's first line, the close = the last sequence's first
line, a middle pair) and speaks them in the script's voice or `--voice` into `audition.mp3` (a paid voice only with
`--allow-paid`, i.e. after the user picked it); `python3 scripts/voice_qa.py <film_dir>` marks where it sounds written
(advisory). MiniMax candidates: `MINIMAX_API_KEY=… python3 scripts/voice_sample.py <film_dir> --gender female|male
--lang <code> --text "<the hook line>"` -> `voice_samples/` (the key out of band, never in chat or a file). Only
edge reports word timings: for every other voice `say.py` works them out from the clip on this machine, nothing sent
online (`scripts/word_align.py`; median ~20 ms, 9 in 10 within ~0.1 s, a number written in digits up to ~0.3 s; needs
faster-whisper and its `small` model, checked before a voice is paid for), and stops with the reason if it cannot: the
timeline is never guessed.

Voices (tts.py EDGE_VOICE_CATALOG, chosen by measured pitch movement): zh `zh-CN-YunyangNeural` /
`zh-CN-XiaoxiaoNeural`; en `en-US-AndrewNeural` / `en-US-EmmaNeural` (their `…MultilingualNeural` twins also read the English
inside a Chinese line; `references/tts-voices.md`). A misreading is fixed in the lexicon, never in the caption.
`python3 scripts/voice_assemble.py <film_dir> [--gap 0.35] [--seam 0.7] [--end 2.0] [--cap 0.28] [--fps 60, kept after]` does the editing below and
writes `audio/voice.wav` + `timeline.json` (Chinese or English lines; a lexicon respelling folded back into the written
word; an explainer that asks the viewer to read a diagram per line takes more room, e.g. `--gap 0.45 --seam 1.0 --end 2.5`).
Editing the clips: trim leading/trailing silence, cap pauses inside a line (~0.25 s), a longer breath (0.4-0.6 s) at
each sequence seam; no clipping, even loudness across lines.

## Look (step 5) and the animatic (step 5b)
- `python3 scripts/animatic.py <film_dir> --keyframes` puts the script's own captions, at the film's size and home, on the hero moments the
  designer saved without one (`design/keyframes/clean/*.png`, their lines in `captions.json`); red where one has no quiet ground.
- The designer's brief includes the user's taught taste, every stage: `python3 scripts/taste_ledger.py brief --stage all`.
- `python3 scripts/animatic.py <film_dir> [--page film.html] [--width 1280]` -> `design/animatic.mp4`: each shot's
  board (`design/boards/<shot>.png`, else the hero keyframes in hero order, else — with `--page` — the page itself at
  20/50/85 % of the shot, else a grey card from the treatment marked BOARD MISSING), each caption ON the picture: the
  page's own `data-caption` (with `--page`), else at the film's caption home; never over a keyframe (it has its own); the shot id and line in a strip under it, the voice on the timeline. With `--page` it runs the
  fast layout checks on the blocking: the caption home must be quiet ground (scenery the letters read on passes; drawn
  content, words or melting letters do not: `caption_spots.py`), and it runs page_overlap_qa (~80 s for
  2 minutes). It exits 1 until they pass. The user approves it before the full build. To look at a blocking between
  animatic runs, render only the moments (`film_frames.py <film_dir> --at 2.9,8.9 --out work/look`), never the whole
  film: that is the build's render, after approval.
- **The register, measured** (`scripts/register_qa.py <film_dir> [--page film.html]`, run by `animatic.py --page` on
  its own captures): `content_plan.json` `subject` (real | mechanism | product | tutorial | data | maths | story) and
  `shot_plan.json` `register` + `register_why` must be written; a `real` subject (what a real place, person or history
  looked like and did; a mechanism inside a real event, Apollo 11's computer or the Titanic's compartments, is
  `mechanism`) must show real, sourced pictures (an imagefetch record, images_ok.json `from` a sourced file, input/, a
  geo.js map) over >= 25 % of the frame in >= 50 % of the probed shots' time. Measured: Shenzhen v1 (clay model) 6 %,
  v2 (documentary) 66 %. It does not see a photo drawn into a 2D canvas or a non-Stage3D WebGL: look before overriding.
- **Every line against its picture** (`scripts/line_sheet.py <film_dir> --page film.html`; `--video final.mp4` for a
  cut): each spoken sentence's frame at 90 % of the sentence (one frame per line missed a contradiction in a line's
  first sentence), captions hidden, beside its words (`design/lines/sheet_NN.jpg`),
  and `design/line_ledger.json`, which keyframe-review fills per line: SHOWS / PARTLY / NOT-SHOWN / CONTRADICTS + why.
  `line_sheet.py <film_dir> --check` is red on a line without a verdict or any CONTRADICTS; a rerun keeps the verdicts
  of lines whose words did not change. An anatomy error (an eight-legged cat) is the objects sheet's job
  (`design/objects.jpg`, reference beside the model: count the parts), not the line sheet's.
- `references/video-looks.md` (11 looks, a vocabulary) and `references/visual-styles.md` (palette and type
  sub-registers, with the vetoes).
- `python3 scripts/theme.py <film_dir> --style <key>` writes `theme.css`: the style's contrast-safe palette and type as
  CSS variables; `assets/html/base.css` is a typeset base that reads them.

## Building (step 6)
**Pages.** One `film.html`, every frame a pure function of time (`window.seek(t)`), captured with headless Chrome.
Icons: `references/icons.md` (one inline-SVG line family, Lucide). Captions: `python3 scripts/caption_words.py "…"`
shows where a CJK caption may break; placement and line rules (on the frame's own ground, no strip, nothing else in
the band) are `references/captions.md`. A director-path film has ONE caption home, bottom centre (SKILL.md step 6),
kept clear by every framing. Verify it: render once with captions hidden (the page's own switch), write
`[[t0, t1, text], ...]`, then run `python3 scripts/caption_spots.py <film_dir> --caps caps.json`. It checks that the
home is uniform ground for each caption's whole time and gives the ink (`"light"` ground → dark text). A caption it
cannot place there is red: reframe that shot. Only a film whose picture cannot keep one band clear (a screen
recording filling the frame) passes explicit `--x/--y` candidate lists, which places each caption on the first clear
spot. The Numbers film's `tools/build_page.py` is a worked example of the page drawing captions at their spots.

**The 3D stage** — `assets/html/stage3d.js`, one classic script (three.js 0.180 from the stage's own pinned toolchain,
`assets/html/stage3d/package.json`, bundled by `scripts/build_stage3d.sh`), so a film page loads it with a plain `<script>`:

    const st = Stage3D.create({canvas, background: '#06070a', toneMapping: 'agx', fog: {near: 9, far: 22}, dof: {aperture: 0.0016}});
    st.floor({});                                  // dark, slightly glossy: it reflects and grounds the screens; {surface: 'concrete'}: a real ground
    const hero = st.panel('screens/dash.png', {width: 2.6, x: 2.5, y: 1.4, rotY: -0.55});   // a physical screen
    st.panel('screens/chat.png', {width: 1.8, x: 0.9, y: 1.15, z: -2.2, dim: 0.5});        // a background one
    st.studio({subject: hero, cam: [0.5, 1.8, 6]});   // the product rig over a real studio HDRI (a bare st.studio() is old films' light)
    st.spot(hero, {from: [0.5, 8, 6]});            // the one placed light
    await st.ready();
    window.seek = (t) => st.render({pos: [...], look: [...], fov: 30, focus: 7});           // pure function of t

Screens EMIT their picture (unlit, exact colours, rounded) inside a lit slab body; `dim` darkens a background one.
Use CLEAN screens (crop out any documentation annotations first). `create({pixelRatio: 2})` supersamples: small screen
text and characters' edges stay crisp in the capture (the default 1 read as "low resolution", Grok Bot 2026-11-18).
`dof` blurs with a few taps: anything far from the focus distance turns into offset ghost copies (icons, text), so
keep it off when near objects carry marks or words, or set `focus` on them; new films use `st.finish({dof})` (below),
which never blurs a word or a real picture (`create({dof})` stays as it was for the films made with it). Two objects never end in the same place
(coplanar cards flicker through each other): send what has done its job out of frame and hide it.
**Finished, not clay** (rail bench 2026-12-19): a physical object the page builds takes `Stage3D.craft` geometry
(rounded edges, filleted profiles) and `Stage3D.surface(kind)` materials (micro-variation, edge wear, cavities), the
ground `st.floor({surface})`: `references/3d-engines.md`, "three.js at its ceiling" item 8. `scripts/surface_qa.py
--stills` reports a CLAY still.
**Built fine, not only rendered fine** (Titanic 2026-11-27; pixelRatio 2 was on, and the user still saw both faults):
- a line that follows a curve (a deck, a sheer, a waterline on a hull, a cable) is ONE geometry along the curve
  (`TubeGeometry` on a `CatmullRomCurve3`, or a strip sampled densely), never a chain of short level boxes: those
  step like stairs however well they are antialiased;
- two surfaces closer than the depth buffer can separate at the shot's distance (water a few cm over a floor, a
  plate on a shell) flicker into a smeared mosaic: give one of them a real gap, `polygonOffset`, or hide the one that is
  covered; a cut section is closed by a solid cut face, never left showing the inside of the shell;
- an outline handed to `Shape`/`ShapeGeometry`/`ExtrudeGeometry` is a SIMPLE polygon: a profile that can rise above its
  own top (a keel climbing at bow and stern, a sheer under a deck) is clamped or trimmed first, or the triangulation
  spills the face over the frame (the Titanic's double-bottom face covered the water in the rooms above it, leaving a
  stray bright line). When a region will not name itself, colour each suspect mesh a flat red/green in a one-frame debug
  copy of the page: what the region IS settles in one render.

**Writing your own** (`assets/html/examples/stage3d_starter.html`, sheet `stage3d_starter.jpg`: a time-driven shader,
force-field particles and geometry in pieces in one 8 s shot). The stage is plain three.js r180: `st.THREE` (=
`Stage3D.THREE`, with r169's `ExtrudeGeometry`), `st.scene`, `st.camera`, `st.renderer`. Anything three can make goes
in `st.scene` and is lit, tone-mapped and captured with the rest. What makes it a film frame:
- **Every frame a pure function of t.** `seek(t)` sets everything from t and the rest state: geometry rebuilt from its
  rest arrays, never from the frame before; no clock, no `Math.random` (`Stage3D.rng(seed)`), nothing carried between
  seeks. Heavy work goes in `filmReady` (it resolves to `'ok'`); seek only looks up and sets. film_frames' probe draws
  moments in two fresh pages in opposite orders and fails on any difference.
- **A time-driven shader**: a `ShaderMaterial` whose uniform seek sets (`mat.uniforms.uT.value = t`); its fragment
  shader ends with `#include <tonemapping_fragment>` and `#include <colorspace_fragment>`, so the stage's tone mapping
  and colour space apply to it as to the built-in materials.
- **Many moving copies**: one `InstancedMesh`. Moved instances need `mesh.frustumCulled = false` or bounds refreshed
  after the move (`computeBoundingSphere()`): three culls by the rest geometry's bounds, so instances that left them
  vanish with no warning. The same holds for any geometry whose vertices move.
- **Force-field particles**: a closed-form path is evaluated at t. A field with no closed form (curl noise, a vortex,
  an attractor) is integrated ONCE in `filmReady` from seeded starts at a fixed step into a table that seek
  interpolates. Keep the field divergence-free (the curl of a vector potential, a swirl, Hill's spherical vortex) or the
  particles pile into its sinks: curl noise faded by n is curl(n A), not n curl(A).
- **Geometry in pieces**: `geometry.toNonIndexed()` so each face owns its vertices; per piece a centroid, a direction,
  a spin axis and a delay from the seed; seek rebuilds positions and normals from rest and sets `needsUpdate`. Other
  fractures (Voronoi cells) follow the same rule: cut once in `filmReady`, move from rest by t.
- **Growth**: grow the structure once in `filmReady` (seeded); reveal it by t with `geometry.setDrawRange(0, n)` or an
  instance count.
- **Computed physics without a Look**: `assets/looks/sci_viz/sci.js` (`window.SciKit`: B-fields and field lines, waves,
  membranes, potential flows and tracers, spins, explode and cutaway) needs no Look: copy it beside the page, load it
  after `stage3d.js`, and pass `Stage3D.THREE` and your own materials (`SciKit.waveTube(THREE, {components, x0, x1,
  metresPerUnit, radius, material})`); its API: `assets/looks/README.md`, "sci_viz".
- Judge on frames: `film_frames.py <film_dir> --at …` for one sheet, then a short range with the probe on. Fine detail
  under a move shimmers (MotionKit.noise rejects features under 60 px).

**An object at the stage's ceiling** (a product, a device, a scanner; the boundary with Cycles:
`references/3d-engines.md`). Model it in Blender (a scene script, finishes from `blender/kit/materials.py`), export it,
copy the kit's HDRI next to the page, and render with passes:

    python3 scripts/blender_clip.py <film_dir> scene.py --glb --ao 2048     # -> models/<name>.glb + <name>_ao.png
    cp blender/kit/hdri/studio_small_09_1k.hdr <film_dir>/

    const st = Stage3D.create({canvas, background: '#d7dadb', toneMapping: 'agx', pixelRatio: 2, passes: 64});
    st.hdri('studio_small_09_1k.hdr', {intensity: 0.5});                       // light + what gloss reflects
    st.areaLight({pos: [-3.2, 4.2, 3.6], aim: [0, 1, 0], size: 3.5, power: 520});   // soft boxes, Blender watts
    st.areaLight({pos: [2.5, 3.6, -2.8], aim: [0, 1, 0], size: 2, power: 380});
    const m = await st.glb('models/scanner.glb', {ao: 'models/scanner_ao.png'});
    await st.ready();
    window.seek = (t) => st.render({pos: [...], look: [...], fov: 28, lens: 0.015, focus: 6});  // lens: true DOF

`passes` renders each frame K times (area lights over their squares, sub-pixel camera, the lens) and averages:
penumbras, clean edges, depth of field without ghosts — 0.3 s a frame for 64 passes on the bench. `lens` needs
passes; `dof` cannot be mixed with them. No whole-frame bloom (it lifted every dark part beside a white shell): the
stage's own bloom (below) glows only from what emits.

**Lens and finish** (`st.finish`, opt in, any stage and renderer; a pure function of t, call it again from `seek` to
change it per shot, `st.finish(null)` turns it off):

    st.finish({bloom: {strength: 0.6, threshold: 1, knee: 0.5, radius: 0.5},           // glow from emitters past white
               rays: {at: [x, y, z], strength: 0.5, decay: 0.965, length: 0.75, radius: 0.3},  // shafts from one light
               grade: {lift: [0.004, 0.004, 0.012], gamma: 1, gain: [1.03, 1, 0.96], saturation: 1.05}});

- **Bloom for lit displays, lamps and night scenes**: only EMITTERS feed it (an emissive material, an unlit one such as
  a lamp bulb `MeshBasicMaterial({color: new THREE.Color(6, 5, 3.5)})`), never a real picture or a metal highlight, and
  it never lands on a face that carries a texture (a screenshot, a device display, a card, a drawn instrument's
  window, a label): the glow falls on what is around a lit thing — its bezel, the console, the air — and every picture
  and small text stays exactly as it was (measured: 0.0 % change in edge strength on a screenshot's 16 px text and on
  a lit display's labels; without that protection the labels lost 12 %). `userData.crisp = false` on a drawn display
  with big digits and no small text lets its glow over its own face; `userData.crisp = true` keeps an untextured
  surface clear. A day-lit product shot has nothing to bloom: leave it off.
- **Rays** need a visible bright emitter near `at` (a lamp, a window, the sun as a disc) and something dark in front
  of it to cut the shafts; the march starts at `at`'s point on screen and fades past `radius` (frame heights).
- **Grade = the film's ONE light**: one setting for the whole film (warm highlights, cool shadows, a little less
  saturation), on the tone-mapped picture; it shifts screens and photos with everything else, as a camera's grade
  does. At zero strength the finish is the stage without one (only 1-px edges between tone-mapped and unlit surfaces
  move). Cost: one extra flat render (the protect mask) and a few small passes a frame.

**Motion blur and text-safe depth of field** (`assets/html/stage3d/blur.js`, `finish.js`; opt in, pure functions of t):

    st.motion({shutter: 180, fps: 30, max: 31});      // a shutter: sub-frames averaged in linear light
    st.finish({dof: {lens: 0.05, max: 12}});          // lens: aperture radius (m), max: widest blur (px); focus: render's
    function pose(t) { /* set every moving thing for time t */ return {pos, look, fov: 38, focus: 6.4}; }
    window.seek = (t) => st.shoot(t, pose);           // st.motion() reads the last frame: {subframes, fastest, held}

- **Use motion blur when** something crosses the frame FAST — a launch, a flight, a whip, a burst: drawn sharp at
  60+ px a frame it strobes, a streak reads as speed. **Don't** for slow pushes and creeps: it does not fix their
  shimmer (8 sub-frames measured 15.2 % -> 14.6 % at 11x the time, open-work.md) and a fast stretch costs ~6x a frame.
- **Use depth of field when** the staging is layered in depth and depth is the point (a subject in front of a room, a
  constellation of objects): the room goes soft behind a sharp subject. **Don't** use it to soften a real picture or a
  UI the viewer must read: it cannot (every readable thing stays sharp by construction), and pushing one back is done
  by size, dimming or overlap. A sharp card in a blurred room still reads as "in focus": set `focus` on the subject.
- **How motion blur adapts**: the sub-frame count follows the fastest thing that MATTERS on screen (copies at most 2 px
  apart, up to `max`); a frame where nothing fast matters is ONE sub-frame and exactly the stage without blur. A small
  accent that spins all the time (`userData.noBlurDrive = true`) or anything shorter than 2 % of the frame's height (a
  speck, a spark) never sets the count and never streaks by its own motion (a whip still streaks it with the room), so
  it looks the same throughout. `pose(t)` is
  called between frames: everything in it a pure function of t, nothing awaited (re-lay a screen in `seek` before
  `st.shoot`). Not with `passes`, `create({dof})` or a splat (it says so).
- **Pictures and text stay sharp**: an object carrying a picture or text (a textured face, `userData.crisp`) that moves
  slower than 6 px a frame rides with the camera through the shutter — its pixels are IDENTICAL with blur on or off
  (tested), and where nothing moves the frame keeps the stage's own pixels; from 6 to 12 px a frame its streak grows
  from none to full, so a card braking into its slot softens into focus instead of snapping. `userData.sharp = true`
  holds an object always, `false` never (then a slow one is blurred, and blur_qa says so).
- **Depth of field** blurs by the scene's depth (a ~40-tap gather at half size, no ghost copies) and never a readable
  thing — a screenshot, a display, a card, a label, `userData.crisp`, and the whole panel, card or device that carries
  one, rim included (a sharp face on a blurred rim haloed) — at any depth. A real picture blurs only when it is a far
  background that says why: `userData.blurOk = '<why>'` AND behind the focus (blur_qa lists it as declared).
- **Cost** (1920x1080, the demo `assets/html/examples/finish_demo.html`, Apple GPU, per frame including the capture
  step, 90 frames, pixelRatio 1 / 2): the stage alone 32 / 35 ms; with `dof` 34 / 115 ms (two flat renders: the keep
  mask and, under fog, the fog share); with `motion` a frame where nothing fast matters 36 / 38 ms (one sub-frame), a
  fast frame (~19 sub-frames, about 8 ms each; sub-frames render at the frame's size) 183 / 236 ms, both on 220 / 341
  ms. The demo averages 75 ms a frame with motion blur (its spinning ring is `noBlurDrive`; 207 ms when it drove every
  frame). Budget the fast stretches only.
- **blur_qa** reads each stage's own report (`st.blurs()`: every picture on screen, its blur and its speed): a picture
  blurred while it moves fast is MOTION (listed, never red), one blurred while slow is red as before. A stage picture
  is measured over the part of its own face that is in the frame and not hidden behind something opaque (a group's box
  centre and hidden sets read in-focus pictures as 9-19 px blurred). Corpus check (2026-12-03, 44 delivered films):
  no verdict changes under the films' own libs (they report nothing; the DOM speed only reclassified fast pans in one
  film, every red picture stays red); with the new stage, the two QR films that use `create({dof})` turn red: it
  softens a phone's viewfinder (~2 px) and the QR overlays (3-11 px), seen on their frames. picture_glide_qa
  on the demo (frames 0-100): the held panel's half reads the same (shimmer 3.0 % off, 2.9 % with motion blur); the
  whole frame 3.7 % off, 3.1 % dof, 4.3 % motion blur (its braking cards' streaks shorten frame by frame), 3.5 % both.
- The finish (bloom, rays, grade, dof) now fogs a plain stage as the canvas does (three mixes fog after the sRGB
  encoding on the canvas, in linear light in a target): a fogged screen through the finish had come out ~50 levels
  brighter. Films made with a finish over fog take their plain-stage look when their lib is refreshed.

**A 3D scan of a real place or object** (a Gaussian splat: `.spz`, `.ply`, `.splat`, `.ksplat`, `.sog`) through Spark
(@sparkjsdev/spark 2.4.0, MIT, World Labs), only where a scan you may use exists (CC0 / CC BY / CC BY-SA with its
credit carried into the film's credits; never a scan whose licence is unstated). Load the add-on after the stage:

    <script src="stage3d.js"></script><script src="stage3d_splat.js"></script>
    const st = Stage3D.create({canvas, toneMapping: 'neutral', pixelRatio: 1});    // neutral: a scan keeps its colours
    await st.splat('scans/fountain.spz', {rotX: Math.PI, scale: 1});               // placed like glb(); meshes beside it
    await st.ready();
    window.seek = (t) => st.render({pos: [...], look: [...], fov: 50});           // RETURN it: a promise with splats

A scan is depth-sorted with the stage's meshes (a box in front hides it, it hides a box behind). With a splat on the
stage `render()` sorts for exactly this frame's camera and returns a promise: return it from `seek` so the capture
waits (film_frames does). Level of detail is off (it streams over time, which would make a frame depend on the ones
before it). 3DGS `.ply` files are usually y-down (`rotX: Math.PI`) and in no particular unit: measure something of
known size in the scan and set `scale` (the demo fountain's scan ran at about two units a metre). A splat is soft by
nature; frame it as a place, not as a surface to read, and keep the camera inside what was scanned (no flight past its
edge into the void, nor through a bush: test the path against the splat positions). Start a move already moving and
land it decisively: a long ease-in-out tail creeps under a pixel a frame and the scan's fine detail shimmers after
the encode (picture_glide_qa red at 20 % on the fountain demo; a 0.9 s landing passed). Keep the file small: crop to
the place the film shows and drop near-transparent splats (the 744 MB fountain `.ply` became a 73 MB `.splat`).

**Characters and marks as soft 3D bodies**: `st.inflate('bot.png', {width: 0.9, x, z, front: 0.42, back: 0.3})` turns a
flat character or mark on a TRANSPARENT background into a glossy inflated body standing on its own y = 0, its artwork
redrawn crisp on the face (its own colours), its main colour on the back. Cut the shape out of a screenshot with
`python3 scripts/cutout.py <shot.png> <bot.png> --box x,y,w,h` (flood fill from the edge, so white eyes inside it
stay; refuses a shape the box or a phone frame cuts off). inflate refuses what it would draw wrong: a shape touching
the image edge, transparent holes inside it (a background removed by colour), a shape not star-shaped about its
centre (a crescent, a ring, several parts). **Cast from one official image**: take every character from the same
screenshot that pairs it with its role (a Bot list, a roster) and keep that image's pairs; never pair a role with a
character by colour from another picture (Grok Bot 2026-11-18: round Bots matched by colour, where the app's own
list shows a hexagon, a bean, a triangle). A character is in one place at a time: one that leaves its group is gone
from it. Act with
`const h = Stage3D.hop(u, {height: 0.4}); g.userData.body.position.y = h.y; g.userData.body.scale.set(h.sx, h.sy, h.sx)`
(anticipation, arc, a volume-keeping landing squash). Whatever a character carries rides on it:
`Stage3D.carry(card, bot, {h: cardHeight})` every frame after the pose puts it on the top of the body as posed now
(it rises with the hop, dips with the squash); never a fixed height, which a hopping head sinks into. A face with 1-3
compact marks gets them as separate raised EYES (`g.userData.eyes`; `eyes: false` keeps them painted; a face with
more marks, a logo, keeps them painted and says why in `g.userData.eyeReason`): `Stage3D.blink(g, 0..1)` shuts them
like a lid, `Stage3D.look(g, dx, dy)` moves both together, kept on the face — a character blinks now and then and
looks at what it is about to act on. `create({pixelRatio: 2})` for every stage that carries characters or words. Brand colours stay true with `create({toneMapping: 'neutral'})`. Type stays in the page's DOM over the canvas
(crisp). Capture with Chrome's `--allow-file-access-from-files` (WebGL refuses `file://` images otherwise) or serve the
folder over http. Measured on the first keyframes (2026-11-17): a hand-tuned frame went from "screens floating in a
void" to cinematic only after three render-and-judge rounds — composition is the designer's work, not the kit's.

**Light, material, depth.** In Remotion: `runtime/material`, the lit stage, the craft kit's `surface`, `slide.optic`
(`references/building-blocks.md`). A lit film keeps one light direction and one material language throughout.

**Real 3D (Blender)** for what 3D physicality IS the content of (a real object, a material, optics, physics, a device).
Write a scene script in the plate API (`build(k)` / `pose(k, t)`, `references/blender-plates.md` "The scene-script
API"), using the kit: `studio.world` (the HDRI), `studio.softboxes(<position>)`, `studio.tune_cycles`, `stage.place`,
`materials`. Look at one frame first, then render the clip:

    python3 scripts/blender_clip.py <film_dir> scene.py --seconds S --still F            # one frame to look at
    python3 scripts/blender_clip.py <film_dir> scene.py --seconds S --size 960x540 --samples 8 --name N_draft --probe 0   # the move, fast
    python3 scripts/blender_clip.py <film_dir> scene.py --seconds S --engine cycles      # alpha PNGs + preview mp4, once

More than a shot or two: `scripts/render_queue.py <film_dir>` (drafts of all for the rough cut, a final still of each for the user, then the hours;
`references/3d-engines.md`, "The render queue"). Output: `<film_dir>/clips/<name>/rgba/NNNN.png` (alpha, or opaque with `--env`) and `<name>.mp4`. A stopped render goes on
where it was; an edited scene is drawn anew (delete the clip's folder after changing only a model or a picture it loads).
The finished clip is checked against a second Blender process (`--probe`, 4 frames), and wrong stretches are drawn again. Glass, gems, water
and metal show only what they refract or mirror: render them in Cycles with the kit's HDRI and soft boxes. In EEVEE
with no world a diamond came out flat grey; with them, a believable stone at 10 s a frame (640x360).

**Devices.** The product's real screen on a lit MacBook, the camera pushing in to what the voice names:
`python3 scripts/blender_clip.py <film_dir> blender/kit/scenes/laptop_screen.py --seconds S --engine cycles --screen
<folder of screen pictures, one per frame> [--params '{"focus": [0.3, 0.2]}']` (the params are in the scene file's
header; about 25 s a 1920x1080 frame).

**The library's shots and objects as parts.** The catalogue is `remotion/LIBRARY.md` (what each of the 227 shots is
and when to use it); the objects (devices, the Earth, satellites, clocks…) are in `references/building-blocks.md`.
Write a film's own shot or object in its workshop and let it wrap any library shot (`@shots/<Name>`, e.g.
`import {ChartRace} from '@shots/ChartRace'`) or runtime module (`@runtime/<module>`):

    python3 scripts/workshop.py <film_dir> new-shot <Name> --means "<what the viewer must see>"
    python3 scripts/workshop.py <film_dir> new-object <Name> --means "<what the viewer must see>"
    python3 scripts/workshop.py <film_dir> check
    python3 scripts/workshop.py <film_dir> still <Name>
    python3 scripts/workshop.py <film_dir> clip <Name> --props p.json --dna film_dna.json    # -> clips/<Name>.mp4
    python3 scripts/workshop.py <film_dir> fidelity <Name>    # a built object against its references (references/object-audit.md)

- **In the film's look:** the DNA file gives the WHOLE palette (`bg`, `fg`, `dim`, `accent`, `accent2`, `onAccent`,
  `surface`, `surfaceBorder`, `line`, and the fonts `fontDisplay`, `fontBody`, `fontMono`); a partial one is filled
  from a DARK default (`runtime/dna.tsx` NEUTRAL_DNA).
- **On a light look, LOOK at the part before using it:** render one frame in the film's DNA (`workshop.py <film_dir>
  clip <Name> --props p.json --dna film_dna.json --frames 90-90`) and read every word on it. Some library shots were
  built for dark grounds and hard-code light ink; `python3 scripts/ink_contrast_qa.py --only <Name>` catches a shot
  whose ink is mostly near-white, but NOT a few labels beside large coloured shapes: ChartRace passed it while its
  labels vanished on paper (fixed 2026-11-17: it now takes the film's `fg`/`dim`). A part whose words do not read is
  restyled in the workshop or swapped.
- **Placing a clip:** `clip` writes the frames the page draws, `clips/<Name>/0000.png …` straight from Remotion (no
  H.264 generation, exact sRGB), plus a BT.709 `clips/<Name>.mp4` preview; the page draws frame N at its time, so it
  stays a pure function of time. Rendering: ChartRace with real rows took 45 s for 4 s. Every Remotion encode is
  CRF 17 + aq-mode=3 (remotion.config.ts), like film_deliver: the default smoothed away the film's dither (CAMBI
  7.1 -> 1.7 on a dark opening).

**Generated imagery** states no fact. Generate: a design target (film-designer §4, never shipped); a 3D background layer
that names no real place; non-factual surface art (a painting on a wall, a fabric pattern, paper grain); 2D atmosphere
or illustration in the film's one declared style. Never: a real object, place, person or product; a data or mechanism
diagram; UI or a logo; any text in the image; the key light (a generated image has no HDR range: never an HDRI or
a light source of its own; a plate behind a modelled object, projected on a proxy room, gives that object its
reflections and a soft fill, and lights placed at the plate's lamps light it: `references/3d-engines.md`); material physics (measured materials stay). `python3 scripts/imagegen.py --prompt "…" --out x.png
[--ref frame.png]` adds the no-text tail; `--ref` (repeatable) keeps a picture's subject. Providers, in order: the Codex
subscription (~1672 x 941; a plan limit prints when it resets); the paid OpenAI API only after the user agreed to a
budget — `--key "$(cat ~/.openai_key)" --budget <USD agreed>`, 2048x1152 (`--size 1152x2048` vertical), ~$0.17 a
`--quality high` image (estimated from its usage, kept in its record and `<film_dir>/.assets/imagegen_spend.jsonl`; an `--out` outside the film folder needs `--ledger <film>/.assets/imagegen_spend.jsonl` or the paid call is refused);
past the budget it refuses: ask the user again. Google: later, not built.

**A real photograph of a person** (or of any subject a camera caught) stays the photograph: whole, as a thing in a place,
or cut out into a world made in its print, in that order (why: `agents/film-designer.md`). `scripts/photo_print.py`:
- `ground <photo> img/x_wide.jpg --scale 0.52 --at 60,-170` puts the whole print on a 1920x1080 frame (`--size`) with its
  own ground and grain carried on past its edges: room for a number or a caption beside a studio portrait. Refused where
  an edge that shows holds picture (a street, a crowd): fill the frame with it instead, or show it as an object.
- `tone <photo> --scale S` writes `<photo>.print.svg` and `<photo>.grain.png`. On the page the WORLD gets
  `style="filter:url(img/x.print.svg#print)"` with the grain over it (`mix-blend-mode:overlay`), and the photograph sits above
  both, untouched; rendered frames take `--world <folder> --out <folder>`. Single-tone photographs only.
- `check <film_dir>` (run by `animatic.py --page` and `film_qc.py`) draws every cut-out with and without its photograph and
  reds one whose colours were changed, whose world is another print, or whose shot does not say it is a reconstruction.
  In `images_ok.json`: `{"img/x_cut.png": {"from": "img/x.jpg", "label": "Reconstruction"}}` (the words on the shot), or
  `"object": "a paper figure on the desk"` for a thing lit by its scene, which is not judged.
Look at the light's side, the scale and the cut edge yourself: the check sees colour only.

**A page of an old book or magazine** (the engravings, the advertisements, the catalogue of the very object):
`asset_fetch.py <film_dir> archive "<words>"` finds the books and magazines (`"title:(catalogue lamps) AND year:[1880 TO
1895]"`), `... archive <item id> "<words>"` the pages that say something, `... archive <item id> 50-62` draws those pages small
on one sheet, `... archive <item id> 58` fetches the one with the picture; crop it and declare the crop `from` the page.
Commons has many of the same pictures; the Library of Congress refuses programs.

**A real photograph that moves in 3D** (the documentary 2.5D look: history, place, people, a mission's own photos).
`python3 scripts/photo_depth.py img/x.jpg` writes `img/x.depth.png` (16-bit, white = near; Depth Anything V2 Small,
Apache-2.0, run locally with onnxruntime, 99 MB fetched once to `~/.topic-to-video/models/`; ~10 s a photo); declare
it in `images_ok.json` as `{"own": "depth map of img/x.jpg"}`. Copy `assets/html/depthphoto.js` beside the page:

    const dp = DepthPhoto.create({canvas});                      // one WebGL2 context for every photo of the film
    const lm = await dp.photo('img/x.jpg', 'img/x.depth.png', {center: [0.5, 0.45], focus: 0.35, dolly: 0.5,
      from: {zoom: 1, x: 0}, to: {zoom: 1.05, x: -16}, start: 0, dur: 1.0});        // in filmReady
    window.seek = (t) => dp.draw(lm, t - shotStart);

`x`/`y` = px of parallax between the nearest and farthest plane, `focus` = the depth (0..1, read off the depth map)
that stays put (the subject: an orbit; 0: a drift), `dolly` = how much faster near things grow than the focus plane in
the push. A ~1 s ease from the cut, then hold: on grainy scans a 1.6 s ease shimmered in its slow landing (glide red,
10-25 %; an ideal Lanczos push of the same photo too), 1.0 s passed. `photo()` REFUSES (the page then fails to load) a move past the photo's native
pixels, one that shows its edge, and a stretch over `DepthPhoto.MAX_STRETCH` (12 px) at a textured depth edge: the
mesh has nothing behind a foreground edge, so it stretches background there (the depth is dilated toward the near side
first, so the foreground's edge never smears); `shot.report` gives the numbers. Measured on three Apollo photos
(2026-11-26): 33 px at a thin near panel read as a smear, 9-14 px over a lunar leg/ground edge did not. It fails on
what the depth model misses (a thin dark object in front of a dark ground, glass, a reflection: it moves with what is
behind it), and on a fine-detailed picture under a slow constant move (shimmer; film_qc glide).

**Accents.** `assets/html/accents.js`, each a pure function of (t, seed):
`burst` (confetti), `ring` (an expanding shockwave), `rays` (short radiating lines), `sparkle`, `pop` (arrival, no
overshoot), `drawOn` (a stroke drawing itself), `countUp`, and `drawParticles` for a canvas. A celebration is `burst` +
`ring` + `rays` started on the same frame, drawn BEHIND the element it celebrates. Tuned on a rendered sheet: at the
first defaults the confetti stayed a puff on the card; drawn over the card it crossed the text. Accent lines last 4-10
frames. Never `Math.random` in a film page; never grow past full size and shrink back (rewind_qa reads it as the
picture going back, as on a Memphis film's label pops).

## Devices, app screens, cards, marks (step 6; `assets/html/stage3d/devices.js`, `screens.js`)
    const ph = st.phone(canvas, {width: 0.71, finish: 'black'});      // canvas at 1179x2556's aspect (official phone screenshots fit)
    const tb = st.tablet(canvas, {width: 2.16});                      // 2064x2752 (the App Store's iPad Pro 13 screenshots)
    const lp = st.laptop(canvas, {width: 3.13, open: 1.9});           // 3024x1964; lp.userData.setLid(a), 0 = shut
    const la = st.laptop(canvas, {model: 'air', width: 3.04});        // MacBook Air 13: 2560x1664, silver key well, no grilles
    ph.userData.refresh();                                            // after drawing on the canvas, every frame it changes
- A film's own `lib/stage3d.js` is a COPY: refresh it from `assets/html/stage3d.js` when you revise a film made with an
  older kit (an old copy has no devices, cards or screens).
- Real proportions in decimetres by default (a desk scene); `finish` natural | black | white | blue (phone),
  silver | space-black (laptop); `off: true` = dark glass; `island: false` when the picture already has the Dynamic
  Island; `glare` the glass's reflectivity (0.06; the glass takes no light highlights: a lit glass washed the display).
- A picture of another aspect is REFUSED (`fit: 'contain'` letterboxes it whole). The phone shows the phone layout.
- `await Stage3D.screen(canvas, markup, {size: [390, 844], css, fonts: {'Inter': 'fonts/Inter.woff2'}, name})`: the
  markup laid out by the browser at `size` (CSS px: a phone's points, a 14" laptop's 1512x982) and drawn at the
  canvas's pixels; images and fonts inlined; same markup = cached. `window.seek` may be async and await it.
  `stage_contacts_qa` lints every shown screen (SCREEN-OVERLAP, SCREEN-CLIPPED, SCREEN-OFF-SCREEN; `data-overlap-ok`
  on a deliberate badge; `data-clip-ok` on a deliberate crop; SCREEN-JITTER: a line that keeps its words and jumps
  back and forth between frames; SCREEN-IMITATED-TERMINAL: a terminal program drawn by hand) and `film_copy_qa` reads
  its words. The page's own words over the stage are followed too (PAGE-JITTER; `data-motion-ok` on a deliberate
  wobble).
- A real reference for every app screen, in the film folder: the official screenshot (measure its sizes, colours and
  type off it) or, for a web page anyone can open, a headless capture of it. The demo world inside is `demo` content.
- A terminal program (Claude Code, Codex, a shell) is captured, not imitated:
      python3 scripts/term_capture.py --out work/cc.json --cols 84 --rows 14 --cwd <a demo folder> --wait 6 \
        --type "the request" --type-at 5 --type-every 0.08 --replace "<path it shows>=>~/job-search" -- claude
  one frame per typed character (Enter is never pressed); answer a first-run question with `--keys '[[5, "3"]]'` (a
  menu number is safer than arrow keys, whose timing can land on another option); it refuses a capture that still
  shows your home path, login name or an email. Crop a frame's rows to what the shot needs: never the account, plan,
  usage or MCP lines of a header, nor a `/` popup (it lists the user's own skills and commands);
  never add text it did not show. Draw it: `const t = Stage3D.terminal(frame, {px: 16, title: 'job-search — claude —
  84×14'})` -> `{html, css, size}` for `Stage3D.screen` (a canvas of `size`'s aspect); typing = the frames in turn.
- `Stage3D.caret(on, {color, block})` in any screen markup: a caret that cannot move its line (zero-height anchor,
  blinked by opacity, always in the markup). A caret laid out inside the line box, or added and removed as it blinks,
  shifts the line 2-3 px per blink.
- `st.card(src, {width, glow})`: paper, a chip, a note — its outline is its picture's (leave `radius` out; one that
  disagrees with the picture's corners is refused: the slab showed past them); CORNERS in contacts() catches a
  hand-built rounded face on a square backing.
- `st.quad(obj)` -> the object's face corners on screen; `Stage3D.brackets(ctx2d, quad, {grow, arm, lineWidth})` draws a
  scanner's corners along them (grow 1.2 -> 1 to close in).
- **On a surface** (a card landing on a screen, a badge on a character, a note on a panel): `st.mount(obj, host, {at:
  [x, y]})` (layout px of a display) or `{face: '+z', at: [u, v]}` (0..1 across a face of any body's own box), `lift`,
  `spin`: flush on the surface and a child of it from then on, so it turns and moves with it; `st.mountPose(obj, host,
  o)` -> `{pos, quat}` to land into (`pos.lerp`, `quat.slerp`), `st.unmount(obj)`. Never position-only: a card placed at
  `screenPoint(...).pos` keeps its own angle and half of it sinks in. `st.contacts()` / `stage_contacts_qa` (and the
  animatic, at every capture) report CROSSES (any two bodies cutting each other, the floor and page-built bodies
  included), INSIDE, and COVERS (a body over a screen's words >= 0.5 s); a deliberate touch: `userData.contactOk`.
- **A pointer over a screenshot** (no element to aim at): `UIKit.pointer(layer, cur, kind, xy, {scale, press})` (this
  Mac's pointer, its real hot spot on xy). Aim at a point MEASURED in the picture's pixels (the control's ink or fill),
  never a typed guess; `press: true` on the frames the button is down. stage_contacts_qa (and the animatic) report a
  press on bare ground (CLICK-MISS) and a pointer drawn any other way (POINTER-UNCHECKED). `st.pick(x, y)` -> the
  picture and its layout px under a frame pixel. Every `click` in the sound cues (`sfx.py --cues` keeps them beside
  its track, `audio/<track>.cues.json`) must fall within two frames of a press seen (a pressed pointer, or the closed
  hand of a drag): else CLICK-UNSEEN.
- **Screen <-> world** (a push onto a button, a dive into a display, a 2D layer kept on a 3D point), never hand-written:
  `st.screenPoint(dev, x, y)` -> `{pos, normal, right, up, px, size}` for layout px (x, y) of a device's display or a
  panel's/card's picture (layout = the `Stage3D.screen` size; a canvas the page paints itself: set
  `dev.userData.layout = [w, h]`, else its pixels; a letterboxed picture where it is drawn); `px` = world size of one
  layout px. `st.frameRegion(dev, {x, y, w, h}, {fill: 0.8, fov: 30, from})` -> `{pos, look, fov, up}` framing that
  region square on (or from the world direction `from`) with the screen's up. `st.cameraPath([{t, pos, look, fov, up?,
  focus?, stop?}, ...])` -> `path(t)` for `st.render(path(t))`: smooth through every key (Catmull-Rom velocities in
  time), at rest at the ends and at a `stop` key, held outside; a frameRegion pose is a key: `{t: 3.2, ...pose}`.
  `st.toScreen(worldPos[, pose])` -> `[x, y, depth]` in the frame's CSS px (depth < 0: behind the camera).
  `Stage3D.rng(seed)` -> a seeded `() => [0, 1)` for anything scattered; never `Math.random`. These helpers update the
  world matrices they read: a page's own `obj.matrixWorld` read before the first `render()` is the identity, and its
  first frame is wrong in every render page (probe_creative B, 2026-12-03; film_frames' probe now catches it).

**Swarms: a burst, a constellation, a pile, a converge** (`Stage3D.emit`, `assets/html/stage3d/emit.js`; worked
examples `examples/emit_chat.html` and `examples/emit_converge.html`). Every frame a pure function of t; every choice
from a seed. The end state is composed, never scattered.

When to use it, and when not:
- USE it when the swarm IS the point: overload turning to calm (a flood of messages or notifications settling into
  order), many becoming one (scattered items converging on the one thing that matters), scale made felt (a count you
  can see), a count that IS the content.
- At most ONE swarm moment per film, unless the film is about scale itself: one signature staging repeated over a
  whole film reads as a gimmick (the user reverted such a pass before). Never as decoration or a transition filler.
- A converge figure is TRUE: a real, sourced number, or the swarm's own count (the demo's 3,000 pills form "3,000").
  Never a number made up for the shape.
- The objects are the film's own material (its app's real elements, its product's items). Nothing in the kit is a
  character or mascot; a figure, when a film has one, is designed for that film's subject.

    const S = Stage3D.emit;
    const els = await S.elements({html, css, size: [393, 852]}, [['[data-b="7"]', '[data-a="7"]'], ...]); // rects, radii, pictures
    const px = st.screenPoint(phone, 0, 0).px, cards = els.map((e) => S.card(st, e, {px})); // one object each, 9 % thick
    const lay = S.constellation(st, cards.map((c, i) => ({w: c.userData.size[0], h: c.userData.size[1], text: c.userData.text,
                                weight: W[i]})), {cam: END, px: [500, 1080], depth: [2.9, 4.8], avoid: [phone], floor: 0,
                                focus: [1060, 400], read: {weight: 0.7}, keepOut: [captionBand]});
    const sw = S.swarm({objects: cards, from: S.fromScreen(st, phone, rects, {depth}), to: lay.ends, start: 1,
                        stagger: {accel: [0.17, 0.09], order: 'farthest'}, dur: [1.25, 1.55], lift: 0.55, arrive: 0.35,
                        float: {amp: 0.012, period: 4.2}, seed: 7, clear: {st, cam: path, delays: [0]}});
    S.shadows(st, sw, {y: 0});                         // soft contact shadows, one draw
    window.seek = async (t) => { /* the screen's own next state */ sw.apply(t); st.render(path(t)); };

- Sources: `fromScreen` (rects of a device's display, start ON the glass in its orientation), `fromRegion(st, dev,
  rect, n)`, `fromBox(min, max, n)`. Screen elements are cut with `elements` from the screen's markup AS IT IS at each
  one's launch (the rest hidden, layout kept); an array of selectors is ONE object (a bubble with its avatar); an
  element the screen does not show whole is refused. Keep the screen alive: the row folds away, older messages scroll
  in, a new one arrives — never a blank screen behind the burst.
- Ends: `constellation` composes in the END camera's frame (`compose`: inside the title-safe 90 % less `pad` for the
  float, off `avoid`'s silhouettes and `keepOut` boxes, `gap` px of air growing outward, heaviest items first and
  nearest `focus`, each beside two placed ones (no orphan at the edge); `mode: 'orbit'` rings `center` instead; it
  THROWS when items cannot fit), heavier nearer (`depth`). READ OR TEXTURE: an item with words (`text`, a card's
  `userData.text`) and weight >= `read.weight` gets words >= 32 px; the rest are held smaller and dimmed (their end
  pose's `dim`), visibly background. `pile(n, {base, thick})` (with `stagger: {accel}` and `path: 'ballistic'`: the
  pile-up quickens, then rests); `shape({text, font} | canvas | image, n, {center, width, quat, lattice: 0.6})` puts
  exactly n points inside a number, word or mark — with `lattice` on aligned brick rows that fill it cleanly (size
  the items from its `pitch`; float them with `turn: 0` so the settled figure stays crisp); `assign(from, to)` pairs
  neighbours with neighbours; `stream(n, {from, dir, clear})` is an endless flow past the camera, its middle clear.
- Paths: `'bezier'` (lift off the face, curve in), `'ballistic'` (lands exactly under `gravity`), `'spring'`
  (`damping` 1 = no overshoot). `stagger`: seconds, `{each, accel, order: 'farthest'}` (far places fill before the near
  ones they would cross), or the times themselves. `clear: {st, cam: path}` picks each card's route (lift, a bow to
  either side, duration; `delays` may add a wait) so that through the film's camera no card ever passes behind
  another; `sw.conflicts` counts those still within `margin` px.
- Cards are registered with the stage: `st.contacts()` and `st.pictures()` see them (a card lying on the glass it
  leaves is not "stacked").
- Scale: `S.instanced(st, n, {size, colors})` is one InstancedMesh: 3,000 items pose in 1.7 ms a frame, and the
  converge demo renders at 1920x1080, pixelRatio 2, in ~0.25 s a frame per page (165 frames: 10 s on 4 pages).
  `S.rects(st, objs, cam)` gives each card's frame box: check the hold, not only the landing.
- Fidelity: the chat demo is Signal for iOS measured from its open source (the page's header lists every number);
  a film's own app is measured from ITS real screens the same way.

| `examples/emit_chat_strip.jpg` | `examples/emit_converge_strip.jpg` |
|---|---|
| ![chat burst](../assets/html/examples/emit_chat_strip.jpg) | ![converge](../assets/html/examples/emit_converge_strip.jpg) |

**Screen <-> world transitions** (`assets/html/stage3d/portal.js`; `examples/portal_demo.html` runs all four on the real
slide-maker home page, strip: `assets/html/examples/portal_strip.jpg`). For a film that goes INTO a product's screen
and back, or brings something out of it. The device's page is HTML (the real page, rebuilt or snapshotted, never a
drawn OS); every frame a pure function of t:

    const st = Stage3D.create({canvas, transparent: true, ...});   // transparent: 3D can stand over the live page
    const P = await Stage3D.portal(st, laptop, {html, css, size: [1512, 982], fonts});  // the page the device shows
    const cam = P.track([{t: 0, pose: wide}, {t: 2.4, region: {x, y, w, h}}, {t: 4, region: r2}, {t: 5.2, pose: med}]);
    const card = await P.emerge('#card-ink', {leave: 5.4, land: 7.5, lift: 0.55, path: (t) => ({pos, quat | rot, scale})});
    P.cross(character); P.ripple(9.0, x, y);               // a character that passes the glass; the glass moment
    const spot = P.anchor('#cta', {room: 84, scroll});     // a surface: an element's top edge with room above it
    const pose = P.inside(character, spot.x, spot.y, {height: 74});   // standing there, inside the page
    const back = Stage3D.reveal(filmEl, outerEl, {size: [1920, 1080], slot, view});   // back(k), k 0..1
    window.seek = (t) => { back(k(t)); return P.render(t, cam(t), {scroll: y(t)}); };  // instead of st.render
- DIVE: `track` keys are world poses or page `region`s (layout px, the frame's aspect). Between the first and last
  region of a run the camera is inside: the live page is a DOM layer placed by the display's exact projection
  (registered to the device's picture at the hand-off, then sharp at any depth, scrollable); near the hand-off the
  display brightens to 1 and the glass reflection fades so both agree. The path runs one way between keys (no dive
  past a region and back: `st.cameraPath(keys, {monotone: true})`). Hand off where the device canvas meets the frame
  ~1:1 (a 2x laptop canvas: a region ~1000 layout px wide). A pose between regions that tilts the display off the
  frame throws. While inside, a transparent stage draws cards that are out, crossed characters and `P.over(obj)`
  over the page with the same camera (an opaque stage is hidden there); the stage's fog veils the page as it does
  the display.
- EMERGE: the element is cut at its DOM rect (screen and layer redraw without it while it is out: never shown twice);
  the card is `st.card` of its own pixels drawn alone at `scale` (4x), flat and unlit in its slot (identical to the
  screen), lifting off the glass, lit, onto your `path(t)`; it lands back before `land` and the page shows it again.
  Lit, it shades but keeps its colours (a warm key does not turn its white cream).
- CROSS: the body stays lit 3D. In front of the glass it renders as usual, clipped at the glass; behind it, the same
  camera and lights render it into a texture the display composites over the page (refracted with the glass, a soft
  drop shadow). Move the character yourself (an arc from the room to `P.inside(...)` at a `P.anchor` surface: it
  throws when other ink sits above it); `P.ripple(at, x, y)` is a dent as it presses through, then one ring that
  dies in ~0.6 s — once per crossing, never as decoration. The character is never a default: the product's own, or
  one designed for the film's subject and content (the demo's orange blob is a placeholder).
- REVEAL: the film's frame (an element holding the canvas and layers) zooms back into `slot` of a larger page,
  geometric about the point that stays still (one camera pulling straight back).
- **Use it when / don't.** DIVE when the film moves from "the device" to "what's in it" (once or twice per film).
  EMERGE when one element IS the point, the thing the line names; never to decorate. CROSS only when the film has a
  character whose action matters. REVEAL once, for a payoff or a zoom-out twist. Each is the star once: one
  signature staging run over a whole film reads repetitive (a lit pass applied everywhere was reverted for exactly
  that), so a film uses one or two of these as its seams, not all four.
**Acting on a real screen** (`assets/html/uikit.js`; `examples/uikit_demo.html` runs it on the macOS desktop of
`sysui/macos.js` with the slide-maker site in a window, strip `references/uikit-strip.jpg`, which shows the drawn
lookalike Dock because Apple's icons are not published with the skill; a film renders this Mac's own): a cursor, or the film's
figure, DOES something on a real screen and the screen really answers (the Dock bounces and the app's window opens, the
site re-renders its grid, a palette chip turns the card to night). Never a pointer, a press or a ring drawn by hand
(probe_creative B: a hand-made stomp read as a pancake, the click had no pointer, its ring was cut by the frame).
- **Use it when** an agent or a character OPERATES software in a product or agent film, for a launch hook, or for a
  moment that shows what a tool does by doing it. At most ONE such sequence per film, unless the film is about
  operating the UI.
- **Don't** use it for a how-to or a tutorial: there the operating steps stay RECORDED from the real app
  (`app_record.py`, `term_capture.py`, "Operating steps: a real recording" below), and a simulated cursor is never shown
  as if it were a real recording.

    python3 scripts/macos_cursors.py <film_dir>                  # the Mac's own pointers -> cursors/ (Apple's art: stays in the film)
    const s = await UIKit.surface({html, css, size: [1512, 982], scale: 3});   // the real markup, laid out live, measured every frame
    const ui = UIKit.timeline(s, {cursors: await UIKit.cursors('cursors/'), start: [1200, 700]}).attach(st, st.laptop(s.canvas));
    ui.hook((t) => ui.html('#dockbox', MacOS.dock({t, launch: {app: 'browser', at: 2.7}})));   // a screen that animates itself
    ui.move(sel, t0, t1).click(sel, t, {down: {filter: 'brightness(.55)'}, then: () => ui.attr(sel, 'aria-pressed', 'true')});
    ui.type('#q', 'chalk', t0, 8, {then: (n) => ui.html('#grid', states[n])});                // a real caret; the pointer hides
    ui.drag(sel, to, t0, t1);                                                                  // the item lifted under the hand
    const f = ui.character(figure, {width: 40});           // the FILM's figure (st.inflate group or any Object3D), layout px
    f.stand(sel, 0); f.hopTo(sel2, t0, t1); f.press(sel2, t, {down, then}); f.carry(item, to, t0, t1);
    window.seek = async (t) => { await ui.seek(t); st.render(path(t)); };    // full frame: ui.view2d({width, height}) + ui.follow(t)

- The screen is REAL markup and CSS: a capture of the product's live page (`examples/uikit_site/capture.py`) or the
  measured macOS of `sysui/macos.js` (Dock tiles `.mac-tile[data-app=...]`, windows, menu bar), never a redrawn UI.
  Its `:hover`, `:active`, `:focus`, `:focus-within` work (the pointer's hit test and the clicks set them), so a button
  takes its site's hover colour and a field its focus border; the pointer is the one the CSS asks for (arrow, hand,
  I-beam over text and fields, closed hand while dragging grab). A press reads hover, press-down (`down`: the app's own
  pressed look, a Dock icon darkens), release, then the app's response in a `then` or a hook. Transitions are off.
- Anchors are measured from the live DOM each frame: a figure standing on an element rides it while it moves (a
  bouncing Dock icon, a bubble being sent); a pointer's approach aims at a moving target, then RESTS where it arrived (a
  mouse does not ride the element away). State is replayed from the first layout up to t every frame (`ui.attr`,
  `ui.cls`, `ui.style`, `ui.text`, `ui.html`), so any frame in any order is the same picture.
- **No default figure.** The figure is the subject's own character when it has one (a brand mascot, the product's icon
  as a body) or one designed for this film; the demo's orange blob is a labelled PLACEHOLDER, never a figure to reuse.
  It stays the lit 3D body standing just off the glass, feet on the element's top edge, a soft shadow on the screen;
  squash keeps volume and is capped (0.3 refused); a stomp crouches, jumps a little and presses the element 2 px.
- `ripple` (off by default) shrinks to stay inside the frame. `agent: {color, label}` tints the pointer and hangs a name
  on it; `ui.follow(t, {lag, window})` gives the point a camera trails (the demo's follow stays under 48 px a frame).
- Scale the surface for the closest shot: a card that fills ~900 frame px needs `scale: 3` and its pictures at ~1000
  px (the demo's close-up was soft at 2). `film_frames`' probe passes on the demo (identical in two pages).

**Moments.** `assets/html/moments.js` (`examples/moments.html` runs every one), each a pure function of the film's t:
the small exact motions where ONE element keeps its identity while it changes what it means. `choose` (one-frame
press, solid flip, the rest dim to 18 % IN PLACE), `become` (a thing turns into another on one hard frame, holds,
travels to its slot), `demote` (a title steps down into its section's label), `change` (old value held, struck, the new
one in), `slot`/`reel` (the sentence still, the word in its slot cycling), `lead`/`follow` (one word first, the line
forms around it; `x` goes on the whole line), `underline`, `scan` (a constant-speed read; bracketed and named only
after the line passes), `lock`, `lift`/`land`, `type`/`retype`, `list`, `strip`, `carry`. And two built from the
film's own material: **`morph`** — write the product's screen in two states as HTML with `data-k` keys; `snapshot`
both in `filmReady`, `plan(A, B, {at})`, `stage(el, plan)`, then `draw(t, plan)` in seek: leavers dim in place,
survivors travel on one curve, changed text is struck and replaced, newcomers pop (small) or rise (large) — and
**`perform`** — a key word on screen does what it says while it is spoken (`count`, `split`, `join`, `strike`,
`mark`, `rise`, `weigh`), timed by `Moments.wordTime(timeline, word)`. Starting values adapted from video-shotcraft
(NOTICE); judge them on this film's frames.

**Shot moves (product films).** `assets/html/promo.js` (`Promo`; load `moments.js` first) is the shot-level layer
above Moments: `brandInk`, `spotlightHero`, `materialize`, `pushStack`, `circleIris`, `crashZoom`, `cardFlip`, `whip`,
`pageCam` (laid out once at the shot's largest zoom: `await Promo.pageCam.mount(...)` in filmReady, `draw` in seek),
`orbitSlab`, `dealIn`, `flyToSlot`, `marquee`, `collabCursors`, `themeSwitch`, `typeAndFilter`, `toast`, `groupPhoto`,
`logoLockup`, `uiToBrand`. Pure functions of t with tuned defaults (holds, acceleration, landing slots, the rewind
floor); the page draws them in the film's own look. The designer composes a product film's shots from these before
improvising new ones: `references/promo-moves.md` (what each is for, options, pitfalls), `docs/assets/promo_moves.jpg`,
every one running in `examples/promo_gallery.html` (`tests/test_promo_moves.py`).

**Kinetic type and SVG moves (GSAP).** `assets/html/gsapseek.js` drives GSAP 3.15.1 (`assets/html/gsap/`: the pinned
builds of the core, SplitText, DrawSVGPlugin and MorphSVGPlugin, free for commercial use under GSAP's standard licence,
`gsap/LICENSE.md`) from the page's seek. Copy `gsap/` and `gsapseek.js` next to the page; plain `<script>`s, file://
or http:

    window.filmReady = (async () => {
      await GsapSeek.ready();                    // every declared font loaded (split letters are measured), plugins registered
      const film = GsapSeek.film();              // ONE paused timeline; never `await` it (a timeline is a thenable)
      GsapSeek.roll(film, '#code', {at: 0.25, value: '1202'});
      GsapSeek.trace(film, slotRects, {at: 1.6});
      film.fromTo(slotRects, {attr: {'fill-opacity': 0}}, {attr: {'fill-opacity': 1}, duration: 2 / 30,
                  stagger: 0.14, immediateRender: true}, 3.0);              // any GSAP tween, ON the film, at its time
      GsapSeek.assemble(film, '#line', {at: 4.3});
      window.seek = (t) => { GsapSeek.seek(film, t); /* Moments, a stage */ };
    })();

- `assemble(film, el, {at, each 0.032, dur 0.8, rise 115, tilt 7, from})` — a line of type assembles letter by
  letter: each rises out of its line's lower edge (hidden until its own start), tipping up onto its baseline, and
  settles (no overshoot) in the line's KERNED layout (split letters lose their kerning pairs; the helper measures the
  typeset line first and puts each letter back). One line per element (`white-space: nowrap`).
- `roll(film, el, {at, value, from '0000', dur 1.1, each 0.14, turns 0})` — a number rolls to its value digit by
  digit, each column one window tall, landing left to right; tabular lining figures. Give the element a line-height.
  Whole extra `turns` on a big figure cross ~180 px a frame and strobe (pan_speed_qa red): small figures only.
- `trace(film, paths, {at, dur 0.7, each 0.09, to '100%'})` — strokes draw themselves on (DrawSVG) one after another
  and stop at the shape they name (`to` stops a line part-way, at the box it points to).
- `reshape(film, path, to, {at, dur 0.6, shapeIndex 'auto'})` — one shape becomes another (MorphSVG): a mark becomes
  the icon it means. Both drawn in one style; the change is the shape.

The seek rule: GSAP's ticker is switched off when `gsapseek.js` loads, so nothing moves unless a seek moves it; every
tween goes on the film timeline at an absolute time (`GsapSeek.seek` refuses one left outside it, by its target);
`fromTo` with both ends written, never `from` (it reads whatever state the playhead left); no callbacks for state
(seeks suppress them; a per-frame drawing goes in `GsapSeek.draw(film, fn)`); `GsapSeek.seek` returns nothing (the
frame tools await what seek returns, and a paused timeline never resolves). Each moving letter and digit carries the
baseline unlock in its OWN transform, at rest too (on a parent, a letter at rest became a bare translate and later
frames came out a quarter pixel off depending on the first frame the page drew), and transforms stay 2D (`force3D`
off: a 3D letter is its own resampled layer, dropped on its last frame). Measured on a slow letter move (0.46 px a
frame, `tests/test_gsapseek.py`): 0.08 px RMS against its true place with the unlock (Skia's quarter-pixel floor),
0.29 px without it (a whole-pixel staircase). A per-letter split is not judged by `film_copy_qa` (one letter per
element); read the settled line yourself.

**Data, maps and texture (D3, noise) and GSAP plugins.** `assets/html/motionkit.js` (`MotionKit`) wraps the vendored
D3 7.9.2 (`assets/html/d3/`, ISC) and simplex-noise 4.0.3 (`assets/html/simplex-noise/`, MIT) as moves in
explainer.js's style: pure functions of `(t, o)` returning numbers and path data, drawn by the page in the film's look.
Copy `d3/`, `simplex-noise/` and `motionkit.js` next to the page; `<script src="d3/d3.min.js">` then
`<script src="motionkit.js">`. Every one runs in `examples/motion_kit_gallery.html` (overview `docs/assets/motion_kit.jpg`,
`tests/test_motion_kit.py`); options and returns in `references/explainer-moves.md` "Data, maps, texture".

    window.filmReady = (async () => {
      G.land = MotionKit.land(await (await fetch('land110m.geojson')).json());   // once: rewound for d3-geo
      G.band = MotionKit.band(epicentre, 104, 140);                              // once: area-checked, throws if wrong
      const field = await MotionKit.noise(23);                                   // seeded; sample it here, once
    })();
    window.seek = (t) => {
      const c = MotionKit.chart(t, {values, labels, box, times: Explainer.cues(timeline, words)});  // bars on their words
      const g = MotionKit.globe(t, {cx: 1080, cy: 590, r: 400, from, turns: [{at, to: [lon, lat]}], land: G.land,
                                    band: G.band, arcs: [{from: BJ, to: AMS, at}], points: [BJ, AMS]});
      sea.setAttribute('d', g.sphere); landPath.setAttribute('d', g.land); /* ... */
    };

- `chart` — bars rise to their values ending ON the word (never past them), or `kind: 'line'` draws on
  (curveMonotoneX: no overshoot between points; give the path `pathLength="1"`, dasharray `1 1`, dashoffset
  `1 - draw`; clip the area at `clip`). Ticks are d3's nice ticks: lay the axis out once. `trace` — a recorder
  (seismogram, ECG) written at CONSTANT speed by a pen; marks (an arrival) named as the pen passes. `globe` —
  orthographic, clipAngle 90, turns the shorter way to bring a place to the centre, graticule, land, great circles
  drawn on (geoInterpolate), a ring band, points with `visible` (hide their labels with them). `rng(seed)`
  (mulberry32) for any seeded layout. `ease(u)` is the film ease without GSAP.
- D3 is maths only: scales, ticks, shapes, interpolators (`d3.interpolateHcl` for a ramp whose middle must not go
  grey — the gallery's D scene measures it), geo, hierarchy. NEVER `d3-transition`, `d3-timer` or `.transition()`:
  they run on the browser's clock, cannot be seeked, and the frames come out wherever the clock was.
- d3-geo reads a polygon's exterior CLOCKWISE; GeoJSON (Natural Earth) winds the other way, and the globe then fills
  "everything but" the land — the whole sphere turns land. `MotionKit.land` reverses any polygon over a hemisphere.
  A geoCircle ring band has the same trap (a hole wound the wrong way fills the rest of the sphere, a plausible but
  wrong picture): `MotionKit.band` checks its area against the zone's `2π (cos r0 − cos r1)` and throws.
- simplex-noise is an ES module: `MotionKit.noise` loads it by dynamic import, which a file:// page refuses — serve
  over http (film_frames does). Always seeded. LOW AND MID FREQUENCY ONLY: `field(x, y, px)` throws under 60 px
  features (fine grain shimmers under a move and the encoder and reads as generated). Sample once in filmReady into a
  canvas or geometry (a flow field's streamlines); per frame move what was built (a dash offset by t). A procedural
  material is judged on the frame like any picture: a "polished stone" sample read as a contour map and was dropped.
- GSAP plugins: `gsapseek.js`'s `ready()` registers `MotionPathPlugin` and `CustomEase` when their scripts are on the
  page and makes `ease: 'film'` (constant acceleration to 30 %, then constant deceleration to rest; `GsapSeek.FILM`).
  Land big things on it, not on `power3.out` / `expo.out`: a slow tail creeps under a pixel a frame for many frames and
  shimmers (a globe landing on cubic-out read 24 % in `picture_glide_qa`; on 'film', 0.06 px RMS and no creep). Under
  seek, a MotionPath tween writes both ends (`start: 0, end: 0` → `end: 1`, `immediateRender: true`) and the page is
  laid out (not `display: none`) when it is made, since `align` measures the path; a DrawSVG trail with the same
  duration and ease ends exactly at the moving thing (both go by arc length). Flip (fights seeking: it measures layout
  at play time) and Physics2D (just the projectile formula — write it) are not vendored.

## macOS system UI: real, measured (`assets/html/sysui/macos.js`)
A Mac on screen shows macOS as it is, never a desktop drawn by hand (a gradient, a flat placeholder Dock and a toy
window read at once as "nothing like a Mac", 2026-12-03). The module is markup for `Stage3D.screen` (st.laptop's
1512x982) or a full-frame page; every part is a pure function of t:

    python3 scripts/macos_icons.py <film_dir> [--app id=/path/To.app]   // THIS Mac's icons + default wallpaper -> <film_dir>/macos/
                                    // (automatic: every frame tool extracts a page's MacOS.load / UIKit.cursors folder when missing)
    await MacOS.load('macos/');                                          // the real ones by default (false + loud if absent)
    const body = '<div class="note">...</div>';                          // the app's own content: demo content, your CSS
    const html = MacOS.desktop({t, menu: {app: 'Notes', menus: ['File', 'Edit', 'Format', 'View', 'Window', 'Help']},
      dock: {add: ['terminal'], running: ['finder'], launch: {app: 'notes', at: 1.2}, date: {dow: 'Wed', day: 1}},
      windows: [MacOS.window({x: 286, y: 130, w: 900, h: 560, title: 'Weekend plan', buttons: ['compose', 'share'],
                              sidebar: {sections: [{title: 'iCloud', items: [{label: 'Notes', icon: 'folder', selected: true}]}]}, body})]});
    await Stage3D.screen(canvas, html, {size: [1512, 982], css: MacOS.css() + APP_CSS, name: 'mac'});

- Parts: `menuBar`, `dock`, `window` (titled 32 / toolbar 52, traffic lights, optional sidebar, glass toolbar buttons),
  `wallpaper` (this Mac's default, `{src}`, `{css}`), `icon`, `desktop` (`notch: true` only full frame: st.laptop has its own); `dockLayout(o)` gives every tile's box at
  t (to put a character on the Dock, a cursor on an icon); `magnify(n, px)`, `bounce(t, t0)` are the motions.
- States the real one shows, each measured: the Dock's name label (`dock: {label: 'terminal'}`, or uikit's pointer over a
  tile), a held icon darkening (`dock: {pressed: id}`, or uikit's press: the CSS `:active`), the lights' hover glyphs
  (`window({lights: 'hover'})`, or the pointer over them), a dropped menu (`menu: {open: {title: 'File', items: [{label,
  keys: '⇧⌘N', sub, disabled} | {sep: true}], highlight: i}}`; the item under uikit's pointer lights, `.mac-mi[data-i=i]`
  is the click target). `MacOS.opening(t, at)` (a window appearing as its app launches) is APPROXIMATE, and says so: the
  WindowServer animates it outside the window's own pixels, so no window capture sees it. Not drawn: the menu title's
  highlight while its menu is open and the click's blink (not measured).
- REAL ICONS AND WALLPAPER, from this Mac at render time: `scripts/macos_icons.py` draws every app's own icon as the
  Finder and the Dock show it (NSWorkspace, 1024 px), the system's Downloads folder and the Dock's empty Trash, and the
  macOS 27 default wallpaper ("Golden Gate", /System/Library/Wallpapers/.default) into the FILM's folder; `MacOS.load`
  makes them the default: the Dock is macOS 27's default Dock (22 apps, separator, Downloads, Trash; `add` for the
  film's own), the Calendar tile shows the film's day and date as the Dock draws it. They are Apple's artwork: kept out of
  git (`macos/` is ignored), never committed or shipped with the skill. Any remaining licence doubt for a SPECIFIC film
  (a commercial release, say) is asked of the user at intake, never settled by drawing a lookalike instead. Without them
  the module falls back to its drawn LOOKALIKES (`MacOS.APPS`: Files, Browser, ...; a silk-fold wallpaper) LOUDLY: a
  console error and `data-lookalike` in the markup, which stage_contacts_qa reports as red (SCREEN-LOOKALIKE). Your
  product's icon goes in the Dock as `{id, name, src}` at its real artwork.
- Measured (macOS 27 Golden Gate, current Dec 2026), each number's source beside it in the module:
  - window chrome: screencapture -l of AppKit/SwiftUI windows opened on this Mac (macOS 27.0.1), with the AppKit metrics
    themselves (radius 16, title bar 32, toolbar 52, lights 14 pt at a 23 pt pitch centred 16/26 pt in, sidebar 180,
    rows 32, shadow fitted to the captured key window). Re-measure on a new macOS with
    `swiftc -O scripts/sysui_ref_capture.swift -o /tmp/cap && /tmp/cap <out dir>`: it opens two windows of its own over a
    grey backdrop of its own, captures only them, and never activates or types.
  - menu bar and Dock: Apple's newsroom iMac M6 images (2026-10), the screen rescaled to its 2240x1260 points: titles 13
    pt, 21 pt from the edges, 20.5 pt apart; Dock 82 pt tall around a 64 tile (68 pitch, squircle 51.5, end radius 24, 6
    pt above the screen's edge, dot 3.5 pt). The notched laptop's menu bar is 34 (ceil of safeAreaInsets.top, read on a
    notched Mac); default tile 48 (macos-defaults.com), every Dock ratio scales with it; it shrinks to fit like the real one.
  - motion: magnification `1 + (large/tile - 1) cos(pi/2 d/3)` for d pitches from the pointer, measured frame by frame on a
    macOS 26 screen recording (1, 0.87, 0.48, 0.04 at 0-3 pitches); launch bounce a gravity hop of tile/3 every 0.70 s,
    tracked on a recording of a launching app. Magnification is OFF on a default Mac: use it only when the shot is about it.
  - label, press, menus, glyphs (2026-12-03): the Dock label and the press on a macOS 27 screen recording, its scale read
    from its own menu bar (capsule 26 pt, SF 14, tail tip 2 pt above the glass; a held icon x 0.47 in sRGB, on and off in
    one frame); a dropped NSMenu and the hovered lights captured from windows of the capture tool's own (rows 24, 5 in,
    text at 16, highlight #3478F6 r 6, separator 11, shortcut columns, shadow fitted; glyph colours and shapes).
  - Liquid Glass (Dock, label, menu): the backdrop saturated x1.3 (fitted on the iMac image over a light wallpaper and the
    macOS 27 recording over a dark one, rms 6) with a white veil (Dock 0.06, label and menu 0.53), the Dock's 1.3-pt top
    rim and fainter bottom one, no drop shadow (none visible on either); the blur radius (6) is NOT measured: both
    wallpapers are smooth behind the glass. The name label stays through a click while the pointer stays (measured);
    through a launch bounce it was not seen (neither recording shows one under the pointer) and is kept.
- Still drawn here, and said so: the status glyphs and toolbar glyphs (not SF Symbols). Light appearance only. The Apple
  menu is the system font's own glyph (U+F8FF): it draws only where SF is installed (macOS).
- Check it like the user will: render the screen at 1512x982 beside a real reference at the same scale (the window
  beside a capture, the Dock beside Apple's picture) before a film uses it; `tests/test_sysui_macos.py` pins the numbers.

## Drawn figures: people, places, things, one ink (steps 5-7; `assets/html/toon/`, guide `references/toon.md`)
A film acted by ink people is set up by `python3 scripts/toon_new.py <film_dir> [--size WxH] [--from <series folder>]` (its own copy of the kit, a page that runs,
the staging table); `python3 scripts/toon_cast.py <film_dir>` draws its cast and its own things on `design/objects.jpg`. Everything is placed in metres on one stage; size, depth, shadow, haze and light
follow, so any background takes the same figures. Fault check, every frame in seconds: `python3 scripts/toon_qa.py <film_dir>`. Steps, hooves,
bubbles, the air of each place and the named sounds: `python3 scripts/toon_foley.py <film_dir>` (`--list`) writes `audio/sfx.wav`
for `mix.py`; voices, horns, drums and armies are recordings from `soundlib.py fetch`, and without them they are left out and named. Names and options:
`python3 scripts/toon_list.py [name]`.

## Maths that moves (step 6; `assets/html/math.js`)
A derivation is shown as typeset maths that MOVES, never as an image of an equation or Unicode text: the Remotion
tier's MathJax glyph outlines and its tuned moves (`remotion/src/runtime/mathCore.ts`: Write, TransformMatchingTex,
Indicate, the live number), bundled for the page.
1. List every equation in `<film_dir>/math.json`: `{"equations": ["x^2 + 6x + 5 = 0", {"tex": "x", "display": false}]}`.
2. `python3 scripts/mathtex.py <film_dir>` typesets them (offline, deterministic) into `_math/` + `_math/equations.js`
   and removes what the list no longer names; a TeX error stops here with MathJax's own message.
3. In `film.html`: `<script src="_math/equations.js"></script><script src="<skill>/assets/html/math.js"></script>`, then
   ```js
   const D = MathFilm.derivation({forms: [...the TeX...], box: {x, y, w, h}, em: 120,   // frame px
     write: [t0, t1],                                      // seconds: Moments.wordTime(timeline, word)
     steps: [[a1, b1], {at: [a2, b2], match: 'fade'}],     // one per later form
     highlight: {term: 'root', at: [a, b]},                // '*' = the whole last form; swell, pad (em) optional
     live: {term: 'live', from: '0', to: '9.81', at: [a, b]}});
   const L = MathFilm.label('\\frac{b}{2a}', {x, y, em: 56, anchor: 'center'});  // inline TeX at a point (baseline)
   // in window.seek(t), one target (<svg> or <g>) per equation:
   MathFilm.render(svgA, D.at(t), {ink: '#1d1f24', accent: '#d9480f'}); MathFilm.render(gLabel, L.at(t), {...});
   ```
**What travels.** `\class{name}{…}` in two forms is the same term: it travels to its new place even when it changes
order, and when it changes sides of the `=` it lifts over it as one piece. Any other shared mark travels only if it
keeps its reading order; a mark that would pass through others fades out and in. Name every term that should be
seen to move; names nest, the innermost one matches, so `\class{root}{x = \class{half}{-b}…}` lets `half` travel and
`root` be highlighted. `match: 'all'` (every shared mark travels) and `'fade'` (nothing does) per step.
**Layout.** One scale for all forms of a derivation (the widest decides it) and one baseline; `align` 'equals' (the
`=` signs on one vertical when the box allows), 'center' or 'left'. A step whose layout must differ starts a new
derivation (`D.pl[i]` and `D.eqs[i]` are the placements and typeset forms, for a hand-off). `\color{…}` in the TeX
keeps its colour; `accent` is what the timeline picks out.
**State.** `D.at(t)` returns `{draws, frame, tex, emPx}`; `MathFilm.core` has the raw moves (`writeState`,
`transformState`, `indicate`, `placeAll`, `matchGlyphs`, …) for a film that composes its own. The settled frame
between steps is exactly the typeset form, and every frame is a pure function of t.
Time each step to the word that names it, hold each settled form long enough to read twice, and keep about four forms
per derivation. The glyphs sit in a `<g data-math="<tex>">`, so `page_overlap_qa` reads an equation as a line and
reports a label laid over it.

## The short promo, told in type and music (steps 3-7)
**Type and finish that read as a company launch** (measured on the film that won the 2026-11-21 blind round, the
user: "字体大小的设置和排布就很好…有公司发布的感觉"; 1080p, rendered px):
- headline 104-124 px, weight ~740, tracking about -0.04 em, line-height ~0.94; never past ~130 px in a 16:9 product
  film (168 px headlines on a full-bleed colour read as a poster, not a launch);
- the line under it 46 px / 600, or body 32 px / 450: a strong HEAVY-LIGHT contrast, not two weights in the middle;
- an eyebrow above, 26 px / 700, uppercase, tracked +0.03 em, in the brand's deep colour or a muted ink;
- section titles 60-64 px; brand lines 34-40 px; machine labels in mono 22-28 px;
- the eyebrow, headline and deck sit as ONE left-aligned block (left margin ~120 px), or as a column beside the
  product (left picture, right type), with a lot of space around it; never centred stacks on every beat;
- the stage is the product's own ground (an app's paper white -> a slightly darker tint, top to bottom) with one soft
  key light and soft, colour-tinted shadows under the UI; film grain (film_deliver adds it) and a faint vignette; the
  brand colour as a signal, a few % of the frame.
`script.json` lines are what the viewer READS (type beats) and `{"id", "text": "", "show": s}` picture beats. Then
First the music: `python3 scripts/soundlib.py music --mood "<the film's tone>" --fits "<the product or subject>" --film <film_dir>`
ranks the library's tracks (tags, tempo; a track another film already uses ranks lower and says which); pick by the
film's tone and say why in NOTES.md. A track with no bpm has no steady beat to cut on: a bed for a narrated film, not
for a type clock. Then
`python3 scripts/type_clock.py <film_dir> --seconds 30 --bpm <the track's bpm>` writes `timeline.json` with `"clock": "type"`
(every line long enough to read, every cut on a whole beat; a line over a picture that must be read gives `show` and
gets the longer time; the length is a target, up to 15 % over before it refuses with how much to cut);
`python3 scripts/soundlib.py fit <track id> <film_dir>` writes `audio/music.wav` on that clock (its first downbeat on
t=0, cut to length, credits beside it; `score.py --bpm B --seconds S audio/score.wav` when no library track fits);
`python3 scripts/sfx.py --cues audio/cues.json --seconds S --out audio/sfx.wav --library` (recorded takes);
`python3 scripts/mix.py --music audio/music.wav [--sfx audio/sfx.wav] --out audio/mix.wav` masters it with no voice.
film_qc skips the voice check on a type clock.

## Operating steps: a real recording (step 6; `scripts/app_record.py`, `assets/html/screenrec.js`)
Only for a film that TEACHES operating a desktop app (the steps a viewer will repeat). A film that shows a product
uses its screenshots and captures; a terminal program is `term_capture.py`; a web page in motion is `promo_record.py`.
1. Write the steps (`steps.json`, format in `app_record.py`'s header): the app, its window size, then `click` (window
   points) / `click_text` (the words on screen) / `menu` (a path, clicked item by item) / `type` / `key` / `drag` /
   `wait`, each with an optional `label` (what the narration calls it). Prepare the app's document first (demo
   content only, declared in `copy_ok.json` as `demo`), and close anything private on screen: an app's start gallery
   (Excel's lists the user's recent files) is not the document: open the document, and take a still by the window
   whose title is the document's name, never "the app's biggest window".
2. A recording drives the real mouse: ask the user to leave the desktop free for the take's length plus a minute, and
   never run it while they use the machine (it stops, nothing sent, when the app is not in front).
   `python3 scripts/app_record.py <film_dir> steps.json --name rec`, outside Claude Code's command sandbox (inside it
   the app's windows are invisible to Accessibility). It needs macOS Screen Recording and Accessibility for the terminal, and stops with where to turn them on if either is missing (ask the user; never imitate the app
   instead). The real cursor is moved at a human pace by `app_drive.swift`; the window is recorded at its own pixels
   into `clips/rec/` (rec.mp4, frames/, rec.json with every action's time and place).
   While the user is at the Mac, never drive it; either way below gives the same `clips/rec/`:
   - The user records the take: `python3 scripts/app_guided.py plan <film_dir> steps.json --name rec` writes
     `clips/rec/shot_card.md` (prep, Cmd+Shift+5 settings, each step with where and how long to hold) for them to
     follow; then `python3 scripts/app_guided.py ingest <film_dir> steps.json "<their .mov>" --name rec` crops the
     window, trims, writes rec.mp4 at 30 fps, frames/, poster.png and rec.json with every step found in the footage
     (or stops, exit 2, naming the step it cannot find: re-take, never a guessed time). No `menu` steps (use the key).
   - The user approves a time and leaves: give them `sleep 1200; caffeinate -d -i python3 <skill>/scripts/app_record.py
     <film_dir> steps.json --name rec --unattended 10` to run in their own Terminal. It refuses unless the Mac has been
     untouched 10 min, and stops (exit 3, recorder stopped, partial file deleted) the moment anyone touches it.
3. In `film.html`: `<div id="rec"><img><svg></svg></div>` and `<script src="<skill>/assets/html/screenrec.js">`, then
   ```js
   const E = ScreenRec.edit(REC /* clips/rec/rec.json */, {base: 'clips/rec/frames/', box: {x, y, w},  // frame px
     start, end, anchors: [{action: 2, at: Moments.wordTime(timeline, '图表')}, ...],
     zoom: [{at: 3, z: 1}, {at: 5, z: 1.6}], maxSpeed: 3});
   // in window.seek(t): return ScreenRec.draw(document.getElementById('rec'), E.at(t), {accent});
   ```
   Each anchored action lands on its word: the recording plays its result at real speed, then holds until the voice
   reaches the next action, or runs up to `maxSpeed` when the voice is quicker (beyond that it is refused, with the
   time it would need). The close-up follows the anchored actions (the Remotion tier's `focusTrack`, refused when it
   would whip) and is refused past the recording's own pixels; a ring marks each anchored click.
Check the click rings against the frames once (the log is aligned to the video by the picture's own changes).
4. Sound: `python3 scripts/screenrec_cues.py <film_dir> --until <the take's usable end> --skip <actions before the
   film>` puts a click on every click and a key on every keystroke at the second the edit plays it, then
   `sfx.py --cues audio/cues.json --seconds <duration> --out audio/sfx.wav --library` (recorded clicks and keys:
   `soundlib.py fetch` once) and `mix.py --voice … --sfx …`.

Set the take up so the film can teach from it (a fresh review of the first Numbers cut, 2026-11-25, found each of
these missing):
- A window tall enough that nothing the steps create makes the app scroll by itself (a chart inserted under a table
  scrolled the sheet; its sticky header then hid a row for half the film, and later points in window coordinates
  missed). Start the sheet at its top.
- Start from the state the viewer is in: a sidebar or panel the film teaches opening starts closed (Format), and every
  control the voice names is clicked on screen, never already open or already selected (a click on the active 2D tab
  showed nothing).
- Type what the viewer must read slowly (`"cps": 4` for a value) and wait about 0.6 s after a double-click before
  typing and before a Return, so the ring, the keycap and the result each have their moment.
- End on a clean state: deselect, so the last frames (and an end card made from them) show the result, not a
  stray selection and a parked cursor.
- Say every step the picture shows (a drag of the new chart played in silence and read as a mistake).
- Show what a recording cannot: `E.keys(t)` keycaps (a held Shift, Return) and a halo on `E.cursor(t)` (the real
  pointer is small at film scale); a tutorial ends on a card with the result and its numbered, labelled steps.

What the first real tutorial (Numbers 14.5, 2026-11-25) taught:
- Record a tutorial with `"capture": "avfoundation"` (ffmpeg, a steady 30 fps, the region cropped after): the default
  screencapture writes a frame only when something redraws, so the pointer froze on the Chart button while the open
  popover held the window still, and the click on the popover showed with no pointer at it. screencapture also always
  draws the pointer (-C or not).
- Rehearse first, in the real app, step by step with a capture after each (`screencapture -l<window id>` sees a window
  on another Space without switching to it); then reset the document by script and record the whole take.
- Run outside Claude Code's command sandbox, and only while the user is away (the system idle time, `ioreg -c
  IOHIDSystem` HIDIdleTime): the recording drives the real mouse and keyboard.
- Numbers ignores a synthetic drag-SELECT (a drag over cells selects only the last one), while dragging an object
  works: select a range with a click and `"mods": "shift"` on the last cell, and say Shift-click in the voice (the
  viewer cannot see a held key). A click on an already-selected cell then a drag MOVES its contents.
- An app may scroll by itself (inserting a chart scrolled the sheet 40 pt): later points in window coordinates then
  miss. `{"scroll": 10}` brings the view back before them.
- The automatic sync can be wrong on a take full of cursor motion (+1.10 s at 12 % agreement): measure two or three
  unmistakable events on the frames (a popover appearing, a bar changing) and set the offset by hand.
- screencapture can stop writing frames after a still stretch and only add the last one at the end (the Numbers take
  froze from its 4.5 s wait to the end): end the edit at the last good frame (`rec.n`), and keep waits short.

## Launch and product films (step 6)
A starting point measured on 20 official launch films (`references/craft-standard.md` "A product film",
`references/launch-film-study.md`); the WorkBuddy blind rounds (2026-11-16/17) chose the film that followed it:
- the real product is the hero, at size: its real screens fill most of the frame (about 55 % of the width or more), or
  a crop pushes onto the exact component the voice names, within the screenshot's pixel density, when the screen reads
  at that size; when it cannot (its pixels are too few), the UI is drawn simplified from it, honest: its layout, colours
  and sourced words; the demo world inside it (another app's inbox, a slide, a file list) as plausible generic demo
  content declared `demo` in copy_ok.json, on every screen and at every size (a demo value set inside real material,
  a chart's number on a real slide, keeps every statement of that material true): never grey bars or empty blocks standing
  in for it (they read as a wireframe, the user 2026-11-18, and as a screen with nothing on it, 2026-11-26); text too
  small to read is still drawn as text, which reads as texture. `placeholders` in film_qc (`placeholder_qa.py`) is red
  on a screen of empty bars or blocks;
- one hero object persists: the product's window stays, and the beats are its states, not new scenes;
- type rides with the product: one short display line beside or over the real screen, on the product's own ground
  (the problem, the promise, the payoff), the key word in the brand accent; a type card that leaves the product for a
  flat brand-colour fill lost the 2026-11-21 blind round to a film that stayed in the real UI;
- the brand early (the real logo within ~10 s) and a closing lockup (mark + line);
- one small celebration (a task completing) and a quick rhythm: few shots hold still past 1 s.

## Sound (step 7)
- Score: `python3 scripts/score.py --bpm 112 --seconds S [--climax T] score.wav` (a generated score on a beat grid).
- SFX: `python3 scripts/sfx.py --cues cues.json --seconds S --out sfx.wav [--library]`, cues `[{"t": s, "cue": name, "gain": 0..1}]`
  from 14 synthesised, deterministic sounds (`sfx.py --list`: click, key, tick, focus, whoosh, pop, riser, impact,
  sparkle, strike, chime, swell, settle, reveal); recorded takes in `assets/sfx/kenney/` (click, select, drop, glass:
  UI-game timbres; a product film prefers real-world foley, `promo-shotcraft.md` §4). `--library` plays recorded
  Kenney takes (CC0; `python3 scripts/soundlib.py fetch` once into `~/.topic-to-video/sound/`, licence records beside
  them; level-matched to the synthesised cue's peak, rotated) for click (a mouse press + release), key, tick, pop and
  chime, and synthesises the rest; the sounds used go to `<out>.credits.json` (`soundlib.py credits <film_dir> --write`
  puts them in NOTES.md). A recorded tutorial always uses it (the user preferred the recorded clicks and keys on the
  Numbers tutorial, 2026-12-01); other films' SFX stay synthesised unless asked.
- Mix: `python3 scripts/mix.py --voice audio/voice.wav --music audio/score.wav --sfx audio/sfx.wav --out audio/mix.wav`
  (`--music` only when the user asked for music under a narrated film; else voice + SFX).
  The music follows the voice: 20 dB under it while it speaks (`--under`; WCAG 1.4.7's floor, mixers use 18-24),
  8 dB up between lines (`--lift`, never above 6 dB under the voice), down before each line starts; SFX high-passed;
  the music's 1-4 kHz band (where consonants live) is ducked further while the voice speaks, until it too sits 20 dB
  under the voice's (`--band-deep 9`: broadband 20 dB had left only 14 dB there; the duck lifted it to 19 with the
  music overall 0.2 dB lower); mastered by a linear gain and a 4x-oversampled true-peak limiter to -14 LUFS, true
  peak <= -2 dBTP (loudnorm's second pass fell back to dynamic gain and landed a ZH mix at -15.1). It prints the
  separations it reached and exits 1 when a tenth of the speech has less than 17 dB broadband or 15 dB in 1-4 kHz; a
  max short-term loudness over the programme + 5 LU (EBU R128 s1: a hit that jumps out) is noted. Never a fixed music gain under a sidechain: one sat the score 2 dB under
  the words. film_qc's `mix` check holds a film with a music stem in `audio/` (score*, music*, bgm*, bed*) to the mix
  this script made and measured (`audio/mix.mix.json`).

## Rendering and delivery (steps 6 and 8)
- Frames: `python3 scripts/film_frames.py <film_dir> [--from A --to B] [--workers 4] [--probe 6]` -> `work/frames/`
  (`--from`/`--to` are FRAME numbers, seconds x fps — a fractional value is refused as seconds; every frame written; refuses canvas text drawn before its font loaded; the probe compares K moments in two fresh
  pages); `--at T1,T2,...` renders only those seconds (one page, no probe), to look at.
- The render ledger: film_frames, animatic, blender_clip and `workshop.py clip` each append their run to
  `<film_dir>/_renders.jsonl` (`scripts/render_ledger.py`: tool, frames rendered, size, purpose, time). film_frames
  prints the running total against the film's frames when it finishes, and `film_status.py` shows it by stage (design,
  animatic, build after the last animatic run), flagging the build past ~1.5x the film's frames and any full-film
  render before the animatic was approved. It reports; it never refuses a render. A film page MUST draw canvas text only after `await document.fonts.load(...)` (in `filmReady`), and mark its
  caption element `data-caption` (the cover hides it). It sets `window.filmShots = [{id, start, end}, ...]` (seconds)
  from the table its seek reads: film_qc's shot plan check holds it to shot_plan.json within a frame (red when it is
  missing), and `film_frames.py --at` labels its sheet from it. A vertical page declares its size in its `<head>`:
  `<meta name="film-size" content="1080x1920">`; without it the page is opened at 1920x1080 and a 9:16 film is
  captured as its top half.
- **A second aspect** (ANY other frame size of a film: 9:16 or 3:4 or 4:5 from landscape, square, landscape from a
  vertical film, a feed post of it): the page RE-COMPOSED for the new frame, never one size's picture scaled into
  another with blur or a flat ground around it (the user, 2026-12-12, on the Gemini 4 TikTok post: a 1080x508 band —
  "缩小16:9，然后其余空着 … 这是不行的"; then "其余的size也都是同理，不只是16:9 9:16"). Copy `film.html` to e.g.
  `film_9x16.html` / `film_1x1.html` with its film-size, same clock, captures, voice and moments; then re-think each
  shot for the shape — what this moment must show, how large, in what order: a row
  may become a column (or a column a row, going wider), side by side may become over and under, type beside a
  picture may go under it, a pan may become a travel, a world with depth may get the room it lacked — or none of
  these; judge each shot. The frame's
  text-safe area, on a full-screen vertical film: x 120-900, y 240-1260 of 1080x1920; the feed's own description, buttons
  and tabs cover the rest (`caption_spots.FEED_SAFE`, with its source; `animatic.py` is red on a caption outside it).
  Readable text and the caption home stay inside it; picture fills the whole frame, the world itself doing something below the text zone, never empty ground.
  Captures grow up to 1:1 of their pixels (a phone shows 1080 px across). Look as a sequence (`film_frames.py --page
  film_9x16.html --at …`), render with `--page`, encode with the landscape final's audio track (same clock), and judge
  the captions with `caption_size_qa.py <mp4> --page <film_dir>/film_9x16.html` (it reads the page's caption box; a
  vertical film is measured against its width). First done on the Gemini 4 explainer (2026-12-12).
- `python3 scripts/film_deliver.py <film_dir> --encode [--grain 3]`: the frames + `audio/mix.wav` -> `final.mp4`
  (CRF 17, aq-mode 3, a fine temporal luma grain against banding; the delivered true peak measured and, when the AAC
  encode put it over the mix's ceiling, the mix limited by the overshoot and the audio alone re-encoded once), `final.srt` (the captions the page's
  `data-caption` element shows; without one, the classic chunker on the timeline's words), `out.cover.png` (the final film's first hero shot, captions hidden), and the copy to
  the Desktop (`--no-copy` to skip, `--copy-to FOLDER` for another place). What it encodes and hands over is what is on disk now:
  frames of a changed page are drawn again, a mix of an earlier voice or a film older than its sources is refused.

## Checks (step 8)
`python3 scripts/film_qc.py <film_dir>` (each check's own doc in `references/pipeline-scripts.md`): flash, rewind (against `_plan.json`'s cuts), picture glide, empty frames,
shake, overlaps (`page_overlap_qa`: words or controls colliding on `film.html` over time, judged per line
fragment; mark a deliberate stack `data-overlap-ok`) and caption size (`caption_size_qa`: the burned caption line ≥ 4.6 % of the frame height in glyph ink, i.e. a
~54-56 px font at 1080p) on `final.mp4`; exit 1 on any red. Glide, shake and pan speed print LOOK, never red: they are
craft findings to judge on the frames (`film_qc.LOOK` says why); so does `soft` (`surface_qa.py --film`: shots with no
detail at their finest size, opened at 100 %). `_plan.json` is written by `film_frames.py` (`scripts/film_plan.py
<film_dir>` writes it alone): `{"video": "final.mp4", "fps": 30, "frames": N, "cuts": [...], "segments": [{"id", "start", "end",
"kind": "shot"|"loop"}]}`, every number a FRAME, the cuts taken from the page's `window.filmShots` (a cut inside a shot:
`window.filmCuts = [seconds]`), so they fall where the page switches (a plan that rounded differently put a cut one
frame off and rewind_qa reported a replay; one in seconds left a third of the checks blind and green). picture_glide_qa judges a tile only in the directions its texture pins
down above the grain, so a sky or light whose colours change with nothing moving, a smooth ramp and a beam or band no
longer read as steps (the v4.0.0 sky film's s02, s11 and s19, 2026-12-02); a shot whose only texture is such ground
reads "too little texture" or "nothing moving", which is not a pass by eye. Still open (open-work.md): a tilt under a
recomputed sky (the 2026-11-16 sky film's opening, 0.128) and a slow push with captions changing (the diamond film,
0.120) can read as steps; prove such a red on its frames. A turning object that repeats by design, or one whole cycle shown on purpose (a
heartbeat that ends where it began), is marked `"kind": "loop"` on its shot in `shot_plan.json` (the plan carries it over), with
the seam proved (the wrap frame differs no more than consecutive frames).
Content moving over much of the frame under a camera move (tops spinning, films playing in windows, a line being typed)
reads as stepping: MRI s13 0.126 px, topic-to-video s04 0.134 and s08 0.400 (2026-11-19); the two topic-to-video
shots passed with their content frozen (0.059 / 0.094), MRI s13 split into its stretches (0.101). A field fitted more robustly did not separate them (s13 rose to 0.285), so prove such a red the
documented way: the same move with the content held, recorded in `NOTES.md`. The delivery grain lifts the reading too
(the same frames encoded without grain: Shenzhen s04 0.140 -> 0.073, MRI s13 0.126 -> 0.107, topic-to-video s04 0.134
-> 0.105), and so does a 3D stage's own per-frame noise (dither, particles); reading the raw frames instead was mixed
across six films (some reds gone, one new), so it was not kept. A glide control is therefore encoded WITHOUT grain.
Re-calibrating this check on a labelled corpus of stepping and gliding shots is open work.
picture_glide_qa is slow when several films render at once; on a busy machine run it per shot (`--clip --from --to`).
**Before the film is assembled**, a builder checks its own shots: `film_qc.py <film_dir> --frames A-B` encodes frames
A..B-1 of `work/frames` as the film will be (into `work/qc_A-B/`, the plan and shot plan cut to that stretch) and runs
every check that can judge a stretch; the page checks step through those seconds only (`--frames` on
page_overlap_qa, film_copy_qa, stage_contacts_qa). Repetition, mix and the shot plan wait for the whole film, which
is still checked once at the end (a stretch is encoded on its own, so a borderline glide reading can differ a little).
Also in film_qc: edge cuts in `overlaps` (a readable line held across the frame's edge; `data-bleed-ok` for deliberate
bleed type), pictures (`picture_legibility_qa`: a picture or stage panel on screen that shows almost nothing, a black or
white block; `data-blank-ok` / `userData.blankOk` for an intended blank), copy (every word shown sourced or in `copy_ok.json` with a reason), contacts (stage3d: nothing inside
anything, no coplanar stacks), pan speed (no whip over 48 px/frame), repetition (advisory: one staging as the film's
device), banding (CAMBI > 5 on a shot: encode with the grain finish), shot plan and seams (a plain cross-dissolve
passed off as a planned seam fails). An advisory finding prints as WARN; a check this machine cannot run prints
WARN (not measured), never OK.

## Why these rules (the incidents behind SKILL.md)
- Style frames must differ as looks: the first end-to-end run (2026-11-16) offered one picture with three borders.
- Non-interactive runs still compare frames: two runs of the same sky request chose very different looks; the one
  that skipped the frames chose without ever comparing.
- Every drawn thing is correct: a Memphis film drew the physics model's two body halves as two cats' worth of legs.
- Fit beats habit: a blueprint cat film was well made and still the wrong look for a cat's playful physics (the user).
