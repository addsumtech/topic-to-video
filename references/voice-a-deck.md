<!-- Written 2026-12-01 from references/classic-pipeline.md (the 原样配音 / voice-as-is tier: its interview
questions, steps 2-10 as they applied to `type:"slide"` boards, its guardrails, failure table and red lights), when
the rest of the classic pipeline was frozen on tag `v4.0.0`. -->
# Voice a deck as-is

The user's own deck (a .pptx, a .pdf or a folder of slide images, a slide-maker deck included) narrated unchanged:
every slide stays exactly as designed, a voice explains it, captions sit on it, and the slides follow one another
with a gentle Ken Burns move. Nothing is redesigned. For a NEW film that uses a deck as source material, take the
director path (SKILL.md).

The film is one folder, `<out_dir>`, whose source of truth is `storyboard.json`: you edit text and timing in it,
the scripts make the media. Free by default (the local VoxCPM2 voice when installed, else edge-tts; ffmpeg;
LibreOffice for .pptx).

## 1. Ask — once, with options

Run `python3 scripts/doctor.py` once: missing ffmpeg, ffprobe, PIL, numpy or scipy stops the run (Chrome, which it also
requires, is for designed films: not needed here); edge-tts or soffice missing only narrows the options (no soffice: ask for the deck as a PDF). Then ONE `AskUserQuestion` call
(recommended option first), skipping what the request already answers:
- **Language of the narration and captions** (→ `meta.language`): Match the slides (recommended; detect the deck's
  language) · English · 中文 · Other (any BCP-47 code). It may differ from the slides' language (an English deck
  voiced in Chinese). Never leave `meta.language` as `"auto"` at render.
- **What grounds the narration** (only when a deck is all you were given): I'll share source material (a paper,
  code, notes: then ask the path) · Web-research it for me · Both · The deck is enough (say the script will be
  thinner). Material given in the request is used without asking.
- **Captions**: burned in on the slide's own ground (recommended, `caption_mode: "overlay"`) · Off · Word-by-word
  highlight (`meta.captions_karaoke`).

The voice is not asked here: the user picks it after hearing it (step 4). A logo bug in a corner only when the
user asks for one (below); a deck's own master-slide logo is already in its frames.

**A brand bug** (`meta.brand`, the user's OWN real logo file, copied to `<out_dir>/assets/brand/`):
`{"logo": "assets/brand/logo.png", "logo_dark": "assets/brand/logo_dark.png", "name": "ACME Institute",
"placement": ["bug"], "bug": {"corner": "tr", "opacity": 0.5, "height_frac": 0.045, "margin_frac": 0.02}}`. `logo` is
required and raster (so is every declared variant); `logo_dark` is used when the theme ground's luminance is under
0.5; top corners only (`tr`/`tl`: the bottom is the caption's); height scales by the frame's narrow side and a banner
wordmark is clamped to ~35 % of the width. `render.py` overlays it on every slide (not riding the Ken Burns move,
dipping with the seam), except slide 1 when `"cover"` is in `placement` and the last slide when `"endcard"` is (one
mark per frame). The logo is placed verbatim: never stretched, recoloured or given effects; no brand files, no
`brand` block, never a fabricated one.

## 2. Ingest

`python3 scripts/ingest.py <deck> <out_dir>` renders every page to `frames/NN.png` and writes a skeleton
`storyboard.json` (one `type: "slide"` scene per page, its speaker notes in `notes`). Report the slide count and
whether notes were found. Set `meta.language` from step 1.

## 3. Understand, then write the narration

1. **Understand the material**: `references/research-and-plan.md` §1 — read the deck and any material properly (or
   research the topic up to today), capture every passage a claim rests on with `scripts/sources.py add`, write
   `<out_dir>/brief.json` (its `per_unit` gives each slide's real point) and pass
   `python3 scripts/brief_qa.py <out_dir>`. Never narrate from the slides alone; no notes is not an excuse.
   The slide order is the arc, so there is no content plan here.
2. **Write one spoken passage per slide** into `slides[].narration`: yourself, or dispatch `agents/scriptwriter.md`
   with the brief, the slide text and notes, `meta.language` and the pace. Spoken, not the bullets read aloud
   (`references/narration-writing.md`, `references/anti-ai-voice.md`); every number and name traces to the brief;
   what the slide shows is what the line says. Length: `python3 scripts/pace.py <out_dir>` (the one spoken-length
   model); a slide holds what its content needs, and a dense one is said in short sentences. Write English
   terms as they are read (never "A G P L"); a misreading goes in `meta.tts_lexicon` (`{"AgentHalo": "Agent
   Halo"}`, spoken text only).
3. **One critic round**: ONE subagent given `agents/critic-narrative.md` and `agents/critic-content.md` as its brief
   (faithfulness, sourcing, clarity, the subtitle text, the language and voice matching `meta.language`), one round,
   top issues by impact. Every faithfulness or sourcing finding is fixed, not only the top few.

## 4. Hear it, choose the voice (checkpoint)

`python3 scripts/script_audition.py <out_dir>` speaks five slides (hook, climax, close and two consecutive middles)
in the film's own voice into `audition.mp3`; `python3 scripts/voice_qa.py <out_dir>` marks what sounds written
(advisory). Listen in order, fix what sounds written, then show the user the script and the audition and ask
(`AskUserQuestion`): **keep this voice** (edge-tts, free) · **MiniMax** (paid,
the most natural, especially Chinese) · **OpenAI** (paid) · **macOS `say`** (offline, robotic). A paid pick: the key
out of band (`export MINIMAX_API_KEY=…` / `~/.minimax_key`, `OPENAI_API_KEY` / `~/.openai_key`; never pasted into
chat, never written to the storyboard or any file; a pasted key is to be rotated); MiniMax asks the gender, then
`python3 scripts/voice_sample.py <out_dir> --gender female|male` writes candidates to `voice_samples/` and the user
picks one by name (`meta.voice = "minimax:<id>"`); OpenAI picks a preset (Nova · Onyx · Shimmer · Alloy;
`meta.voice = "openai:<name>"`). Re-audition with `--allow-paid` in the chosen voice; the user approves the script
by ear, in the voice they will get. Nothing is spent before that pick.

## 5. Voice the film

If `meta.voice` is `auto` or `edge:*`, check `python3 -c "import edge_tts"` and offer `pip install edge-tts` once
(declined: a `say:` voice). Then `python3 scripts/tts.py <out_dir>` (`--only N` while iterating on one slide). It
writes `audio/NN.mp3` + `audio/NN.words.json`, sets every `duration` from the measured audio (never guess one),
masters each clip to -14 LUFS, and REWRITES `storyboard.json`: run it before you hand-set per-slide fields.
- `meta.tts_speed` (default 1.0; keep 0.8-1.3 on edge) paces the whole voice: ~0.9 when the film feels rushed —
  reading time belongs inside the narration, never in a long silent tail.
- `meta.scene_pause` (default 0.55 s, keep ≤ ~0.9 s) is the pause heard between slides; `meta.open_hold` (1.0 s)
  and `meta.close_hold` (1.2 s) hold the first and last picture.
- `meta.voice`: `auto` · `edge:<id>` · `say:<voice>` · `openai:<voice>` · `minimax:<id>` (region auto-detected;
  `meta.tts_model`, `meta.minimax_base`). Voices per language: `references/tts-voices.md`.
- Word times: edge reports its own, every other voice's are worked out from its clip on this machine (faster-whisper;
  `references/tts-voices.md`, "Word times"). A slide printed as **NOT TIMED** ends the run with exit 1: fix the reason
  and voice it again (`--only N`).
- A run that printed **MIXED-VOICE RUN** (a cloud or edge engine fell back to `say` on some slides) is never
  shipped (`validate.py` ERROR until every slide speaks in one voice): fix the engine and re-run, or switch the whole film to one engine.

## 6. Motion and captions

Each slide gets a gentle centred zoom (`motion` `from:[0.5,0.5,1.0] → to:[0.5,0.5,1.12]`; keep the zoom delta
≤ 0.20; `meta.intensity` scales it; `meta.reduced_motion` makes it static). Between slides a short dip through the
ground (`meta.transition` `dip`|`none`, `meta.transition_seconds` 0.2; `references/motion-grammar.md`).
**Callouts are OFF**: add one only when the user asks to point at a named region, exactly one, timed with a `cue`
phrase the narration says (or `at` 0..1), and confirm its place on the sample. Captions are derived from the
narration (sentence chunks on the word times); a CJK language gets a system CJK font, `meta.font` when a glyph
still shows as boxes. How they are placed, inked, wrapped and timed: `references/captions.md`.

## 7. Sample (checkpoint)

`python3 scripts/validate.py <out_dir> --pre-tts` catches a missing frame or a wall-of-text caption before audio.
Then `python3 scripts/render.py <out_dir> --sample N` and `python3 scripts/deliver.py <out_dir> --what sample`.
Look at its frames yourself first (caption legibility, glyphs, nothing cut off), then get the user's approval of
voice, pace, motion and captions before the full render.

## 8. Render, check, deliver

1. `python3 scripts/validate.py <out_dir>`: fix every ERROR; group the warnings and put each kind in fix · accept
   with a one-line reason · can't fix here, and tell the user the accepted ones.
2. `python3 scripts/render.py <out_dir>` → `out.mp4` + `out.srt` + `_plan.json` (per-slide clip cache: an edit
   re-renders only that slide).
3. `python3 scripts/check_av.py <out_dir>` must exit 0 (A/V drift, mixed sample rates: clear `.clips/` and
   re-render). `python3 scripts/voice_asr_qa.py <out_dir>` hears the voice back (faster-whisper) and holds each
   slide's narration and caption times to it: a dropped or doubled phrase or drifting captions are red, a single
   misheard word is a place to listen. Fix a misreading in `meta.tts_lexicon`, never in the caption.
4. Look at the real film: every slide's settled frame and the cut between each pair, with the caption on it.
5. `python3 scripts/deliver.py <out_dir>` runs the delivery checks and copies `out.mp4` and `out.srt` to the
   Desktop (else Downloads; `--to` a folder the user names). Give the user THAT path, never one inside the skill or a
   temp folder. A gate that is wrong for this film is waived by name with the measured reason
   (`meta.delivery_waivers: {"<gate>": "<why>"}`), never silenced. The user's viewing is the review; when they ask
   for a second opinion, one `agents/critic-av.md` pass on `out.mp4`.

**Iterate**: any change is an edit to `storyboard.json`, then `tts.py --only N` and `render.py` (the cache redoes
only what changed; `--preview` is a cheap 12 fps check). Never hand-edit the video.

## When a step fails

| Trigger | First fix | If it still fails |
|---|---|---|
| `ingest.py`: `soffice` missing / hangs | Kill stale `soffice`; ask for the deck exported to PDF | A folder of exported slide PNGs |
| No speaker notes | Narrate from the slide content + the brief's sources | Ask the user for each section's intent |
| tts: cloud voice error / no key | It falls back to the language-matched `say` voice and says so — continue, or fix the key | Set an explicit `edge:` or `say:` voice |
| tts: MiniMax error | `2054` voice not on the account, `1008` no balance, `2049` key invalid | Switch to `edge:*` for the whole film |
| tts: edge-tts network error | Falls back to `say` (MIXED-VOICE error if partial, a warning if every slide) | Re-run on a network, or `say:` for every slide |
| Captions show boxes (CJK) | Set `meta.language` (zh → PingFang, ja → Hiragino, ko → AppleSDGothicNeo) | `meta.font` = a .ttc/.ttf covering the script |
| Wrong-language voice / mispronounced | Set `meta.language`; `meta.tts_lexicon` for a word | An explicit voice for the language (`say -v '?'`) |
| Narration overruns a slide | Tighten the wording (`narration-writing.md`) | Lower `tts_speed` a little, never pad a silent tail |
| A/V out of sync on one slide | `tts.py --only N` | `render.py --only N` |
| A/V drift over the whole film | Mixed sample rates: clear `<out_dir>/.clips/` and re-render | Re-voice every slide with one engine, then re-render |
| `render.py` concat error | Re-encode the concat (`references/ffmpeg-recipes.md`) | `--only N` per slide, report the failing one |
| A slide shivers in the zoom | `jitter_qa.py <out_dir>`: a finding on an image slide is a renderer defect — report it | A zoom delta > 0.20 is a lurch: lower it |

Anything else: `references/troubleshooting.md`.

## Never

- Render the full film before the user approved the script BY EAR and the sample.
- Narrate from the slides alone, read bullets aloud, or invent a fact, number or source.
- Guess a duration (it comes from the audio), or hand-edit `out.mp4`.
- Add callouts nobody asked for, or let one slide hold a long silent tail.
- Persist an API key anywhere.
- Point the user at a file inside the skill's folder, `~/.claude` or a temp folder.
