# Narration Writing Guide

Narration lives in each slide's `narration` field in `storyboard.json`.
Edit it before running `tts.py`. The TTS engine reads it verbatim — **and the same text is
auto-derived into the on-screen subtitle**, so write words that are correct *both* spoken
and shown (see "Caption-safe spelling" below).

---

## Ground it in the material — don't narrate the slides
The slides are a *summary*; a good voice-over explains what they can't fit. Before writing,
work from the **comprehension brief** built in step 3 (from the paper/code/doc, or web
research when there's no material). For each slide ask: what is this *really* showing, why
does it matter, and what's the one point to land? Narrate that.

**Stay strictly faithful.** Every claim and number you speak must trace to the source. Don't
round "wins on average" up to "wins everywhere", don't invent a dataset size or a baseline
number, don't add a citation the source doesn't make. If you want to add a forward-looking
remark, flag it as your own ("a natural next step would be…"). The critic (step 5) will fail
the script on any unsupported claim — so get it right here.

## Write in the video's language (`meta.language`)
The narration — and therefore the subtitle — must be written in the language chosen in the
interview and recorded in `meta.language`. Write *natively*, not as a translation of the
English bullets: idiomatic phrasing for that language, correct technical terms, and natural
spoken rhythm. Keep proper nouns, model names, and units in their conventional form (often
Latin even inside CJK text, e.g. "用 PyTorch 训练" / "2D 分割"). The same caption-safe rules
below still apply — avoid raw math/markup regardless of language.

## Caption-safe spelling (the text is spoken AND shown)
Because the narration is also the subtitle, avoid spellings that fix pronunciation but look
wrong on screen: write **"2D"** not "two-D", **"19 datasets"** not "nineteen datasets",
**"ReG-SAM"** not "Reg dash Sam". Modern TTS reads "2D", "19", and hyphenated names
correctly, so you rarely need phonetic spelling — and when you do, prefer a form that still
reads cleanly as a caption. Never put raw math or markup in narration (`g_{Gi}`, `x^T`,
`\frac`) — it garbles both the speech and the caption; say it in words ("the query embedding").
**CJK clause budget:** the caption segmenter can only split at clause marks — in 中文/日本語/한국어,
break with ，、：； (or a sentence ender) **at least every ~36 characters**, or the line burns as an
unsplittable wall of text (`validate.py` warns; `critic-narrative` R7 fails a >36-char unbroken clause).

---

## Rules for Spoken Narration

**Write for the ear, not the eye.**
- Never read slide bullets verbatim. Paraphrase and explain.
- One idea per sentence. Long sentences are harder to follow when heard.
- Address the viewer as "you": "Notice how you can…", "Here you'll see…"
- Expand every acronym on first use: "MRI — Magnetic Resonance Imaging".
- Carry momentum between beats by inherit→hook, not signposts: honor the beat's `continuity` note —
  where it names a hook, end on the tension the next line answers ("so what does that leave?") — and save
  SIGNPOST openers ("but here's the catch…", "Next…") for the few REAL section seams. That rule is about the
  seam between beats; INSIDE a line, keep the ordinary connective tissue people use (但/所以/其实/结果) —
  a script without it reads as subtitle cards (`references/anti-ai-voice.md`, "Restore the connective tissue"). Never bolt "Next…" /
  "In the next slide…" onto every beat — mechanical signposting is an AI-tell (see "Sound human").

**Sound human, not AI** — this is what the audience feels first. Write like a sharp person
explaining the topic, not a model generating text: **vary the sentence rhythm** (mix short and
long — uniform measured sentences are the AI tell), **have a point of view** (lean in: "and that's
the catch"), stay **concrete** (the specific number/name over a generic abstraction), and cut every
machine tell — filler ("值得注意的是 / it's worth noting / in conclusion / let's dive in"),
over-hedging, balanced-triplet padding, and em-dash overuse. Read each line back: if it sounds like
a press release or a chatbot, rewrite it the way a person would say it out loud.

## Natural & human (anti-marketing)
The narration IS the on-screen subtitle, so every line must read like a person talking, not ad copy.
Apply the guide's principles to each line:
- **Explain, don't advertise.** "Turn meeting notes into action items," not "AI-powered productivity."
- **Lead with the user's outcome and a verb.** "Find the files faster" / "Write reports from raw data."
- **Be specific and concrete.** A real noun/number/example beats an abstraction.
- **Everyday language.** Talk to a colleague; drop jargon the audience doesn't expect.
- **Kill buzzwords:** AI-powered · intelligent · revolutionary · cutting-edge · best-in-class ·
  next-generation · seamless · 智能 · 颠覆 · 赋能 · 一站式 · 强大 — use one only if it adds real info.
- **Don't overclaim.** Not "perfect every time" — prefer "helps you…", "makes it easier to…",
  "quickly", "automatically".
- **The conversation test.** If someone asked "what does this do?", your line should sound like the
  first sentence you'd naturally say back. If it doesn't, rewrite it.
This holds in every language (the buzzword/overclaim ban applies to the CJK equivalents too).

## Cut the AI tells (humanizer-informed) — constructions that read as machine-written
Beyond buzzwords, these patterns are the giveaway that a *model*, not a person, wrote the line.
`validate.py` flags the high-precision ones (and `critic-narrative` R1a checks them); cut them all:
- **Inflated "AI-vocabulary" words** — rarely how a person says a terse spoken line: *delve,
  underscore, showcase, pivotal, tapestry, testament, realm, myriad, intricate, robust, leverage,
  foster, garner, landscape (abstract)*. CJK: *彰显、交织、深入探讨、赋能、生态(抽象)*. Say the plain verb.
- **Tacked-on "-ing" depth-tails** — "…, highlighting the importance of…", "…, underscoring how…",
  "…, showcasing…". Cut the clause or make it a plain statement of the fact.
- **Negative parallelism** — "not only X but Y", "it's not just X, it's Y", CJK "不仅…而且…". Just say Y.
- **Aphorism formulas** — "X is the Y of Z", "not a tool but a mirror", "X is the language of trust".
  Make the concrete claim ("symmetric layouts feel more predictable"), not the fortune-cookie.
- **Authority / throat-clearing tropes** — "at its core", "the real question is", "what really
  matters", "fundamentally"; CJK "值得注意的是、众所周知、综上所述". State the point without ceremony.
- **Signposting / fake-candid openers** — "let's dive in", "let's explore", "here's the thing",
  "honestly,", "look,"; CJK "让我们…、在…的今天". Start with the content, not a preview or a fake pause.
- **Synonym-cycling (elegant variation)** — don't rename the same thing every sentence (protagonist →
  main character → central figure); call it the SAME word so the ear can track it.
- **Manufactured staccato** — ONE short sentence for emphasis is human; a *run* of fragments ("It
  arrived. No prior. No symmetry.") is engineered — write it as flowing speech.
- **Written-register words (中文 书面语)** — read on a page, never said: 据X报道 → X报道过 · 与此同时 → 同一年 ·
  其余 → 剩下的 · 由X决定 → 是X决定的 · 约 80 倍 → 大约 80 倍 · 是否 → 有没有 · 逐条 → 一条一条 · 按需 → 需要的话.
  Every one occurred in a past film's script and in none the user approved; `voice_qa.py` names the line.
- **Clipped beats (中文)** — a whole beat of short complete sentences is subtitle copy: 「没人再核对。抽错的要求会自洽地
  全错。」 was heard as speech once it read 「后面就没人再核对了，抽错的要求会自洽地全错。」. One short line for emphasis
  is fine; a script where more than one beat in ten is built this way is the job-hunt film's first cut.
- **Generic upbeat endings** — not "exciting times lie ahead"; end on a concrete fact or the ask.
- **Prefer plain copulas + active voice** — "X is Y" over "X serves as / stands as / represents Y";
  name the actor ("the tool checks each number", not "each number is checked").

Humanizer's own gut-check, applied per line: after writing, ask *"what still makes this sound AI?"* and
rewrite until the honest answer is "nothing — that's how I'd say it out loud."

## Pacing Math

Don't count by a rule of thumb; ask the model the films were measured with:
`python3 scripts/pace.py --budget <seconds> --lang <en|zh>` for one beat, `python3 scripts/pace.py <out_dir>` for
the whole film against `meta.target_seconds`. Every beat carries **~1.2 s of pause after it** (the film's breath
between scenes), so a short beat holds far less than the bare speaking rate suggests. Measured on edge-tts (one
comma per beat):

| Beat length | English (≈3.4 words/s spoken) | Chinese (≈5 chars/s spoken) |
|---|---|---|
| 4 s | ~8 words | ~12 characters |
| 8 s | ~22 words | ~32 characters |
| 10 s | ~29 words | ~43 characters |
| 15 s | ~45 words | ~68 characters |
| 20 s | ~62 words | ~93 characters |

Treat these as a ceiling, not a target. Other languages are UNCALIBRATED (pace.py says so and uses the English rate);
check the real `duration` after TTS. tts.py trims each clip's dead air and adds the scene pause, so `duration` is
what the film plays, not what the voice said.

**These are a CEILING, not a target, and the duration follows the text rather than the other way round.**
`tts.py` is the only thing that writes `duration`, and it writes what it measured from the synthesised
audio — so a longer line simply makes a longer beat. Nothing stops you varying sentence length; the film's
total is what you balance, not each beat.

**A beat may hold more than one sentence, and that is where rhythm comes from.** Write one sentence per
beat and no beat has any internal contrast — the film's whole rhythm then rests on beat differing from
beat. Measured on a delivered 37-beat film: 33 beats of exactly one sentence, sentence-length CV 0.30
against a target of 0.45, and every line individually good. Writing a few beats as **a short line followed
by a long one** puts the shape inside a single beat. See `references/anti-ai-voice.md`, Layer 5.

## BEFORE / AFTER Example

**Slide content (bullets on screen):**
> - Reconstruction: 4D flow MRI
> - Undersampling + compressed sensing
> - 10× speed-up vs. conventional

**BEFORE (bad — reads bullets):**
> "Reconstruction: 4D flow MRI. Undersampling plus compressed sensing. 10x speed-up versus conventional."

This sounds like someone reading a to-do list aloud. It's robotic and gives the
viewer nothing beyond what they can already read.

**AFTER (good — spoken style):**
> "4D flow MRI normally takes minutes — here we exploit undersampling and compressed sensing to reconstruct the same volume ten times faster. That speed-up is what makes real-time cardiac imaging practical for you."

Concrete benefit, second person, one sentence per idea. ~28 words ≈ ~9.5 s with its pause (`pace.py`).

---

## Practical Checklist

- [ ] **Grounded in the material/brief — every claim & number traces to the source**
- [ ] **No invented facts; forward-looking asides flagged as your own**
- [ ] **Caption-safe spelling (2D not "two-D", 19 not "nineteen"); no raw math/markup**
- [ ] No bullet-list recitation
- [ ] Each sentence is one idea
- [ ] Beats hand off by inherit→hook; signpost openers only at real section seams, ordinary connectives within lines
- [ ] A beat whose `continuity` names a hook ends on it — not every beat (a hook on every beat is its own formula)
- [ ] Word (Latin) / character (CJK) count matches target duration ±15%
- [ ] Acronyms expanded on first use across the full storyboard (not just per slide)
- [ ] Critic (step 5) returned PASS before TTS


## Punctuation is the pause control (the free voice takes no SSML)

edge-tts takes plain text only, so where the voice breathes is set by the marks. Measured acoustically (silence
between the two halves, two sentences per mark, 2026-11-25):

| mark | Emma (en) | Andrew (en) | Xiaoxiao (zh) | Yunyang (zh) |
|---|---|---|---|---|
| comma , ， | 0.17 s | 0.33 s | 0.29 s | 0.23 s |
| dash — —— | 0.37 s | 0.40 s | 0.29 s | 0.23 s |
| semicolon ; ； | 0.34 s | 0.44 s | 0.33 s | 0.30 s |
| colon : ： | 0.50 s | 0.46 s | 0.30 s | 0.18 s |
| ellipsis ... …… | 0.47 s | 0.39 s | 0.26 s | 0.25 s |
| full stop . 。 | 0.44 s | 0.42 s | 0.63 s | 0.71 s |

- English: a comma is a breath, not a beat (Emma barely pauses at all). For a beat before the reveal, write a dash, a
  colon or a new sentence.
- Chinese: comma, dash, colon and ellipsis all give the same short pause; only 。 gives a real beat (~0.7 s). A
  ——or …… written for drama changes nothing — end the sentence instead.
- A longer pause than the voice gives is made in the timeline (the gap between two clips), never by stacking marks.
