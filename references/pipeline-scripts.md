# Pipeline scripts — full reference

The full entry for each script: field semantics, flags, the measured history behind each rule, and the
library-maintenance tooling. The director path's commands are in `director-toolbox.md` and a voiced deck's in
`voice-a-deck.md`; entries that speak of the storyboard tiers (html pages, the remotion bespoke-shot tier) describe
code the director path still imports, whose workflow is frozen on tag `v4.0.0`. Read the entry for a script
before you change how you call it, set a `meta.*` field it reads that the index does not explain, or act on a
finding it prints that you do not understand.

- `scripts/style_spec.py <out_dir>`: validates `meta.style`, the film's DRAWING style as values on the fixed axes in
  `remotion/src/runtime/styleAxes.json` (one table, read by Python and the renderer).
  - ERROR: an unknown axis or value, or empty `refs` without `refs_missing`.
  - WARN: a spec that leaves every axis as drawn ("only the palette changes"), and `fill.mode: texture` with no
    surface.
  - `spec_sha256` is what a sign-off is pinned to; shortfalls and credits are notes, not the spec.
  - Procedure and axes: `references/style-engine.md`.
- `scripts/style_sample.py <out_dir> [--to <folder>]` | `--signoff`: the style sample the user approves BEFORE the
  full render.
  - It picks 2–3 beats the style can reach (an object, a diagram, a type-led beat) and renders them at 90% beside
    `style_refs/`. It adds a 2 s clip of the first in the Film (stepping and boil only show in motion).
  - It prints shortfalls, exempt beats and the recolour-only note, and delivers `<film> 风格样张.png/.mp4`.
  - With `surface.source: generated` it first asks Codex for the tile (`imagegen.texture`), or records the shortfall.
  - `--signoff` writes `meta.style_signoff {spec_sha256, sample_sha256, user_ok}`, and is run **only after the user
    said yes in chat**.
  - `render_remotion.style_refusal` refuses the full render without it, or when the spec changed since.
    `--sample` renders are allowed.
- `scripts/style_qa.py <out_dir> [--json]`: a delivery gate for a styled film (in `critic_brief --gates`). Every beat
  is rendered at 90% styled and unstyled; lines and fills are measured on a third render without the surface. It
  measures:
  - `edges`: 1 − IoU of colour-edge maps on a 3×3 blur;
  - `fills`: the drop in ramp pixels on a 15×15 blur;
  - `tooth`: high-frequency gain;
  - `tone`: the medium's mean shift.

  ERROR when:
  - an axis set away from as-drawn moved on no reachable beat ("a recolour");
  - a beat moved nothing while others did (unstyled, inconsistent);
  - a surface shifts the tone by more than 6 levels.

  Exempt beats (photograph, canvas) are listed and left out. It writes `_style/sheet.png`; look at it. The thresholds
  are measured: a pure 60° hue rotation moves edges 0.002, and real restyles move them 0.32–0.75.
- `scripts/dna_from_refs.py <out_dir> [--force] [--dry-run]`: the film's palette READ from its style references, the
  way `dna_from_deck.py` reads a deck. It produces:
  - ground: the most common colour on the references' side;
  - ink: the other end, pushed to 7:1;
  - two accents: the most saturated frequent colours, ≥ 40° of hue apart;
  - dim, surface and line, mixed from those.

  It writes `meta.design_dna` with a provenance block, keeps the board's own faces, and refuses with no reference on
  disk or an authored DNA (unless `--force`).
- `scripts/style_coverage.py <out_dir>` | `--motion`: which beats the style cannot reach and why, derived rather than
  listed (`register_energy.evidence_props()` photographs, a canvas grep). It warns past a quarter of the film.
  `--motion` lists the registers whose own easing the personality does not bend.
- `scripts/style_axis_gallery.py [--out references/style-axes.jpg]`: every axis value alone on ClayStack, cropped to
  the subject. Regenerate it after an axis or the engine changes, and look at it: it found shadows that fell nowhere
  and a `hatch` that drew `cel`.
- `scripts/style_spike.py <work> [--spec path] [--only=A,B]`: the engine's determinism and type-stillness measurement
  on `tests/fixtures/style/corpus.json` (twice, out of order across tabs, census lines matched by text).
- `scripts/ingest.py <input> <out_dir>` — pptx/pdf/image-folder → `frames/` + skeleton `storyboard.json` (pulls speaker notes from pptx).
- `scripts/tts.py <out_dir> [--only N]` — narration → `audio/` + real durations + `audio/NN.words.json` (per-word start times: edge's own, any other voice's from `word_align.py`), used for audio-synced HTML reveals; emits `.mp3`. With macOS `say`, emits `.wav` (rewrapped from say's AIFF, which the Remotion tier cannot read). Exit 1, naming the scenes, when a clip's words cannot be timed. **A voice the engine does not have is refused, never substituted:** `say -v <name>` exits 0 and reads in the system voice, so tts.py checks the name against `say -v ?` and errors (listing that language's installed voices); a bare edge id (`zh-CN-XiaoxiaoNeural`) is read as `edge:` (it used to go to `say`, wrong voice and no word times, silently), and the language's default `say` voice falls to an installed voice of that language. **`tts.py` REWRITES `storyboard.json`** (to store each clip's measured duration) — so run it (and any duration-editing pass of your own, e.g. tail-padding) **BEFORE you hand-set per-scene fields like `transition`**, or a later re-synth/duration pass that loads-then-saves the board will silently clobber those edits. Order: finalize audio & durations → THEN set transitions/motion → validate → render (render only READS the board, so it's safe after).
  **Every speech clip is MASTERED in place before its duration is measured:** loudness-normalised
  (EBU R128, I=-14) + trailing dead-air trimmed (tail-only — leading/internal timing untouched, so
  `words.json` word times stay valid), so levels are consistent across providers and the pacing gates
  see speech, not dead air. The re-padded tail carries the BETWEEN-SCENE PAUSE. Opt out of mastering
  with `meta.audio_master: false`.
  **`meta.scene_pause` (default 0.55s) is the pause the viewer HEARS between two scenes — not the pad.**
  The two are different on the remotion tier, and conflating them shipped a real defect: that tier
  cross-dissolves scene i+1 over the last `SEAM_FRAMES` (12 frames = 0.40s) of scene i, **audio
  included**, so a flat 0.42s pad left **0.18s** of silence at every one of a 37-beat film's 36 seams —
  *shorter than that film's own within-sentence comma pauses (up to 0.55s)*. The pause between two
  scenes was shorter than the pause between two clauses, which reads as the next scene cutting in
  before the sentence has landed. `tts.py` now converts `scene_pause` into a per-tier pad (remotion:
  `scene_pause + SEAM_FRAMES/fps`, parsed from `runtime/motion.ts` so the two cannot drift; html: the
  pause itself), so **both tiers sound the same**. `meta.audio_breath` still sets the RAW pad for a
  board that deliberately wants one.
  **The pause is MEASURED against the film's own full stop; `scene_pause` is only the FLOOR.** A fixed
  number cannot be right: how long a full stop lasts is a property of the voice, the language and the
  rate, none of which the skill chooses. Fixed at 0.55s it shipped a second, subtler version of the same
  defect — a seam of 0.72s against that film's own **0.57s within-beat sentence break**, only 27% longer
  for a change of picture, argument AND register, heard as each beat's last sentence being stopped rather
  than finished. So `tts.py` measures every clip's longest internal silence, takes the **75th percentile
  across the whole film** (`_film_sentence_pause` — the median lands between the one-sentence and
  two-sentence beats and describes neither; the max would let one dramatic pause set every seam) and
  targets that **plus a 0.45 s breath** (`SENTENCE_PAUSE_BREATH` — an increment, not the earlier 1.7× multiple,
  which turned an English voice's 0.90 s full stop into a 1.53 s hold), floored at `scene_pause` and capped at
  `MAX_SCENE_PAUSE` (1.5s) so it stays a pause. The reference is film-wide on purpose: per clip, a two-sentence beat would get a ~1.0s seam and
  a one-sentence beat 0.55s — the rhythm would change for a reason no viewer can perceive. A film with no
  measurable full stop (every beat one unbroken clause) falls back to the floor. `tts.py` prints the
  number it derived.
  **`scene_pause` is a PAUSE, not a reading buffer — keep it ≤~0.9 s.** Padding it to 2–3 s to
  "give time to read" makes each scene end on a frozen, silent frame that reads as the video hanging;
  reading time belongs in a slower `meta.tts_speed`, not a long dead tail (see `tts_speed` below).
- `scripts/beatgrid.py <out_dir>` (prints `beats.json`) / `--detect <track>` — the film's **BEAT GRID**, for a scored
  film only (remotion tier, `meta.sound_design` on, `meta.bgm` `"auto"` or a path; anything else never reaches it, and
  a music-free film voices, mixes and validates byte-identically to before — proved against 16a7af6). `tts.py` runs it
  at the pad stage, after mastering and the open/close holds, because that is the one place a beat can grow without a
  word moving: a clip only gains or loses silence at its TAIL, so `audio/NN.words.json` stays valid.
  **Tier 1** (`fit_to_cuts`) chooses tempo and phase FOR the cuts: frame-locked tempos first (60·fps/n — at 30 fps 90,
  94.7, 100, 105.9, 112.5, 120 BPM, where every beat IS a frame), the beat declaring `relation: payoff` (else `close`) on
  beat one of a bar. **Tier 2** (`snap_pads`) moves each cut onto its beat by stretching the tail of the clip before it
  — at most **+0.30 s**, or trimming at most **0.10 s** and never under the `scene_pause` floor (a voice whose full
  stop is unmeasurable has no slack, so it only stretches). A cut's picture moment is its seam's MIDDLE frame (inside
  a stage run: the beat's first frame; a scored film's close: its arrival, where `sfx` lands the closing impact), and
  "on the beat" is that frame or one before it (picture early: motion-research §3). A cut no beat reaches inside its
  window is left where it is and NAMED. `beats.json` keeps the grid, every cut before and after, each beat's added
  seconds and its base length (so `--only` re-plans instead of stacking pads). `render_remotion` reads it
  (`music_for_render`); if the board's beat lengths no longer match, the grid is re-fitted to the cuts as they are
  and it prints a WARNING — re-run `tts.py`. `meta.music: {bpm?, snap?: "beat"|"off", key?, seed?}` is checked by
  `validate.py` and refused by `tts.py` before any voice is made. **An author track** (`meta.bgm: <path>`) is
  detected and NEVER time-stretched: its head is skipped by less than a bar (`bgm_skip_s`) so its grid slides under
  the cuts. **Detection** is Ellis 2007 in numpy+scipy (librosa is not installed): mel flux at 8 kHz / 4 ms, tempo by
  weighted autocorrelation inside 70–145 BPM, DP beats, flux frames stamped at window end − hop (else ~30 ms early),
  the half-beat lock fixed on the low band, one constant tempo fitted. It returns **None, saying why**, unless the
  beats are steady (≤20 ms off one tempo), phased (robust contrast ≥3 against the period's other phases) and strong
  (onset level ≥2.5 σ): measured, synthetic beds 76–140 BPM and triplet swing 2–3 ms median error, noise / drones /
  speech-like bursts all refused; on 254 local Apple Loops the tempo is right on 78% and the gate keeps 139 of 198
  right grids and 9 of 56 wrong ones (~94% of returned grids right). The residual is a swung track read at 4/3 of its
  tempo — `meta.music.bpm` pins the search to ±3% of the author's tempo. Measured on a copy of the slidemaker-promo
  film (8 beats, one stage run, 7 boundaries): tier 1 alone, 81 ms mean cut-to-beat; tier 2, 105 → 24 ms on its
  chosen 120 BPM grid, 6 of 7 cuts on the beat, +0.43 s in all (max 0.20 s a beat), words untouched.
- `scripts/score.py [--bpm --seconds --seed --key --climax] out.wav` — the **GENERATED SCORE** `meta.bgm: "auto"` now
  is (it replaces `sfx.synth_pad`, a tempo-less drone, which remains only as the fallback below). Synthesised in numpy
  at 48 kHz ON the grid, so snapped cuts land on its beats by construction: falling-pitch kick, shaker and hat, a
  Karplus-Strong pluck arpeggio (fractional-delay loop — measured within 0.13 cents over its range, MIDI 62–88,
  where an integer delay would be up to 44 cents off), detuned band-limited saw pad through a lowpass that opens across each phrase, bass, a clap at the peak, a
  noise riser 150 Hz → 10 kHz over the two beats into the payoff (not into the close — the SFX closing sentence
  already builds there). One chord a bar from a seeded four-chord loop (I–V–vi–IV and relatives; `meta.music.key`
  pins the key, the seed defaults to the title's crc32); sections of 4 or 8 bars counted FROM the payoff; accents by
  velocity, never timing jitter; pumping computed from the kick times. Two stems: the BED (pad, pluck, bass, clap)
  ducks under the voice like the old pad; the PULSE (kick, shaker, hat, riser) is not ducked, so time is kept while
  the voice speaks. `sfx.mix` re-detects the rendered bed's beats against the grid before mixing — **median ≥10 ms
  and it is NOT mixed** (an ERROR line; the film falls back to the pad) — and prints how far the music sits under the
  voice. Measured: 48 beds (8 seeds × 6 tempos) 4.3 ms worst median; through the real chain 3.7 / 5.3 ms; on the
  promo copy the music sits 15.5 LU under the voice while it speaks and 9.8 LU under its level in the pauses (old pad,
  same film: 21.9 / 11.9); delivery −14.0 LUFS, −2.0 dBFS peak, 48 kHz. The listen-proxies (tests/test_score.py: no
  clipping, crest 10–18 dB, <50% of the energy under 100 Hz, ≥10% in 400 Hz–2 kHz) can say it is wrong, never that
  it is good. **A person must listen to it before delivery.**
- `scripts/soundlib.py fetch | list | credits <film_dir> [--write] | music [--mood M --fits F --bpm B] | fit <id> <film_dir>` — the **RECORDED SFX AND MUSIC LIBRARY** (Mixkit tracks and cinematic takes since 2026-12-09; `music` ranks the tracks by their tags, `fit` puts one on the film's clock) `sfx.py --library`
  plays: Kenney's CC0 UI Audio and Interface Sounds packs, named in `assets/sound/catalog.json` (zip sha256 pinned; the
  cue map: click = mouse press + release 82 ms apart, key, tick, pop, chime; every other cue synthesised), downloaded
  through each page's own no-donation link into `~/.topic-to-video/sound/` (`TTV_SOUND_DIR`) with `manifest.json`
  (source, licence, sha256, duration per sound) and `licences/<pack>.txt` (page, date, the pack's License.txt). Never in
  the repo. A page that no longer says "CC0 License", or a zip that is not the pinned one, is refused. Takes are
  level-matched to the synthesised cue's peak. The default for a recorded tutorial's `screenrec_cues.py` cues (the user
  preferred them on the Numbers tutorial, 2026-12-01). A FreePD music library was tried beside the generated score the
  same day and lost the blind A/B: removed.
- `scripts/theme.py <out_dir> [--mode light|dark] [--accent #hex] [--accent2 #hex] [--bg #hex] [--style <key>] [--brand-logo <png>]` —
  derive a topic-fitting palette from `frames/` (or the passed overrides) and write
  `<out_dir>/theme.css` (the HTML tier links it; the programmatic renderers parse the same
  semantic vars — one color world). Run before authoring pages OR programmatic scenes. Contrast is
  **gamma-correct WCAG** (true relative luminance): it enforces fg/bg ≥7:1, nudges a SAMPLED
  accent toward ≥3:1 on the bg (lightness only, capped ±0.15 to preserve the hue's character;
  an explicit `--accent` override is never touched), and picks `--on-accent` by whichever of
  black/white has the higher true contrast on the accent fill. **`--brand-logo <png>`** samples the
  logo's dominant non-neutral hue as the accent source (priority over frames; the SAMPLED contrast
  nudge still applies; explicit `--accent` still wins outright) — and when `<out_dir>/storyboard.json`
  carries `meta.brand.logo` and no accent/brand-logo flag was passed, that logo is **auto-used** as
  the brand source, so a branded deck's accent follows its mark by default. An out_dir themed BEFORE this fix
  may carry a low-contrast `--on-accent` in its theme.css — re-run `theme.py` to regenerate. It also
  emits **`--grain-amount`** per style — a printed/filmic style (risograph/manga/watercolor/terminal/
  noir/cartographic) gets a subtle fixed-seed **film grain** (motifs.css `body::after`, auto-applied,
  FREE tier), clean styles stay crisp at 0; a data-heavy page opts out with `<body class="no-grain">`.
- `scripts/named_objects_qa.py <out_dir>` + `scripts/named_lists.py` — **AN OBJECT THE VOICE NAMES IS SHOWN AS ITSELF** (fast delivery tier, remotion). `named_lists.lists_in` finds the lists a narration names: three or more English noun phrases each led by an article (the first may follow a lead-in: "Pick a template, a colour and a font"), or short Chinese nouns joined by 、/和/与/及; a run of adjectives, a pair, or proper names without articles are not lists. A beat declares `shot_fit.shows` {item: [words the frame carries — a heading, a file extension] | {"by": "picture"|"voice", "how"/"why"}}. The gate reads each named beat's settled frames (60% and 85%, from the render record's ranges) with screen_text, the caption band left out (the caption says every word by construction), and ERRORS on an item no frame shows (its declared words, else its own name); WARNS when the only evidence is under 16 px at 1080. `by` items are said in scope for the critic. validate WARNS of an undeclared list, an item `shows` leaves out, and a list told twice that does not agree (two lists sharing two items are one list); it ERRORS when one deviceSpec model is drawn by two Blender scenes (`blender_plate.device_model_lints`; a plate's model is its kit scene's or one its shot's fidelity record names). Why: the WorkBuddy film said "A report. A spreadsheet. A deck." over three identical blank cards, named the list again differently later, and kept a slab laptop beside the kit MacBook — every gate green; measured on it now: two named-object errors, the list warning, the device error.
- `scripts/brand_mark.py <out_dir>` — **IS A BRAND MARK THE PRODUCT'S OWN? READ ITS LETTERS.** A mark is a file under `assets/brand/`, `meta.brand.logo`/`logo_dark`, or an image under assets/, refs/, media/ or workshop/assets/ named as one (logo, logomark, wordmark, lockup, app icon) or whose sidecar `use` says it is one. The film USES it when it is the declared brand logo, named inside a string of the board or the workshop code (a comment that warns against a file is not a use), or its svg path data is pasted into the workshop code. Each used mark is drawn on a light and a dark ground (svg by headless Chrome, inlined; raster by PIL), read by `screen_text.recognize`, and its sidecar gets `identity: {sha256, name, reads, verdict}` — `match`, `mismatch`, or `no-text` (no letter in what was read: a symbol, or a date in a calendar icon). It is read against `meta.brand.name`, else **`meta.product`**; a third-party mark shown on purpose names its owner in its sidecar's `"brand"`. `validate.py` ERRORS on a used mark never read, changed since, read against another name, naming another product, or a symbol without `identity.confirmed` (the words of someone who knows — ask the user). Why: the WorkBuddy film took a file from the product's own docs site as its mark and built the palette from it; it was CodeBuddy's (the same site serves both), and a contact sheet caught it, not a gate. Calibrated on that film: its WorkBuddy marks read `WORK / BUDD〉-` (match), the CodeBuddy file `CODE / BUDDY` (mismatch); on the Grok Bot film the app icon and Gmail/Drive read nothing and Calendar `31` (all no-text). A mark neither named nor labelled is not found — label what you fetch.
- `scripts/dna_from_deck.py <out_dir> [--pptx deck.pptx] [--mode light|dark] [--dry-run] [--force]` — the
  remotion tier's **Design DNA from the deck's OWN theme**: reads the pptx theme (`scripts/pptx_theme.py`:
  scheme colours with sysClr resolved, major/minor typefaces, the master ground through its clrMap, the master
  most slides use) and the rendered frames (pixel-weighted, spread through the deck), and writes a complete
  `meta.design_dna` object with a `provenance` block naming where each token came from. Ground from the
  frames, ink at WCAG 7:1, a custom theme's accents at 3:1 with the hue kept, typefaces classified onto the
  faces `runtime/fonts.ts` bundles (the deck's Calibri cannot ship, its class can), the form grammar following
  that class. An Office-default theme is detected and demoted so no film goes Office-blue by accident. Never
  overwrites an authored DNA object (`--force`); fails loudly with nothing to derive from. Run it after ingest
  and before the shot-director, which retunes the object; `validate.py` warns when a custom-themed pptx ships
  under a preset. The html tier's `theme.py` is untouched — its palette still comes from frames/logo/flags.
- `scripts/imagegen.py <out_dir> [--key KEY]` — OPTIONAL paid step: generate AI **background/atmosphere
  art** via OpenAI `gpt-image-2` for scenes/pages that carry an `image_prompt`, cached under `.assets/`
  (re-runs are free). Auto-uses the Codex CLI (no key) when installed, else the paid API
  (`OPENAI_API_KEY`/`~/.openai_key`) ONLY under `meta.image_budget` = the USD the user approved (no budget: no
  call, the free fallback; each call's usage + USD in `.assets/imagegen_spend.jsonl`); `meta.image_provider` (`auto`/`codex`/`openai`) selects
  the path. Only acts when `meta.image_source == "openai"`. This is the **`atmosphere`/broll** class —
  generic, no facts — and it lives **behind HTML pages** (soft `.bg-soft` textures / a hero cover),
  never a standalone slideshow of generated stills (data stays in real HTML/charts — the "AI =
  background, code = data" split). `validate.py` enforces the three bright lines on such a background
  (backplane-only, no text/data, never a stand-in for a real named subject → that's `documentary`).
- `scripts/broll.py fetch --kind specific|generic "<query>" <out> [--candidates N | --pick K] [--size WxH]` and
  `broll.py conform <film_dir> <clip> [--from S] [--dur D] [--size WxH] [--grade JSON]` — real b-roll footage: a named
  subject from Commons video only, a generic scene from Mixkit stock video (no key); the record
  is imagefetch's shape, and conform writes native-fps frames declared in images_ok.json (toolbox, "B-roll").
- `scripts/asset_fetch.py <film_dir> polyhaven <id> [--res 2k] | svs <page> <file> [--rows R0-R1] | nasa-image <id> |
  nasa-3d <folder> | khronos <Model> | ambientcg <id> | smithsonian <record> | archive "<words>" | archive <item> <"words" |
  page | A-B> | font "<Family>"` —
  HDRIs, textures, models and rasters for 3D shots, a page of an old book or magazine (Internet Archive, out of US
  copyright by its date: words find the book, then its pages) and free typefaces (Google Fonts), from sources whose licence is on
  record (Poly Haven CC0, NASA public domain, Khronos per-model `legal`), each file's licence and credit in imagefetch's
  sidecar shape under `<film_dir>/assets/` (film_deliver credits them as "Assets"); anything else is refused. `--rows`
  reads rows of a huge uncompressed TIFF by HTTP range only.
- `scripts/imagefetch.py <query> <out_path> [--source commons|nasa] [--candidates N | --pick K] [--prefer W] [--min-width PX]
  [--require TERM...] [--duotone SHADOW HIGHLIGHT]`, and `imagefetch.py --check <film_dir>` / `--credits <film_dir>` — the
  **`documentary` (REAL-image) tier**, FREE + no key: search **Wikimedia Commons** for a
  license-clean (CC / Public-Domain) real photo/map/diagram of the ACTUAL named subject, download it,
  and write a sidecar `<out_path>.json` with the license + attribution. Unlike `imagegen` (generic
  atmosphere), this DEPICTS the real thing, so it can demonstrate the point directly (a real
  rail-network map, a real cityscape) — a FAITHFUL class (real + sourced + credited). API helpers:
  `search(query)`, `fetch(query,out,prefer=)` → attribution dict (or None if nothing license-clean),
  `attribution_line(meta)` for the on-screen `.credit`, and `duotone(in,out,shadow,highlight,mid=)`.
  `--source nasa` searches the NASA Image and Video Library (public domain, credit NASA). `--candidates N` lists the
  relevant candidates and draws them numbered on `<out>.candidates.jpg` (look, then `--pick K`); with `-` as `<out>` it only
  prints them, whole names, size and date. A query `File:<name>` (or its Commons page) fetches that very file. `--check` holds every
  picture a film page names (film.html, shots/, lib/) or a 3D scene loads (the code of `renders/*.json`) to a record — its sidecar, or `images_ok.json` (`from` a sourced
  file, `own`, `generated`); input/, clips/, work/ and design/ need none, nor does a brand mark `brand_mark.py` has read
  (its sidecar's `identity`; that check governs it) — under a licence a film may carry (film_qc
  "images"); `--credits` prints one credit per sourced picture, which film_deliver writes to `<stem>.credits.txt`.
  to tone a real image into the deck's palette ("treated to match" a styled deck). The design-director
  picks `media.treatment: none|atmosphere|documentary` per beat (see its agent + the Imagery
  faithfulness section); reach for `documentary` on CONCRETE topics (a city, place, real system).
- `scripts/render.py <out_dir> [--sample N] [--only N] [--vertical] [--reduced-motion] [--preview]` — storyboard → `out.mp4` + `out.srt`.
  **Ken Burns (image slides):** each frame is the move's FLOAT crop window (`_kenburns_window`) resampled whole by
  Pillow's Lanczos from the source's own pixels (`_kenburns_master`, the fit rebuilt at up to 1.5× the move's zoom)
  and piped to ffmpeg as rawvideo (`_kenburns_frames` → `_run_fed`) — sub-pixel exact, so a slow
  push or pan glides; jitter_qa reads it clean on the fixture films at 16:9/9:16/1:1 where the retired zoompan chain read
  0.22–0.59 px RMS (ERROR); image-slide clips encode with `-tune grain` (`_KB_X264`, headers pinned for the concat). `meta.motion_ss` is retired (ignored; validate warns). Bench and recipe: `ffmpeg-recipes.md` §1.
  On an HTML-tier film (at least one `type:"html"` page) the FULL render — not `--sample`, not `--preview` — also
  leaves `NOT_DELIVERED.md` with the review steps that remain; `critic_ledger.py --final` removes it (step 9e).
  **9:16 = the platform-safe profile** (`meta.safe_zone`, default `"social"`; `"none"` opts out; not in `caption_mode:
  band`), read from `remotion/src/runtime/safeZone.ts` as the remotion tier reads it: every page/frame is drawn in the
  scaled frame with its edges dissolving over the action-safe border into a margin decided per scene from its first
  frame — a solid pad of its own ground when its outer action-safe ring is flat, else its own edges extended and
  blurred, the overlay caption is
  `SAFE_CAPTION_SCALE` larger, wrapped short of the button column and fitted to the scaled page's caption band with its
  bottom on `captionBottomY`, the brand bug starts below the tabs, and the FULL render writes `out.cover.png` (a 3:4
  `cover.card` of beat 1's uncaptioned settled frame, or `meta.cover.beat`) — best-effort, `[render] no cover: …` when
  it cannot. Every other aspect, `band` mode and `safe_zone:"none"` render byte-identical to before.
  **Every clip leaves the graph in limited-range yuv420p, converted** (an html scene's Chrome JPEG frames are full
  range; tagged `pc`, the first html clip made the `-c copy` concat decode every later scene in the wrong range).
  **`--preview`** = the cheap ITERATION tier (~1.4–2× wall-clock; 2.5× fewer captured frames — per-scene fixed overheads eat part of the gain): 12fps captures + lighter JPEG, its own
  clip cache (`.clips_preview`) and `preview.mp4` output — temporally identical (captions/cues/word-sync
  are time-based), just choppier; never touches `out.mp4`/`.clips`. Use it while experimenting with
  design/register changes so iteration cost never argues against boldness; deliver with the full render.
  **Scene transitions:** a gentle dip-to-theme-bg at clip edges (video only — audio/durations
  untouched, so cache + `-c copy` concat + A/V gate still hold). `meta.transition` (`dip` default |
  `none`), `meta.transition_seconds` (0.2). **Per-scene override — the transition is SEMANTIC:**
  `slide.transition` (`dip` both edges · `in`/`out` one edge · `none`) + `slide.transition_seconds`
  override the meta default per scene; the design plan maps the beat's `relation` to it (continuation →
  hard cut; new-topic/payoff/close → an in-edge on the opener PLUS an out-edge on the predecessor —
  a dip needs both sides, validate lints unpaired edges) — see `references/motion-grammar.md`
  "Transition rhythm". **A DEPTH seam — `transition_in:{type:'focus'}`:** the rack-focus hand-off, the only cut in this
  vocabulary that happens in DEPTH rather than in the plane. The leaving beat slides OUT of the focal
  plane while the arriving one pulls INTO it, STAGGERED (they must not start on the same frame — that
  reads as one blurred screen, not a hand-off), with the opacity crossing late so the focus carries the
  cut rather than a dissolve wearing a blur. It cannot flash — racking focus redistributes light rather
  than adding any — so it is one of the two seams (with `carry`) allowed across a dark↔light boundary,
  and `seam_plan` routes a CROSSING `payoff` to it. Borrowed, with its parameters, from the
  video-shotcraft library's hand-off case law.
  **The other two DEPTH seams — `transition_in:{type:'through-dark'}` and `{type:'portal'}`:** a FLIGHT
  through darkness (the leaving beat recedes and its light goes out, the frame passes through black, the
  next subject comes forward out of it) and a PORTAL (an aperture opens on the composition's own centre and
  the next beat is already behind it at full size while the leaving one scales past the lens). The flight is
  the THIRD seam allowed across a dark↔light boundary, and it earns it most strongly of the three: the two
  beats never carry light at the same time, so no bright frame is ever added to a dark one — `seam_plan`
  routes a CROSSING `new-topic` to it, because a bridge line claims continuity and a chapter break is
  claiming the opposite. The portal is deliberately NOT exempt: a bright aperture opening on a dark field is
  precisely the flash the guard refuses, so on a crossing seam it is rewritten to the fade. Only their NAMES
  were recorded in the peer study, so unlike the focus relay their parameters are derived here — see the
  headers in `Film.tsx`. Aliases for `transition_style`: `flight`/`through-black`, `aperture`.
  **BOTH TIERS SPEAK ONE SEAM VOCABULARY (2026-09-20).** `fadethrough` (the same reset as a fade with the
  emphasis on what ARRIVES — leaves in 30% of the seam, the new content gets 70%), `drift` (a cross-fade that
  also travels ~24px in the reading direction) and `blur` (a rack-defocus coda, both beats soft across the
  middle, budget ONE per film) had html pictures and no remotion ones; `push` and `lift` had remotion pictures
  (`slide`, in its two directions) and no remotion WORD, so `transition_in:{type:'push'}` fell through to an
  anonymous fade. All five are now reachable from either spelling through the single resolver
  `render_remotion.seam_type`, and **`validate.py` ERRORS on a seam word this renderer cannot resolve** rather
  than letting the seam go quiet. `drift` and `blur` cross a dark↔light boundary (a translation adds no light,
  a Gaussian redistributes it); `fadethrough` does not. Every seam that fades its LEAVING half — these three
  and the focus relay — paints the beat's own ground under it (E15: two faded layers over nothing composite
  onto BLACK, measured 222 → 13.5 → 222 between two cream beats).
  **Transition STYLE — `meta.transition_style`** (`dip` default | `fadethrough` studio-timed dip |
  `drift` breath-with-direction | `push` horizontal page-push | `lift` vertical page-turn | `wipe`
  bg-sheet sweep | `blur` rack-defocus coda): what a seam LOOKS like, chosen ONCE per deck from the
  register's motion personality — a transition is a CLAIM about how two beats relate, never decoration
  (semantics + taste/rhythm rules + the doc-only match-cut/jump-cut/verbal-J-cut techniques:
  `references/motion-grammar.md` "Transition STYLE"). Each half is self-contained per clip so `-c copy`
  concat still holds; motion is eased and rides the audio-breath silence. Budget ~2-3 marked seams per
  video; never random; no spins. **Karaoke captions:** when `audio/NN.words.json`
  exists, the burned caption highlights the word being spoken, timed to the real word times — for
  space-delimited languages by word index, and for **CJK by CHAR-SPAN** (each token is located as a
  substring of the caption, so 中文 gets the same word-level highlight as English); falls back to
  line-level chunks with no word timings or when token matching is too weak. `meta.captions_karaoke`
  (`auto` default | `off`). The highlight colour is **contrast-picked per scene** against the caption band's
  ground (prefers `--accent`, else `--accent2`/gold/high-contrast b/w) AND kept distinct from the
  neighbouring words — so the spoken word never vanishes into an accent-fill / same-colour band.
  **Caption placement — `meta.caption_mode` (DEFAULT `overlay`):** the subtitle sits directly on the frame's
  own ground — no strip, no white/black halo, ink = the deck's own content colour for that ground, outline =
  the sampled ground; authors MUST keep content out of the bottom caption band (`caption_band_px`: 200 px ≈ 18.5% at 16:9, 257 px on 9:16/1:1/4:5 — keyframe_qa's finding prints the exact edge). `band` is the opt-in footer strip
  (`meta.caption_band` `flush` | `contrast`). The full rule and both modes live in `references/captions.md`
  "Placement". `meta.caption_scale` (default 1.0) tunes the caption font. Same rule on the remotion
  tier: the caption draws on the frame's ground (NO scrim rectangle), contrast-picked, shots reserve the
  band so nothing is occluded (see `references/captions.md`).
  **Timed callouts:** a callout carrying a `cue` anchor phrase (or an explicit `at` 0..1 fraction)
  appears at the moment its region is spoken — resolved via `cues` (the voice's word times; a text-position
  estimate only in a draft) — and holds to the clip end (a vanishing highlight reads as a glitch); untimed callouts
  show for the whole slide (unchanged). The Ken Burns camera is NOT re-aimed mid-clip. Off by default.
  **Motion intensity:** `meta.intensity` (`subtle`|`balanced` default|`bold`) + a per-scene
  `slide.intensity` (the design-director derives it from the beat's `energy`) scale the Ken Burns
  **move** (zoom-delta + pan) so a bold beat pushes harder and a subtle one drifts — the deck builds an
  energy arc (calm intro → bold payoff) instead of a uniform push (see `references/motion-grammar.md`
  "Shot grammar" + "Motion INTENSITY"). balanced/absent = unchanged; reduced-motion still wins. It's a
  gentle DIAL — `validate.py` accepts `intensity` (a tier or a non-negative multiplier) as a known field,
  and the render **clamps** the amplified move back under the zoom-delta/absolute-zoom/pan caps so a
  `bold` beat can never lurch past the gate. `shot` is authoring shorthand: the director must translate it
  into `motion.from/to/zoom` (render reads `motion`, not `shot`).
  **Audacity dial:** `meta.audacity` (`conservative`|`balanced` default|`bold`|`experimental`) is the
  RISK BUDGET for the video's `design_register` (its whole-video expressive identity — see the
  design-director step) — it scales how far the register/motion-personality/type push, so `bold` commits a
  vivid unmistakable register and `experimental` (opt-in) pushes hard and accepts a beat may be sent back.
  It is NOT a render knob and NEVER relaxes the floor: clarity, faithfulness, WCAG, and the
  keyframe/caption/overflow/AV gates are identical at every level — a register move that breaks one is
  redone in-register but in-bounds. `validate.py` accepts it as a known field (warns on a typo);
  design-director honours it when committing the register, design-critic (D2e) judges against it. It
  also sets the **register-contest width** (workflow 3.55): `conservative` skips the contest ·
  `balanced` 3 candidates · `bold` 5 · `experimental` 7 — and validate warns when a bold/experimental
  deck ships a register with no contest recorded.
  **Reduced motion:** `--reduced-motion` (or `meta.reduced_motion`) emits an accessibility variant —
  the image tier holds a static frame (to==from, no zoom/pan) and HTML reveals become opacity-only
  cross-fades (a `reduced-motion.css` linked last), still deterministic + seekable. It's an
  authoring-time opt-in variant (a baked mp4 can't read the viewer's OS setting), and it busts the
  clip cache.
- `scripts/cutout.py <in.png> <out.png> [--box x,y,w,h] [--tol 28] [--pad 6]`: cuts ONE shape (a character, a mark)
  out of a plain background by flood fill from the picture's (or box's) edge, so the background colour inside the shape
  (white eyes) stays; anti-aliased edge, trimmed with a transparent pad. For `stage3d` `st.inflate()`. Exit 1 when the
  shape touches the edge (cut off) or no plain background is found; 2 on a usage error.
- `scripts/promo_capture.py <dir> <url> --name=n [--width --height --full --wait --eval --select --max]` | `--boxes=<png>` | `--mark=<png> --box=x,y,w,h`
  is the raw material of a product beat (references/promo-film.md).
  - **Web.** One headless Chrome at deviceScaleFactor 2 opens the page and waits, bounded, for load, fonts and the
    decode of on-screen images. A slow page fails with its name and a hint, never a hang. `--eval` steps (split by a
    `;;;` line) run next, each settled. The capture writes `caps/n.png` and `caps/n.layout.json`:
    - every acting element's box in CSS px (controls, fields, cards, media, headings), de-duplicated;
    - the page's own title and description;
    - plus `n.boxes.jpg` to pick from.
  - **`--boxes`** finds the card-like rectangles (one fill and a visible edge) in a screenshot with no DOM. On
    WorkBuddy's screenshots it matched the hand-measured boxes within 1–2 px.
  - **`--mark`** cuts a logo from its own page, keying the flat ground to alpha (un-premultiplied, no halo).
  - Why: the first promo's boxes were measured by hand off grids, and a box one cell off is an element landing beside
    its slot.
- `scripts/promo_record.py <dir> <url> --name=n [--seconds=6] [--script=steps.json] [--setup="js ;;; js"] [--width --height --fps --wait]`
  records a page acting out a script (references/promo-film.md "Recordings").
  - **Clock.** After load and `--setup` (real time, awaited: put async work here), the time the page can see is
    replaced (`CLOCK_JS`): performance.now, Date, setTimeout/setInterval and requestAnimationFrame run on a clock the
    recorder advances exactly 1000/fps ms per frame (due timers in order, then one rAF round). The page itself renders
    in real time, so every screenshot has a frame. One 2x JPEG (q95) per frame, encoded crf 14.
    - Why not Chrome's virtual time (the first design): under budgets under ~100 ms a still page produced NO new
      frame and captureScreenshot waited forever. 30 fps never recorded on a still page; it passed only on pages that
      never stop animating, and at 10 fps (the Carbon end-to-end run hit it at 30/25/20/15 fps).
  - **Animations pinned by hand.** Each frame, every `document.getAnimations()` entry is paused and set to
    (frame time − first seen). Why: transform/opacity animations run on the compositor, on its own clock. Under
    virtual time a 0.5 s transform transition read 2/3 pace, then snapped to its end, its first frame varying run to
    run. Pinned, the tests read exactly 0, 20, 40 … 300 px at 30 fps (and 60 px steps at 10 fps) for a CSS
    transition, a rAF loop and a setTimeout-delayed start alike.
  - **Scroll is driven by us** (eased instant `scrollTo` per frame): a smooth `scrollBy` runs on the compositor, off
    the frame clock. A `scrollTo` promise is not awaited, and neither is a script `eval` step.
  - Writes `caps/n.mp4`, `caps/n.png` (poster), `caps/n.layout.json` (elements + `events` with frames).
- `scripts/stereo.py` (library): `pan`, `sweep` (follows the sound's cumulative energy, so a late-swelling whoosh
  crosses the field while loud), `widen` (dry centre + two decorrelated rooms: a delayed copy would comb in mono),
  `place(x, how)`, `measure(lr)` (corr, mono fold-down loss, balance). Used by promo_film's mix with
  `sfx.build_sfx_stereo` (same takes, repeats and peak alignment as `build_sfx_track`, whose mono output is
  byte-identical after the shared refactor).
- `scripts/picture_glide_qa.py <out_dir|promo_dir> [--spec=] [--video=]` | `--clip <mp4> [--from --to]` | `--calibrate`:
  does a PICTURE under a moving camera glide or step? It reads the pixels.
  - **Method.**
    - Textured tiles on a grid are phase-correlated per frame pair at sub-pixel precision (upsample 20).
    - A tile judges only the directions its texture pins down above the delivery grain (`structure()`: the
      structure tensor after a 1 px blur). Both, when its smaller eigenvalue clears `CORNER_FLOOR` (0.08); only the
      shift ACROSS its one strong direction when the larger clears twice that (a beam, a limb band, an edge), and the
      camera field is fitted to that component alone; none for a smooth ramp. The step error is judged on those
      readings; the shimmer is read as before, on every tile with contrast (leaving the ramps out of its median
      turned content acts into shimmer: a fan swinging into a ruler, a diagram's travelling waves, 13-27 %).
      Why (2026-12-02): on the v4.0.0 sky film s02 (a locked camera), s11 (a glow brightening) and s19 (the sky
      recomputed while the ridge stood at 0,0 px) read 0.12-0.13 px STEPS from sky-ramp and beam tiles whose
      readings were the grain (smaller eigenvalue 0.01-0.03; ridges 0.5-1.7). The captions were not the cause: the
      tiles stop at 80 % of the height, above the caption home. Old vs new on the real films and a generated set
      (staircases, 1 px steps, a dim photo, a bilinear photo creep, a diagonal stair on a limb photo, a stair under
      changing light): every generated red still red.
    - Each tile's shift series is compared with its own smoothed self (Savitzky-Golay, 9 frames).
    - The error counts only on SLOW stretches: 0.05-6 px a frame, 4+ pairs from a fast move. A staircase shows there,
      and a fast move's own acceleration is not one.
    - The verdict is the median tile's RMS. Over 0.12 px, the beat steps.
    - Calibrated: a glide reads 0.067, a whole-pixel staircase 0.556.
  - **Why.**
    - jitter_qa judges TYPE against the DOM and leaves pictures out of scope. shake_qa judges vibration-in-place,
      which a staircase is not.
    - A Wikipedia capture under ProductPage's first camera stepped and the viewer saw 文字和图像抖动. The camera set
      CSS `zoom` per frame, so the page was re-laid out and rounded at each zoom. It read 0.16-0.29 px on the beats
      and 0.37 on a probe push, while shake_qa said OK.
    - After the raster camera (laid out once, `will-change` pins the raster across parallel render tabs, soft
      containment, no clock warp, a smooth timeline stretch) it reads 0.02-0.08.
  - **Shimmer.** On frames where the whole picture CREEPS (median tile > 0.03 px a frame, p75 < 0.9), it also measures
    the frame-to-frame change of each tile's sharpness (Laplacian variance after a 1 px Gaussian, so the grain and the
    codec are not read as detail), sustained over at least 12 frames. Over 4 %, the beat shimmers.
    - A sharp page creeping under a pixel a frame breathes at speed × 30 Hz: a compositor resamples bilinearly, crisp on
      a whole pixel and soft half-way.
    - Calibrated: text pages and pictures creeping bilinearly at 0.17 px/frame read 4.2–16 %, a held page 0, the grain
      and the codec on a good creep 1–2.4 %.
  - **Where it runs.**
    - promo_film.py runs it after every render.
    - A failing page shot is re-judged on a camera-only render (its acts removed). A sparse page whose texture is its
      popping elements measures the acts, not the camera.
- `scripts/promo_film.py <dir> [--spec=promo.json] [--check] [--stills=f,f] [--no-sound] [--bgm=file|auto] [--out=]`
  renders a launch/promo film with no narration, written as a shot table (composition `PromoFilm`).
  - **Check.** `check()` refuses, by name:
    - a missing capture, or a `w`/`h` that is not the capture's CSS size;
    - an effective zoom past the capture's density (zoom is authored at a 1920-wide reference, so the cap holds at
      every aspect);
    - keys out of order or aimed off the capture, a box off its capture (or off the OTHER capture a `pop` takes its
      element from), an unknown act;
    - a cut that is not carry/flash/hard/through/morph, a `morph` into the first shot or a `morphFrom` outside the
      frame, a `count` whose `to` is not a number, a missing recording or its video, an outro recalling a non-page shot;
    - accent ink under 4.5:1 on the paper.
    - Shot lengths outside the band are advised, not refused.
  - **`derive_look`** fills a look from `{accent, mode}`.
  - **`plan_sfx`** pins the synthesized cues to the table's actions (sfx.cue, mixed SFX-only or over `--bgm`). The
    cues used are written to `promo_sfx.json`; a spec `sfx` list replaces the plan.
  - Why: the reference product films are a different kind of film from a narrated explainer, and this makes that
    kind of film data (references/promo-film.md).
- `scripts/render_remotion.py <out_dir>` with **`meta.renderer:"remotion"`** — the **cinematic tier**
  (recommended for launch / promo / story — NOT for every video; `scripts/tier_advice.py` decides from the
  purpose and topic, see interview ③): a **bespoke-shot LIBRARY** where every beat is a hand-written, topic-driven design language (the
  registers catalogued in `remotion/LIBRARY.md`), sequenced into a narrated film with cross-dissolve
  transitions + scene-relative captions + per-scene edge-tts narration (served via `--public-dir=<out_dir>`).
  **IT RENDERS ONE BEAT AT A TIME AND KEEPS WHAT DID NOT CHANGE** (`scripts/remotion_segments.py`). Each beat's
  share of the timeline — from the seam into it to the frame before the next beat — is rendered from the SAME
  props with `--frames`, so it is the same film by construction, and kept in `<out_dir>/.remotion_segments/`
  under a key of everything those frames depend on (the beat and the one before it — its tail plays under the
  seam — the film-wide props, the content of every file a prop names, the absolute frames, the code). Video is
  joined by stream copy; audio travels as lossless PCM, joined sample-exact and encoded once. Measured on the
  37-beat job-hunt film: all 5362 frames ≥44 dB PSNR against a one-pass render, every beat's voice within
  ±0.33 ms of it (a one-pass render rounds each beat onto a whole millisecond and starts its whole track
  42.7 ms late — AAC priming it never trims; the joined film places each beat on its frame). What an edit
  costs: a **visual** edit (a prop, a register, a ground, a seam — the shot-critic loop) re-renders that beat
  and the next — **43 s** end to end, keyframes included, against **6:20** for the whole film; a **narration**
  edit changes that beat's length and re-renders **every later beat**, because the Atmosphere under the film
  pulses on the absolute frame and nothing guarantees it is covered (open-work D4). The first render is ~25%
  slower than one pass (**7:55 vs 6:20**: each segment pays a browser start-up; the bundle is built once). A
  render that dies keeps its finished beats — re-running is a resume. **THE LIBRARY IS KEYED PER BEAT
  (2026-11-12).** The film-wide part of the key is only what the entry reaches without going through a register
  (Film, the seams, the runtime Film imports, the stages, the objects, the fonts, the config: `LibrarySplit.core`);
  each beat adds the register-only modules ITS registers reach, its workshop code's `@runtime/…` imports included.
  So an edit to a register, a kit, or one of the ~25 runtime modules only registers import re-renders only the beats
  that draw it, and a film built in its workshop keeps every beat when a library register changes. Sound because a
  register-only module does nothing when it loads (`registry.ts` loads all of them; pinned by
  `test_no_register_only_module_does_anything_when_it_is_loaded`); conservative where it cannot see (a shot it cannot
  find keys on every register; a stylesheet stays film-wide). A plate's screen keys the same way
  (`library_code`). Measured on ANC (24 beats): an edit to `runtime/kineticWord.tsx` re-rendered beats 2, 3 and 24 in
  **2:19** against **6:56** for all 24, and the joined film matched a fresh, cache-less render of the same code on every
  beat to the run-to-run noise (≤ 0.28 mean grey, no frame > 0.5; the edited beat itself moved 4.9). The two fixed
  films (job-hunt, WorkBuddy) reach no register-only library file, so a library register edit re-renders none of
  their beats; an edit to Film or the runtime it imports still re-renders all. **`python3 scripts/remotion_segments.py
  <out_dir>`** lists which beats the next render would redo, read from the board as it is now. `--whole`,
  `meta.segment_cache: false` or `REMOTION_SEGMENTS=0` render in one pass as before; a disagreement between
  the segment model and the film is never shipped — it is reported and the film is rendered whole.
  **DEVICES AND THE PRODUCT'S OWN SCREENS.** `DeviceDemo` performs one operation — type, tap, scroll, drag — on
  a phone, tablet, laptop or monitor showing the user's own screenshots or recording, each step on the words
  the narration says; `DeviceHero` shows the product on its device with one screen whole. The step script is
  written in `shot_props.steps` and checked and scheduled by `scripts/device_script.py` (text targets are found
  in the screenshot on a Mac; too many steps for a beat is refused in seconds). The step format — targets as
  fractions of the visible screen or recognised words, cues, the time each step needs, what a recording allows —
  is the **Step script** section of `remotion/cards/DeviceDemo.md`. Spec:
  `docs/superpowers/specs/2026-09-26-device-layer-design.md`. **The device is the real model**:
  `scripts/device_models.py <image>` names the model a capture came from by its exact pixel size (416x496 = a 46 mm
  Apple Watch Series 12, 1206x2622 = a 6.3-inch iPhone; sources in `runtime/deviceSpec.json` `models`), and the
  beat draws that model's proportions; an unknown size is drawn on the generic kind with a WARN naming it.
  `scripts/device_fidelity_qa.py <out_dir>` (and validate, through `device_script.check_slide`) checks the model
  against a named `model`, the crop or pad inside the aspect tolerance, the capture's magnification at the
  media_res_qa scales, concentric corners and even bezels, a picture that is already a mockup, and a workshop shot
  that draws a known device's capture without the kit. A label set ON the device is `text_safe_qa`'s finding
  ("ON THE DEVICE", runtime/textSafe `device`).
  **THE CUT IS PART OF THE DESIGN — and it has to be authored, not assumed.** The tier implements five seams:
  `clock` `slide` `wipe` `dissolve` and **`carry`**, a collapse-to-line match-cut that reads as CONTINUITY
  rather than a swap and is the one seam allowed to cross a dark↔light boundary (its neutral bridge line IS
  the luminance dip; every other kinetic mark placed on such a boundary is silently forced back to a fade by
  `Film.tsx`'s guard). **None of that reaches a film unless something writes `transition_in`.** A delivered
  35-beat film shipped with all 34 cuts identical because the key was never in the storyboard at all — the
  capability was complete and unreached, which is indistinguishable from absent. Two things close it:
  **`python3 scripts/seam_plan.py <out_dir>`** derives ~2-3 MARKED seams from the `relation` each beat already
  declares (`new-topic` → `clock`, the frame opens onto a different subject · `payoff` → `dissolve`, setup and
  result share the screen · `close` → `carry`; `continuation` is never marked, because most cuts should be
  invisible and a mark only reads as punctuation while it stays rare), keeping them ≥5 beats apart and
  luminance-safe; and `validate.py` WARNS when a film of ≥12 beats carries no mark at all, or when more than
  ~1-in-8 are marked. An explicit authored `transition_in` always wins over the plan. Where the beats' registers
  draw ANCHORS (`python3 scripts/carry_anchors.py [Register]` lists them, read from the source) the plan reaches for
  the anchored seams — `container`, `grow`, `through-window`, `punch` — and sets `camera.handoff` on a move that
  continues across an unmarked cut; `references/motion-grammar.md` "The anchored seams" says when each is right.
  **REAL IMAGERY IS EVIDENCE, SO GIVE IT THE FRAME.** `imagefetch.py` returns license-clean photographs of
  the ACTUAL subject, and the tier used to spend them as insets: measured on a delivered film about a
  physical city, the real images occupied 5.3%, 8.5% and 16.3% of the frame — the evidence was a footnote in
  a film of drawings. **`PhotoPlate`** is the shape that was missing: the photograph mounted as a plate that
  IS the frame (~32%+, aspect-capped so an arbitrary image is not cropped to a slit), with the film's own
  numbered marks placed at points in it and arriving as the narration names them. Reach for it on a CONCRETE
  topic whenever the claim is "look at the actual thing"; the library's other image registers answer
  different questions (ScanReconstruct = revealed by its process, MuseumLabel = cited beside a catalogue
  label, RealVersus = A against B).
  **Attribution is a licence condition, not a caption.** `validate.py` now ERRORS when a beat shows a
  `media/*` file whose sidecar names an author the beat does not credit — matched on name TOKENS, because
  Commons writes 'Koning, J.P. de (fotograaf)' where a credit reads 'J.P. de Koning'. This caught a credit
  naming the wrong photographer entirely. Take the credit FROM the sidecar; never type it from memory.
  **SPACE — depth and a motivated camera (`remotion/src/runtime/depth.tsx`).** Two things, and both are
  measured rather than assumed. **Depth is 2D on purpose:** a text-dense shot under
  `perspective(1200px) translateZ(50px)` loses 38% of its glyph edge strength and is plainly fuzzy, because a
  3D-composited layer is promoted, rasterized once at layout size and GPU-upscaled; the same shot under a
  plain 2D `scale` is indistinguishable from the baseline. (video-shotcraft answers this with layout-level
  CSS `zoom`; the answer here is not to put text on a Z plane.) So `<Plane depth={DEPTH.behind}>` builds depth
  from the cues that survive — SIZE, FOCUS, SHADOW, PARALLAX — and the type stays sharp. Use it only where it
  ENCODES the beat: `PlanPalimpsest` puts the earlier survey one plane back because "two plans in register on
  the same ground" is the register's whole claim and a flat drawing can only assert it. A shot that scatters
  things across planes for the look of it is decoration.
  **FOCUS is the depth cue that says which one matters (`runtime/focus.ts`).** `focusAt(d, U)` returns one
  recession — opacity, blur, brightness and scale together, blur as a fraction of the frame's short side — so a
  film's off-focus material recedes the same way in every shot instead of each one inventing three numbers;
  `focusFilter` returns NOTHING in focus, so sharp type is never promoted to a filter layer. Reach for it
  whenever a shot shows several things and means one: `SurfaceCarousel`'s corridor, and `PointerTour`, which
  needs it most — a flat interface under a moving camera reads as a page scrolling until the part the lens is
  not on goes soft.
  **SOUND — a register can read the film's own narration (`runtime/voice.tsx`).** `<Voice samples={n}>{({bars,
  level}) => …}</Voice>` analyses the BEAT's mp3 (the Film provides it; nothing to author), so an audio
  register goes quiet when the speaker does. Standalone stills and the energy sweep get a deterministic
  synthetic voice with the same shape, gaps included, so the still stays evidence about the film.
  `VoiceSignal` (a mirrored bank) and `SpectrumPulse` (a ring) are the worked examples.
  **The camera is per-BEAT and motivated.** The film-wide sinusoidal drift (`meta.camera_drift`) has no
  relationship to anything being said, which is exactly why it reads as a wobble once noticed — it stays off
  by default. `slide.camera:{move:'push'|'pull'|'hold'}` moves for a reason: `payoff` → push (look closer at
  what is here), `close`/opener → pull (here is the whole of it), everything else holds. `seam_plan.py` derives
  ~2-4 moving beats from `relation` alongside the seams. Moves ride `useT()`, so a cut never happens over a
  moving camera, and the amount is clamped by `maxCameraPush()` — a push scales about the CONTENT zone, and
  without that clamp it would drive the lowest content down onto the burned caption.
  **`meta.design_dna.seam`** sets the film's NATIVE cut — what an *unmarked* seam becomes. The five shipped
  presets get theirs from a switch (terminal → screen-clear, editorial/blueprint → a sheet laid down), but a
  **bespoke direction matched no case and fell through to an anonymous cross-fade**, so declare it:
  `seam:{type:'wipe',direction:'from-bottom'}` for a sheet-over-sheet world, or `{type:'fade'}` to say plainly
  that a plain cut is the intent.
  **GLOBAL VISUAL SYSTEM (Design DNA):** the chosen template is NOT a set of reusable frames — it is the film's
  whole visual system. The **shot-director** FIRST expands it into an explicit **`meta.design_dna`** (an artifact:
  type / palette / container / motion / annotation grammar — `remotion/src/runtime/dna.tsx` `DesignDNA`, terminal
  preset `TERMINAL_DNA`). The DNA is provided to the Film at render (a `DesignDNAContext`) and every DNA-migrated
  register READS it via `useDNA()`, so a library register contributes only its STRUCTURE and the DNA contributes
  the VISUAL IDENTITY — 19 different compositions read as ONE visual universe (the remotion analogue of the html
  tier's `theme.css`; reuse the structural idea, NOT the visual identity). No explicit `design_dna` + a preset-mapped
  `shot_template` → `render_remotion.py` auto-applies the preset; neither → shots render their original hardcoded
  looks (`validate.py` warns). **Three-layer model + Style Assimilation (style-AGNOSTIC — see references/remotion-
  shot-authoring.md §C2 + shot-director Step 0.7):** consistency ≠ repetition. Only 2-3 ANCHOR beats show the
  explicit style CONTAINER (terminal window / glass hero / drawing sheet); every OTHER beat inherits the DNA
  grammar on OPEN canvas with a per-content layout, and reveals via the style's native action→result MOTION. Each
  shot is ASSIMILATED into the DNA (≥2-3 of type/layout/components/motion/transition/metaphor); a shot that could
  move to a different style unnoticed is rejected. This holds for ANY template — `runtime/dna.tsx` ships DNA
  presets (terminal / editorial / product-apple / blueprint / neutral) + the reusable `TermFrame` (surface-vs-open
  + action→result); terminal's `Term*` family is the worked example of style-native components. shot-critic **S11**
  audits per-frame DNA coverage + monotony + the "remove the themed shots — can you still infer the design
  language?" final test.
  **FORMS COME FROM THE SUBJECT, NOT FROM THE CATALOGUE.** A design language has two layers: the ATMOSPHERE
  (palette/type/motion — the direction contest conceives that from the topic) and the **FORM VOCABULARY**,
  meaning what kind of OBJECT each frame is: a dictionary entry, a stratigraphic column, a ledger, a
  departure board, a score, a docket, a patent plate. That second layer used to arrive from `LIBRARY.md`,
  which meant **whatever the catalogue was mostly made of became every film's vocabulary** — a city
  documentary came out of this library speaking developer-tool (six terminal shots, a SaaS dashboard under a
  children's book character, a factory conveyor belt for people cycling to a station: 16 of 35 beats, every
  one passing its own gates). So the director now DERIVES 6–10 forms from the subject BEFORE opening the
  catalogue (`agents/shot-director.md` step 0.5), records them as `meta.form_vocabulary`, and each beat names
  the one it realises in `shot_fit.form`. Two gates make it stick: `validate.py` ERRORS on a beat with no
  `shot_fit.form` or one outside the derivation, and — because every register carries a `PROVENANCE`, the
  world its idiom comes from (`product-ui`, `developer-tooling`, `print-editorial`, `survey-archive`,
  `industrial`, `scientific`, `photographic`, `craft-handmade`, …; `scripts/shot_director.PROVENANCE`) — it
  ERRORS on a beat drawing from a world the film did not declare in `meta.idiom_world`. **What that cannot
  catch:** one beat misusing an IN-world idiom (an industrial belt is fine in a harbour film and still wrong
  for people cycling to a station). That stays the shot-critic's S10 meaning judgement. When a derived form
  has no register, **BUILD it** — the normal case on a subject the library has not met, and how families J
  (survey: map plate, strata column, plan palimpsest, growth profile, technical plate) and JA (archive:
  gazetteer entry, tally ledger, museum label, inscription) came to exist.
  **A register may only put on screen what the FILM supplied.** Four times in one review a viewer found
  words that had nothing to do with the subject — `WORKBUDDY` on a title card, `©2026 · LOCAL` in a corner,
  `DASHBOARD` over a children's book character, `x:960 y:540` (the centre of a 1920×1080 frame) beside a
  cathedral as though it measured it. Every gate was green each time, for one reason: `shot_proof`'s
  demo-default check compares a beat's props against the register's prop DEFAULTS, so a string literal
  written into the JSX is invisible to it — there is no default to differ from, and it prints on every film
  that ever uses that register. So: **every word comes from a prop**, or is declared as belonging to the
  form (`export const INTRINSIC_TEXT = ['REC', '▶ PLAY']` — an axis label, a status light).
  The same rule binds NUMBERS, and there a word-scan is blind: `BlueprintGrid` rendered `{specN}`, where
  `specN` counted `0 → 100` off the clock, so it printed a confident **100%** over a beat whose claim was
  that the cathedral's nave was *never finished* — and would have printed one over any topic that reached
  for the register. `100%` has no letters in it. So the check follows PROVENANCE instead of shape: a
  rendered value must trace back to a prop, or the readout is not drawn at all. **A measurement gets a prop
  with NO default** — unlike copy, where the literal becomes the default — because a defaulted number is
  still a fabricated number on every film that omits it.
  A number that belongs to the FORM rather than the topic — a tape deck's running timecode, a frame counter
  — is declared like intrinsic text: `export const INTRINSIC_READOUT = true;`. And **`SHOT_LUMA` in
  `shotLuma.ts` must be MEASURED, never guessed**: `register_shot.py` writes `'dark'` as a placeholder for
  every new register and nothing used to come back for it, so nine cream-coloured registers all declared
  themselves dark and the luminance guard that exists to stop a bright-over-dark flash was reading the
  opposite of the truth. The placeholder is marked `PROVISIONAL` now and
  **`python3 scripts/measure_ground_luma.py --luma [--emit|--check]`** renders each shot on its own defaults
  and derives the value from the pixels. (`SHOT_LUMA` describes a register on its OWN palette — under a film's
  DNA the same register may paint an entirely different ground, which is why the seam guard resolves through
  `DNA_GROUND_TOKEN` first and falls back to this bucket only when it cannot.)
  `python3 scripts/onscreen_text_qa.py` reports all three, plus type sized in bare px (which does not scale: a
  44px caption is 2.3% of a 1920-wide frame and 4.1% of a 1080-wide portrait one), plus **a prop the register
  declares and never reads** and **a prop default it also writes as a bare literal** — two shapes of the same
  lie, in which the film's copy is accepted and silently discarded while a hardcoded word draws instead.
  A test ratchets the count so the library cannot regrow it. **Never invent a number** — a readout comes from props or is
  absent. And **a label beside a point is clamped into its box** with `placeLabel()` from `runtime/layout`:
  choosing a side by `x > 0.5` reads the point's half rather than the room left, so a point near an edge
  pushes its label out of the container — two city names crossed a map plate's border that way. No raster
  check can catch that one, because text crossing a drawn border and a full-bleed field reaching the frame
  edge are the same pixels; it is prevented at the source instead.
    **`meta.design_dna.motif` — the film's MATERIAL.** Every register draws its own structure and nothing else,
  so a themed film is a set of clean but bare frames: right palette, right type, no material. A motif states
  the subject's own surface once and every frame inherits it — `coursing` (a built subject) · `waterline` ·
  `graticule` (mapped/measured) · `hatch` (printed) · `deckle` (written) · `contour` · `staff` (notation) —
  drawn by `runtime/motif.tsx` above the shots and below the caption, blended as ink on paper (`multiply` on
  a light ground, `screen` on a dark one) so it never prints across the type. Keep it near 0.05: removing it
  should make the film look flatter without anyone being able to name what left.
  **ICONS ARE THE DEFAULT ON A LABELLED LIST.** `remotion/src/runtime/icons.tsx` is one coherent line family
  (same 24-grid / 2-stroke / round caps as the html tier, so both read as one system). Before it, a register
  with a list drew an abstract mark chosen by INDEX — the same four shapes in the same order on every film,
  whatever the labels said. Pass `icon` per entry (`panels[].icon`, `items[].icon`); `shot_proof` WARNS on a
  labelled list of 2+ entries with none, and the reasons that survive are categorical (a headline figure the
  icon would compete with, a motif-dominant frame), never "it looked fine". See
  `references/remotion-shot-authoring.md` "Icons".
- **Editing the library itself** (a register, `runtime/`, or a gate) — walk
  `references/engineering-case-law.md` before committing: E-numbered case law, each rule carrying the commit
  that repaired the incident behind it, reported as `En ✓` / `En ✗ (where)`. `critic_ledger.py` parses the
  hashes and a test resolves every one against this repo's history, so a fabricated precedent cannot be
  committed.
  **Authoring:** the shot-director (`agents/shot-director.md`) reads `content_plan.json` +
  `remotion/LIBRARY.md` and writes, per scene, `shot` (a register id) + `shot_props` (the beat's topic copy)
  + `shot_adaptation` (a REQUIRED `{kept, redesigned, topic_idea, theme_cues}` note — KEEP the register's style,
  REDESIGN its modules/components + content for THIS topic, never a raw text-swap, and name the 2-3 `theme_cues`
  tying the shot to the Design DNA; `validate.py` warns on empty props / a missing note / missing theme_cues,
  shot-critic S10+S11 check it against the render — see `references/remotion-shot-authoring.md` §B2)
  — matching the beat's intent to a register's "use when" and **varying the FAMILY across the film** (no two
  adjacent beats read as one look). `python scripts/shot_director.py <out_dir>` is a deterministic skeleton that
  PROPOSES a register per beat as MATERIAL (`shot_fit.material`, verdict `unjudged`) after the ideals are written —
  never the assignment; it keeps `shot_fit.ideal`/`form`/`composition` and leaves routed beats (and declared stage
  runs) alone. It reads each beat's argument — its form, the form's vocabulary entry, its ideal, the plan's
  `learning_point`/`narration_intent` — for the shapes the library has a built tool for (`REACH`,
  `references/remotion-shot-authoring.md` §F), proposes that tool first, records every match in `shot_fit.reach`
  (and `shot_fit.timing` for a kinetic register on a beat shorter than its own length), and prints the world runs
  (`WorldStage`), shared elements (`container`) and cut tempo the board implies. The design-first floor
  (`shot_fit.ideal` first, `shot_adaptation.changes` visible in the props, half built, one built) is
  agents/shot-director.md Step 0.55.
  **Faithfulness:** a register that shows a NUMBER (ChartLive/BeforeAfterSlider/VelocitySnap) MUST be given a
  SOURCED figure in `shot_props` — never its illustrative demo default (`validate.py` warns; see
  no-fabricated-stats). `validate.py` ERRORS on a missing/unknown `shot`, and on a partly-filled beat that leaves any copy prop
  to its demo default (the register's illustrative text renders as content — a real film shipped six English
  demo labels onto a Chinese frame with every gate green; `scripts/demo_copy_qa.py <out_dir>` lists them, and
  the FOUR evidence registers — PhotoPlate/ScanReconstruct/RealVersus/MuseumLabel — REFUSE to render without a
  real image rather than drawing an empty plate). Each shot is standalone-renderable
  (`cd remotion && npx remotion still src/index.ts <Id> out.png --frame=N --gl=angle`) and topic-driven via
  `--props='{...}'` (ASCII only — a multibyte `·` breaks the CLI arg). **`meta.sound_design:true`** (opt-in)
  adds a restrained SFX bed under the VO: transition whooshes pinned frame-exact to the marked seams, and the
  film's one **closing sentence — riser → impact → sparkle** (a 35-frame build that crosses the last cut, the
  landing on the close's arrival as the film's loudest SFX, a 25-frame afterglow), the shape a mature peer
  library pins its payoff with. Cues are chosen by PICTURE KIND (a move, a landing, a build, a glow), never by
  UI event — event-semantic clicks/bells read as a game, which is why the close no longer rings a bell. The
  impact's body lives under 110 Hz, so the SFX bus is split in-graph into a >800 Hz band and a <110 Hz band,
  both outside the voice's 300 Hz–3 kHz (measured: the low bus adds nothing there). `meta.bgm` (a path, or
  `"auto"`: the generated score on the film's beat grid — `scripts/score.py`, `scripts/beatgrid.py`) scores it, and a
  scored film also ships an `out.nobgm.mp4` twin — same cues, same
  frames, no music — so the user can score it themselves without a re-render. **Audition it before delivery
  (the pipeline can't hear it).** **"Frame-exact" is now MEASURED, not assumed:** the cue times were computed to the frame
  (a seam whoosh lands 2 frames EARLY on purpose) and then handed to an encoder nobody had checked, while the
  only audio gate (`check_av`) compares total stream durations with a 0.3s tolerance — nine frames, and blind
  to where a cue sits against its cut either way. `mix()` now sends a click through the real filtergraph
  before every mix and subtracts whatever it finds, so a different ffmpeg or an added filter is corrected for
  instead of silently shifting the bed; `python3 scripts/sfx.py --calibrate` prints the number and exits
  non-zero past half a frame. Measured on this chain it is **0.000 frames** — the reference implementation's
  1.27-frame AAC-priming compensation is THEIRS, and hardcoding it here would have introduced the error it
  was meant to remove. Needs the Node toolchain (one-time `cd remotion && npm install`); the html/local tier
  (`render.py`) is untouched by this path.
  **CAMERA BED (OFF by default — `meta.camera_bed: true` turns it on):** a beat with NO authored `camera` drifts gently instead of
  sitting dead — a slow, monotone lateral pan (`depth.tsx bedPan`; the Ken Burns floor the html tier has
  always had), edge-safe and caption-bounded by construction, at 45% of the camera cap so the seam_plan
  punctuation (push/pull with causes) stays legible above it. Measured: the reference 6-beat film went
  0.0035 -> 0.0042 motion_p75 (over the 0.0037 floor) with shake_qa wander 1.46 and local flicker DOWN.
  **That figure did not reproduce.** Re-measured as a controlled pair (the same six-beat cut of a real film,
  rendered twice, the bed flag the only difference) it is worth **+0.0001 on p75** — 0.0025 vs 0.0026, 4%
  not 20% — while drifting every beat that has no authored camera. Hence opt-in.
  An authored camera (even `hold`) wins outright; un-themed films are pixel-untouched (null-DNA rule);
  reduced motion zeroes it; it refuses to coexist with `meta.camera_drift`; **It is OFF by default** — shipped as the default it drifted 21 of a film's 25 beats and read as
  the type sliding sideways for the whole runtime (the motion number rose; the film looked worse). `meta.camera_bed: true` is the
  film-wide opt-IN (render_remotion passes `cameraBed` only when the board sets it to `true`).
  **FINISH (film optics, DEFAULT ON for themed films):** every themed film carries a photographic finish —
  deterministic grain, corner falloff, a key-light direction — from `design_dna.finish` (preset-tuned in
  `remotion/src/runtime/dna.tsx`; an authored partial DNA inherits the mild NEUTRAL default through coerceDna).
  It is STATIC by construction (not the withdrawn light ARC — nothing pumps or drifts), mounted below the
  caption; opt out with `design_dna.finish: "none"`; un-themed films get nothing (null-DNA rule). Costs ~12ms/frame.
  **Aspect:** the Film Composition is aspect-driven — `meta.aspect` (`16:9` default · `9:16` · `1:1` · `4:5` ·
  `4:3`) or `--vertical` renders portrait `1080×1920` etc. (Root.tsx `calculateMetadata`). Shots author in W/H
  FRACTIONS so they reflow; **on a non-16:9 film the shot-director must still-render each chosen shot at that
  aspect and fix/swap any that don't reflow** (multi-column must STACK in portrait; wide elements must not run
  off-frame) — see `references/remotion-shot-authoring.md` §A.11. Most centered/stacked/chart shots reflow as-is;
  the library's fixed multi-column + wide-horizontal registers need this per-shot pass.
  **That pass is now MECHANICAL, and it is not a rare problem.** `python3 scripts/text_safe_qa.py --library
  --aspect=9:16` measured **68 findings across 24 of 149 registers** where 16:9 reports zero — every one a
  LEFT/RIGHT cut, i.e. a 1920-wide layout that never narrows. About one register in six is unsafe in
  portrait, so "it reflows" is a claim to verify per beat, never a property of the library. Delivery is
  already covered — `text_safe_qa <out_dir>` audits each beat at the board's own `meta.aspect` — but run the
  library sweep BEFORE promising a vertical film, so the shot-director picks from the safe pool instead of
  discovering the cuts at the gate.
  **`meta.renderer:"remotion"` is an ALIAS for `remotion`** (both render the bespoke-shot library). The old
  generic-scene tier was REMOVED in the phase-3 cutover — `"remotion-legacy"` now errors with a migration hint.
- **Design-DNA tooling (remotion tier).** `python scripts/dna_audit.py [--depth]` — which registered shots read the
  film's Design DNA and HOW DEEPLY (deep / partial / ground-only); it also fails `--check` on a shot that calls
  `useDNA()` without importing it (a hard render crash a presence-grep would score as migrated).
  `python3 scripts/measure_ground_luma.py --check` — verifies `shotLuma.ts`'s
  `DNA_GROUND_TOKEN` (WHICH DNA token each shot paints its ground from, so captions contrast-pick against the
  ground the frame ACTUALLY has) against 160 renders. `gen_dna_ground.py` is RETIRED and exits 2: it wrote a
  BOOLEAN set meaning "grounds on the DNA", which was then read as "…so its luminance is luminance(dna.bg)"
  — false for any shot grounded in another token, and its `--check` compared the file against its own
  detector, so a detection gap was invisible by construction.
  `remotion/src/runtime/atoms.tsx` — the content atoms (bar / figure / list / label / divider / marker) whose FORM
  follows the DNA; a shot declares the part, never the form. **Type** — a shot's face comes from `var(--f-display|
  body|mono, <original list>)`, never a bare family name (`references/remotion-shot-authoring.md` §C3). Loading
  these faces was a one-time, deliberate visual change to EXISTING un-themed films too: before this layer,
  `fonts.ts` loaded nothing, so declared families (including a shot's own un-themed fallback names) silently
  rendered whatever the render host had installed; now they render the real bundled fonts (~42,779 px differ on
  `EdStat` un-themed, pre-layer vs. now — see `remotion/LIBRARY.md`). `python scripts/font_gate.py` proves each
  declared face actually loads (not a silent fallback to its generic — known blind spot: a family whose name
  matches a font already on the render host, see the script's docstring); a one-time codemod (removed
  2026-11-16, its report at 0 rewrites left) rewrote hardcoded families onto those variables; `python
  scripts/null_dna_pixel_gate.py --save/--check <hashes.json>` is a ONE-SHOT migration-verification instrument
  (not a standing CI gate — no baseline is committed to the repo) that proves an un-themed render stays
  pixel-identical across a change you make: run `--save` yourself against the tree BEFORE your change, then
  `--check` after; `python scripts/dna_audit.py
  --type` reports per-role (display/body/mono) reach across the library, the same tracked-metric discipline as
  `--depth`.
- `scripts/render_remotion.py <out_dir>` — the render CLI for the **remotion bespoke-shot tier** (see the bullet above). The legacy generic-scene Remotion tier (atmospheres / cinematic templates / TRUE-3D archetypes / `type:"cinematic"` scenes) was REMOVED in the phase-3 cutover — its scripts, reference docs, and tests were deleted; `meta.renderer:"remotion-legacy"` errors with a re-author hint.
- `scripts/cues.py` — pure anchor→cue-time resolver: reads per-scene `audio/NN.words.json` (per-word timings) and resolves each `data-cue` anchor phrase to an absolute timestamp, used by `render_html` for audio-synced HTML reveals.
- **Before authoring or critiquing a remotion beat — and ALWAYS when a film measures as inert, when a gate blocks a full-bleed / cropped-type frame, or when you are about to argue about what "cinematic" means — read `references/launch-film-study.md`.** Four official launch films (Apple / OpenAI / Figma / Anthropic) downloaded and measured with one instrument against a film this skill delivered: which of them a DOM compositor can actually reach (Figma's — it is fully generative and tops the motion and light columns), the three moves to steal, why the old action-safe gate was inverted, and — the part that costs the most to relearn — the five ways a frame passes every energy floor and is still not finished.
- `scripts/text_safe_qa.py <out_dir>` (or `--library`) — the **TEXT-SAFE gate** (remotion tier): asks the DOM, at each beat's settled frame, whether any TYPE is cut off by the canvas. It replaces `frame_safe_qa`'s EDGE-BLEED **error**, which was measurably INVERTED — the three registers whose type is genuinely cut read 1.00%/1.45%/4.40%, all UNDER its 4.5% error floor, while four deliberately full-bleed registers (9.6–35.2%) were all blocked, as would be 100% of the sampled frames of OpenAI's launch film, 57% of Figma's and 57% of Anthropic's. Coverage runs OPPOSITE to the defect, so no threshold fixes it. A **deliberate** frame-break needs no waiver: text clipped by an `overflow:hidden` ancestor SMALLER than the frame (a marquee, a mask, a crop window) is the author's intent, and a travelling world or a character texture marks its layer `data-bleed` with a written `data-bleed:` reason beside it (a test requires the reason). Full-bleed GRAPHICS are never a finding — only type can be destroyed by an edge. **This is what makes Figma-grade framing legal here**: full-bleed, floods, and type cropped by a container are now shippable.
- `scripts/text_safe_qa.py <out_dir>` also measures **TYPE SIZE** (2026-10-16): the size a viewer sees — computed font-size × every CSS transform, or an SVG's screen transform (its viewBox) — against the frame's short side: under 2.2% (~24 px at 1080) is an ERROR on the film's OWN shots and a warning on a library register, under 2.75% (~30 px) a warning. Nothing measured size before: the first sweep found 53 of 194 registers under ~24 px and 70 more under ~30 px (`remotion/type_debt.json`, regenerated by `--library --type-size --write-debt`, may only shrink). Declared texture opts out with `data-small="why"`. It also reads each beat's TITLE (its largest type) and warns when most beats put it in the same ninth of the frame — the GPS design review's "every title top-left".
- **Per-beat reuse (2026-10-22).** `text_safe_qa <out_dir>`, `shot_proof <out_dir>` and `energy_skeleton` key each beat on what its picture is made of (`scripts/beat_key.py`: the shot's import closure, the runtime and renderer entry files, every workshop asset and every object/kit, the props, duration, DNA, aspect and language, and the instrument's own source) and reuse an unchanged beat's RENDER — every measurement still runs on the pixels, so a reused beat reports exactly what a fresh render would. Measured on a 25-beat film, cold → warm: `shot_proof` 687 s → 49 s, `text_safe_qa` 488 s → 1 s, `energy_skeleton` 327 s → 4 s, outputs identical (the design sheet byte-for-byte). A failed render is never kept. Force a full re-render with `shot_proof.py --no-cache` or `TEXT_SAFE_NO_CACHE=1`; the caches live in `<out_dir>/_proof/.cache/`, `._textsafe_cache.json` and `.energy_own.json`. Editing ONE shot now re-measures only the beats on it (and a shared kit's edit, every beat that imports the kit).
- `scripts/text_safe_qa.py <out_dir> --glide` (or `--library --glide`) — the **TYPE-GLIDE census** (remotion tier, runs in `critic_brief`'s machine gates): every frame is rendered with no picture taken and the DOM is read for type that crawls under an axis-aligned matrix, which Skia draws as a hold and then a whole-pixel jump (the "字体会有很轻微的抖动" on a camera push). ERROR at 3+ steps in one crawl, WARN at 1-2. Fix: pass the moving transform through `glide()` (`runtime/glide.ts`) over the span it moves in — inside any blur/drop-shadow. ~35 s on a 75 s film.
- `scripts/jitter_qa.py <out_dir> [--census=PATH.gz] [--video=PATH] [--json=PATH]` — **TYPE JITTER FROM THE PIXELS** (remotion tier, a blocking delivery gate). The census says where every line of type truly is on every frame — on 3D and composited layers too, which `--glide` cannot judge and hands over — and each line's displacement between consecutive frames is measured in the delivered `out.mp4` (phase correlation + Lucas-Kanade, sub-pixel). Error = measured − true: ERROR when a quarter-second window reaches 0.15 px RMS (a staircase, wobble or stall-and-jump), a single 0.6 px POP, or a still line redrawn in place (SHIMMER); WARN from 0.10 px. Calibrated (`--calibrate`, synthetic controls through x264 + the film's dither): glides 0.00–0.06 px, defects 0.27–0.52 px; a real film's 2D type 0.002 px median, 0.12 worst; on SlabTypeProbe (`runtime/__probe_slab.tsx`) a panel re-laid out per frame 0.54–0.65 px, the same panel through `<SurfaceView>` 0.05–0.08, with `raster` 0.02. Only the frame-to-frame part of the error is judged (its 9-pair local mean taken out): a smooth bias is not jitter. Prints its coverage (what it did not judge, and why). `--clip <mp4|png_dir> [--truth=census.gz]` judges any clip. Fix: a camera over a panel is a `<SurfaceView>` (`runtime/surfaceView.tsx`); anything moving inside a panel moves by a transform. **Two traps measured on the promo (2026-11-04):** type inside a `backdrop-filter` is drawn as a layer the unlock does not reach (CommandSummon's frosted palette: 0.41 px RMS as it scaled, 0 without it; the census now counts it composited), and a glyph from a fallback face (a `'✓'` in Inter) trembles where a path glides — draw a tick as a path. **Intended distortion** (a displacement warp, a glitch that IS the beat): put `data-distort="why"` on the type or its group; the census flags the line `d` only if it is also drawn under a spatial filter, and jitter_qa lists it as not judged with that reason — a marker on type no filter touches is ignored and the line judged. ~100 s on a 49 s film (+35 s for its census). **On the HTML tier too** (a blocking delivery gate there): `scripts/jitter_html.py` builds the census — each page's own text boxes on the capture plan render_html ships (cue mode, reduced-motion.css on a reduced-motion film), each image slide's edge-dense tiles carried through its Ken Burns move exactly as render draws it (`render._kenburns_window`), the platform-safe frame mapped and lines under its dissolving border left out and counted; seam frames and lines under the overlay caption are left out and counted; programmatic PIL scenes are judged as still tiles on their settled span (their reveal is counted as not judged). Measured on fixture films rendered by render.py: a page crawl under a plain translate 0.50 px RMS (ERROR), the same crawl with base.css's unlock clean; an image slide's Ken Burns drawn by the retired zoompan chain (`meta.motion_ss` 2) read 0.22–0.59 px RMS on every tile (ERROR — its crop sat at whole supersampled pixels; 0.10–0.14 even at `motion_ss` 8), and the float-window resample that replaced it (encoded with `render._KB_X264`) reads clean on the fixture films at 16:9, 9:16 and 1:1 and on the 16:9/1:1 bench; the 9:16 bench keeps a few findings on featureless or aperture-limited tiles (`ffmpeg-recipes.md` §1). Scene lengths come from the cached clips (else round(duration·fps)) and must add up to out.mp4, else exit 2. **Every shape:** thresholds are stated at a 1080 short side and scale with it; `--calibrate --aspect=16:9|9:16|1:1|4:3` draws the controls at the delivered size (Latin or CJK). **Verdicts:** OK · FAIL (1) · NOTHING TO JUDGE (the census read every frame and found no type; 0, said in words) · UNMEASURED (2: type found and none judged — all too faint under the dither, too weak, or seen for fewer than 5 consecutive pairs, as on a 1 s beat; a missing out.mp4; a frame-count mismatch). A window whose edges do not clear the grain (2 grey levels) is skipped, and a line whose pixels do not follow its census is a WARN ("does not follow its geometry"). Every run prints `scope:` lines — what it measured, what it tracked and could not judge, what it never measures. **The picture must be this board's** (remotion): before rendering its census it asks `remotion_segments.render_currency` whether out.mp4 is still a render of the board as it is now — each beat's key in `.render_record.json` against the key the board gives it on the backend the film was drawn on — and refuses a stale one (exit 2, naming the beats). The frame count was the only guard before, and an edit that keeps every beat's length keeps it: on the WorkBuddy film (2026-11-07) shots edited after the render read as dozens of trembles in no frame. A render with no record, a record older than the video, or one with no keys is said in `scope:` as of unknown currency. A whole render records the same per-beat keys.
- `scripts/text_safe_qa.py <out_dir> --sync` — the **SYNC gate** (remotion tier, in `critic_brief`'s machine gates; the html tier runs the same audit inside `keyframe_qa`): the same census, read per beat for WHEN each on-screen text element first becomes readable (opacity ≥0.5, half its box visible, its words already typed) against when the narration first says it (`audio/NN.words.json`; CJK runs ≥2 content characters, Latin words, numbers — Chinese numerals read as numbers). LATE past 0.6 s is a WARN, past 1.5 s an ERROR; more than 3 s EARLY is a spoiler WARN. Text the voice never says is skipped. **The remotion fix is automatic:** `render_remotion` measures the film on its registers' own clocks and gives each beat a time WARP (`Film.tsx` `BeatClock`, knots in `sync_warp.json`) so a register's entrance lands on its word — register files untouched, seams and the opening never warped, speed held to 0.4–2.5x, identity when nothing is off, re-derived when anything it depends on changes. A board can say `"sync": "off"` (meta or slide) or give `"sync": {"anchors": [[voice_s, register_s], ...]}`; registers on the voice or a recording (`runtime/voice`, `runtime/screen`) and beats timed by `{"cue": ...}` props are never warped. **A warp cannot REORDER**, so an item the voice names before the ones the frame shows ahead of it is cued on its own: `film_props` hands each beat whose register imports `runtime/cue` its `cues` — every text item in its props (`caption`, `labels.0`, `parts.2`…) matched to the narration with the audit's own matching (`sync_qa.item_cues`) — and the register starts that item early enough to read on its word, never later than its own slot, through the warp (adopted by OpenQuestions, TechnicalPlate, ObjectStage, PhotoPlate, KSpaceToPicture and the workshop shot scaffold; not under `sync: off` or `sync.anchors`). What is still late stays an ERROR: time the item through `cue.win` (references/remotion-shot-authoring.md), time the register by a cue prop, or move the text.
- `scripts/density_advice.py <out_dir>` — **which beats are STARVED, and what the same family offers**. The density axis is the one that has not closed (a delivered film measured 5.2% median ink against Apple's 24.3%), and four candidate SHARED levers were built, measured and refuted — the container-fill token, more content per beat, and a divided ground painted either under the shot or through `bgGrad` (that last one worked on the number, 5.7%→14.4%, and was reverted after looking at it: the register's content ignores the boundary, so it renders as a coloured margin). Density is per-register work. What generalises is DIRECTION: every design family holds both starved and dense registers (family F spans 1.3%→63.9%, A 1.7%→47.9%), so a starved beat usually has a denser neighbour on the SAME shelf, which is the one substitution that does not change the film's visual language. **It names candidates, never instructions** — a register is chosen because it ENCODES the beat's idea, and swapping to whatever measures densest is how a film ends up carrying ink no viewer can decode. Run it after the shot-director, before the render.
- **ARRIVALS have weight — `springAt` / `useSpringAt` (`runtime/motion.ts`).** 160 registers animated with
  hand-rolled cubics, so every element in every shot landed on the same curve. Three presets name the three
  jobs — `SPRING_LAND` (arriving), `SPRING_SEAT` (taking its place in a row), `SPRING_POP` (appearing, and
  deliberately past 1.0) — and the OVERSHOOT is the point: a thing that settles past its mark has mass, one
  that eases into place has been faded in. They run on `useT`'s window via `useAnimSpan()`, so a spring is
  settled across the frames the cross-dissolve runs over, and freezes under reduced motion like every other
  clock here. In a stagger loop call the pure `springAt(t, span, fps, delay, config)` — hooks cannot be
  called per item. `SourceDeal` (pills dealt) and `PortRail` (modules seating) are the worked examples.
- **CJK TYPE — the renderer bundles a Chinese sans AND a Chinese serif** (`Noto Sans SC` / `Noto Serif SC`,
  SIL OFL, subset to GB2312 + kana: 2.2 MB and 3.0 MB). Before that, ten Latin faces were loaded and none
  carried a Han glyph, so every Chinese character was drawn by whatever the render machine had installed —
  the same determinism defect `runtime/fonts.ts` exists to end, left in place for CJK. Measured on one
  register across the two DNAs whose display faces differ most: **English 1480 px vs 1573 px, Chinese
  1383 px vs 1383 px** — the Design DNA's typography, the first token it declares, did nothing at all on a
  CJK film. (Width is the wrong metric for CJK, since every Han glyph is one em wide; the proof is shape —
  the same DNA's Chinese title changed at IoU 0.689 once the faces were bundled.) A character OUTSIDE the
  subset would be an empty box beside correct type, so `validate.py` refuses a board holding one and names
  it; Hangul and rare/classical Han are not covered (`assets/fonts/NOTO-SC-SUBSET-NOTE.txt`). The faces only
  do anything if a stack NAMES them: `validate.py` warns when a CJK film's `meta.design_dna` lists system
  families only, because then every Chinese glyph is drawn by whatever the render machine has installed and
  the film is not reproducible. `dna_from_deck.py` puts the subsets at the head of every chain it builds
  (the serif worlds take `Noto Serif SC`) — it did not, which made the one path a real Chinese film takes
  the one path that never reached them.
- `scripts/text_safe_qa.py --library --all-aspects` — the type sweep at **every aspect the renderer
  offers**, and `--only=Id,Id` to iterate on one finding without 160 renders. `--aspect` had existed since
  the portrait work and three of the five supported ratios had never been passed to it: the square sweep
  found **21 registers drawing into the caption band** (a 190px 'DONE!' by 81px; a whole recon panel and
  both its labels printed through the subtitle), 4:5 and 4:3 two more each. The aspect list is READ from
  `Root.tsx` ASPECTS, so a sixth ratio is swept by the run that adds it rather than the run that remembers.
  Looking at those frames also found what the gate cannot: `GaugeCluster` is 580px wide from its centre
  against a 540px half-frame at 1:1, so both side gauges hung off the edge — what is cut there is an ARC,
  and this instrument measures type.
- `scripts/stale_measurements.py` — **run after ANY edit under `remotion/src`, before committing** (no renders,
  ~7 s). Every measured manifest (`register_energy.json`, `prop_reach.json`, `_ground_reach.json`,
  `_ground_luma.json`) keys a row by the hash of its register's source AND everything it imports, so one runtime
  edit stales every register importing it: `runtime/gesture.tsx` gaining `fingerPx` staled five registers in all
  four, and three times the full suite found such rows only after a push. It calls each manifest's own `stale()`,
  names every stale register under its manifest, prints the re-measure command per manifest (the luma cache's is
  `measure_ground_luma.py --only=A,B --record`, `record_spot` on the command line; a recorded token that CHANGED
  exits 1 and points at `--check`), and treats a missing manifest as an error. Exit 1 on any stale row.
- `scripts/measure_ground_luma.py --check` — the **GROUND-TOKEN gate** (library maintenance, ~15 min: 160
  renders). Which DNA token each register paints its ground from is what the caption ink and the seam guard
  both read, and it is MEASURED, not declared: every register is rendered under a probe DNA whose tokens sit
  far apart in luminance and the frame's border is matched against them. A `bg` ground is rendered again under
  a LIGHT probe: one that stays dark there (a `@dark-world` night) is recorded as the colour it keeps. Run it after changing any
  register's GROUND — the whole table is a claim about pixels, and a claim nobody re-measures is a
  declaration. It also judges the entries it cannot put a token on (a gradient flood, a split screen, a
  register that paints its own stock) by asking whether the DECLARED ground is anywhere near the pixels,
  at the seam guard's own `HARSH_GROUND_GAP` — because skipping those is how `PaperSlot` shipped declaring
  `bg` while printing on `#efe9dd`, and the caption drew #ffffff on it at 1.22:1 under every preset while
  the gate printed "matches the measured pixels (157 shots)" of a 160-shot library. A ground that is not a
  token at all is written as a literal (`PaperSlot: '#efe9dd'`) and checked as a luminance.
  `--luma --check` is the OTHER table (`SHOT_LUMA`, each register on its own defaults, no DNA); they answer
  different questions and both are run.
- `scripts/onscreen_text_qa.py` — library hygiene, exit 0 always. Text a register prints that no film
  supplied, NUMBERS no prop feeds, **props a register DECLARES and never reads**, and **a prop default the
  register also writes as a bare literal** (which makes the prop look wired when it is not). The last two
  were added after `MagazineSpread` declared `sectionLabel`, printed the word FEATURE into its JSX instead,
  and put an English word on a Chinese film's frame that no prop could reach — `validate.py` warns about
  EMPTY props and `shot_proof` compares props with defaults, and a dead prop passes both. Both classes are
  held at zero by `tests/test_remotion.py`.
- `scripts/cjk_type_qa.py --library` (or `<out_dir>`) — the **CJK TYPE gate** (remotion tier, pre-render).
  Renders each register with CHINESE copy shaped to its own prop signature and asks the DOM whether the type
  collides: `leading` (one element's own wrapped lines overlapping — never intentional, an ERROR),
  `overlap` (two elements' type crossing — sometimes the technique, so a candidate), `tight` (wrapped
  Chinese below the library's own `CJK_MIN_LEADING` — nothing collides and there is no air either, a
  report), `orphan` (a wrapped Chinese label whose LAST LINE holds one character — Chinese breaks between
  any two glyphs, so a label a unit too wide for its box drops one onto a line of its own; fix it with
  `textWrap: 'balance'` on that element), and `unmeasured` (drawn on a tilt and unreadable by the orientation-free instrument — an ERROR,
  because nothing is known about it either way). Type drawn on a TILT is measured from font metrics, not
  from client rects: a rect is axis-aligned, so a rotated line's rect is its bounding box, and the rect
  instrument was wrong in BOTH directions on tilted type (a well-set block read as a 148px collision, a
  mis-set one read as clean). A frame that draws almost nothing is arbitrated by asking the DOM which of
  the strings it was fed actually reached the screen, never by comparing its ink with the register's
  demo defaults — and HOW MUCH of the copy vanished decides which of two things it says: half or more gone
  is `unfed` (the fixture never reached the register, an ERROR), a few gone is `dropped` (the register was
  reached and capped a list or hid a conditional panel, a report). **Run it serially.** Four concurrent
  shards reported five registers as render failures that render fine alone, called twelve "drew almost
  nothing" that draw fine alone, and MISSED findings the serial run then reported: a starved render makes a
  partial frame, and every measurement here is of a frame. It exists because a
  delivered Chinese film had two registers set their copy into an unreadable pile while every gate was
  green: `text_safe_qa` asks whether type falls OFF the canvas, and this copy stayed inside the frame. The
  cause is one thing — the library is authored with short English demo strings, and `line-height: 0.82` is
  confident Latin display typography and a collision in Chinese, because Latin glyphs sit inside their em
  box and CJK glyphs fill it. The fix lives in `remotion/src/runtime/cjkType.ts`: `leading(text, latin)`
  raises the leading to `CJK_MIN_LEADING` **only when the copy is actually CJK**, and `fitIfCJK` shrinks a
  size only then — so an English film renders exactly as it did. **Run it before authoring a CJK film**, and
  when adding a register that sets tight leading on author-supplied text. Its positive control is synthetic
  and permanent (`TypeCollisionProbe`), because the first controls were two real registers and stopped
  working the moment both were repaired.
- `scripts/energy_skeleton.py <out_dir>` — the **ENERGY-SKELETON check** (remotion tier, pre-render, no render
  needed). The content-planner declares an `energy` per beat and the library sweep measures a motion per
  register; this prints the declared skeleton against the measured curve and names each beat whose register
  contradicts its energy — a HIGH/PEAK beat on the stillest third, the PEAK under the delivery motion floor, a
  LOW hold on the liveliest third, three kinetic beats in a row, the film's summit off its peak — with in-band,
  unused alternatives from the beat's own intent pool. Learned from a mature peer library's rule "fill the
  skeleton first, then pick the cards": on a delivered film the picker that could not see energy put the plan's
  climax on a register UNDER the motion floor. `validate.py` repeats the findings as warnings; the deterministic
  `shot_director.py` prefers an in-band register and gives the peak the liveliest one (on that film's plan: 5
  hard findings → 0, family variety unchanged). Findings are candidates: a beat's real motion also depends on
  props, ground, camera and length.
- `scripts/shake_qa.py <out_dir>` — the **SHAKE gate** (remotion tier, post-render), and the precondition for
  any work on the motion axis. `film_energy_qa`'s motion score is the p75 frame difference, which rises for a
  push, for a reveal, **and for a frame vibrating in place** — measured on this repo's own renders, a locked
  film scores 0.0036 and the same film with 3px of per-frame jitter scores 0.0077, i.e. shake is the cheapest
  way to clear a 0.0037 floor. This gate separates them by RATIO, not magnitude: it estimates the global
  translation per frame (phase correlation, sub-pixel) and asks, over half-second windows, whether the frame
  is TRAVELLING (path ≈ net displacement, wander ≈ 1) or VIBRATING (long path, no net, wander ≫ 1). Calibrated
  on eight rendered controls — locked / smooth pan / chaotic content / minimal title card all pass; 0.5px,
  1px, 3px jitter and a shaken title card all fail. Content moving INSIDE a still frame is deliberately
  invisible to it (it is about the CAMERA), so animating a register to raise motion can never trip it. A frame
  with no structure to lock onto is reported UNJUDGED, never guessed at.
- `scripts/phrase_steps.py` + `scripts/focus_plan.py` — **the beat's EVENTS on the voice's clauses**, attached by `render_remotion.attach_phrases` (no CLI). Built from craft_qa's finding that our beats hold a frame still (5.0 s against 2.5 s) and let several equal elements share it. Two mechanisms survived measurement on four films (espresso 16:9, a watch film 9:16, bench-rams 1:1, gps 16:9), each re-rendered before/after and checked with craft_qa and jitter_qa:
  - **Focus lead** (`focus_plan.py`, `runtime/focusLead.tsx`): on a beat whose props hold a LIST of two or more peers (`parts`, `steps`, `rows`, `stations`… — not `lines`/`words`/`tokens`/`context`/`headers`, nor a list most of whose items end in clause punctuation or carry `*emphasis*`, which is one sentence set as lines), the item a clause NAMES (sync_qa's own matcher) leads and its peers recede to 32% of their own opacity, holding through the rest of its sentence; after a sentence ends a clause naming nothing gives the frame back. No plan when any hand-over would come sooner than 1.2 s (a list read straight through, measured flickering every 0.8 s on TuningScale). The layer finds each item's container by its text and MULTIPLIES opacity (an item still entering keeps entering); it refuses — dims nothing — when the DOM does not separate the items or a container would cover half the frame. Hand-overs are LINEAR over 0.3 s: eased, their slow ends read as 0.15-0.17 px "tremble" on TrainSlab's composited rows (jitter_qa judges a line only while its opacity steps under 0.06; nothing here moves a glyph). Works where items are substantial (TrainSlab's gears, watched); on ~20 px callouts (TechnicalPlate) the change is too small to read as an event.
  - **Phrase steps** (`phrase_steps.py`, `runtime/phrase.ts`, Film.tsx `PhraseCamera`): an AUTHORED push/pull on a beat of `LONG_BEAT` (10 s) or more arrives in eased steps on clause onsets (settle at 30% of the beat, steps 1.8-3.0 s apart, none in the last second, a silent tail gets one) instead of a creep spread over the beat: espresso's 15.2 s pull and 18.8 s push beats went from 8.2 s and 9.8 s still to 2.7 s and 5.6 s, with jitter_qa unchanged (8 lines before and after, all pre-existing on ExtractionFlow). Shorter authored beats keep their creep (5.5-8.5 s ones never held past 2.5 s, and stepping gps's ListeningPhone raised its tremble 0.16 -> 0.28 px).
  - **WITHDRAWN, with the numbers:** steps on beats nobody gave a camera — as a scale (TechnicalPlate's callout digits trembled 0.19-0.22 px) and as a constant-overscan travel (gps went from 6 failing lines to 17, up to 0.47 px; Chrome positions moving type to a quarter pixel, and small low-texture glyphs read that as tremble). Holds on unauthored, unlisted beats remain (espresso TechnicalPlate 10.4 s, the watch film's DeviceHero 5.8 s) and need a different remedy (shorter beats).
- `scripts/craft_qa.py <out_dir> [--json]` | `--file film.mp4` | `--reference` — the **CRAFT read** (remotion tier, post-render, advisory). Three axes a viewer feels that no other gate measured, each compared with numbers measured by this same script on 28 launch films published on skillry.dev (2026-10-31/11-01; `references/craft_reference.json` keeps the numbers and the source URLs, never the films): the **longest still hold** (a 1/12 s step under 0.3 grey levels changed nothing visible — reference median 2.5 s, ours 5.0 s, 16 of our 22 films past 3 s), the **motion p90** (how hard the accents hit — 4.3 against our 2.1) and **hierarchy** sampled once a second above the caption band (the largest element's box over the box around all elements — 0.63 against our 0.48 — and the number of elements, 2 against 3). Content occupancy was measured too and did NOT separate the corpora, so it is not an axis. Two measurement traps found while building it and fixed in the script: a hierarchy decode fixed on the LONG side made a 9:16 frame 136 px wide and counted motif specks as elements, and a fixed-pixel dilation made the hierarchy number depend on decode size (0.72 → 0.49 on the same films) — it now fixes the short side at 240 px and dilates by 2.2% of it, stable between 240 and 360 px. Findings name the beat; a hold on purpose (a lockup, a reading hold) is a decision and stays one. **`--type`** runs one type census of the Film (text_safe_qa's runner, every 15th frame) and reads, per beat from 40% of it on, the tallest readable line over the short side and the number of readable lines. The census measures line boxes and the reference was measured on glyph boxes with Vision OCR; on the same film the two read 0.95 of each other (IQR 0.78-1.12, 78 frames). It names SMALL CROWDED TYPE only — the lead under 6% among 5+ lines AND no element leading (hierarchy under 0.5) — so a diagram led by its drawing keeps its small labels: our explainers' strength is the labelled mechanism, and the rule is built not to touch it. On six films it named 8 of hermes-explainer's 19 beats (its terminal registers: 4.2-4.9% type over 6-18 lines) and nothing in the other five.
- `scripts/film_energy_qa.py <out_dir>` — the **FILM-ENERGY gate** (remotion tier, post-render): measures `out.mp4`'s frame-diff p75, median ink coverage and luminance span, and ERRORs under floors set at HALF the lowest of four measured official launch films (Apple / OpenAI / Figma / Anthropic — the table and the derivation are in the script). It answers the one question no other gate asks: **does this film use the fact that it is a film?** Every other gate judges a frame; a 30-beat film once passed all of them while measuring 3.3x under the quietest reference on motion, 5.6x on density and 3.4x on light — i.e. something the html tier could have rendered for a fraction of the cost. A deliberately quiet film declares `meta.energy_waiver` with a REASON (the numbers stay printed as warnings); silence is not a waiver. Its headline leads with COVERAGE — `measured 88.8s of the 88.9s out.mp4 claims` — because the numbers describe the frames ffmpeg handed back and that is not always the file: a truncated delivery once read as a 31s film, `OK 0 error(s)`, exit 0. A short decode is a `COVERAGE` ERROR no waiver can absolve (a waiver is a judgement about a film someone watched; this says the film was never read) — re-render or repair the file rather than reaching for the waiver. **A MOTION finding names its beats** (when storyboard.json sits beside out.mp4): per beat, the seconds under the floor and, of those, the FROZEN ones — no pixel changed by a mark's step, frame to frame or across a second. Under the floor is not frozen: a small object moving (a needle, settling grains, an idle clock) stays under a whole-frame floor and is never frozen; measured on three delivered films, a GradientRuler beat was 94% under and 0% frozen, a NeuralField beat 96% under and 74% frozen. The line also says roughly how many under-floor seconds would have to move for the film to clear it, and it rides into a waived line too, so the critic confirming a motion waiver (S12) judges its reason against the frozen seconds rather than the prose.
  **`meta.energy_waiver` is PER-AXIS.** It used to be one string that switched off all four floors at once,
  and that shipped a hole within a day of being used: a waiver reasoning about DENSITY silently excused a
  MOTION failure that appeared later from an unrelated change. An OBJECT waives only what it names —
  `{"density": "…"}` leaves motion gated — and a plain string still waives everything but now says so.
  Waive the axis you actually reasoned about.
- `scripts/check_av.py <out_dir>` — deterministic A/V gate: probes `out.mp4` video-vs-audio duration + per-clip sample-rate uniformity across `.clips/`; exits non-zero on A/V drift above tolerance (0.3 s) or non-uniform rates. Run AFTER the full render (step 9) as a gate before delivery.
- `scripts/doctor.py [--json]` — environment preflight: reports which tools/libraries are present (ffmpeg/ffprobe/PIL required; PyMuPDF/python-pptx/edge-tts/soffice/Chrome/font optional) and, for each missing one, the stage it gates + the install hint. Exits non-zero only when a REQUIRED dep is missing. Run once at the START (step 1).
- `scripts/validate.py <out_dir> [--pre-tts] [--vertical] [--json]` — deterministic PRE-render gate on `storyboard.json` (runs in ~1s): structural contract, duplicate indices, every referenced image/audio/html-page/`file://` asset + `theme.css` exists on disk, caption craft (no wall of text, no widow, ≥0.7s on screen — see `references/captions.md`), motion sanity (zoom delta + zoom-past-1.25 + callout-framing — see `references/motion-grammar.md`), per-point reveal↔voice alignment (each point spoken-% vs shown-% → leads/lags warning, cued or paced), an **animation-TRUNCATION gate** (a cued element starts at its cue and runs for its own `animation-duration`; when `cue + duration > scene duration` the render freezes it mid-flight and hard-cuts — a connector stopping in mid-air. ERROR under ~90% complete, WARN above, reporting the exact duration to set. `.draw` at 1.4s is the usual casualty, double the `--dur` .7s every other reveal uses; durations are parsed from base.css/motifs.css so they can't drift. **This is the ONLY gate that sees it** — `keyframe_qa`'s `?p=` sheet renders in blind-envelope mode where p=1.0 means "every animation finished" by construction), a **composition-gate ABSTENTION** (anchor/balance are read off the `.stage`'s flex signature + a few
layout classes; an absolute-positioned page has neither, so the gate now says it cannot measure instead of
reporting the defaults as a finding — it once reported "0% break the centered column" for a deck the DOM
measured at 12-left/8-mid/7-right, a confident false verdict that hid the real defect), a **dead-backdrop
lint** (a backdrop painted BEFORE an opaque full-bleed `.world`/`.near-black` layer is fully occluded and
renders as NOTHING; and an undeclared `inset:0` background-image div is invisible to the flatness gate and
the opacity cap — together these once let five PAID generated images ship contributing literally zero), a **duplicate-`style` lint** (HTML keeps the FIRST `style=` on an element and DISCARDS a second — an element that already carried its position and then gained `style="animation-duration:…"` silently lost the position and collapsed onto its neighbours; the resulting pile is inside the canvas, not blank and not overflowing, so no geometry gate can see it), a **hardcoded-hex lint** (WARN on a raw `#hex` in a `style=`/SVG-`fill`/`<style>` color — pages must use semantic vars), figure-traceability (a stat on screen/voice must trace to the brief; **UI-idiom chrome text opts out via `data-ui`** on the leaf element — never mutate chrome text to dodge the lint), CJK-font/cue/pacing/anti-slop warnings. Exits non-zero on any ERROR. Run BEFORE every render (step 9); `--pre-tts` validates right after authoring (skips audio checks); `--vertical` mirrors render's 9:16 canvas (also auto from `meta.aspect`). Errors block; warnings don't.
- `scripts/split_beats.py <out_dir> [--beat N] [--limit S]` — splits a long remotion beat BEFORE the voice is made. `pace.long_beats` names every beat predicted (or measured) over 8 s on one shot — measured on 311 beats of 22 of our films with craft_qa, 51-100% of beats that long held a frame still past 3 s — except a stage run's beat and one whose authored push/pull is 10 s or more (stepped on the voice, render_remotion.LONG_BEAT); validate prints each with its split, pre-tts. `pace.split_point` cuts at the sentence end (。！？；：) nearest the middle when one lies within 25% of it, else at the nearest comma — measured on bench-aurora, cutting at the comma nearest the middle took a clause from its predicate — recursively until every piece is under the limit. `--beat N` rewrites the board: the first piece keeps the shot and props; each later piece is a new beat with NO shot (`relation: continuation`, `split_from: N`), which validate refuses until the director designs it — the first beat's shot again would replay its reveal, a stutter rather than a cut. Indices are renumbered; durations and audio are dropped from the split beat (run tts after).
- `scripts/rhythm_qa.py <out_dir> [--json]` — deterministic PRE-render VIDEO-RHYTHM gate: the
  video-native complement to the layout-diversity gate. Reads `storyboard.json` (real `duration`s after
  tts, else estimates from narration) and flags flat pacing — durations too uniform (monotone), a climax
  not at ~70–85% (or none on a >75s video), a non-sparse closer, a static image held too long, and no
  attention reset for >~35s; and a REMOTION beat over 8 s on one shot (`LONG_SHOT_S`) — measured on 311 beats of 22 of
  our films with craft_qa, beats of 4-6 s held a frame still past 3 s 9% of the time, 6-8 s 31%, 8-10 s 51%, 12 s and
  over 89-100%; the planner's own rhythm (~3-6 s, ~8 for a climax) was never enforced. A beat whose authored push/pull
  is stepped on the voice (10 s and over, render_remotion.LONG_BEAT) is not named. Advisory (warnings) except ONE hard defect — a MEASURED static frame held
  past ~16s → non-zero exit; a missing climax is only a WARNING (an estimate never gates a render). Run
  after tts, before the full render.
- `scripts/audio_demo.py cancel <out.wav> [--seconds 2.5] [--gap 0.4] [--gain 0.94] [--lag-ms 0.1]` — a sound the
  viewer HEARS, for a beat whose point is a sound. `cancel` synthesizes the noise-cancelling A/B: a low hum, a gap, then
  the hum with its inverted copy a hair short and late — the small residual a real canceller leaves — with a sidecar
  `<out>.json` (`kind: synthesized`, `switch_s`). Put it on the beat as `slide.audio_demo: {clip, gap?, gain_db?}`:
  `tts.py` appends it after the beat's voice and before the pause that ends it, at its own level (not ducked), and
  records `at_s` / `switch_s` on the board for the picture to time to. validate ERRORs on a missing clip or one whose
  sidecar does not say where it came from. Why: the ANC film explained noise cancelling for 157 s and played none of it.
- `scripts/taste_ledger.py add --said "<the user's words>" --rule "<the rule>" --stage plan|design|build|render` (also `list`, `retire <id> --gate G`, `brief --stage S`, `check <out_dir>`) — what the user taught about taste.
  The file is `~/.topic-to-video/taste-ledger.json` (`TTV_TASTE_LEDGER` overrides; the test suite always points it
  at a temp file), never this repo: it quotes the user. An entry is RETIRED once a gate enforces it, so the briefs
  carry only taught-but-ungated taste. Rules that hold for every film live in the repo, `references/house-rules.json`
  (no quotes; `TTV_HOUSE_RULES` overrides, `off` in the suite), briefed and checked with the user's own. `check` (and `critic_ledger --final`) names each active rule without a
  `meta.taste_review[<id>] = {answer, sha256}` answer whose sha256 is a file of this film; a corrupt ledger is an
  error naming the file, never an empty ledger. Waive by name: `meta.delivery_waivers.taste_ledger`. Why: every
  design correction so far came from the user (header titles, a landscape behind a satellite, a red palette for
  satellites, wireframe 3D) and nothing carried the next mistake of the same kind.
- `scripts/user_profile.py brief` (also `set who|default|dial <key> <value> --said ... [--purpose P]`, `forget`,
  `record <film_dir>`, `show`) — who the user is and what they usually choose: their role and viewers, per-purpose
  defaults (language, length, voice, music, aspect, look), graded dials, the last 10 films. `~/.topic-to-video/profile.json`
  (`TTV_PROFILE` overrides; the suite points it at a temp file). The intake offers a remembered answer as the
  recommended option, still asked; `film_deliver` runs `record`, and a default is inferred only when the last two films
  of a purpose agree (a default the user said is never overwritten). No file: no profile; a broken file is an error.
- `scripts/sketch_sheet.py <out_dir> [--no-desktop]` — every remotion beat's `slide.sketch` as a greybox tile
  (PIL, seconds): ground, the aspect's caption band shaded, the hero dark, the other rects as named tone blocks, the
  camera intent; the metaphor under each tile; `meta.through_object` as a ribbon. Writes `_sketch_review.png` and a
  copy on the Desktop; exit 1 with findings: a beat with no sketch, a hero under 12 % of the frame, a sparse film
  (median coverage under shot_proof's 14 % line), one layout 3 beats running, a rect reaching into the caption band.
  Rects are fractions of the WHOLE frame. The user approves the sheet at 3.6 before any shot is built. A film made
  before the sketch rule that the user keeps as it is: `validate.py <out_dir> --keep-sketch "<their words>"` (each
  kept beat stays exempt while it keeps its shot). Why: every
  composition problem on the ANC film was found by gates after fourteen shots were built.
- `scripts/subject_craft_qa.py <out_dir> [--beat N --box x,y,w,h] [--json]` — the hero subject's light range, rim
  separation, highlight, surface detail and flat-fill share on each `meta.hero_moments` beat's settled frame
  (`_proof/beat_NN.png`; run shot_proof first). The subject is found from a plate's boxes, else the sketch's hero
  rect, else `--box`, then cut to the pixels that differ from the ground (a macro hero is measured un-zoomed; run
  by hand, no gate runs it). REPORT-ONLY: calibrated on GPS and ANC,
  no measure separated the film the user found lacking from the one they found okay (craft-bar.md), so nothing is
  enforced; a hero it cannot locate is NOT MEASURED and exits 1.
- Density and real use (2026-11-06): shot_proof's film-wide ink median leaves out `meta.hero_moments` and title
  beats; under 6 % (a line of type per beat) it is an ERROR unless `meta.sparse_reason` names the minimal register,
  6-14 % stays the SPARSE warning (calibrated: the ANC film the user found okay measures 12.9 %). validate warns
  a launch/promo film with under a third `real_use` beats (FilmScreen and DeviceDemo count) or no hero moment in
  its first 5 s.
- `scripts/progress.py <out_dir>` — one line: where a long step is (plates, the per-beat render, the delivery gates
  write `_progress.json` and a self-reloading `_progress.html` as they go), with an ETA from the items done so far.
  Why: the ANC render sat 1 h 35 min on one beat behind an empty, block-buffered log.
- `scripts/sources.py fetch <out_dir> --sid <slug> --url <url> [--tier …] [--fetched …] [--as-of …]` — captures a
  web page WHOLE in its own words (urllib; a page whose text is under 1,500 characters, a JS shell, is rendered with
  headless Chrome `--dump-dom`; a PDF is stored as its text via pdftotext or pypdf, or refused; an out_dir that is the
  sources folder itself resolves to its film), marked `"captured": "fetched"` in the index; exit 1 naming why when no readable page
  came back. `add` with a web URL warns: hand-entered page text must be the page's words. Why: refs that resolve
  against a researcher's notes check nothing (`agents/fact-checker.md`, "Why you exist").
- `scripts/fact_qa.py <film_dir> [--texts FILE] [--json]` — the gate on `fact_check.json` (written by
  `agents/fact-checker.md`): every spoken line of `script.json`, every non-demo label in `copy_ok.json` and every line
  of `--texts` (post copy, recompose titles) must be an item, matched character for character (an edit after the
  check reads UNCHECKED), with verdict `ok` and each claim `supported` by a `source_ref` that resolves in `sources/`.
  Exit 1 on any finding, 2 nothing to judge. Part of film_qc (`facts`, also in `--page`). Why: every number can trace
  and the framing still be wrong (`agents/fact-checker.md`, "Why you exist").
- `scripts/sources.py add|list|verify <out_dir>` — capture the SOURCE TEXT behind each claim into
  `<out_dir>/sources/` (extract verbatim + origin + kind + fetch date), so `source_ref` becomes a
  pointer a critic can follow rather than a string nobody reads. Refs are `<sid>#<literal quote>`;
  matching ignores whitespace/punctuation so a hand-typed citation still resolves. Without it a
  web-researched brief is unverifiable after the fact — the single point where a wrong input
  produces a fully-green output. Each source also carries **`--tier`** — *how hard the evidence is*:
  `primary` (the thing itself: official doc, paper, repo, spec) · `secondary` (reporting ABOUT it) ·
  `community` (forum posts, tutorials, "I tested it") · `self` (material the user handed over).
  Tier is NOT a quality score — a forum post can be right and a vendor page stale; it records WHERE
  the support comes from, so "this number rests only on tutorials" is visible to a critic instead of
  living in your head. **`--as-of`** dates a TIME-SENSITIVE fact (distinct from `--fetched`: a page
  pulled today can itself be out of date). Defaults to `secondary` deliberately — an unlabelled
  source is not assumed to be the thing itself.
- `scripts/brief_qa.py <out_dir> [--json]` — deterministic PRE-plan gate on the **comprehension brief**:
  reads `<out_dir>/brief.json` and ERRORs on a missing/empty required key (`thesis`/`mechanism`/`evidence`/
  `why_it_matters`/`the_one_thing`/`source_health`), an evidence `source_ref` that does not RESOLVE against the captured
`sources/` (unknown source id, or a quote absent from the extract — this is what stops an invented
figure), a non-singular `the_one_thing`, or a
  `source_health:contradictory` with no resolved conflicts; WARNs on a verbless (topic-label) thesis or an
  evidence item with no `source_ref`. It also grades **evidence HARDNESS** off the source tiers (WARN,
  never blocking): a claim backed by **no primary source**, a claim resting on a **single non-primary
  source** (no corroboration), and a **time-sensitive** claim (price / version / count / "currently")
  whose sources carry **no `as_of`**. Resolving a ref proves the quote EXISTS in what you read — these
  three say how much that is worth. `source_ref` may be a **string or a list** (every ref in the list
  is still resolved; cross-sourcing a claim clears the corroboration warning). The STRUCTURAL floor so a hollow brief can't reach the planner —
  run at step 3.5 BEFORE dispatching `content-planner`. The SEMANTIC depth audit is `critic-content` C0.
- `scripts/critic_brief.py <out_dir>` — assembles ONE file (`_critic_brief.md`) plus a CONTACT SHEET
  (`_contact_sheet.png`, every beat numbered in a single image) for the rendered review, and records the render
  (its render id) in `_contact_sheet_history.json`. On remotion it is the shot-critic's: the machine verdicts
  already run with an explicit list of what NOT to re-judge, the catalogue entries for only the registers
  this film uses, and the repetition / family / library-growth facts computed rather than eyeballed. On an HTML
  film it is design-critic's delivery review's: `keyframe_qa` re-run FIRST (the sheet is built from its page
  filmstrips `_keyframes/scene_NN.png`, labelled with each page's design route), one delivered frame per beat
  pulled from `out.mp4` into `_frames/` (with its burned caption, for the A/V lens), the HTML gates' verdicts
  (validate, check_av, keyframe_qa, rhythm_qa, pedagogy_qa, voice_qa), the BUILT/BESPOKE routes to confirm and the
  built components.
  **Run it before dispatching the critic.** A review used to open 37 keyframes one at a time and re-read a
  1200-line contract to re-derive things a script had already decided; the mechanical half is gated before
  the render now, so the critic's pass is spent on meaning, faithfulness, register fit and the film's shape.
  `scripts/contact_sheet.py` builds the sheet alone if you want it without the brief.
  **The delivery gates are one list per tier** (`critic_ledger.DELIVERY_GATES`; remotion adds cjk_type_qa on a CJK
  film, film_energy_qa, shake_qa, rhythm_qa and pedagogy_qa to the frame gates), and the brief runs all of them and
  records each exit code against the render id. `critic_brief.py <out_dir> --gates` does only that — no brief, no
  `_frames/`, no review round spent — and exits 1 on a blocking failure, 2 when there is no contact sheet to anchor
  the record. `critic_ledger.py --final` refuses a render whose record is missing a gate or holds a failure, on
  every path (a `none` answer included): until 2026-10 the remotion brief never ran the five gates above and
  `none` was never briefed at all, so a film they refused could be delivered. **A gate run is reused, not repeated:** each run leaves its verdicts in `_gate_runs.json` with the render id and, per gate, a key over what THAT gate reads (the film folder minus the review's and the gates' own `_`/`.`-prefixed outputs, the review answer and `meta.script_review`, and the run's notes or pictures at the top level that the board does not name; plus the gate's own code closure in `scripts/`, and the renderer's source for a gate that renders), so the brief that follows `--gates` on the same render takes under a second instead of re-running two to three and a half minutes of gates. A change to a gate's inputs re-runs that gate and says which file changed; a failure is recorded with its output but never reused; a pass that turns into a failure on the same render is said loudly, with what changed in between (nothing = suspect the environment).
- `scripts/settled_frame.py <clip.mp4|out_dir> <out.png|dir/> [--at 0.90] [--beat N]` — the frame worth
  JUDGING a design on. Every register animates in: type sets word by word, a plate draws on, a stamp lands
  at 0.62–0.78, a counter rolls toward its final string. A frame grabbed mid-clip shows that machinery
  in flight, and produces confident wrong readings — measured on one review pass, from mid-clip grabs:
  "MagazineSpread drops the `deck`" (it fades in at 0.72–0.90), "the climax bar is 3.36:1, under the ink
  floor" (settled: 10.94:1), "StatedBy never draws its stamp" (it lands last, by design). Two of those
  nearly bought a "fix" to correct code. Sample late, at a fixed fraction, every time; `--beat N` finds
  the beat's window in `out.mp4` itself, because the renderer compresses every cut and the board's running
  duration is not the film's clock.

**BEFORE you dispatch an agent to re-pick registers, run `validate.py` and read it.** It answers, in about
a second and in any script, the two questions such a task is usually about: *one register drawing more than
one FORM* names the beats that were cast on resemblance rather than on meaning, and the catalogue-shopping
line reports which declared forms were BUILT versus drawn by a register the library already had. On the film
that motivated this, a 49-minute agent explored five beats and had three of its picks rejected; the gate
names the two that were actually miscast. Diagnose with the cheap deterministic instrument, then spend the
agent on the beats it points at.

- `scripts/register_shot.py <Id> <Family> --use-when "…"` — scaffold and register a NEW shot at every
  sync point in ONE command (`src/shots/<Id>.tsx` stub + `registry.ts` + `Root.tsx` + `shotLuma.ts` +
  `shot_director.FAMILY` + `LIBRARY.md`), `--check` verifies an existing one. **The library is meant to
  GROW**: when a beat's argument has a shape no register carries, the director BUILDS one (shot-director
  rule 0, `shot_fit.verdict == "build"`) instead of settling for the closest match. That never happened
  in practice for a simple reason — registering by hand meant five files, four of which fail silently —
  so the cost is now one command. A new register must be REUSABLE: it carries an ARGUMENT SHAPE with the
  topic arriving through props (`shot_proof.py` ERRORS if a register hardcodes a film's own prose), so
  the library compounds instead of filling with one-offs.
- `scripts/shot_proof.py <out_dir> [--no-stills]` — the **PROOF SHEET** for a `remotion` deck: the
  mechanical half of a shot review, run BEFORE the full render. A shot-critic pass over a finished
  37-beat film cost a render plus a long review and filed 15 findings; more than half were things a
  script can decide. Static (~1s): a register's **demo default** left in `shot_props` (a card's
  `backLabel` still reading the sample word on the film's closing frame), and **two beats rendering
  the same picture** (same register, same prop shape, words swapped — reported grouped per register).
  With `--stills` (~5s/beat) it renders each beat's shot at its settled frame INSIDE the film's DNA
  (`--props='{"dna":"…"}'`) and adds: action-safe overflow, ink in the caption band, **colour
  outside the film's palette** (the arc BETWEEN its two accents — a blend of the two is in-system by
  construction), a **dead frame** (content spanning <45% of the width), and a **caption that will not read**
  (the film inks a library beat's caption for the ground `DNA_GROUND_TOKEN` resolves to, so a row naming the wrong
  ground inks a caption that will not read; a `@dark-world` register's row is the night it keeps on a light film,
  measured under a light probe). Run it after the
  shot-director step and fix everything before rendering; the critic's pass is then spent on the half
  a script cannot judge — meaning, content-fit, faithfulness, register fit. Passing is a FLOOR, not a
  verdict.
- `scripts/voice_qa.py <out_dir> [--json]` — deterministic **VOICE** gate on the narration: does it read
  like a person or like a machine imitating one. Two families — the well-known zh/en AI-slop VOCABULARY
  (随着…的不断发展 / 赋能 / 值得一提的是 / delve / "not just X, but Y"), and the RHYTHM tells every
  checklist misses. The second family is why this exists: a delivered 37-beat Chinese explainer scored
  **zero** on every vocabulary list and still read as machine-written, because the signature had moved —
  sentence-length CV 0.30 (every sentence the same length), 40% of beats an `A。B。` balanced pair, only
  11% carrying any connective at all. Read once that is punchy; read 37 times it is a template.
  **Run it right after the script step and again after any rewrite, in EVERY language**, and read
  `references/anti-ai-voice.md` before writing or revising narration. Its numbers mark where to LOOK —
  published practice says rules remove only ~40–50% of AI flavour and that over-applying them produces
  its own "rule voice", so the last pass is always a human read-aloud.
- `scripts/blender_plate.py <out_dir> [--only ID] [--still F] [--layout] [--skip-layout] [--preview] [--yes]` — **BLENDER PLATES**, remotion tier: for
  each beat carrying `slide.blender`, runs Blender (≥ 5.0; `meta.blender` / `TTV_BLENDER` / the macOS app / PATH)
  headless on `blender/runner.py` with the film's scene script, per frame an RGBA pass and a half-size Workbench ID
  pass, and writes `media/blender/<id>/` (plate.webm VP9+alpha, anchors.json, boxes.json, camera.json, plate.json)
  and `workshop/assets/plates.ts`. Keyed on scene + kit + assets + cue times + frames/size + engine/mode + Blender
  version (Python files by their CODE: comments and docstrings do not rebuild); a fresh plate is never rebuilt, a
  partial of an older key is discarded. LAYOUT FIRST: a plain build first builds the ID pass of every plate whose
  layout has not passed (`--layout` does only that), runs plate_qa, and renders pictures only when it is clean
  (`layout.json` records the pass against the key; `--skip-layout` builds anyway). A frame that did not change is
  copied and one where only some objects moved renders just their rectangle (blender/kit/reuse.py), each verified by
  whole renders — a mismatch turns reuse off and re-renders. Exit 0 built/fresh · 1 failed · 2 no Blender · 3 over
  `meta.blender_budget_min` (default 60; the estimate is every frame whole, an upper bound — ask the user, then
  `--yes`) · 4 the layout failed plate_qa (no picture rendered).
- `scripts/plate_qa.py <out_dir> [--every=N] [--json]` — **TYPE CLEAR OF PLATE OBJECTS**, remotion tier, blocking on a
  film with a plate: renders the Film with `plateClear` armed (runtime/plateClear.tsx), captions ON, and measures each
  line of the shot's own type, and of the caption, against every plate object's silhouette (`data-plate-object`, then
  the ID pass) on every 3rd frame, on the film as it will play (a missing warp is derived first, as the render does).
  ERROR at ≥15% of a line's worst glyph-sized window (a square as tall as the line, slid along it — a share of the
  whole box diluted a satellite wing over the last two glyphs of a 13-glyph title to <5%) on ≥2 sampled frames,
  WARN at ≥5%. On 9:16 the margin echo's copy of the plate is not judged (only its ground shows). A caption finding names the OBJECT to move: the
  caption's place is fixed (GPS beat 2, 2026-11-04: the Earth's limb ran under it with every gate green while the
  census had captions off). Exit 0 / 1 / 2 unmeasured.
- `scripts/media_res_qa.py <out_dir> [--every=N] [--json]` — **PICTURE RESOLUTION**, remotion tier: renders the Film
  with `mediaRes` armed (runtime/mediaRes.tsx, a census through `glide_frames.cjs --tag=MEDIA-RES_ --every=3`) and
  compares every img/video/canvas's natural pixels with the box it is drawn in, on every 3rd frame — seams, cameras
  and pushes included. ERROR past 1.25x on ≥2 sampled frames, WARN past 1.08x; a CSS blur ≥2 px or opacity <0.25
  is excused and listed; an image sequence (`f00028.jpg`…) is one picture. A tilted picture is measured by its
  bounding box, so it can only over-report. Measured on the Agent HUD film: the hero panel 1000 px drawn 2857 px
  (2.86x) and the bots row 2.01x — the softness the user saw — while every type gate was green. Exit 0 clean ·
  1 findings · 2 frames unmeasured. The fix is pixels (sharper source, native/vector rebuild, draw smaller), never
  the threshold. A blocking DELIVERY gate (critic_ledger.DELIVERY_GATES).
- `scripts/workshop.py <out_dir> fidelity <Name> [--props p.json] [--host ObjectStage]` — **OBJECT FIDELITY**
  (references/object-authoring.md rule 7; `scripts/fidelity.py`). For a built thing that depicts a real thing — a
  workshop object or shot, or a library object — renders it at hero size (Root's `FidelityHero`) and as the film
  shows it, with `fidelityParts` armed (runtime/fidelity.tsx logs every `data-part` node's box; the stills go
  through `scripts/fidelity_stills.cjs`, whose renderStill sees the page's log), and composes
  `<out_dir>/_fidelity/<Name>.png` + `.json`: the reference images beside the render with each part outlined, the
  film-size frame, a 100% crop of every part, the record's proportions and the findings. ERROR: a declared part not
  drawn (MISSING), a part touching no other (DETACHED, unless `exploded`), a part off the part `mounted_on` names, and every record error. Exit 0 clean ·
  1 findings. The record itself (`META.fidelity`, or a shot's `meta.build_list[i].fidelity`) is checked by
  `workshop.py check` and `validate.py`; `critic_brief.py` hands the critic each real built thing's sheet (S16) and
  `shot_proof.py` reports a sheet that is missing, stale or has problems.
- `scripts/banding_qa.py <out_dir> [--every SECONDS] [--json]` — **BANDING** on the DELIVERED file: CAMBI
  (libvmaf's banding index, visible past ~5) on one frame a second of `out.mp4`, judged per scene by its median.
  A dark gradient banded by the encode is invisible in every still a gate renders and in the DOM — this is the only
  instrument that sees it. Measured: the remotion tier's films 12-22 before its delivery dither, 0.0 after; the html
  tier 0. Exit 0 clean · 1 findings · 2 not measured (no out.mp4, or an ffmpeg without libvmaf — said, never passed
  as clean). Advisory in both tiers' delivery gates. ~1 s a sample at 1080p.
- `scripts/determinism_qa.py <CompositionId> [--props JSON] [--range M-N] [--layer name=JSON ...]` /
  `--film <out_dir>` — **DETERMINISM**: is a frame the same however and whenever it is asked for? Renders frames
  M..N twice at concurrency 1, at 1 vs 3, and frame N cold (a fresh tab) vs after M..N-1, on the film's own GL
  backend, and fails a frame when more than 0.01% of its pixels differ by more than 2/255 (above the measured
  rasterisation noise of a deterministic composition, ≤2/255 on ≤0.003%; far below the 10/255 a backend change makes).
  A failure names the test, the frame, the box the difference sits in, and — with `--layer` toggles, or a film's
  built-in ones (optics, dither, finish, captions) — the layer whose removal makes it agree. A state leak (a canvas
  context left set between frames, a module-level cache) is invisible in any still; this is the instrument that sees
  it. **ADVISORY for a new register** that keeps any state; the optics tests hold every optic to it. ~35 s a run.
- `scripts/pedagogy_qa.py <out_dir> [--json]` — deterministic PRE-render **teaching-order** gate: walks
  the concept-dependency DAG in `<out_dir>/content_plan.json` (`introduces`/`builds_on`/`stage` +
  `meta.assumed_known`) and ERRORs on a **concept used before it is introduced**; WARNs on an `introduces`
  that's a list (>1 new idea/beat), no `ground` before the first `build`, or a `build` with no `why`/`land`
  within one beat. The mechanical backstop for `critic-content`'s prerequisite gate — run at step 9
  alongside `validate.py`/`rhythm_qa.py`. No-ops when `content_plan.json` isn't persisted.
- `scripts/keyframe_qa.py <out_dir> [--p N] [--json]` — cheap PRE-render VISUAL QA for the HTML tier:
  sweeps every cued `html` page across its **REAL cue timeline** (`?p=`+`?cues=`+`?dur=`) at N points,
  so each per-scene sheet `scene_NN.png` is an actual **FILMSTRIP**: leftmost tile = the frame at t=0
  (what the viewer sees while the narration's first words play), rightmost = the frame that ships at
  the cut. Previously the sweep ran BLIND (no `?cues=`), where seek.js sets `total = max(delay +
  animation-duration)` — a timeline that never ships, in which `p=1.0` means "every animation has
  finished" BY CONSTRUCTION, so a truncated animation was not representable and a blank opening was
  invisible. Same shot count as the blind sweep; strictly more information. `all.png` is built from
  the shipped frames. Two checks fall out of it: an **OPENING gate** (a page still blank a quarter of
  the way in has held the viewer on black for seconds → blocks; blank only at t=0 is a legitimate beat
  of black → advisory), and **`scene_NN_resting.png`**, one blind shot kept so the geometry probe still
  measures the AUTHORED layout rather than a mid-flight entrance. A scene whose probe could not run is
  reported **UNVERIFIED**, never `ok` — an unmeasured scene is not a passing scene. It also — via
  CDP DOM measurement — flags any BLANK page (a reveal that never fired) or content mis-PLACED three
  ways: OVERFLOWING the 1920×1080 canvas (full-bleed backdrops are correctly ignored); text CLIPPED
  INSIDE a card/box (a fixed-height / `overflow:hidden` box slicing its own content — the box fits so
  the canvas check can't see it; fill/bar components that legitimately clip a `.fill` are excluded);
  and content reaching into the bottom **caption zone** (`caption_band_px` — 200 px ≈ 18.5% at 16:9 — where an overlay subtitle
  burns — it would sit under the caption; `caption_mode:band` and captions-off decks are exempt).
  It also advises (non-blocking) on any
  CENTERED multi-line running paragraph (body text should be left-aligned to scan; display/diagram
  classes are excluded); on **mystery furniture** (an empty bordered box with no text and no
  `data-role` — every element must be viewer-decodable in ~1s, see html-pages.md "Decodability rule");
  on **near-miss alignment** (sibling edges off by 5–22px — snap to a shared guide, see "Alignment &
  order discipline"); on **silhouette repetition** (deck-level clustering of the **area-weighted** content centroid — weighting each ink-carrying box by its area, because the bbox MIDPOINT it replaced sits at ~0.5 for any page whose content spans the frame, and so reported 23-of-29 pages "centred" on a deck measuring 10-left/9-mid/10-right by visual weight); on **enclosure containment** (text overlapping a `.ring` without being inside it — an enclosure asserts “these ones, not the others”, and text crossing its edge breaks the claim invisibly to every other check); on **content-band uniformity** (the deck-level check the centroid can't make: when
  >60% of pages start or end their content on the SAME line, the pages differ but the ENVELOPE doesn't —
  which is what actually reads as templated. A deck measured 12-left/8-mid/7-right horizontally still
  felt like one page because 21/29 of its pages ended at ~0.82 frame-height); and, on a 9:16 deck, on any page filling <60% of the vertical zone (the
  "fill the column" rule — heroes with a full-bleed `.bg-photo` are exempt). Exits non-zero on a
  blank / overflow / clip / caption-occlusion (advisories don't block). Run after
  authoring the pages, BEFORE the full render — a ~1-minute catch of the exact failures that would
  otherwise silently ship in a multi-minute render. (No CDP → screenshots + blank-check only.)
- `scripts/contest_diversity.py <frameA.png> <frameB.png> … [--json]` — MECHANICAL divergence check for
  contest candidate frames (mode / palette distance / 16×9 ink-silhouette hamming): a pair that matches
  mode AND clusters on both metrics is flagged as "two skins of one idea" (exit 2). Semantics:
  **flag = rediverge OR keep with a NAMED justification** — it complements the judge's semantic
  anti-collapse; it never auto-kills a topically-right pair.
- `scripts/snapshot.py <page.html> <out.png> [--p 1.0] [--vertical] [--no-captions] [--json]
  [--motion clip.mp4 [--mseconds 2] [--mfps 12]]` — render
  ONE designed HTML page frozen at `?p=` to a PNG and run the SAME box-geometry floor probe keyframe_qa
  gates on (canvas overflow / intra-box clip / caption-zone) — no storyboard.json needed. Exit 0 =
  clean · 2 = floor issues (printed) · 3 = rendered but floor NOT probed (no CDP — screenshot only;
  unusable as a contest verdict, drop to paper mode) · 1 = could not render; `--no-captions` skips the
  caption-zone check (band/captions-off decks). The **register-contest** primitive (every candidate gets
  real pixels + a deterministic floor verdict before any style points); also handy while authoring any page.
- `scripts/scenes.py` — deterministic ANIMATED scene renderers (no slides): `title`/`keypoints`
  (PIL), `chart`/`timeline`/`compare` (matplotlib), `html` (headless Chrome). A storyboard scene
  with `type` `title`/`keypoints`/`chart`/`timeline`/`compare`/`html` (+ a typed `props` block)
  renders an animation instead of a slide image; `type` defaults to `slide` (unchanged). Animated
  scenes render ONLY their `props` (faithful by construction). **Theme-aware palette:** the
  programmatic renderers read the SAME `theme.css` semantic vars the HTML tier uses (via `meta._out`),
  so charts/titles/timelines match a light-or-dark deck instead of always rendering dark — one color
  world across both tiers; falls back to the dark palette when no `theme.css`. **Type contrast:**
  editorial roles (title/kicker) use a bundled serif, data/labels stay sans/mono. **Key-number
  landing:** a `counter`/hero-stat scene flagged `props.climax:true` reaches its final value at ~68%
  then holds it static (no overshoot) so the key figure registers. **Word-synced chart builds:** a
  `chart` scene may carry a `props.cue` array (one anchor phrase per bar, in spoken order — the same
  anchors the HTML tier uses); when it resolves (`audio/NN.words.json`, else a narration
  text-position estimate via `cues.py`), each **bar grows** and its value label fades in exactly when
  the narrator speaks that figure, and a **counter counts up to land** on the spoken number — instead of
  the blind frame timer. No `cue` ⇒ the blind build (unchanged). Turns a narrated chart into a data video.
  The SAME `props.cue` word-sync now drives **`timeline`** (each node lands as its date/label is spoken),
  **`compare`** (each bar/segment grows on its part's cue), and **`keypoints`** (each row reveals on its
  phrase) — one anchor per element in spoken order; cues change only WHEN an element appears, never the
  faithful final frame. So "the element lands as it is spoken" is no longer chart-only.
- **HTML pages tier** (optional, free): `scenes.py:render_html` screenshots bespoke designed
  HTML pages (authored on `assets/html/base.css`, see `references/html-pages.md`) via headless
  **Google Chrome** — no new dependency. Each page's paused CSS reveals are captured frame-by-frame.
  **Audio-synced reveals:** tag each point's reveal element `data-cue-index="N"` (spoken order) and
  `data-cue="<spoken anchor>"`. When `audio/NN.words.json` exists, `render_html` resolves
  each anchor's timestamp via `cues.py` and reveals each point exactly when its phrase is spoken.
  Before the board is voiced it **estimates cues from the anchor's position in the narration text**
  (`cues.estimate_cues_from_text`), for a draft; a voiced scene without word times is a `validate.py` ERROR. Only a
  scene with no anchors/narration uses the blind `anim_seconds` stagger.
  **Fast capture (default):** frames are grabbed from ONE persistent Chrome over the DevTools
  Protocol as JPEG (`scripts/_cdp.py`) — one launch + many fast grabs instead of a cold Chrome per
  frame (~18× faster on a full render; ~5–7× per scene). If CDP can't run (no Chrome, old build,
  any error) it falls back automatically to the per-frame `--headless --screenshot` path (thread-
  pooled across cores). Tunables in `meta`: `capture` (`cdp` default | `screenshot` to force the
  fallback), `chrome_workers` (parallel Chromes; default ≈ cores−1, capped 8), `jpeg_quality`
  (default 90). render prints a per-scene progress line + an in-place frame bar.

## Director path (SKILL.md, the default since 2026-11-16)
- `scripts/toon_qa.py <film_dir>` — a film of drawn figures (`assets/html/toon`): reads where everybody is from the page at every frame and
  names a figure that slides, jumps, floats, stands on water, a face cut or covered, a hand short of what it holds (RED), and one that is
  frozen, tiny, before a busy ground, or gone (LOOK). From frame to frame: SNAP a pose that changes in one, SHAKE a tremble over 5 a second, STROBE too fast
  for the frame rate, FLIP a label from ink to paper; LABEL a word over a face, a bubble or another word. `film_qc.py` runs it as `figures`; `rewind_qa.py --film` leaves the acting to it.
- `scripts/toon_new.py <film_dir> [--size WxH] [--from <series folder>]` — sets such a film up: a copy of the kit with its commit, `film.html`, `cast.js`, `film.js`,
  `design/treatment.md` with a row for every line; writes over nothing. `--update` takes today's kit, a link becomes a copy.
- `scripts/toon_cast.py <film_dir>` — its model sheet, `design/objects.jpg`: everybody with an `id` at one scale, small as in the widest shot, and the film's own things.
- `scripts/toon_list.py [name ... | place | thing | person | light | define | sound]` — what the drawn-figure kit has and the options each part
  takes, read from the kit's own code; an unknown name prints the nearest.
- `scripts/toon_foley.py <film_dir> [--list]` — its sound: a step for every foot and hoof that lands, from the poses; bubbles, cards;
  each shot's `bed` and `floor`; the `sounds` a shot names on its words. Voices, horns, drums and crowds are recordings (`foley_map` in
  `assets/sound/catalog.json`), the next take each time, or left out and named. Writes `audio/sfx.wav`, `audio/sfx.credits.json`; refuses a name or a
  second it cannot place.
- `scripts/film_qc.py <film_dir>` — the director path's picture checks in one command: flash_qa, rewind_qa (against
  `_plan.json`'s cuts), picture_glide_qa (`--video=` the plan's video) and empty_frame_qa on `<film_dir>/final.mp4`,
  plus shake, cadence (moving content stepped below the film's fps), captions, pan_speed, soft (`surface_qa.py --film`,
  LOOK: the finest octave of detail against the next ones, per shot); with a film.html page_overlap and film_copy; on a stage3d page stage_contacts; with
  a shot plan shot_plan and seam (which also fails a plain cross-dissolve passed off as a planned travel/push/light).
  One line per check; exit 1 on any red, 2 when `_plan.json` is missing or cannot be true, or the video is missing. It writes
  `<film_dir>/_qc.json`: each check's result and the encode it judged (by content), so film_status knows what is not known of
  the film that ships. `--frames A-B`: a builder's
  own stretch before the film exists (frames A..B-1 of work/frames, encoded as the film will be into work/qc_A-B/;
  the film-wide repetition, mix and shot-plan checks wait for the whole film); 2 on frames not yet rendered.
- `scripts/film_plan.py <film_dir> [--page film.html]` — writes `<film_dir>/_plan.json`, the cut plan in frames, from the page's
  `window.filmShots` (else shot_plan.json); film_frames.py runs it after a render. Every reader loads it through this file,
  which refuses a plan that cannot be true (seconds for frames, another cut's length). A plan written by hand is kept.
- `scripts/made_from.py` — a library, no command: what each output of a film was made from, by content, in
  `<film_dir>/_made.json` (frames: every file the page loaded; the voice, the mix, the film, the checks). film_status,
  film_deliver and film_qc ask it one question: is this still made of what is on disk?
- `scripts/empty_frame_qa.py <film.mp4 | dir> [--json]` — a blank HOLD: the frame above the caption band under 3 %
  occupied for >= 1 s (the closing 2 s exempt). Occupied = differs from the frame's dominant colour or sits on an
  edge, closed outlines filled, so a light card on light paper and a big solid fill both count. Calibrated on six
  films: it reported the two real holds and nothing else.
- `scripts/workshop.py <film_dir> clip <Name> [--props p.json] [--aspect 9:16] [--frames a-b]` — render a workshop
  shot or object to `<film_dir>/clips/<Name>.mp4` at full size, silent, so a film assembled outside the storyboard
  renderer can place the kit's lit / material / 3D work in it. Counted in the render ledger (`_renders.jsonl`).
- `scripts/blender_clip.py <film_dir> <scene.py> --seconds S [--name N] [--fps 30] [--size WxH] [--engine eevee|cycles]
  [--samples N] [--env] [--params JSON] [--still F] [--probe 4]` — a Blender scene (the plate scene API and kit) rendered as a
  clip for a director-path film, with no storyboard: `blender/runner.py --no-reuse` into `<film_dir>/clips/<name>/rgba/`
  (alpha PNGs, or opaque with `--env`) plus a preview `<name>.mp4`; `--still F` renders one frame to look at first.
  `--probe K` frames (after the largest jumps of light, the middle, the last) are drawn again by a second process; a
  stretch that differs is thrown away and drawn again (3 rounds, then exit 1). Frames are kept across runs only for the
  same code, params and settings (`clip.json`). Takes its turn on the GPU (`gpu_turn.py`: a still goes ahead of a clip, a clip
  gives way after its next frame). Waits beside another background Blender while under 40 % of memory is free.
  Each still or clip is counted in the render ledger (`_renders.jsonl`).
- `scripts/render_queue.py <film_dir> [drafts [ids|all] [--every 3] | stills [ids|all] | run <ids>|all | same <ids>|all]` — a film's Blender shots, one file
  each (`renders/<id>.json`: a plate scene, or the film's own Blender command with `{out}`, `{frames}`, `{width}`, `{samples}`). `drafts`:
  every shot small and rough for the rough cut, `design/drafts_*.jpg` with its captions at their real size; exit 1 on a shot not drawn or a
  caption without quiet ground. `stills`: one
  final-quality frame per shot, `design/final_stills_*.jpg` with a crop at 100 %, SOFT / CLAY, the measured time of each whole
  shot, and for a long one the fewest samples that draw the same picture; shown to the user. An edit to one shot's own function or
  entry in a shared script leaves the others as they are. `run`: draws the approved shots one by one, resumes, probes, tries a failed one twice, picks up
  shots added meanwhile, keeps the computer from dozing off (a shut lid still puts it to sleep; the time lost is printed);
  exit 3 names shots whose present still nobody saw. `same`: after an edit to shared code, six
  frames compared, so that finished shots whose picture did not change keep their frames. Without a verb: the state and the
  hours left.
- `scripts/gpu_turn.py [--what TEXT] -- <command>` — one heavy render on the GPU at a time on this machine, short looks first
  (`~/.topic-to-video/gpu`, or `$TTV_GPU_DIR`).
- `scripts/caption_size_qa.py <film.mp4 | dir> [--json]` — burned captions too small for a phone: the tallest caption
  line in the bottom 22 %, median over 16 frames, under 4.6 % of the frame height in glyph ink (~54 px font at
  1080p; glyph ink ≈ 0.93 of the font size, calibrated on rendered captions). A film without burned captions is not
  judged. Part of film_qc.
- `scripts/shot_plan_qa.py <film_dir> [--json]` — the craft plan (`shot_plan.json`) before building: features mapped to
  shots, each technique the hero once, opening ≥3 s, closing hold ≥1 s, a named seam at every boundary ("cut" inside
  one `sequence`, or to the next one outside a product film), one motion voice, shots tiling the film, a signature idea placed in a real shot. Part of film_qc when the plan
  exists; with a film.html it runs with `--page`: the page's `window.filmShots` matches the plan within one frame.
- `scripts/seam_qa.py <film_dir> [--json]` — each cut of `_plan.json` measured for a bare swap (≥85 % of the change
  within ±8 frames in one step, no flash spike; calibrated on synthetic hard cut 1.00 / flash 0.51 / cross-fade 0.58 /
  push 0.28) and checked against the plan's seam: a seam planned as hidden that measures bare is an error, and so is a
  plain cross-dissolve (each frame a blend of the cut's two ends; not one view going on through the cut, nor a picture
  coming up from black) where the plan names any seam but `fade`. Without a
  shot plan, bare cuts are only noted. Part of film_qc when the plan exists.
- `scripts/page_overlap_qa.py <film_dir> [--page film.html] [--every 0.25] [--frames A-B] [--json]` — steps a film page's
  `window.seek(t)` in headless Chrome and reports visible words / controls whose boxes overlap (per line fragment, by
  more than a quarter of the smaller) for ≥0.5 s; `data-overlap-ok` exempts a deliberate stack. Found the Grok Bot
  film's "Send an email" pill over "Check a calendar" (2026-11-17); 0 on the WorkBuddy films. Also EDGE-CUT: a
  readable line (≥20 px, ≥60 % strength, letters or digits) whose glyphs cross the frame's edge for ≥0.75 s (a shot's
  frame-sized clip box counts as the frame); `data-bleed-ok` exempts deliberate bleed type. Found the topic-to-video
  film's prompt line running off the right edge (34.5-36.75 s) and nothing on four other films. Part of film_qc when a
  `film.html` exists.
- `scripts/voice_asr_qa.py <film_dir> [--model small] [--json]` — the voice heard back: audio/voice.wav (else the
  film's audio) transcribed once by faster-whisper, in the script's `language` (else the one heard), with word times on the film's clock, each timeline line held
  against what was heard in its span (numbers as numbers, plurals folded, a lexicon respelling accepted): 3+ script
  words (6+ characters in Japanese, Korean, Thai) not heard = DROPPED, 3+ heard not in the line = EXTRA, median word offset over 0.35 s = DRIFT (all red); a
  single word = WARN listen. Needs `pip install faster-whisper` (model downloads once; audio decoded by ffmpeg),
  else NOT MEASURED (exit 2). ~30 s for a 2-minute film. Part of film_qc ("voice") when timeline.json exists.
- `scripts/geo.py place "<name>"` · `geo.py ne <film_dir> <layer> [--scale 10m|50m|110m] [--bbox W,S,E,N]` ·
  `geo.py osm <film_dir> <name> --what coast|roads|water|rail|admin|parks --bbox W,S,E,N` · `geo.py credits <film_dir>` —
  real geography as GeoJSON with its record (`geo/<name>.geojson.json`: source, licence, credit): Nominatim (one
  request a second), Natural Earth (public domain; cached per machine under ~/.cache/topic-to-video/natural-earth),
  OpenStreetMap via Overpass (ODbL; three public servers with backoff; a failure is said, never "nothing there").
  Drawn by `assets/html/geo.js` (Geo.fit / Geo.svg / P.xy). Measured on Shenzhen (2026-11-20): place 1 s; admin_1 at
  10m 7 min on its first download (41 MB), then cached; the coast at OSM detail 1039 ways in ~60 s.
- `scripts/photo_print.py ground <photo> <out.jpg> --scale S --at X,Y [--size WxH] [--crop x,y,w,h] | tone <photo> [--scale S]
  [--world in --out out] | check <film_dir> [--page film.html] | check <photo> --with a.png --without b.png` — a real
  photograph in a film: carried on past its edges on its own ground, a made world brought to its tones and grain, and a
  red for a person cut out and pasted (colours at equal lightness: real prints 0-3.8 apart, three pasted frames 9-14).
- `scripts/photo_depth.py <image> [--out <depth.png>]` — a depth map for one still photo, for the 2.5D move drawn by
  `assets/html/depthphoto.js` (toolbox "A real photograph that moves in 3D"): a 16-bit grayscale PNG, 65535 = nearest,
  at the model's working size (short side 518, the photo's aspect), default `<stem>.depth.png` beside the image.
  Depth Anything V2 Small as ONNX (onnx-community/depth-anything-v2-small, pinned revision + sha256; Apache-2.0 — Base
  and Large are CC-BY-NC-4.0, never swap them in) on onnxruntime's CPU, fetched once to
  `~/.topic-to-video/models/depth-anything-v2-small/` (`TTV_MODELS` overrides). Prints the weights' licence. Exit 2
  with the reason when onnxruntime is missing or the model cannot be fetched.
- `scripts/render_ledger.py` (a module, no CLI) — `log()` appends one render run to `<film_dir>/_renders.jsonl`
  (time, tool, frames rendered, size, purpose; animatic runs add `composited`); `summary()`/`table()` are what
  film_status and film_frames print. Writers: film_frames, animatic, blender_clip, `workshop.py clip`.
- `scripts/film_status.py <film_dir> [--json]` — where a director-path film stands, read off its folder: each step
  done / stale / skipped / to do (the script after the voice, page code after the frames, frames or mix after the
  encode, the encode after the last `film_qc` run recorded in `_qc.json`), NEXT with its command, the measured time of
  the mechanical steps left (frames, encode, check) and the film's own clock. The resume entry for a stopped run.
  It also prints the render ledger (`<film_dir>/_renders.jsonl`, `scripts/render_ledger.py`) by stage: page frames
  and their multiple of the film's frames, animatic captures (the pasted animatic frames apart), Blender/workshop
  frames, full-film passes; design = before the first animatic run, animatic = up to the last one, build = after it.
  It flags the build past ~1.5x the film's frames and any full-film render before the last animatic run; it never
  refuses. A film with `renders/*.json` gets a "6 Blender shots" step: which shots wait for a still, for the user's yes or
  to be drawn, and the hours. Why: the v4.0.0 bench promo rendered 5,083 frames for a 900-frame film (two whole-film blocking passes
  before its animatic, a 1.68x build) and nothing counted until the bench did.
- `scripts/picture_legibility_qa.py <film_dir> [--page film.html] [--every 0.5] [--frames A-B] [--json]` — every
  picture on screen (page img / canvas / video of 160x90 px or more and under 60 % of the frame, and each stage3d panel
  via `st.pictures()`) cropped off the rendered frame: blurred-luma std under 4 and 1-99 % spread under 16 levels for
  ≥1 s = a picture that shows almost nothing. A frame that is itself flat (a dip to black) is skipped; `data-blank-ok`
  (or a panel's `userData.blankOk`) exempts an intended blank. Found the MRI recap's black lightbox (std 2.9); real
  pictures read 27-44; nothing on five delivered films. Part of film_qc ("pictures") when a `film.html` exists.
- `scripts/voice_assemble.py <film_dir> [--gap S] [--seam S] [--end S] [--cap S] [--fps N]` — the voice track and its clock from
  `say.py`'s clips: silences trimmed, inner pauses capped (word times moved with them), gaps between lines and seams,
  `audio/voice.wav` + `timeline.json`; Chinese lines taken as said, English folded back through `lexicon.json`; words
  that do not spell their line stop with its id.
- `scripts/film_frames.py <film_dir> [--page film.html] [--fps 30] [--from A] [--to B] [--workers 4] [--out work/frames]
  [--probe 6]` (A, B are FRAME numbers; `--at` takes seconds) — THE renderer for a director-path page: every frame `window.seek(t)` captured to `<out>/f_%05d.jpg`
  (each frame written, never skipped; contiguous blocks per page). A page is ready only when `filmReady` is "ok", its
  fonts loaded, and no canvas text was drawn before its font loaded (that text falls back per page and flickers).
  The probe draws K moments in two fresh pages, the second in reverse order, and fails on any difference (fonts,
  Math.random, timers, state only an earlier frame sets). Shared page
  driver: `scripts/_filmpage.py` (local http, GPU, backlog sized for parallel pages). `--at T1,T2,...` renders only
  those seconds (one page, no probe) and tiles them into one labelled `<out>/sheet.jpg` (time, frame, shot): the way
  to look at chosen moments. Every run goes into the render ledger, and the running total against the film's frames
  is printed when it finishes.
- `scripts/doc_section.py <file.md> (--toc | "<part title>")` — one part of a long skill doc (a heading or a bold-led
  paragraph) instead of the whole file; `--toc` lists the parts with line numbers. Agents read references by part.
- `scripts/run_cost.py <run.jsonl | session.jsonl>` — where a run's time and tokens went: per agent turns, minutes,
  context at its end and share (dollars when the run reports its total, else shares), the token classes, the tool
  output that filled the context and its largest results. Its summary goes into the film's NOTES.md. `--stage <name>
  [session.jsonl]` (live: the session of CLAUDE_CODE_SESSION_ID), after each director step: what ran since the
  previous `--stage` call against that stage's budget (`STAGE_BUDGET`), the main thread's context, any wait that
  outlived the cache, and over budget the largest things that entered the context.
- `scripts/wait_until.py (--exists FILE | --match REGEX LOG | --gone PID) [--slice 270]` — waits in the foreground
  for at most one slice (exit 0 done, 3 still waiting: call it again), so a subagent's 5-minute prompt cache never
  expires during a render or a sub-agent's run (an expired cache writes the whole context again at 1.25x).
- `scripts/fact_pack.py <film_dir> [--per-line 3] [--chars 300]` — `fact_pack.md` for the fact checker: every item
  fact_qa gates, each with its candidate source passages and a resolving `ref:`, the brief's cited passages, and a
  fact_check.json skeleton with the exact texts. Leads, not verdicts.
- `scripts/animatic.py <film_dir> [--page film.html] [--width 1280] [--fps 12]` — the film's boards cut to its real
  voice (checkpoint 3): own boards, hero keyframes, or (`--page`) the blocking page at 20/50/85 % of each shot; a grey
  BOARD MISSING card from the treatment otherwise; each caption drawn at the film's caption home (bottom centre), the
  shot id and line in a strip under the picture. `--page` also runs the fast layout checks on the blocking (caption
  home clear, page_overlap_qa). Exit 1 when one is red. Why: Apollo 2026-11-26 re-framed every shot for
  the captions after the animatic was approved. A picture the page asks for that does not exist is red (MISSING PICTURES).
  `--keyframes`: the script's captions onto `design/keyframes/clean/*.png`. Each run goes into the render ledger: its page captures as rendered
  frames, its pasted frames as `composited` (the sky bench counted 2,460 "animatic frames" that were 102 captures).
- `scripts/register_qa.py <film_dir> [--page film.html]` — the register against the subject: `content_plan.json`
  `subject` and `shot_plan.json` `register` + `register_why` written; a `real` subject's real, sourced pictures measured
  on the page (>= 25 % of the frame in >= 50 % of the time). animatic.py --page runs it on its captures. Why: Shenzhen
  v1, a real city as a clay model (6 % vs its documentary rebuild's 66 %).
- `scripts/line_sheet.py <film_dir> [--page film.html | --video PATH | --check]` — every spoken sentence beside its
  picture at 90 % of it (captions hidden), `design/lines/sheet_NN.jpg`, and `design/line_ledger.json` for the reviewer's
  per-line verdict (SHOWS / PARTLY / NOT-SHOWN / CONTRADICTS + why); `--check` reds a missing verdict or a CONTRADICTS.
- `scripts/film_siblings.py <film_dir> [--images design/keyframes] [--out design/siblings.jpg]` — each keyframe beside the
  three delivered frames it most resembles (`~/.topic-to-video/films/` strips), with its `void` share (flat near-black or
  off-white above the caption band). A sheet to look at; advisory.
- `scripts/film_deliver.py <film_dir> --encode --from A --to B` encodes frames A..B-1 with the voice to
  `work/range_A-B.mp4` (a sequence to watch before assembly); `film_qc --frames A-B` works before assembly from
  shot_plan.json + timeline.json.
- `scripts/film_deliver.py <film_dir> [--encode] [--grain 3] [--no-copy]` — the final encode (CRF 17, above 30 fps lowered so that a frame keeps its quality; aq-mode 3, a
  fine temporal grain against banding: the Grok Bot night sky CAMBI 8.0 -> 4.1), `final.srt` = the captions the page's
  `data-caption` shows (else the classic chunker on the timeline's words), `out.cover.png` (the final film's hero shot, `data-caption` hidden), the Desktop copy.
- `scripts/word_align.py <clip> --text "<the words it says>" [--lang en] [--out …]` — when each word of a clip is
  spoken, offline: forced alignment of the known words (faster-whisper `small`), then each measured pause given to the
  word it comes before (median ~20 ms against edge's own times, 5 languages). `say.py`, `tts.py` and `promo_film.py`
  call it for every voice but edge; refuses a silent clip and one that does not say the words.
- `scripts/script_audition.py` and `scripts/voice_qa.py` also read a director film's `script.json` (the audition picks
  hook, the payoff sequence's first line, the close sequence's first line and a middle pair; `--voice` auditions a
  candidate voice without changing the script).
- `scripts/voice_cast.py <clip> [--want "<description>"]` — the pitch of a voice clip and whether it is the man or woman
  described (exit 1 when not). Every VoxCPM2 design runs it on each draw (`references/tts-voices.md`).
- `scripts/blur_qa.py <film_dir> [--frames A-B] [--json]` — a REAL PICTURE HELD OUT OF FOCUS: steps the page every 0.1 s and
  finds each visible <img>, <video>, svg <image> or background-image under a CSS blur of 1 px or more (its own and its
  ancestors'); one held longer than 0.5 s is RED (a whip's motion blur passes; a <canvas> is not judged). A blur that
  is the point says so on the element or an ancestor, `data-blur-ok="<why>"` (listed, never red; no reason is red).
  Part of film_qc ("blur"). Why: the Airbnb film's depth and focus blurs read to the user as blurry originals
  (2026-11-25); on that film's page it found all seven and passed its two whips.
- `scripts/placeholder_qa.py <film_dir> [--every 0.5] [--frames A-B] [--json]` — A SCREEN OF PLACEHOLDERS: hooks every 2D
  canvas's paint (filled shapes, and the text and images in them) and lays each HTML screen (Stage3D.screen) out again,
  then steps the page and judges every screen shown: three or more empty text-line bars (>= 3x as wide as tall, no text
  or picture on them), or three or more empty blocks of one colour not on one baseline (a bar chart's bars are), is
  RED. A screen meant to look so says why: `data-placeholder-ok="<why>"` on its canvas or markup (listed; no reason
  is red). Part of film_qc ("placeholders"). Why: a Grok Bot promo's Bot screens were grey bars and blank calendar
  blocks, and the user saw screens with nothing on them (2026-11-26): every screen shows real or declared demo
  content, and text too small to read is still drawn as text.
- `scripts/caption_spots.py <film_dir> --caps caps.json [--frames work/frames] [--size 56] [--x …] [--y …] [--out …]` —
  verifies each caption sits ON the picture's own ground at the film's ONE caption home (bottom centre, by default;
  explicit --x/--y lists search candidates instead): on a caption-free render, the first candidate centre (the
  previous caption's spot first) whose box (text width at --size + 24 px) is one uniform ground on every frame the
  caption is up; its tone picks the ink. Writes `{index: [cx, cy, "light"|"dark"]}`; exit 1 names a caption with no
  clean spot (change the edit, never add a strip). Why: a black caption band under the Numbers tutorial (the user,
  2026-11-25); on that film it placed all 29 captions clear of a dragged chart, a popover and the card's ground.
- `scripts/screenrec_cues.py <film_dir> [--rec clips/rec/rec.json] [--page film.html] [--edit E] [--until S] [--skip i,j]`
  — the click and keystroke foley of a recorded tutorial: every logged click (two for `"clicks": 2`), a drag's press
  and release, each typed character (rec.json's `"text"`), each key, placed on the first film second whose
  `<edit>.recAt(t)` reaches it (sampled at 1/120 s on the page: a hold stays silent, a sped-up stretch stays in
  sync) -> `audio/cues.json` for `sfx.py`. Why: the user asked for click and typing sounds on the Numbers tutorial
  (2026-11-25); it reproduced that film's hand-placed 35 cues to the sample.
- `scripts/film_copy_qa.py <film_dir> [--every 0.5] [--json]` — every word the page shows (DOM text and canvas
  fillText) must occur in the sources (`input/sources/`, `sources/`, `script.json`, `brief.json`), as text or as an
  in-order excerpt of one sentence; anything else is declared in `<film_dir>/copy_ok.json` WITH a reason, or fails.
  A canvas whose glyphs are texture, not copy (a type case's atlas), is declared before drawing:
  `canvas.dataset.copy = "texture"` (OffscreenCanvas: `canvas.copyTexture = true`); it is counted, not judged. Words a
  viewer reads are never declared texture.
  Found "Weekly account research" (docs: "Weekly account health") and an invented email quote on the Grok Bot film.
  Part of film_qc when a `film.html` exists.
- `scripts/stage_contacts_qa.py <film_dir> [--every 0.0667] [--json]` — a stage3d page swept for physical contacts
  (`st.contacts()`: a panel's face or a body INSIDE a character's exact volume; two panels in one plane overlapping),
  objects in view only; `userData.contactOk` exempts a deliberate one. Found the Grok Bot film's sunk relay card, the
  approval card swung through the Bot and three coplanar action cards. Part of film_qc on a stage3d page.
- `scripts/pan_speed_qa.py <film_dir> [--limit 48] [--json]` — the whole frame's motion per frame (phase correlation
  at quarter size, cuts excluded): a run of 6+ frames above 48 px/frame (at 1920 wide) is a whip that strobes. Found
  the Grok Bot film's 94 px/frame follow-pan. Part of film_qc.
- `scripts/build_stage3d.sh [out_dir]` — rebuilds `assets/html/stage3d.js` (the 3D stage, three.js bundled) from
  `assets/html/stage3d/src.js`, and `assets/html/stage3d_splat.js` (Spark, the Gaussian-splat add-on, on the core
  bundle's THREE). It bundles from the stage's OWN pinned toolchain (`assets/html/stage3d/package.json`: three 0.180.0,
  @sparkjsdev/spark 2.4.0, esbuild 0.28.1; install once with `cd assets/html/stage3d && npm ci`), not from
  `remotion/`'s three, which Remotion pins. `tests/test_stage3d_finish_splat.py` fails when a committed bundle is stale
  and when the stage renders an r169-era film differently (a golden frame from the old bundle).
