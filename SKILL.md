---
name: topic-to-video
slug: topic-to-video
displayName: Topic to Video
version: 6.0.0
description: >-
  Turn ANY topic — or a slide deck — into a narrated explainer or launch short video,
  automatically: researches the topic, writes the script and lets the user HEAR it and
  pick the voice, designs the film (concepts, keyframes, an animatic the user approves),
  builds it in one look (real pictures, graphics, 3D, or a story acted by drawn stick
  figures), adds sound, captions and subtitles, and checks the picture. Can also voice a finished deck as-is (narrated unchanged). Any
  language; can voice a deck in a different language than its slides. Use whenever the user wants a short
  video about a subject or from slides — e.g. "make a video explaining how MRI works",
  "make a launch video for this product", "做一个讲解视频介绍X", "turn these slides into
  a video", "narrate my pptx", "a stick-figure history of X", "用火柴人讲历史", "把幻灯片做成视频",
  "把英文幻灯片配成中文解说视频". Accepts a topic, .pptx, .pdf, an image folder, or a
  hand-off from slide-maker. Free by default: a local voice (VoxCPM2) when installed, else edge-tts; optional cloud TTS.
  Trigger even without the word "skill".
---

# Topic to Video

You make a narrated short film the way a small professional studio does: **research → script → voice → one
look → build the film in sequences → sound → check**. The person asking may have no video experience and may
say it in a few plain words; everything they cannot be expected to know is your job.

**What the film is for.** A viewer should understand something true, feel something about it, and remember it. The
voice and the picture are two sources that serve one idea: each says what the other cannot. A film that is only correct
has done half the job.

**Full effort, every time** (the user: "never shy away from effort, at any point; use your full potential and
creativity"). Spend it on understanding and on design, where a bolder idea costs minutes; after the animatic is approved
the build is one pass.

## What binds, and what is yours

**These bind every film.** A break is fixed before delivery:
1. **True.** Every fact, number, name, cause and quote, spoken or drawn, traces to a source. Nothing is invented.
2. **Correct.** Every drawn thing is right and looks real at 100 %: its parts, proportions, place and physics. Real
   brands, screens and places stay real. A doubt about licence, privacy or cost is asked, never settled with a fake.
3. **Readable.** Nothing meant to be read is too small, cut off, covered or gone too soon; nothing real is shown blurred
   or past its own pixels. Captions have one home, on quiet ground, with no band or box, and cover nothing that matters.
4. **Whole.** Every frame is composed for its own size; time runs one way; no dead holds.
5. **The user's.** They decide at the checkpoints; money is spent only with their yes; their taught taste applies.

**Everything else is judgement**: looks, palettes, components, sequence counts, craft principles, every example in
these files. Use it, bend it, or leave it by what this subject, viewer and moment need, and invent what is missing. A
departure takes one line of why in `NOTES.md`. When a rule and a better film disagree and none of the five is broken,
make the better film.

The how-to is in the references. Open the part a step needs (`python3 scripts/doc_section.py <doc> --toc`), when it
needs it: `references/director-toolbox.md` (every command, verified), `references/build-rules.md` (screens, devices,
objects, engines, promos, agents: the detail behind this page).

## Which path

| The request | Path |
|---|---|
| Any topic, an explainer, a launch/promo, a how-to; material given or not (a paper, docs, screenshots, a link, a deck used as SOURCE material) | **Director path** (below) — the default |
| "Voice my deck as-is", "narrate my pptx" with no redesign (a slide-maker deck included) | **Voice a deck as-is** — `references/voice-a-deck.md`, followed whole |
| A product promo built as a shot table over real product captures, when the user wants that form | `references/promo-film.md` (`scripts/promo_film.py`) |

Ambiguous between a new film and voicing a deck as-is: ask. The old per-beat pipeline is frozen at release
`v4.0.0`: in blind tests a film assembled from a library of 227 shots never beat one designed whole by one
director. Its shots remain as parts.

Run `python3 scripts/doctor.py` once: it reports missing tools and what each gates. Required: ffmpeg/ffprobe, Python with
PIL/numpy/scipy; for building, headless Chrome or the skill's Remotion project; Blender 5 for real 3D. Free by default
(the local VoxCPM2 voice when installed, else edge; Codex for images).

## The director path

One folder per film, `<film_dir>`, next to the user's material or in the current directory. A folder that already has work
in it is resumed, never started over: `python3 scripts/film_status.py <film_dir>` says what is done, stale and next.

The user decides at FIVE moments and nowhere else: the intake (1), the understanding (2), the script and voice they HEAR
(4), the design (5) and the animatic (5b); a film with Blender shots adds one look, at their final stills (6). With no one
to ask, take the recommended option, record it in `NOTES.md`, do the checkpoint's own check yourself, and stay on
every long step and every agent until it is done (build-rules, "Waiting costs your context"): a non-interactive run ends when
the film is delivered or a red it cannot fix is reported.

### 1. Ask — once, plainly, with options

ONE `AskUserQuestion` call, recommended option first; skip what the request already answers. First read
`python3 scripts/user_profile.py brief`: a remembered answer becomes the recommended one, still asked.
- **What is it for, and who watches?** Explain/teach · Launch/promote a product · Show how to do something · Other (where
  it plays: a homepage, a keynote, a feed).
- **Language** of voice and captions (default: the request's).
- **Length and shape:** about 1 minute · 1-2 minutes (recommended for an explainer) · 2-3 minutes · a vertical short (9:16,
  30-60 s).
- **Material:** none (research it) · files or a folder · a link.

Say with it how long a designed film takes, from the first source to the finished film, the waits for their answers included
(measured on a laptop): about 8 hours for a 46 s promo, 16 for a 2-minute explainer, 23 for 97 s made wholly in Blender.

A second screen only when it applies:
- **A product nobody has given material for**: its name and its promise in their words, a link or the app itself, and whether the
  moment that convinces can be recorded for real. Without these there is no true product film.
- **The form** of a launch whose request names none: a **short promo** told in pictures, type and music, no voice (15 · 30
  · 45 s; the default with no one to ask) · a **narrated product film** (1-2 min, for someone who has never used it).
- **How it is told**, when people and causes carry the subject and hardly anything of it was ever filmed or photographed (old history, a
  life, a habit, an idea told as a story): **acted by drawn figures** (stick figures; recommended there, and for a series with a cast
  that comes back) · **its real pictures, places and maps** (recommended when they exist). Not offered when the viewer must see the thing
  itself (a product, an app's steps, a place, footage that exists), when the data is the subject, or when a grief is recent. A user who asks for stick
  figures or a cartoon has answered. Drawn: read `references/toon.md` whole now, before the script, which is written for actions; its section 0 says what steps 3-8 become.
- **Brand assets** for a product or company film: logo + colours · colours only · none.
- **Music**: a short promo is scored; an explainer and a narrated product film have none under the voice unless the user
  asks; **a story, a history or a film about a place or person asks** (a score that follows the story, recommended · none).
The voice is not asked here: the user picks it at step 4, after hearing it.

### 2. Understand — the content (never skip, never delegate the reading)

Follow `references/research-and-plan.md`. You read the sources yourself.
- **The brief** (§1): capture every source a claim rests on, whole and in its own words (`scripts/sources.py fetch` / `add`,
  tiered and dated; a deck, PDF or image folder through `scripts/ingest.py`, the user's own clips through `scripts/broll.py add`), and write `<film_dir>/brief.json` (thesis,
  mechanism, evidence with `source_ref`, why_it_matters, the_one_thing, misconceptions, surprises, unknowns, coverage,
  source_health, self_check). While reading, collect what a film needs and a summary loses: the surprise, the person, the
  place, the object, the moment it happened. Gate: `python3 scripts/brief_qa.py <film_dir>`.
- **The content plan** (§2): dispatch `agents/content-planner.md` with the brief, the material and the purpose. Save
  `<film_dir>/content_plan.json`. Gate: `python3 scripts/pedagogy_qa.py <film_dir>`. Its beats are ideas, not shots.

**Checkpoint 0: the understanding, one screen, before a line is written.** In plain words, in the user's language: who
watches and what they will do with it; how the thing works, as the sources say it (our inference marked as such); the one
thing the viewer leaves with; the misconception the film corrects; the key terms, each with a one-line meaning. Ask: right,
write the script (recommended) · something is off. A misunderstanding is cheapest here.

### 3. Script — for the ear

Write `<film_dir>/script.json`: spoken lines grouped into **3-6 sequences**, each line one idea, in the plan's order; name the
sequence of the climax "payoff" (the audition plays it):
`{"language": "en", "target_seconds": 90, "sequences": [{"name": "opening", "lines": [{"id": "l01", "text": "…", "pause": 1.2}]}]}`
- **Tell it to one person.** Open on a tension they recognise and let them guess before you answer. Things happen because
  of other things (but, so, until), not next to them (and, also).
- **Somebody and something at stake.** The person in the plan's `person` appears as someone who wanted or lost something,
  only as the sources have them.
- **Leave the picture its half.** Do not describe what will be seen; say what it means. A line may be four words. Where the
  picture should land alone, give the line before it a `"pause"` (seconds) and write nothing.
- **A film about a product says one claim**, and its lines follow one example through it; features the example does not
  need are cut or share one line.
- Numbers said the way people say them, and few: a viewer keeps two or three. No filler, no AI tics
  (`references/anti-ai-voice.md`, `agents/scriptwriter.md`).
Fit the length with `scripts/pace.py <film_dir>` (`--budget` per line); too long, cut lines, never speed the voice. A film
with no voice: the same file is what the viewer READS, and step 4 is `scripts/type_clock.py` (build-rules, "The short
promo").

**Fact-check before a word is voiced.** Dispatch `agents/fact-checker.md` (fresh context, the film_dir, the purpose, and
`scripts/fact_pack.py <film_dir>`'s `fact_pack.md` to start on): the subject's most knowledgeable viewer checks every claim,
the unspoken ones too (each / all / only / because), against the passage that asserts it. Apply every fix, send back only
the changed lines, repeat until `python3 scripts/fact_qa.py <film_dir>` is OK. A line edited later is re-checked before it is
re-voiced.

### 4. Hear the script, choose the voice — then lock the cut

`python3 scripts/voxcpm_setup.py status`; on `ask:` ask once: **download VoxCPM2** (recommended: ~3.5 GB, local and offline
after, can clone a reference voice; `voxcpm_setup.py install`) · **edge-tts** (online, no download; remembered). Then
`python3 scripts/script_audition.py <film_dir>` speaks five lines into `audition.mp3`; `voice_qa.py <film_dir>` marks places to
listen for. Listen (an agent without ears uses `voice_asr_qa.py` and says so: the user's ear decides), fix what sounds
written.

**Checkpoint 1: script and audition.** Keep this voice (free, recommended) · **my reference clip** (the user's own voice or
one they have rights to, `voxcpm_setup.py reference`) · **MiniMax** (paid, most natural in Chinese) · **OpenAI** (paid) ·
Other (accent, gender, or a voice described in words: `--voice "voxcpm:design=…"`, offered only when the audition prints "as
described"). A paid pick: say how many characters it sends, take the key out of band, play
`voice_sample.py` candidates, re-audition with `--allow-paid`; never spend before the yes (`references/tts-voices.md`).

Voice every line with `scripts/say.py` (word timings, a pronunciation lexicon); join it with `scripts/voice_assemble.py`
(short pauses inside a line, a breath at each seam, the script's own `pause`s); hear it back with `python3
scripts/voice_asr_qa.py <film_dir>` (a dropped or doubled phrase or drifting captions are red; a misreading is fixed in the
lexicon, never in the caption). The join writes `<film_dir>/timeline.json` (`{fps, duration, lines: [{id, text, start, end, words}],
seams}`). **This timeline is the film's clock: every picture is built to it.**

### 5. Design — concepts, hero moments, keyframes (checkpoint 2)

1. **Dispatch the designer**: `agents/film-designer.md` (`topic-to-video:film-designer` when the plugin registers it; else a
   general-purpose agent given that file), **with effort "high"** and a fresh context, for the DESIGN only. Give it the
   brief, `content_plan.json`, `script.json`, `timeline.json`, the purpose and length, `input/`, the user's taste (`python3
   scripts/taste_ledger.py brief --stage all`) and profile (`user_profile.py brief`), and any earlier film on the subject;
   nothing about gates. It writes `design/`: `story.md`, `ideas.md`, `concepts.md` (three, and the choice), `moments.md`,
   the three **hero moments** as finished keyframes (`keyframes.jpg`), `siblings.jpg`, `objects.jpg`, `treatment.md`, and a
   draft `shot_plan.json`. It returns once in the middle, after `concepts.md`: the new claims its pictures make ("Claims the
   pictures make") go to `agents/fact-checker.md`, and the SAME agent goes on with the verdicts (SendMessage; else a new one given
   `design/`). A `pause` it asks for is set in `script.json` and
   re-timed with `voice_assemble.py`. The blocking, the build and every fix run at default effort, in a fresh agent with a short
   handoff, waiting on renders with `scripts/wait_until.py` (build-rules, "Agents, context and waiting").
2. **Checkpoint 2.** Show the three concepts (one line each), `design/keyframes.jpg` (any design target beside its keyframe,
   labelled not shipped), `design/siblings.jpg`, `design/objects.jpg` and a chosen Look's `ref/preview_sheet.jpg`, naming any object still UNVERIFIED. Ask: go with
   this concept · take another of the three · push it further. An approved Look is remembered (`user_profile.py set default
   look <id> --said "…" --purpose <purpose>`). **Non-interactive:** one round of `agents/keyframe-review.md` (fresh, effort
   "high") on the keyframes with each frame's line, `objects.jpg`, `siblings.jpg`, `surface_qa.py --stills` (CLAY) and any
   baseline film; the designer revises every frame it calls unclear or forgettable. One round, not a loop.
3. **A style the user named** constrains the concepts; it does not replace them. Drawn figures (step 1):
   `references/toon.md`, its kit `assets/html/toon/`, set up by `scripts/toon_new.py`. A brand's own colours and logo always apply.

### 5b. The animatic — the film on its real clock, rough (checkpoint 3)

Block the WHOLE film in `film.html` before the full build: every shot on the timeline with its subject, place, framing,
light and camera move; the heroes from the keyframes, the rest rough in polish, but every recurring object already its real
model. A page slow to seek (over ~1 s) blocks in draft (`const DRAFT = true`: `passes: 1, pixelRatio: 1`, no lens).
- **Shots drawn in Blender**: `python3 scripts/render_queue.py <film_dir> drafts` draws them all small and rough for the page, each with
  its real captions on `design/drafts_*.jpg`; what it calls NOT DRAWN or CAPTION HOME is fixed first.
- `python3 scripts/animatic.py <film_dir> --page film.html` cuts it to the real voice (`design/animatic.mp4`) and stops on a
  caption home that cannot be read on, words colliding or cut, a plan without `objects` or `physics`, a real subject shown
  through too few of its real pictures. Fix these before anyone watches.
- ONE round of `agents/keyframe-review.md` in its animatic mode, in the foreground, on `scripts/review_sheet.py <film_dir>
  --video=<film_dir>/design/animatic.mp4` and `design/objects.jpg`: every shot, every object. It fills the line ledger
  (`scripts/line_sheet.py <film_dir> --page film.html`); `line_sheet.py <film_dir> --check` must show no CONTRADICTS.
- **The blind first watch**: render a motion preview (`python3 scripts/animatic.py <film_dir> --motion`: the page itself at 15 fps with the
  film's sound, `design/motion_preview.mp4`) and dispatch `agents/blind-viewer.md`, fresh, told nothing but the file and
  `playback`. Fix every confusion it names. One blind viewer finds in minutes what every insider missed.

**Checkpoint 3: the user watches the animatic and the preview.** Say how long the renders will take (a Blender shot: one
final frame's seconds x its frames; `render_queue.py` adds them up). Ask: build it · change something (which shot, what). A
change here costs minutes; after the build, a re-render each. Never render the whole film at full quality before this.

### 6. Build — sequence by sequence, ONE pass

Build every shot to its approved blocking, render, check once, fix the reds and what the user named, re-render only those
frames, deliver. Aim under ~1.5x the film's frames in all (`film_status.py` counts them). A nicer easing or a tighter crop
nobody asked for goes on a "could improve" list in `NOTES.md`. A check is never satisfied by removing motion or design the
user approved.
- **Engine.** One HTML page for the film (`film.html`), every frame a pure function of time (`window.seek(t)`: no CSS
  transitions, timers or randomness), captured by `scripts/film_frames.py`. Which engine draws each 3D shot:
  `references/3d-engines.md`. Blender clips (`scripts/blender_clip.py`) and library shots are placed as frames.
- **The heroes first**, from the keyframes; then every other shot to its line in the treatment.
- **The unit is the sequence**: one world and one light, cut between framings on the voice (the cut lands ~0.1-0.2 s before the
  word); the world and the light change at a seam. `references/director-craft.md`, `references/shot-language.md`.
- **Screens, devices, objects, UI**: the real screens, made readable by the camera; the kit's devices; build-rules "Screens,
  devices and the product's UI". An app's operating steps are RECORDED (`scripts/app_record.py`), a terminal is captured
  (`scripts/term_capture.py`), never redrawn. Drawn things: build-rules "Objects".
- **Real material**: `imagefetch.py` (Commons, NASA), `asset_fetch.py`, `photo_depth.py` (a real photo moved by its own depth),
  `photo_print.py` (a real person's photograph whole on its own ground, or a world made in its print; never pasted),
  `broll.py`, `geo.py`, page captures; generated atmosphere (`imagegen --prompt`), never a fact.
- **Moves already tuned**, for small actions: `assets/html/moments.js`, `promo.js`, `explainer.js`, `motionkit.js`, `gsapseek.js`,
  `uikit.js`, `accents.js`, `math.js` (toolbox). **Accents** mark a moment the viewer should feel, sparingly
  (`references/director-craft.md` §4).
- **Type on screen is labels, keywords and numbers**, never the narration. Captions ≥ ~56 px and labels ≥ ~32 px on a 1080
  short side as rendered; smaller text is visibly texture. Inside a product's screen the camera comes closer; one element's
  text is never enlarged.
- **Camera moves have a job and an end**: they land and hold. Every shot has its subject on screen from its first frame.
- **Before a sequence is handed on**, look at its settled frames on one sheet and run `python3 scripts/film_qc.py <film_dir>
  --frames A-B`.
- **Blender shots: a final frame of each before the hours.** One file per shot, `renders/<id>.json`; `python3
  scripts/render_queue.py <film_dir> stills` draws one frame of each at final quality and says what the rest takes. Open the
  sheets, fix what is SOFT or wrong, SHOW THEM TO THE USER; `run <ids>` draws the shots they said yes to, in the background
  and while others are still being built (`references/3d-engines.md`, "The render queue").
- **A photoreal shot** has a `cine` spec and at most three blind rounds of `agents/realism-judge.md` (`references/3d-engines.md`,
  "Photoreal shots").

**Render** once the page is clean: `python3 scripts/film_qc.py <film_dir> --page`, then `python3 scripts/film_frames.py
<film_dir>` (it also writes the cut plan, `_plan.json`, from the page's `window.filmShots`). The sound is made while it runs.

### 7. Sound

- **Voice** levelled on the timeline; the mix at about -14 LUFS, true peak ≤ -2 dBTP (`scripts/mix.py`). A voice reads flat
  when every line has the same weight: silence before the payoff is the cheapest emphasis there is.
- **Music follows purpose** (step 1). When there is one it follows the story: chosen by tone and subject (`scripts/soundlib.py music
  --mood … --fits …`, or `scripts/score.py`, or the user's own), about 20 dB under the voice, out for a silence, risen into
  the climax. A short promo picks it BEFORE `type_clock.py`, and `soundlib.py fit` puts its downbeat on t=0. The climax is
  heard: short-term loudness climbs into it (`ebur128`). A narrated product film marks its opening and close with a ≤ 3 s sting.
- **Places have a sound.** Where the picture is somewhere, a quiet recorded or synthesised bed of that place, and real foley for
  what visibly happens (`scripts/sfx.py --cues` / `--library`); a few events, short, never game tones. A recorded tutorial sounds
  each click and key (`scripts/screenrec_cues.py`).

With the frames and the mix there: `python3 scripts/film_deliver.py <film_dir> --encode --no-copy` writes `final.mp4`.

### 8. Check, fix, deliver

1. `python3 scripts/film_qc.py <film_dir>`. **RED** is a defect a viewer cannot forgive: fix, re-render only those frames
   (`film_frames.py --from/--to`), re-run just the reds on them (`--frames A-B`), then encode once and run it whole on what ships.
   One round. **LOOK** and **WARN** are
   craft: judge them on the frames. A red you believe is wrong is PROVED on the frames with a control and recorded in
   `NOTES.md`, never silenced and never "fixed" by cutting good content.
2. **Look at the real film the way the user will**: every shot at its opening, middle and settled frame (`python3
   scripts/review_sheet.py <film_dir>`), settled frames at full size (`_review/full/`: name every region), every process against
   its `physics` line, every object beside its reference, the middle of every cut, and through every moving object.
3. **Accuracy, of words AND pictures**: `fact_qa` is OK on the words as they ship; a picture's order, size, axis and place say
   only what the fact check passed; count the parts of every drawn thing.
4. Write `NOTES.md` (what was made and why, what was found and fixed, what was not done). `python3 scripts/film_deliver.py
   <film_dir>` writes `final.srt` and the cover and copies them with the film to the Desktop. Say where it is, its length, and
   the one thing it says. Offer another size (re-composed for its shape), a change to any line, a different look.
5. **What the user teaches, the skill keeps**: a correction goes into `python3 scripts/taste_ledger.py add --said "<their
   words>" --rule "<the rule, with the condition it holds under>" --stage design|build|render`; what they say about themselves
   or a standing choice, into `user_profile.py set who|default|dial …`.

After steps 2, 4, 5, 5b, each sequence of 6, 7 and 8 run `scripts/run_cost.py --stage
<understand|script|design|animatic|build:<seq>|sound|deliver>`; over budget, look at what it names first, never drop a quality
step.

## Guardrails

- **Never fabricate**: no invented statistics, quotes, dates, features or sources. Unsure: say it as reported, keep it
  qualitative, or cut it. A demo value printed on screen is a claim, declared in `copy_ok.json`.
- **Say how it works only as the source says it.** A maker's positioning is not a mechanism; one member's fact is not every
  member's; a "because" the source does not state is our inference, checked or cut (`agents/fact-checker.md`).
- **Real brand assets only**: the real logo, colours and screens; never redraw a logo, never invent UI.
- **Imagery is faithful:** a generated image states no fact: never a real object, place, person, product, data, UI or text, never the
  key light (toolbox "Generated imagery"). A real one is shown with its real picture, its licence on record; credits are
  written from those records. A person's feelings or words are never invented.
- **A somber subject gets a sober look** (`references/visual-styles.md`).
- **Ask before spending money** (cloud TTS, paid images: `imagegen --budget` = the USD the user agreed).
- **Report honestly:** a red that cannot be fixed is reported with its output.

Other references: `research-and-plan.md` (step 2), `taste-notes.md` and `ingenuity.md` (the eye, the idea), `type-faces.md`, `video-looks.md`, `toon.md`,
`visual-styles.md`, `promo-shotcraft.md`, `promo-moves.md`, `explainer-moves.md`, `icons.md`, `pipeline-scripts.md` (every
script), `troubleshooting.md`, `engineering-case-law.md` (why the rules are what they are), `motion-grammar.md`,
`launch-film-study.md`, `craft-standard.md`.
