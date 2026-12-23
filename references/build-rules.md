# Build rules — the detail behind the short instructions

SKILL.md and `agents/film-designer.md` say what to decide; this file holds how, by part. Read the part a task needs
(`python3 scripts/doc_section.py references/build-rules.md --toc`), never the whole. The passages were moved here
unchanged from those two files on 2026-12-22, when they had grown to 16,700 words of rules and incidents and the
judgement was drowning in them (models follow fewer of their instructions as the count grows: Jaroslawicz et al.,
arXiv 2507.11538). A passage that names a film records why the rule exists.

## Screens, devices and the product's UI
**Devices come from the kit** (`st.phone`, `st.tablet`, `st.laptop`), never made of boxes or a 2D outline (they read as
fake, Grok Bot 2026-11-18), each showing the layout made FOR it (another screen only whole, letterboxed, never cropped);
**a product's own screens are the REAL screens** when the film has them (a 2x capture, the user's screenshots): placed
as pictures and made readable by the CAMERA (push in, crop onto the component, within the picture's pixels), never
redrawn, and never edited into a state nobody captured (a highlight moved to another option, a header over an answer
from another run): a state the film needs is CAPTURED, and a wait and its result come from ONE run (Gemini 4,
2026-12-11; a signed-in web app: toolbox "A signed-in web app"); an app screen is rebuilt as HTML (`Stage3D.screen`: the browser lays it out and the checks look inside it)
only where its elements must MOVE (a morph, a press, rows landing) or no screenshot exists, built from a real reference
in the film folder (an official screenshot, measured), never from memory, and **at the real screen's proportions**:
every text and box keeps its measured ratio to the rest of that screen, and the whole screen is scaled as ONE object.
Never enlarge one element's text to make it readable (a WorkBuddy promo, 2026-11-21: the typed prompt set at 92 px in an
input box whose placeholder was 34 px read as fake at once: "the typed text is so big"; the shotcraft film beside it kept the real
screen and moved the camera in, and won); a terminal program
is CAPTURED (`scripts/term_capture.py`, drawn by `Stage3D.terminal`: an imitated Claude Code read as fake, job-hunt
2026-11-19); a desktop app's OPERATING STEPS (a tutorial: the
clicks, menus and typing a viewer will repeat) are RECORDED from the real app (`scripts/app_record.py` + the page's
`assets/html/screenrec.js`, toolbox "Operating steps"; while the user is at the Mac, they record it from a shot card,
`scripts/app_guided.py` plan/ingest, or approve a time away, `app_record.py --unattended N`), never rebuilt, and only then: what a product looks like or
made stays its screenshots (the user, 2026-11-24); a caret is `Stage3D.caret` (one inside the line box made lines jump at each blink); a row of
categories, roles or steps carries one icon each, of one family (`references/icons.md`, Lucide); cards are
`st.card` with the picture's own corners; a mark that frames an object follows its tilt (`st.quad` + `Stage3D.brackets`). All in the toolbox,
"Devices, app screens, cards, marks". Create stages with `pixelRatio: 2`
(supersampled; the default read as low resolution) and no `dof` near words or marks (its few-tap blur ghosts them).

## Engines, stages and photoreal shots
**Which 3D engine is decided per shot** (`references/3d-engines.md`: the boundary, measured on one scanner rendered
every way). An object or device comes from a real model first (CAD, a CC0 museum or agency model), else is modelled
in Blender to the standard there, with a named finish per part; an opaque one that moves with
the voice or carries words is rendered on the page's stage at its ceiling — `hdri()`, `areaLight()`, `passes: 64`,
AgX, the model by `blender_clip.py --glb --ao` (within ~10 % of Cycles at ~1/100 of the time); a hero whose look IS
light transport (glass through glass, caustics, subsurface, volumes, simulation) is a Cycles clip under
`kit.studio.product_light` placed as frames. Both lit by the same HDRI. A film that stages every
screen as a tilted panel on a dark floor turns into a visible device (rejected on Grok Bot twice, 2026-11-12 and
-17); alternate grounds (light UI shots, dark 3D shots) for rhythm. Commands in the toolbox. Pieces made elsewhere (a
Blender clip, a library shot rendered through the workshop) are placed as frames the page draws by frame number.
**A 3D shot meant to read as filmed** (weather, a vehicle, a generic world, terrain rebuilt from real data such as a
DEM, called a reconstruction where a viewer could take it for footage; never a stand-in for a real place's own
pictures: `"look": "photoreal"` in its
`shot_plan.json` entry) gets a `cine` spec before it is modelled (real reference photos, true scale, lens and shutter,
light ratios and colour temperatures, a near/mid/far detail inventory, wear, variation, optics) and is judged on 2-3
stills by `agents/realism-judge.md`, blind and fresh, before its clip is rendered once; at most 3 rounds, each in
`design/realism/<shot>.json` (`references/3d-engines.md`, "Photoreal shots": the engine alone was never enough).
Lit displays and night scenes can take the stage's lens finish (`st.finish`: bloom only from emitters, never over a picture or text; one grade per film), and a real place or object a legal scan exists for can be a Gaussian splat (`st.splat`).

**The kit, where the look calls for it** (commands in the toolbox): light and material from the Remotion runtime;
real 3D from Blender (`scripts/blender_clip.py`) for what 3D physicality IS the content of — a real object, a
material, optics, physics, a device (the product's real screen on a lit MacBook); the library's 227 shots and its
objects as parts inside a film's own workshop shot, rendered in the film's look (a FULL palette file; on a light
look, render one frame of it and read every word, since some library shots hard-code light ink); real images (`imagefetch`:
Commons or NASA, `--candidates` to look before `--pick`; a crop of one is declared in `images_ok.json` so its credit
carries over, and `film_qc` holds every picture the page names to a record); a real photo moved in 3D by its own
depth, sharp, refused past its pixels or a smeared edge (`photo_depth.py` + `assets/html/depthphoto.js`); real b-roll
footage as an accent (`broll.py`: a named subject from Commons only, a generic scene from Mixkit, else generated + depth); real geography (`scripts/geo.py`:
places, Natural Earth borders and coasts, OpenStreetMap streets and water, drawn with `assets/html/geo.js`, credited), page
captures, generated atmosphere (`imagegen --prompt`, never a fact); icons; CJK caption breaks; typeset maths that
moves (`assets/html/math.js`: a derivation written on and carried form to form, toolbox "Maths that moves").

## A launch or product film
**A launch or product film** usually works best with the real product as the hero at size (its real screens large,
or a crop onto the component the voice names, where they READ at that size; where they do not, a phone screenshot or
a small dialog on a big desktop, draw the UI simplified and honest: the real layout and colours, the product's own
words verbatim from the sources; a device with no official screenshot (the desktop app) takes the layout of the
closest one (the iPad app), never an invented one). The DEMO WORLD inside a screen (a fictional company's inbox, a slide
title, a file name, a terminal command) is written as plausible, generic demo content — Acme-style names, never a
statistic or a claim about the real product — and each string is declared in `copy_ok.json` with the reason `demo`;
every screen with real content, never grey bars or empty blocks standing in for it at any size (they read as a
wireframe or an empty screen; text too small to read is still drawn as text; `placeholders` in film_qc), its own characters acting the steps out when it has any, one persistent hero object, short type beats between product beats,
the real logo early and a closing lockup, one small celebration, and a quick rhythm (the full grammar and its
evidence in the toolbox). Before building one, write `<film_dir>/shot_plan.json` (features → shots, each shot's
job, technique and seam, the motion voice, the signature idea; format in `scripts/shot_plan_qa.py`) and pass
`python3 scripts/shot_plan_qa.py <film_dir>`; `film_qc` then holds the film to it (`seam_qa`: a seam planned as hidden
must not be a bare swap; build the seam the plan names, never a generic cross-dissolve to pass it: a dissolve
between two viewpoints of the same characters double-exposes them (Grok Bot 2026-11-18: two approval cards and two
Bots at once). Where the same subject carries across, plan a `match` cut; between two framings of one world, a
straight `cut` inside one `sequence`). An explainer may write one too, and gets the same checks. What lifts one from correct to crafted — the UI
as physical objects in a lit space, the look grown from the product's own design system, each technique the star
once, a focused opening climbing to the close, designed holds, no bare cuts, demos as causal chains — is
`references/promo-shotcraft.md`; read it before building one. Its moves are CODE in `assets/html/moments.js`
(tuned values, tested; toolbox "Moments"): a UI micro-move (a press, a slot, a morph) uses them, since one rewritten
from its description loses its tuning; a signature or hero moment is drawn from the subject first.

## The short promo and the first-time viewer
**The short promo (no voice).** Same steps, a different clock: the content is understood as for any film (step 2),
the script (step 3) is what the viewer READS — a few short lines (the promise, the proof, the payoff; one idea each,
the product's real feature names; a picture beat `{"text": "", "show": s}` states in a `job` field what it shows and why
it needs the time — never added to reach a length: the 4 s uncaptioned stretch of slide-maker v3 was filler) — and
step 4 is replaced by `scripts/type_clock.py` (every line long enough to read,
every cut on the music's beat; the length is a target: up to 15 % longer rather than a read cut short — a line whose
picture must also be read, an approval card or a run of looks, carries `show` for the picture's time; the user,
2026-12-10, on a 45 s cut whose late shots ran 2.3 s: "no need to lock it, some flexibility is fine") and the score
on the same grid. **The product stays on screen**: the
film is one world, the product's own (its real screens, its app background and chrome, its type), lit softly, the
camera moving THROUGH the real screens (pull back to reveal, push onto the component, parallax layers, a scan that
reads it); the lines ride ON that stage (beside or over the product, in its own type, entering with a designed move:
`slot`, `lead`, `perform`, `blurSlide`), never on a separate card that leaves the product, and never a subtitle strip.
The brand colour is a SIGNAL (the scan line, a bracket, a ring, the mark: a few % of the frame), not a ground to fill
the frame with. A blind round (2026-11-21) settled it: a cut that alternated flat brand-green type cards with redrawn UI
lost to one that never left the real product ("stays in the real UI", "overall look"). The clever moments act on the
real UI, the logo comes early and the lockup holds >= 1 s. **Its UI moves come from the tuned shot moves** in
`assets/html/promo.js` (openings, transitions, camera, batches, interactions, closes; catalogue
`references/promo-moves.md`, overview `docs/assets/promo_moves.jpg`), in the film's own look; its signature and hero moments come from the product itself. Type sizes, layout and finish that read as a company launch (headline ~104-124 px, a
heavy/light pair, an eyebrow, one left-aligned block) and the commands: toolbox, "The short promo".
**What a product film must do for a first-time viewer** (a head-to-head, 2026-12-09: three blind judges preferred this
skill's slide-maker promo 3-0 for its real proof, and all three docked it for the opening): the first 3 s name the
product and its one-line promise in its own words, then show; each read line is ONE headline that appears whole at one
fixed place (a word-by-word reveal costs every beat its reading time); a process the viewer must trust is drawn as the
product's own checklist (Outline ✓ · Design ✓ · Build after you approve) rather than as thumbnails; every claim on screen
pays off on screen (a typed "make it 10 slides" shows the ten slides); and everything is judged where the film plays
(`playback` in the content plan: a README autoplays muted ~800 px wide, a feed on a phone): what cannot be read there
is texture, never information. Three more from the second head-to-head (Excalidraw, won 3-0, 2026-12-09): nothing
that carries the beat is cut by the frame edge (a shape, a cursor's name, a panel that slides in over a shape); a
group beat (people drawing together) is framed close enough that its names read; the close holds ≥3 s with the URL or
install line, the licence and the brand, the film's last word.

## Objects: real references, metaphor objects, physics
Every drawn object is checked against its real reference before it is drawn (`references/object-authoring.md`).
The film's recurring objects (the ship, the device, the machine, the character) are made FIRST: a real model first
(the user's CAD, a CC0 museum or agency model: `references/3d-engines.md`), else modelled from real plans and photos
in Blender to its standard, the stage's kit for devices; and listed in `shot_plan.json` `objects`:
`[{"name", "reference": "<real photo/plan in the film folder>", "render": "<the model at a comparable angle>"}]`.
`animatic.py` refuses a plan without them and sets each reference beside its render in `design/objects.jpg`, which
the user sees with the keyframes. Make that sheet BEFORE the keyframes are judged: fetch each reference first (a file
named `TO_FETCH_...` is not a reference: the rail bench modelled its rail and clips from memory, 2026-12-19), list its
parts beside it, build the hero to it, render it at the reference's angle, then `python3 scripts/animatic.py
<film_dir> --objects` (the sheet alone; exit 1 while a reference or render is missing). It goes to the keyframe
reviewer with `design/keyframes.jpg`. A film with no recurring object says why in `"objects_note"`.
**When Commons has no reference** (no results, or `cirrussearch-too-busy`: imagefetch retries it and exits 2,
which is a failed request, never a finding), go down this order, never to memory: (1) imagefetch again —
`--candidates 8` to see what is there, a plainer query or fewer `--require` terms, re-run after a busy refusal;
(2) the other free sources the scripts support — `--source nasa`, `asset_fetch.py` (`nasa-image`, `smithsonian`
and `nasa-3d` models, which are their own reference); (3) a reference READ, not shipped: the manufacturer's public
product page or datasheet, or a patent's drawing sheet (Google Patents), captured into the film folder with
`scripts/capture_page.py <url> --name <obj>_ref --out <film_dir>/refs` and its text with `sources.py fetch` —
studied for shape, parts and proportions, never placed in the film. Nothing found: the object stays out of
`objects`, `"objects_note"` names it UNVERIFIED with what was searched and what it was modelled from, and the
first line of your report says so, for the user to hear at the keyframes.
**A metaphor object** stands in for an abstract mechanism (movable type for an LLM's tokens, a postal sorting room for
routing). Its `reference` is the real object it borrows, and it is built correct as THAT object; what changes is the
`physics`: it lists what the MECHANISM really does (its steps, counts and order, from the sources), with `basis` the
source, and the metaphor shows only that, never a behaviour of the borrowed object the mechanism lacks.
A shot meant to read as filmed carries `"look": "photoreal"` and its `cine` spec in `shots` (`references/3d-engines.md`,
"Photoreal shots"), written from real reference photos before it is modelled.
Every physical process the film shows (water flooding a hull, light refracting, heat flowing, a gear train turning)
is written down before it is animated, in `shot_plan.json` `physics`: `[{"phenomenon", "behaviour", "basis",
"shots"}]`. `behaviour` says how it really happens: the direction it moves, what drives it, its levels and rates,
the order of its stages, and what it never does (water never rises above the sea that drives it; a free surface stays
level in the world while the hull tilts). `basis` is the source passage (`source_id#quote`) or the first principle.
Every shot in `shots` is built to that line and checked against it. A film with none says so in `"physics_note"`.
A simulation that fails to show the phenomenon its line claims is missing physics, not honest: add the missing term from
the sources, or show the real phenomenon (a real photograph, credited); never ship a picture that contradicts its narration.
Where the brief gives the stages of a process (times, levels, the moment a threshold is crossed), the film shows THAT
moment, not a vaguer one. When the subject is a computation, an algorithm or a standard, what is shown is computed
from the real thing: run the open model, encode and decode the real code, trace the real optics; every number on
screen comes from that run, recorded as a source (`sources.py add`).

## Objects at 100 %
- **Detail is the design, everywhere.** Every object is built to its real reference at full detail before any shot uses it:
  the ship's sheer, funnels and rigging, the device's ports and bezel, the machine's real parts. A box-built or
  parametric stand-in is never a design, in any shot, at any stage. The Titanic film's ship stayed a box from its
  first blocking to its build. The user: "this shouldn't be your mistake; make every object as refined and beautiful
  as possible… does this live up to amazing?" (2026-11-27). And not only objects: every line, edge, surface, texture,
  light and label in the frame is fine and true at 100 %. A curve is one continuous curve, two surfaces never sit
  close enough to flicker, and every region of the frame is something a viewer can name. The same holds for what is ON a
  screen: real OS chrome, real app icons, the product's real UI. If you hesitate to use the real thing (a licence,
  privacy, cost), ask the user with options; never decide it yourself by putting a lookalike in its place — a fake or
  coarse object is fatal to the design (the user, 2026-12-03: a Mac Dock of self-drawn icons read fake). Things meet
as solids do: a thing ON another (a card landing on a screen, a badge on a character) takes that surface's angle and
moves with it (`st.mount` / `st.mountPose`), never placed by position alone; nothing cuts into anything, the floor
included, and no body stands over a screen's words (the user, 2026-12-04: the error card met the turned terminal at its
own angle, the NEW badge did not turn with Clawd; `st.contacts()` reports each). A click lands ON its control: aim at
the point measured in the picture, draw the pointer with `UIKit.pointer` (the Claude film's clicks hit bare white 63 px
above the + and the send button, 2026-12-04). A morph between two real states lands
on the second state WHOLE (every line, count and number) and holds it before the cut. A physical process moves as
  it really does (`physics`, below). In the same film's rebuild, deck lines stepped like stairs, a smeared band filled
  the double bottom, and the sea sprayed OUT of the hull it was flooding. The user: every part of the film, above all
  the details, object or not, must be fine and accurate. Judge each frame at 100 %, not only on the sheet.

## Finishing a keyframe: design targets, the stage's surfaces, capture
**A design target** when a hero moment's finish is uncertain, BEFORE building its keyframe: `python3
scripts/imagegen.py --prompt "…" --out design/targets/<shot>_<n>.png` (Codex; the paid API only with the budget the
director passes from the user), once with and once without `--ref` of the current frame (a reference keeps the subject
but anchors its framing: good for a decent shot, worse for a weak one). The prompt states the real constraints — sizes
and gaps, what the real object looks like, the film's colour code, no text — so the picture can be built. Check its
sizes and physics against a real reference BEFORE choosing it: a target often reads well because it breaks a real
proportion or limit the build must keep. Record what each target gave or was refused in
`design/targets/take_refuse.md`. Then build the keyframe to follow the target's look as closely as the facts allow:
light, depth, materials, composition; where real physics caps what a moment shows, pick the instant in the shot where
it reads. A target never ships; checkpoint 2 shows it beside its keyframe, labelled "design target, not in the film" in
the user's language: the keyframe is what is approved.
For the 3D stage, a page-built object gets the finish pass (`references/3d-engines.md`, "three.js at its ceiling" item
8): geometry from `Stage3D.craft` (`roundedBox`, `profile` + `extrude`: edges rounded at the shot's size, never a bare
`BoxGeometry`), every part a `Stage3D.surface(kind)` (concrete, asphalt, ballast, steel, painted, rubber, any measured
kind, or a CC0 scan), never `MeshStandardMaterial({color})` alone; the ground `st.floor({surface})`, never a speckle
canvas (it read as sand); lit by the Look's rig, else `st.studio({subject, cam})` (the product rig over a real HDRI;
a bare `st.studio()` is old films' light), never one directional sun + a hemisphere. Then `python3
scripts/surface_qa.py --stills design/keyframes`: a CLAY line (a lit surface with no texture at its size) is fixed
before the review, by material, never by flatter light. A SOFT line (nothing at the finest size) is looked at at 100 %
and fixed here too, unless the softness is meant: an approved soft keyframe became 28 s of soft film.
Capture with Chrome's `--allow-file-access-from-files` (or serve the folder over http);
`Stage3D.panel()` takes the CLEAN screens (crop out any documentation annotations first); `st.inflate()` takes a
WHOLE character or mark on a transparent background: cut it out of a screenshot with `scripts/cutout.py` (never one
cropped by a phone frame), every character from the one official image that pairs it with its role.

## What each capability is built from
- **Reach for the whole toolbox**, whatever the subject asks for:
  - real 3D (the stage, Blender) and scans of real places;
  - photographs that move in depth;
  - kinetic type and morphs, typeset maths, maps and data that animate;
  - light, particles and the lens finish (motion blur only for fast flights, whips, launches, never a slow push; depth of field only where layered depth is the point, never to soften a real picture or a UI to be read; a photoreal shot's shutter and lens are its `cine` spec's);
  - swarms (`Stage3D.emit`) only where the swarm IS the point (overload to calm, many to one, a count that IS the
    content, and a true number), one swarm moment a film unless it is about scale;
  - real screens and recordings, generated atmosphere, sound cut to the picture;
  - moves between a device's screen and the room (`Stage3D.portal`): DIVE when the film goes from the device to
    what's in it, EMERGE when one element is the point the line names, CROSS only for a character whose action
    matters (its own design, never a default), REVEAL once as a payoff — each the star once, never a film-wide staging.

  Each sequence can earn its own technique under the one look. A film told in one technique throughout is a
  slideshow with a filter. `references/director-toolbox.md` has the commands, e.g. "A real photograph that moves in
  3D", "Kinetic type and SVG moves (GSAP)", "Lens and finish", "A 3D scan of a real place or object", maths, maps and
  Moments.
- **The subject first, the kit second.** A signature or hero moment is drawn from the subject: decide its picture,
  then look for a kit piece that IS that picture, and where none is, write it on the engines (the stage is plain
  three.js: director-toolbox "Writing your own", `assets/html/examples/stage3d_starter.html`; Blender). The tuned kit
  is for UI micro-moves (a press, a slot, a morph), where a rewrite loses the tuning. What each capability is built from:
  - procedural and maths pictures: a ShaderMaterial on a time uniform (the starter); `SciKit` fields, waves and
    membranes, usable without their Look (toolbox "Writing your own"); `math.js`; `MotionKit.noise`;
  - parametric type: GSAP kinetic type and `reshape` (toolbox "Kinetic type and SVG moves"); 3D glyphs as
    `Stage3D.THREE.ExtrudeGeometry` of their outlines;
  - decomposing and reassembling geometry: faces as pieces recomputed from rest (the starter); `SciKit.moves.explode`, `cutaway`;
  - growth: `SciKit.fieldLines` / `streamlines` with `set(t, {grow})`; a structure grown once in `filmReady` and
    revealed by `geometry.setDrawRange` or an instance count on t;
  - continuous deformation and materials: vertex displacement on t (the starter); `SciKit.waveSurface`; `Stage3D.measured`;
  - force-field particles: an InstancedMesh advected through a divergence-free field, integrated once (the starter);
  - particles mapped between shapes: `Stage3D.emit` `shape` + `assign` + `swarm` (`examples/emit_converge.html`);
  - reveals toward a target shape: `reshape`, `Moments.morph`, an emit converge, `Stage3D.portal`;
  - computed physics: `SciKit.flow`, `tracers`, `spin`, `membrane`; Blender's solvers and `kit.fx` (`references/3d-engines.md`).

## Characters, baselines, reference films and Looks
**Start from what the product already has that is alive.** Its characters, mascot, signature object, the motion its
own UI makes: that is the protagonist, and it should ACT (enter, carry the work, wait at the gate, hand it back) with a
character's motion (anticipation, arc, squash that keeps volume, follow-through: `Stage3D.hop` on a page,
`remotion/src/runtime/character.ts` in Remotion), and stay ALIVE between moves: it blinks now and then, looks at what
it is about to act on, and what it holds rides on it (`Stage3D.blink`, `Stage3D.look`, `Stage3D.carry`).
When an agent or a character OPERATES software (a product or agent film, a launch hook, a tool shown by doing it), the
move is `assets/html/uikit.js` on the REAL screen, whose state really changes: one such sequence per film, never in a
how-to (its steps stay recorded), the figure the subject's own or designed for this film (director-toolbox "Acting on a real screen").
A concept whose metaphor pushes the product's own protagonist to the margins (a crop on a sill, a row of stickers) is
the wrong concept, however bold (Grok Bot, 2026-11-17: an abstract tower beat the Bots' own 3D characters to the lead,
and the user preferred the older film where the characters acted: "那些小人的动态很不错，但是你却没有想到").
**Beat the baseline.** If a film on this subject already exists (a published version, an earlier cut), watch it first
(a frame every ~3 s with ffmpeg, tiled into a sheet, plus its captions or transcript) and write down what it does well; your keyframes are judged side by side with its frames, and a concept that loses
what it did well is not an improvement. "What it did well" means its virtues (real screens, clarity), never its
protagonist, example or framing: a redo is designed from zero, and a concept built on the old film's hero object is
a variant, not a redesign (slide-maker v2, 2026-12-08, kept v1's slide 11 and its 28.4 as the whole film's spine).
**Study before you design** (the user, 2026-12-09: "对于之后的设计环节，我希望对于整体的架构，转场，动效，设计等等可以多思考学习").
Before the concepts, and after your first `design/ideas.md` (a film watched first gets copied; study it for craft,
not for its idea), take 2-3 reference films of this film's KIND that are better than what this skill has made:
the user's own references first; else the strongest films the brief or the user's folders point to (a head-to-head
winner, a published launch film of the category, the skill's own best of the kind). Watch each as frames (2 fps,
tiled in order; frame-step its transitions) and write `design/study.md`, about a page: its STRUCTURE (the beats,
their lengths, where energy rises and lands), every TRANSITION and how it is built, the MOTION voice (speeds,
easings, holds, how groups enter), the TYPE and LOOK (sizes, weights, colour, light, how the product's UI is staged),
the SOUND's role, and then what this film takes from it, what it rejects and why, and what it will do better.
Your concepts, `shot_plan.json` seams and treatment cite it: each structural choice, transition and motion rule
either learned from a reference (named) or departs from it on purpose (one line why). The tuned moves are code —
`assets/html/moments.js` (element moves) and, where present, `assets/html/promo.js` with its catalogue
`references/promo-moves.md` — the UI micro-moves come from them, in this film's own look; the signature and hero
moments come from the subject ("The subject first, the kit second", above). An explainer's
recurring moves (a process lit on its words, a value landing on its word, a time line, a powers-of-ten zoom, before |
after, cause → effect, a flow, labelled parts, split / merge, a cutaway) are `assets/html/explainer.js`, catalogue
`references/explainer-moves.md`, overview `docs/assets/explainer_moves.jpg`; charts, recorder traces, globes and seeded
noise are `assets/html/motionkit.js` (director-toolbox "Data, maps and texture"). A reference
is studied, never copied: no frame, asset or brand of it enters the film.
**Then pick the finish: a code Look, or none.** `python3 scripts/look.py list` prints each Look in `assets/looks/`
(`sci_viz`: an invisible mechanism; `cinematic_product`: a real product, hardware or software) with its best_for,
avoid_when, presets and reference frames. A Look is one option, never the default: the subject decides. A `look`
default in the profile brief is the finish the user last approved, not a choice made for this film; repeating the
finish of the last film of this purpose takes one line of why. Pick one or none, with one line of why (a Look adds
little to a flat, head-on UI world), then read `assets/looks/README.md` by part (`scripts/doc_section.py <doc> --toc`;
its "Known edges" per Look) and only the `look.json` keys you use. A Look is the FINISH (light, material, lens, grade, type pair, motion timing, caption ink); it never supplies
the concept, the world, the stage or the signature idea, which still belong to this subject alone: two films in one
Look share their finish and nothing else, and its reference frames show that finish, never a composition to copy.
In `design/concepts.md` state which Look and why; which of its components and moves you reuse as they are, which parameters you change, what you must build new; and, for the chosen concept,
each shot's engine (Blender, Stage3D or 2D, by section 3's rules). A Look or a ground never changes a fact: a
functional thing on screen (a code that must scan, a value a colour encodes) is re-verified on the final ground, and
a finish that breaks it loses. Record it in `shot_plan.json` as
`"look_kit": {"id": "<id>", "presets": [...]}` and install it before the keyframes:
`python3 scripts/look.py install <id> <film_dir> [--preset a,b]`; with none, `"look_kit": {"id": null, "why": "<the line>"}`
(or `null`).

## Agents, context and waiting
(6) and every fix run at the default effort: dispatch the designer again WITHOUT `effort` (it keeps its files), or
   work in the main thread while `run_cost --stage` shows it under ~120k. A high-effort designer that also blocked and
   built took 307 min and ~75 % of a run's tokens (2026-12-09). **Spend on the film, not on
   re-reading**: cost is turns x context (2026-12-19: 63 % is re-reading it; directors built at
   ~185k). A re-dispatch for the blocking, the build or a fix is a FRESH agent with a short handoff (what to do,
   which shots, which files), never a grown one; every agent reads a long doc by part
   (`doc_section.py <doc> --toc`, then the part) and its own `design/*.md`, not whole references; looks
   at frames through one sheet (`film_frames.py --at` writes `sheet.jpg`; `review_sheet.py` for a video) and opens a
   full frame only for a cell in doubt, a picture once (it writes down what it showed); edits `film.html` by
   `grep -n` + `sed -n` ranges after its first read; a fix pass applies every fix of a review, renders the affected
   moments once and judges that sheet, repeating only what still fails; shell loops print counts, not every file;
   waits on a render or an agent with `scripts/wait_until.py` in the foreground (a subagent's cache dies after 5 min
   and its whole context is written again). After steps 2, 4, 5, 5b, each sequence of 6, 7 and 8 run
   `scripts/run_cost.py --stage <understand|script|design|animatic|build:<seq>|sound|deliver>`; over budget,
   look at what it names first, never drop a quality step. The whole-run report goes in NOTES.md.

**Waiting costs your context.** Wait on a render, a Blender job or a sub-agent with `python3 <skill>/scripts/wait_until.py
--exists <file>` (or `--match <regex> <log>`, `--gone <pid>`) in the foreground (Bash timeout 300000), run again on
exit 3; never end your turn on a background wait longer than ~4 minutes: your cache lives 5 minutes, after which the
whole context is written again (a builder paid ~259k units for one 6.4-minute render, 2026-12-19).

**Several builders, one GPU** (what each is told when shots are built side by side): every Blender look goes through
`blender_clip.py --still` or `gpu_turn.py -- <command>`, small and a few frames, never a lock of your own; a shot that is right
gets its `renders/<id>.json` and `render_queue.py <film_dir> stills <id>` at once, so its final can run while the others are
built; wait with `wait_until.py`, not `sleep 170`. In the heartbeat film (2026-12-22) four builders waited up to 29 minutes
for one still behind each other's 100-frame drafts, and no final started before the last shot was built.

**When you are dispatched again** for the blocking, the build or a fix (a fresh context, by design): read the handoff,
your own `design/*.md` and `shot_plan.json`, and only the doc parts the task needs (`scripts/doc_section.py <doc>
--toc`, then the part) — not the references again. Look through one sheet (`film_frames.py --at …` writes
`sheet.jpg`), open a full frame only for a cell in doubt, and write down what a picture showed instead of opening it
again; after one full read of `film.html`, edit it by `grep -n` + `sed -n` ranges. A fix pass applies every fix, then
renders the affected moments once and judges that sheet; only what still fails gets another round. (The Meta Muse fix
pass took 89 turns for 12 fixes and ended at 300 k tokens of context, 2026-12-10.)

## The build is one pass
- A flaw that no binding rule names (a nicer easing, a tighter crop) goes on a "could improve" list in `NOTES.md`,
  offered at hand-off. It is not reworked silently: the user's review judges polish.
- A red that is deliberate motion (a piece that drops and regrows, a light that flickers) is proved on its frames and
  recorded, never re-rendered away. A fix that would REMOVE motion or design the user approved at the animatic (a
  push, a drift, a move) is asked first (interactive) or proved with a control and kept (non-interactive); never
  silently traded for a green check (slide-maker v3 lost its approved pushes to the glide check, 2026-12-08).

Apollo 1202 (2026-11-26) rendered 11,169 frames for a 3,639-frame film: 4.4 h of build after approval. The user had
to ask, again and again, when it would be done.

Before building, read the user's whole taught taste again (`python3 scripts/taste_ledger.py brief --stage all`):
every rule applies to every shot, the heroes and the shots between them alike.

## The voice, step by step
Then voice every line with `scripts/say.py` (the skill's voice layer: word timings in the written words, a
pronunciation lexicon for characters with more than one reading and for names, initialisms spelled for a Chinese
voice; a paid or `say` voice, which reports no timings, gets them ALIGNED from the free voice saying the same words (VoxCPM2: heard back locally) —
`scripts/word_align.py`, median error ~10-30 ms; voices and flags in the toolbox). Then hear it back:
`python3 scripts/voice_asr_qa.py <film_dir>` transcribes the voice (faster-whisper, ~30 s for 2 minutes) and holds
every line against the script and its caption times — a dropped or doubled phrase or drifting captions are red, a
single misheard word is a place to listen (a polyphone read wrong, e.g. 圈 as juàn, is rephrased or put in the lexicon). Fix a misreading in the lexicon, never in the caption. Trim silences, keep pauses inside a line short and give each sequence seam a breath (`scripts/voice_assemble.py` does it). Write
`<film_dir>/timeline.json` from the timings — `{fps, duration, lines: [{id, text, start, end, words: [{w, t}]}],
seams: [seconds a sequence starts]}`, the shape `type_clock.py` writes for a film with no voice. **This
timeline is the film's clock: every picture is built to it.** Captions are chunked from it.

## The animatic, step by step
Before the full build, block the WHOLE film in `film.html`: every shot placed on the timeline with its subject,
framing and camera move, the heroes from the keyframes, the rest rough in polish and motion, but every recurring
object already its real model from `objects` (a box stand-in in the blocking becomes the build's object: the Titanic
film's ship stayed a box from 0:13 to the build, 2026-11-27). A page whose full-quality frame takes over ~1 s to seek
(passes > 1, a lens, heavy geometry, a Look) blocks in draft (`const DRAFT = true`: `passes: 1, pixelRatio: 1`, no
lens: the animatic's tools time out on slow seeks); the build sets it false. Then
`python3 scripts/animatic.py <film_dir> --page film.html` cuts it to the real voice in seconds (`design/animatic.mp4`,
each shot at 20/50/85 %, the caption drawn at its home; `design/boards/<shot>.png` overrides a shot). With `--page` it
also runs the fast layout checks on the blocking: a caption home that is not clear ground, and words colliding or cut
by the frame's edge; and it refuses a plan without `objects` or `physics` and writes the objects' sheet. It exits 1 until they are fixed;
fix them before the user sees the cut. It also reds a film whose register contradicts its subject (`scripts/register_qa.py`: a real
place, person or history shown through too few of its real, sourced pictures). Judge the blocking through the animatic or `scripts/film_frames.py --at`;
never render the whole film before it is approved. Then ONE round of `agents/keyframe-review.md` in its animatic mode, in the foreground (act on its report before the user sees the cut), on the
animatic's sheet (`scripts/review_sheet.py <film_dir> --video=<film_dir>/design/animatic.mp4`) and
`design/objects.jpg`, with the full taste brief: it judges EVERY shot and EVERY object, not only the heroes, and the
designer fixes what it fails. It also fills the line ledger (`scripts/line_sheet.py <film_dir> --page film.html`: every
line beside its settled picture); `line_sheet.py <film_dir> --check` must pass (no CONTRADICTS) before the user sees the cut. Then **the blind first watch**: render the film once as a continuous motion preview
(`scripts/film_frames.py <film_dir> --fps 15 --out work/preview`, encoded with the clock's audio to
`design/motion_preview.mp4`) and dispatch `agents/blind-viewer.md` in a fresh context, told nothing but the file and
`playback`. It says what the product or subject is, who it is for, what the first 3 s told it, what confused or bored
it, and would it act; fix every confusion it names before the user sees the cut. A film whose first 3 s it cannot name
is not ready. (Every insider review missed what one blind viewer found in minutes: slide-maker v3, scored 6/10.)

## Rules every frame obeys, with the defect behind each
- **Every drawn thing is correct.** A cat has four legs, a hand five fingers, a molecule its real bonds, a device its
  real ports, and a thing stands where it belongs: a house or a factory on land, never over the river or the sea
  (a map's land is `Geo.inside`-tested before anything is placed on it); a simplified model is drawn as a simplification OF the real thing, never as a new creature. Before
  building, look at a real reference (a photo, the source's figure) for each recurring drawn subject; label a
  schematic as one, in the film's language.
- Nothing cut off, overlapping or unreadable.
- **Captions sit ON the picture's own ground**, never on a band, strip or scrim added under the film, and cover nothing
  (a Numbers tutorial, 2026-11-25; the user: "that black block at the bottom… can the subtitle blend into the background without affecting the content?"). **One
  caption home for the whole film**, bottom centre, fixed at design, on QUIET ground: scenery the letters read on counts
  (sky, water, a wall, fog), the subject, a face or words do not; the keyframes and the animatic show the caption there,
  and `scripts/caption_spots.py` verifies it on a caption-free render and picks the ink. Captions that move shot to shot read as jumping (Apollo 2026-11-26; the user:
  "the captions jumping up and down doesn't look good"). A blocked home → change the shot, never the caption.
- **Never draw a raster beyond its native pixels**; a real screenshot is cropped and pushed within its density.
- Time runs one way: a state reached stays reached; nothing replays after a cut; nothing overshoots and shrinks back.
- No slow constant creep on fine detail (hard edges shimmer); a camera move has a job and an end: it lands (eased,
  ~0.7-1.5 s) and HOLDS, planned so at the animatic. A push that creeps under a pixel a frame for its whole shot over
  stone grain, ruled paper or dense rays went red in glide (now a LOOK finding) on three shots at the final check and was retimed after
  approval, a second render round and a question to the user (earth interior, 2026-12-10).
- No blank holds: every shot puts its subject on screen from its first frame (lead the cut by ~0.1 s).
- Real pictures are shown sharp. A product screen or photo blurred for depth, a focus pull or a texture reads as a
  blurry original, not as an effect (Airbnb 2026-11-25; the user: "anyone who doesn't know would think the original picture is blurry"). Push one back by size,
  dimming or overlap; blur only as motion inside a whip (under 0.5 s). `blur` in film_qc (`blur_qa.py`) is red on a
  picture held out of focus; a blur that IS the point says why in `data-blur-ok="<why>"`. A CG render (a Blender clip)
  is not a real picture and `blur` exempts it, but its viewer reads softness the same way: only a photoreal shot has a
  lens blur (its `cine` spec); a designed one has none, and `soft` in film_qc lists the shots with no fine detail
  (`references/3d-engines.md`, "Soft or sharp").
- Text on screen is labels, keywords and numbers, never the narration as body text.
- **Text is either read or texture.** Words meant to be read are big enough on a phone: captions ≥ ~56 px on a 1080 px
  short side (about 5 % of the frame's short side; `caption_size_qa` measures it), labels ≥ ~32 px, counted on the rendered frame
  with every scale applied. Small text not meant to be read is visibly dimmed (softened only when it is not
  a real picture); nothing in between.
  Inside a product's screen the floor is met by FRAMING (the camera closer on the whole screen), never by resizing
  one piece of its text: the screen's proportions are part of its truth.
- Build each sequence, export its settled frames, look at them on one tiled sheet (a single frame at full size only
  to read text or check a collision or fine detail), fix, then move on. Before a sequence is handed on
  (each builder's shots, when the build is split), run the checks on its own rendered frames:
  `python3 scripts/film_qc.py <film_dir> --frames A-B` (the same checks on that stretch, about 30 s per 6 s of film).
  A red found there costs one shot; found on the assembled film it costs a re-render, re-encode and re-check of all
  (MRI 2026-11-19: seven checks red across four builders' shots, an hour).
- A Blender shot is settled (framing, move, easing, look) on `--still` frames and a small fast clip
  (`--size 960x540 --samples 8`) before its ONE full render: a full 1080p clip costs minutes per second of film (MRI:
  one 2.8 s shot, 34 min to re-render in a fix round). Its first final frames are opened at 100 % while the rest render.

## Building a sequence
**The unit is the sequence.** Each sequence is one world (subject, ground, camera language) and flows inside
itself; the world changes only at a seam. Within it, every shot has one focal point, appears with its words
(the cut lands ~0.1-0.2 s before the word), and moves with intent; inside it, cut between framings of that world on
the voice (wide, close, the insert on what is named: `references/shot-language.md`). Read
`references/director-craft.md` (editing, teaching, design, motion and sound principles) before building.

**Engine.** Default: one HTML page for the whole film (`film.html`) in which **every frame is a pure function of
time** (`window.seek(t)`: no CSS transitions, no timers, no randomness; canvas text drawn only after its fonts load),
captured frame by frame with `scripts/film_frames.py` (headless Chrome at 1920x1080, 30 fps; it refuses text drawn
before its font and probes that a frame is the same in any page), encoded with ffmpeg. A plan with `look_kit` is
installed first (`python3 scripts/look.py install <id> <film_dir> [--preset a,b]`; `assets/looks/README.md`, "Using
one in a film"). **The hero moments are built first**, from the designer's
keyframes, and every other shot is built to its line in the treatment: the shots between the heroes are where
labels, tilts and filler creep in. **3D where physicality is the content**: the product's characters or mascot as
soft lit bodies that ACT (`assets/html/stage3d.js`: `st.inflate` builds the body with its eyes as separate raised
pieces; `Stage3D.hop` for an arc with anticipation and a volume-keeping squash, `Stage3D.carry` for what it holds,
`Stage3D.blink` and `Stage3D.look` so it is alive between moves), a device, an object; a screen can be a lit panel
there, and settles facing the viewer when it carries something to read.

**The kit, where the look calls for it** (commands in the toolbox): light and material from the Remotion runtime;
real 3D from Blender (`scripts/blender_clip.py`) for what 3D physicality IS the content of — a real object, a
material, optics, physics, a device (the product's real screen on a lit MacBook); the library's 227 shots and its
objects as parts inside a film's own workshop shot, rendered in the film's look (a FULL palette file; on a light
look, render one frame of it and read every word, since some library shots hard-code light ink); real images (`imagefetch`:
Commons or NASA, `--candidates` to look before `--pick`; a crop of one is declared in `images_ok.json` so its credit
carries over, and `film_qc` holds every picture the page names to a record); a real photo moved in 3D by its own
depth, sharp, refused past its pixels or a smeared edge (`photo_depth.py` + `assets/html/depthphoto.js`); real b-roll
footage as an accent (`broll.py`: a named subject from Commons only, a generic scene from Mixkit, else generated + depth); real geography (`scripts/geo.py`:
places, Natural Earth borders and coasts, OpenStreetMap streets and water, drawn with `assets/html/geo.js`, credited), page
captures, generated atmosphere (`imagegen --prompt`, never a fact); icons; CJK caption breaks; typeset maths that
moves (`assets/html/math.js`: a derivation written on and carried form to form, toolbox "Maths that moves").

**Render** once the page is clean: `python3 scripts/film_qc.py <film_dir> --page` runs the checks that read the page,
not frames (copy, images, overlaps, pictures, contacts, voice, shot plan), so a red costs an edit, not a second full
render (Gemini 4, 2026-12-11: 3.5x the film's frames rendered). Then the frames with `python3 scripts/film_frames.py <film_dir>` (1920x1080, or 1080x1920 when vertical; 30
fps) and write `<film_dir>/_plan.json` (format in the toolbox) with the cut frames computed by **the same rule the
page uses to switch shots**; `python3 scripts/film_deliver.py <film_dir> --encode` makes `final.mp4` (H.264 + AAC
with a fine grain finish: an 8-bit dark gradient otherwise bands after encoding).

## Sound, in detail
- **Music follows purpose:** a film with a voice has none under it unless the user asks — an explainer and a
  narrated product film alike (music under narration costs recall; the user, 2026-12-10: "产品讲解就不加音乐了"; a
  narrated product film marks its opening reveal and closing call with a ≤ 3 s sting by default, `agents/film-designer.md`); a launch
  or short promo told in type is scored: a produced track from
  the library picked to fit the film's tone and subject (`scripts/soundlib.py music --mood … --fits …`, chosen and
  recorded with why; a short promo picks it BEFORE `type_clock.py` and builds the clock on its bpm, then
  `soundlib.py fit <id> <film_dir>` puts its first downbeat on t=0), `scripts/score.py` when no track fits, or the
  user's own; SFX from recorded takes (`sfx.py --library`: Mixkit whoosh/riser/impact, Kenney clicks and keys). A
  head-to-head lost on sound first (2026-12-09: "它的背景音乐和一些音效的运用都更好"); the slide-maker promo re-scored this
  way was preferred ("B还可以，确保和主题适配就行"). Mixed by `scripts/mix.py`: about 20 dB under the voice while it speaks, by measurement (a film's
  own hand-set mix left its score 2 dB under the words, job-hunt 2026-11-19).
- **The climax is heard**: a scored film rises into its landing and the landing hits — check the mix's short-term
  loudness (`ffmpeg -i audio/mix.wav -af ebur128 -f null -`) climbs over the bars before it and peaks on it (a riser
  into an impact, a music section change, the bed dropping out a beat before). Blind judges measured the head-to-head
  films "flat at about −14 LUFS the whole way, no build" (2026-12-09).
- **An operating-steps film** (a recorded tutorial) sounds its real actions: a soft click on every recorded click and a
  key on every keystroke, placed on the second the edit plays them (`scripts/screenrec_cues.py`, then `sfx.py --library`
  (recorded clicks and keys; `scripts/soundlib.py fetch` once) and `mix.py --sfx`; the user, 2026-11-25: "add some click or typing sound effects in scenes like this").
- **SFX** on a few real events, short and high-passed (`scripts/sfx.py --cues`: 14 synthesised sounds). Not every cut
  gets a sound. A product film speaks the film vocabulary (whoosh, impact, riser, sparkle) with real foley for
  visible actions, never game-feedback tones (`references/promo-shotcraft.md` §4).

## Checking and delivering, in detail
1. `python3 scripts/film_qc.py <film_dir>` runs flash, rewind, picture-glide, empty-frame, shake, cadence, caption-size, pan-speed,
   (with a film page) word/control overlap, a line cut by the frame's edge, a picture that shows almost nothing, a screen of empty
   placeholder bars or blocks, and
   on-screen copy (every word sourced or declared in `copy_ok.json`),
   (on a stage3d page) 3D contact checks against
   `final.mp4` and `_plan.json`, and exits 1 on any red; the checks run side by side (a 2-minute film in a few
   minutes). Fix, re-render only the frames that changed (`film_frames.py --from/--to`), encode once, and re-run just
   the reds (`--only rewind,seams`) until CLEAN. ONE round of this, then step 2 and the user: the QR run spent two hours
   re-checking an already-checked film (the user's review is the judge, not repeated self-review).
   A red you believe is wrong is never silenced and never "fixed" by cutting good content: PROVE it on the frames
   (measure the thing the check claims) and with a CONTROL (the same shot with the suspected cause removed), and
   record both in `NOTES.md` (the checks' known blind spots are in the toolbox).
2. **Look at the real film the way the user will** — every shot at its opening, middle and settled frame on one sheet
   (`python3 scripts/review_sheet.py <film_dir>` writes it to `_review/`; a shot that opens soft or empty shows only
   there; `--video=design/animatic.mp4` sheets the animatic the same way), AND every shot's settled frame at FULL
   size (`_review/full/`: name every region; one nobody can name, a stepped curve or a flickering surface is a defect
   the sheet hides), AND every physical process against its `physics` line, AND every object at its largest beside its
   reference (`design/objects.jpg`), AND the
   middle frame of every cut, AND frame by frame through every moving object and camera move (a defect in motion is
   between the settled frames: a card sunk into a head, two Bots double-exposed by a dissolve, an arrow that changed
   shape between render pages were all invisible on a contact sheet). One layout repeated, a frame cut off, a
   caption over a picture, an empty hold, a sequence that drops the look or flips its light warm/cool (`light`
   in film_qc lists those cuts): fix before delivering.
3. **Accuracy, of words AND pictures**: every number, name and quote on screen or in the voice traces to the
   brief's sources, and every claim, framing and cause too: `fact_qa` (in film_qc) is OK on the words as they ship,
   and a picture's encoding (an axis, an order, a size) says
   only what the fact check passed; and every drawn subject is checked on a close settled frame against its real reference: count
   its parts (legs, fingers, wheels, keys), check proportions, direction and labels. A wrong drawing is a factual
   error, fixed before delivery like a wrong number; so is a picture that contradicts its narration (a simulation
   missing the phenomenon its line claims: add the missing term from the sources, or show the real one, credited).
4. Write `<film_dir>/NOTES.md`: what was made, the look and why, what the checks found and how it was fixed,
   anything not done. `python3 scripts/film_deliver.py <film_dir>` writes `final.srt` and the cover (the final
   film's hero shot, captions hidden — mark the page's caption element `data-caption`) and copies them with the film
   to the Desktop. Say where it is, its length, and the one thing it says. Offer: another size — vertical, square, 3:4,
   or landscape from a vertical film (re-composed for that shape, toolbox "A second aspect" — never this picture in a band), a different look, a
   change to any line (re-voice that line, re-time, re-render).
5. **What the user teaches, the skill keeps**: each correction they give on the film goes into
   `python3 scripts/taste_ledger.py add --said "<their words>" --rule "<the rule>" --stage design|build|render`, so
   the next film's designer is briefed with it (step 5). What they say about THEMSELVES or a standing choice
   goes into the profile instead: `user_profile.py set who role "<value>" --said "<their words>"` (their job, their
   viewers, where films play), `set default voice|language|length|music|aspect "<value>" --said ... --purpose <p>`
   ("always in English"), `set dial pace "brisk" --said ...` (a graded preference, not a rule). `film_deliver`
   records each film's choices itself; a default is inferred only when two films of a purpose agree.

## The treatment and the draft plan
A picture's encoding is a claim: what an axis means, the order things stand in, their sizes, what hangs from what.
It says only what `fact_check.json` passed (its `mental_model` is what the film may leave a viewer believing): things
hung at three depths say they differ by depth (`agents/fact-checker.md`, "Why you exist").
Movement by movement: EVERY shot's picture in a line or two (what we see, what it says, why each element is there),
its technique and seam, the camera, the light, the motion voice; where the three hero moments sit; the signature
idea. The shots between the heroes are designed here too: left to the build, they fill with labels and tilts.
Group the shots into sequences (one world each) and plan the coverage inside each (`references/shot-language.md`):
the wide that orients, the insert on what the voice names, the reaction; straight cuts between framings within a
sequence, carried seams only between sequences. One beat held as one shot is the metronome the craft study measured.
The build blocks every shot from this treatment and the user approves the cut as an ANIMATIC on the real voice
(`scripts/animatic.py`) before anything is polished: write each shot so its blocking reads; a rough board of your
own for any shot (`design/boards/<shot id>.png`) is used in place of the blocking frame. Look at the blocking through
the animatic and its sheet (`scripts/review_sheet.py <film_dir> --video=<film_dir>/design/animatic.mp4`), or at chosen
moments with `scripts/film_frames.py <film_dir> --at 2.9,8.9,19.8 --out work/look`: never render the whole film before
the animatic is approved (the v4.0.0 bench promo rendered all 900 frames twice before its animatic only to tile 28 of
them; every render is counted in `_renders.jsonl` and `film_status.py` names a full-film pass made that early). Draft `shot_plan.json` in the format
of `scripts/shot_plan_qa.py` (with `signature`, the clever `moments` from 2b, the hero moments marked `hero: true`,
and each shot's `sequence` and `framing`) and make it pass.

**Wild is not noise.**
  - The ambition is in the idea and its execution, and it obeys the bar above: understood first (one focal point
    per frame, every word readable), then remembered.
  - A technique the content does not ask for is decoration.
  - Each technique stars once: one staging repeated across a whole film read as a gimmick (2026-11-25).
