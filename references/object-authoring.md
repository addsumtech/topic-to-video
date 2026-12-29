# Object authoring — building a thing a film needs

In a designed film (SKILL.md) an object is modelled for its shot by `references/3d-engines.md` and build-rules "Objects": read here
"The rules", "Built like a product" and the good and bad objects. Registers, `meta.build_list` and the workshop's object files belong to
the storyboard renderer (frozen at release `v4.0.0`) and to a library shot used as a part.

A film builds an OBJECT when its beat needs a thing no register draws: a coffee puck in section, a sensor, a street's
strata, an interface that does not exist yet. The object lives in the film's workshop
(`python3 scripts/workshop.py <out_dir> new-object <Name> --means "<what the viewer must see>"`), goes into a register
that has a slot for one — `ObjectStage`, `ObjectCompare`, `ObjectPath`, `ObjectTurntable`, `TechnicalPlate` (`art`),
`HudReticle` (`object`), a device's `screen` — and is named on the film's `meta.build_list`. What to draw it WITH is
`references/building-blocks.md`.

> **Designing a shot from nothing** — the premium checklist (one idea, encoding, focal hierarchy, restraint, type hierarchy, colour that means, motion that reveals, a signature moment) is below, "Designing a shot from nothing". `references/building-blocks.md` is what you assemble the result FROM.

## Designing a shot from nothing — the per-beat checklist (premium, not merely new)
<!-- moved from agents/shot-director.md Step 0.55 on 2026-12-01 (that agent is frozen at tag v4.0.0) -->
- [ ] **What the viewer must see** — the one claim, as a picture; one strong visual idea per beat.
- [ ] **Encoding** — which quantity/relation rides on position, size, colour, motion or sequence (each channel
      means one thing; nothing decorative on a channel that carries data).
- [ ] **Focal hierarchy** — one focal point, then a second read, then detail; the eye's path is the argument's.
- [ ] **Restraint** — few elements, real whitespace; cut anything the claim does not need.
- [ ] **Typography with hierarchy** — at most three sizes; the display size goes to the one word that matters.
- [ ] **Colour that MEANS** — the accent marks the thing the beat is about, nothing else.
- [ ] **Motion reveals the argument in sequence** — cause before effect, part before whole; it settles, and then
      KEEPS LIVING (the held object's idle clock, an orbit that keeps turning, light that moves). A frame frozen for
      seconds after its reveal reads as a slide: the old diagram films were frozen 30-74% of many beats, and
      film_energy_qa now names each beat's frozen seconds.
- [ ] **The film's SUBJECT, crafted once, recurring** — find the ONE thing this topic is made of and build it as an
      object with real craft, then let it recur in different compositions. The GPS film drew one GPS satellite
      (gold-foil body, radiator, cell wings, helix array) and used it in 11 of 15 beats — wide, cropped, engraved,
      flat. The test: name three parts of the subject that are DRAWN (body, material, a working part, light on it); a
      shape you cannot name three parts of is a pictogram — the HTTPS test's phone and router were clean line icons and
      the judge now ranks such a hero below a drawn one. A physical topic has its object (a puck, a cell, an engine). An ABSTRACT topic's subject is its
      domain's own artifact: inflation → the receipt, the price tag, the basket of goods; a law → the document,
      the seal; an algorithm → the data it moves; a historical event → the map, the letter, the instrument of the
      time. Never an icon in a container standing in for it.
- [ ] **Composition chosen from the idea, not repeated** — wide/establishing, close-up/cropped, off-centre with real
      negative space, split/compare, full-bleed, macro detail, a diagram plane. Two adjacent beats must not share a
      composition, and the title MOVES with it (bottom over the ground, right column, inside the scene) or is left
      out where the picture speaks: the user's first review of the GPS design found nearly every title top-left, and
      the compound-interest test put 9 of 11 there. `text_safe_qa` ERRORS when ≥60% of the beats (≥4) set their title
      in one ninth of the frame, unless `meta.fixed_title_position` says why one position IS this film's system.
- [ ] **Type a viewer can read on a phone** — labels ≥ ~30 px and titles ≥ ~56 px at 1080 (≈2.8% and ≈5% of the
      frame's short side). Cut words rather than shrink them; `text_safe_qa` reports type under the floor.
- [ ] **Supporting frames are not a step down** — every beat after the hero is held to the hero's craft; flat blocks
      in an off-palette grey beside a crafted hero read as two films (the GPS contest judge's finding).
- [ ] **Signature moment** — the film builds toward one built beat designed to SURPRISE: an unexpected but RIGHT
      metaphor or encoding a viewer would remember. Bold never overrides clarity or faithfulness.

**Object or shot?** Build an OBJECT when a template's frame is right and only its subject is missing — the stage,
the compare, the route, the turntable, a plate's field, a device's screen already say what the beat's FORM is.
Build a SHOT when the form itself is new. An object is reusable across the film's beats (the same puck loose on
beat 3 and tamped on beat 4, through its `props`) and across templates; a shot is one composition. A film-local
shot declares `GROUND` (the DNA token its ground is painted from — the caption's ink is picked from it and
`shot_proof.py` measures the claim) and `PROVENANCE` (its idiom world).

## The rules

1. **It ENCODES its beat.** Hide the caption: the object must still carry THIS beat's idea — the build-list entry's
   `means`, tested by its `accept`. On topic by colour or subject is not enough (see SwirlOfCoffee below).
2. **It is a designed diagram, not an imitation of a photograph.** When a beat needs the thing as it LOOKS, the
   documentary tier composites a real, credited image (`scripts/imagefetch.py`, `PhotoPlate`, `MuseumLabel`); an
   object shows how a thing WORKS or what it MEANS — a section, a flow, a state, a count.
3. **Every word comes from props, and no figure is invented.** The film writes its words in its own language; an
   object that writes its own prints them in every film (`workshop.py check` and `shot_proof.py` both refuse it). A
   word that genuinely belongs to the form — a unit symbol, an axis letter — is declared `// @fixed-text: <why>`. A
   quantity the object shows comes from a prop the film sourced; texture is declared `// @decor: <why>`.
4. **It sizes to its box.** It is drawn at `w × h`, whatever those are; `META.aspect` says the shape it wants and the
   slot letterboxes it. No fixed pixels, nothing outside the box unless it is meant to overhang.
5. **It is a pure function of `t`.** `t` runs 0 → 1 over the part of the beat its host gives it and then holds; at
   any frame the object is fully determined — no `Math.random`, no `Date`. What its host does with `t` is on the
   host's card (ObjectPath hands it the object's progress along the route; TechnicalPlate its drawing phase).
   **Moving type glides:** a transform or position that moves words goes through `glide()` from `@runtime/glide`
   over the span it moves in, or Skia steps the type a pixel at a time — `text_safe_qa.py <out_dir> --glide` refuses it.
6. **A natural cycle keeps running on `idle`.** Once a stage's reveal is over it HOLDS `t` at 1 until the cut, and
   a frame frozen for a third of its beat is a slideshow. So the slot also hands `idle`: seconds held since the
   host's reveal ended, easing up from rest and back down before the cut (0 under reduced motion, on a beat whose
   storyboard sets `"object_idle": false`, and for an object whose `META` says `idle: false`). An object whose thing
   genuinely cycles — water flowing, a precession turning, a wheel spinning — keeps that cycle going from it
   (`phi = phiSettled + 2π·rate·idle`), with the settled `t = 1` picture as its starting state, and keeps words
   off whatever moves. An object with no cycle ignores it; never invent one. A stage's callout stays where the
   SETTLED part was, so a callout that names a part the cycle carries away (the tip of a precessing arrow) ends
   up pointing at empty space: label what holds still, or set `"object_idle": false` on that beat.

7. **It is TRUE to the thing, and finely made.** Anything an object draws that depicts a real thing — a satellite,
   a gear train, an espresso puck, an organ, a vehicle, a building, a plant, a tool, a device — is held to the
   thing itself, and declares how in `META.fidelity` (a workshop SHOT that draws a real thing inline declares the
   same record on its `meta.build_list` entry, and a LIBRARY register does as `export const FIDELITY = {…}` beside its
   `DURATION` — `references/object-audit.md` is the library's triage of which registers owe one):
   ```ts
   fidelity: {subject: 'GPS Block IIF satellite', depicts: 'real',          // 'abstract': a chart, a metaphor shape
     references: [{kind: 'drawing', source: 'refs/gps-iif.jpg', note: '…'},  // photo | spec | drawing | asset
                  {kind: 'spec', source: 'https://…', note: 'span 43.1 ft'}],
     proportions: {span_to_body_width: {value: 5.3, source: 'https://…'}},  // each cites a reference's source
     parts: ['bus', 'solar-array', 'wing-boom', 'helix-array'],            // each drawn on data-part="<name>"
     materials: ['gold insulation foil', 'dark-blue solar cells']}
   ```
   - **References first, before drawing:** a real photo via `scripts/imagefetch.py` (it writes the licence sidecar
     the check requires) or the product's own asset (`asset`), AND a spec, drawing or diagram from a source you
     actually READ. Never fill a source from memory. A film's paths are relative to its out_dir.
   - **Proportions from the references:** record the key ratios, each with the reference it came from (`drawn` may
     say what the drawing has, so a gap is visible on the sheet).
   - **Defining parts:** the parts without which it is not that thing — the crown and band of a watch, the helix
     array of a GPS satellite, the portafilter basket of a puck. Each is attached where the real one is: no
     floating or detached part, no part larger than the whole. Mark each on the node that draws it,
     `data-part="crown"` (several nodes may share a name: two wings, twelve helices).
   - **Materials as the real thing has them,** lit consistently with the film (one light for the object and its
     ground).
   - **One geometry:** one projection and one transform for the object and everything on it — no level text on a
     skewed body; consistent symmetry, concentric radii and edge thickness.
   - **Detail that holds at the size it is shown,** checked at a 100% crop.

   **Stylised ≠ inaccurate.** Rule 2 still holds — an object is a designed diagram, not an imitation of a photograph
   — and it may be engraved, flat or schematic. But a diagram keeps the TRUE proportions and EVERY defining part: a
   two-tone satellite with the wrong number of panels per wing is not stylised, it is wrong. `depicts: 'abstract'`
   is for what has no real referent; never use it to skip the references of a real thing.
   `workshop.py check` and `validate.py` refuse a real thing with no reference (or no reference image), a
   proportion without a source, empty `parts`, a reference file that does not exist and a photo without its
   imagefetch sidecar. `workshop.py <out_dir> fidelity <Name>` renders the **fidelity sheet**
   (`<out_dir>/_fidelity/<Name>.png`): the reference images beside the hero-size render with every part outlined,
   the frame as the film shows it, and a 100% crop of every part. It reads the parts from the DOM and refuses a
   declared part that is not drawn (MISSING) or that touches no other part (DETACHED — SVG shapes are measured by
   their drawn outlines, within the smaller of 2% of the drawing's diagonal and 10% of the part's own short side;
   `exploded: true` for an exploded view). In a MECHANISM parts touch everywhere — a pallet jewel rests on an
   escape tooth and crosses the balance rim in the picture — so touching something proves nothing: declare what
   each part is FIXED to, `mounted_on: {'exit-pallet': 'pallet-fork'}`, and the sheet refuses one that does not
   touch its mount. A real thing of two or more parts accounts for EVERY part there — on the part it is fixed to,
   or `null` when what holds it is not drawn (`'escape-wheel': null`, a pivot in the plate) — and `workshop.py
   check` / `validate.py` warn, naming each part left out: a part no mount names is checked against nothing. The critic judges every real built thing on that sheet (`agents/shot-critic.md` S16). A
   device's sourced spec table (`runtime/deviceSpec.json`) is the device-shaped instance of this record.

`META` carries `aspect`, `provenance` (the idiom world its look comes from — the film's `idiom_world` is judged on
it), for an object that draws its own 3D from `yaw`, `turns: true` (objects/DemoForm is the reference), and for a
static diagram the idle clock must never move, `idle: false`, and always `fidelity` (rule 7).

## Built like a product (craft study 2026-11-10, references/craft-study.md P8)

The published product films (TE, B&O, Apple, Nothing) show their objects as MANUFACTURED things, and the difference is
readable in a still: an edge that catches light, a seam where two parts meet, two materials that differ. Before an
object ships, check it has:
- **an edge that takes a highlight** — a chamfer or a rounded rim drawn as its own lighter band (OP–XY's keys, the
  MacBook lid's edge light), not a flat fill meeting the ground;
- **a seam or a split line** where the parts meet (a lid, a button's gap, a housing's parting line) — the eye reads
  assembly from it;
- **two materials that differ in roughness** (brushed metal + matte plastic, glass + fabric, a glossy screen in a satin
  body) — one material all over reads as a toy;
- **a named finish per part** (2026-11-11, craft-study P0): every part is a manufactured finish — `gloss_plastic`,
  `anodized_alu`, `copper`, `silicone`… — `blender/kit/materials.finish` on a plate, `runtime/solid` (`solid`, `tube`)
  in 2D, one key for the whole film. A physical HERO (the product, the machine the film is about) is a Blender plate
  under `kit.studio.product_light`: measured, 2D finishes on a vector diagram barely change how it reads, a rendered
  object does;
- **a finished inside** (2026-11-11, Ive: "finishing the inside of products"): in a cutaway or an exploded view
  every internal part is built to the same standard as the shell — a board with its components and traces, a cell
  with its can and wrap, a coil with its turns — never a flat placeholder block;
- **assembly a technician would recognise** (2026-11-11, fridge film): seals, hinges, fasteners, joints, vents —
  the details the 2D kit already drew must survive into a Blender rebuild (the first one lost the gasket and vents);
- **a material at its screen size** (2026-12-19, three bench rounds called the 3D stage's boxes clay): a page-built
  part is `Stage3D.craft` geometry in a `Stage3D.surface(kind)` (grain, pores, tool marks, wear where they are true),
  checked beside its reference in `design/objects.jpg` (`animatic.py --objects`) and by `surface_qa.py --stills`
  (CLAY); `references/3d-engines.md`, "three.js at its ceiling" item 8;
- **a rim against the ground** — `runtime/lighting` rim/key falloff in 2D, `blender/kit/stage.py product_rig` in
  Blender; `subject_craft_qa.py` reports light range, rim separation and highlight on the settled hero frame
  (ANC's Blender earbud measured a highlight of 0.04–0.13: matte, unlit plastic).

## Three good objects

### A mechanism in cutaway — `PuckInSection`
![PuckInSection on ObjectStage](object-examples/PuckInSection.png)

Drops enter at the top and fight down through a packed bed; the more `packed`, the thinner and denser the bed and
the fewer drops get through. Caption hidden, the beat's claim — resistance is the point — is on the frame. It draws
no words: the stage's labels name the bed and the water. Source: `object-examples/PuckInSection.tsx`.

### Layered strata — `StrataOverTime`
![StrataOverTime on ObjectStage](object-examples/StrataOverTime.png)

A column grows layer by layer, each as thick as the film's numbers say, the newest on top in the accent. The eras'
names are the stage's labels; the object draws only what the numbers say. Source: `object-examples/StrataOverTime.tsx`.

### An interface being operated — `ComposeScreen`
![ComposeScreen on DeviceHero's screen](object-examples/ComposeScreen.png)

A screen that does not exist yet, drawn for a device (`{"screen": {"object": …}}`): the draft types itself in and
the send button lights when it is done. The recipient, the draft and the button are props. Source:
`object-examples/ComposeScreen.tsx`.

## Three bad objects — and which of them the gates catch

### An imitation of a photograph — `ChromeMachine`
![ChromeMachine on ObjectStage](object-examples/ChromeMachine.png)

Gradients and a highlight dressing up an espresso machine. It is clip-art, it shows no mechanism, and it competes
with the real machine a documentary image would show. **It passed every gate until rule 7:** its record says it
depicts an espresso machine and names no reference, so `workshop.py check` now refuses it — but references alone
would not make it a mechanism; that stays the critic's.

### Words written into the object — `LabeledPuck`
![LabeledPuck on ObjectStage](object-examples/LabeledPuck.png)

The bed and the water are named in Chinese in the code, so every film prints Chinese there and no prop can change it.
**`workshop.py check` refuses it** (and `shot_proof.py` names the words on the frame).

### Decoration that carries nothing — `SwirlOfCoffee`
![SwirlOfCoffee on ObjectStage](object-examples/SwirlOfCoffee.png)

A turning spiral in coffee colours: on topic by colour and by nothing else. Hide the caption — it says nothing about
extraction. **It passes every gate.**

One of the three bad objects (SwirlOfCoffee) still passes every machine check. A gate measures type, words and geometry; it cannot measure
meaning. That is why the shot-critic judges every built thing on its rendered frames (`agents/shot-critic.md` S15),
and why the build list states `means` and `accept` before anything is drawn.

## The loop

1. Write the build-list entry first: `means` (what the viewer must see) and `accept` (how it is judged). If it
   depicts a real thing, collect its references NOW (rule 7) and write its `fidelity` record before drawing.
2. `workshop.py <out_dir> new-object <Name> --means "…"`, draw it, `workshop.py <out_dir> still <Name>` — LOOK at the
   settled frame, caption hidden. A screen on a device is previewed with `--host DeviceDemo` (or `DeviceHero`):
   the still takes the beat that shows it and prepares its step script the way the film plays it; `--frame N`
   looks at a tap's moment. `still` writes one `_stills/<Name>.png` per name, so copy it aside before a second host.
3. `workshop.py check` until it is clean; for a real thing, `workshop.py <out_dir> fidelity <Name>` until its sheet
   has no problem — and LOOK at the sheet beside the references; then `validate.py`, render, and the film gates.
4. The critic judges it against `means` and `accept` (S15), and a real thing against its fidelity sheet (S16). At delivery the user decides whether it is promoted
   (`scripts/promote.py`).
