# Captions

Two paths burn captions, each its own way. **A designed film** (the director path) draws them in its page; **a deck voiced
as it is** has them drawn on by `render.py`. The published numbers for Chinese captions at the end hold for both.

## A designed film's captions

- **One home**, bottom centre, on the frame's own quiet ground: no band, box or strip, and nothing that matters under it.
  `scripts/caption_spots.py` judges the ground and says light or dark ink; `scripts/animatic.py` is red on a home that cannot be read on.
- **Size**: 56 px on a 1080 px short side. In 1920x1080 one line stands at y 967-1057, two at 897-1057, up to 70 % of the width; in
  1080x1920 at y 1170-1260 and 1100-1260, inside x 190-890 (~12 Chinese characters or ~25 letters a line).
- **Words**: the script's own, chunk by chunk on the voice's word times (`timeline.json` `words`; `animatic.caption_chunks` is the
  same chunking `final.srt` has). A Chinese line breaks only between words, never inside a number: `python3
  scripts/caption_words.py "…"` shows where.
- The page marks its caption element `data-caption`: the checks, the `.srt` and the cover read or hide it.

## A deck voiced as it is: the renderer's captions

Everything from here to "CJK CAPTIONS" describes `render.py` (`references/voice-a-deck.md`): its `meta` settings do nothing in a
designed film.

**No libass required.** Captions are burned directly with PIL using the
bundled `assets/fonts/DejaVuSans.ttf`. The ffmpeg pipeline composites a
pre-drawn PNG overlay on top of each slide — no subtitle filter, no libass,
no special ffmpeg build needed.

---

### How the caption bar looks

- **Position:** Centered, near the bottom of the frame.
- **Background:** DEFAULT = `overlay`: NO strip/bar — the subtitle is burned DIRECTLY on the frame's own background (the frame fills the whole frame), text contrast-picked against the frame's real bottom ground, and the per-glyph outline is the frame's OWN ground colour (never a white/black halo). Content is kept clear of the caption zone so they never conflict. (`band` is the opt-in alt: a separate strip below the content, canvas grows.)
- **Text:** White, horizontally centered within the bar.
- **Font size:** ~4.0% of the NARROW dimension (`int(min(W,H) * 0.040)`; `meta.caption_scale` tunes) —
  captions are a reading aid, not a headline; they must not compete with the page's own type.
- **Font face:** follows the DECK's type — `--font-kind` (theme.css) maps to the same bundled style
  face the pages use (sans→Space Grotesk, mono→JetBrains, serif→Playfair, comic→Bangers), so the burned
  caption reads as the deck's own voice. CJK captions use the system CJK face (the deck's CJK fallback).
  ~43 px in BOTH aspects (min-dim scaled).
- **Bottom safe margin:** ~2% of frame height above the very bottom edge (`H*0.02`).
  At 1080p ≈ 65 px from bottom — comfortably inside the safe zone.
- **Text wrap:** Greedy word-wrap to 90% of frame width.
- **Leading:** a line pitch of 1.30 × the type size for every script (the band strip reserves two lines of it;
  the face's own ascent + descent made Chinese lines touch). Each mode FITS its band — overlay the bottom
  `caption_band_px` keyframe_qa keeps clear, `band` its strip, 9:16 the scaled caption band — shrinking the type
  only when a caption wraps to one line more than fits. validate.py lints the same layout (`render._caption_layout`).
- **9:16 (platform-safe, `meta.safe_zone` default `"social"`):** the page is scaled into the `runtime/safeZone.ts`
  frame and the caption follows Film.tsx instead — `SAFE_CAPTION_SCALE` larger, wrapped short of the button column
  (a closer that would overhang it takes the glyph before it down a line), shrunk only if its lines would not fit the
  scaled page's caption band, its ink ending on `captionBottomY`. `meta.safe_zone: "none"` or `caption_mode: band`
  keeps the placement above.
- **CJK line breaks (remotion tier, 2026-10-24):** the burned caption is NOT left to the browser, which breaks Chinese
  between any two characters (benchmarks burned 「交回成 / 片」 and 「…加速电 / 子。」). `remotion/src/captionBreak.ts`
  decides a CJK chunk's lines — breaks only between words (Intl.Segmenter), never before closing punctuation or after
  opening punctuation, a clause break preferred when no line becomes a scrap, else the most balanced — and Film.tsx
  draws each line as its own block. `python3 scripts/caption_breaks_qa.py <out_dir>` runs the same file in node at the
  film's frame and face and ERRORS on a line that starts with closing punctuation or a caption ending on one glyph;
  `out.srt`'s CJK cues are broken by it too (16 glyphs a line). A caption it cannot break cleanly is fixed in the copy.
- **Never inside a number or a word — BOTH TIERS (2026-10-31).** ICU cuts numerals (负|四, 四百|五十, 两|万|八千), and the
  HTML tier wrapped between any two characters and hard-split a long clause every N characters: validation films burned
  「负 / 四」, 「正方 / 形」 and 「四百 / 五十」. A number is one unit — prefix + numerals (a joiner only between two) + unit
  (`remotion/src/captionGlue.json`: 负四, 第三十二届, 约三点八公斤, 28,800 拍, 3.8 kg, 95%, 一億二千万人) — and ICU's
  one-character out-of-vocabulary fragments are joined back for the breaker (黑|尔|斯, 正|多边|形). Remotion:
  `captionBreak.ts` (glueSpans, wordStarts). HTML/image: `scripts/caption_words.py`, the same rules (ICU in plain node;
  without node, per-character with numbers still whole, said out loud), used by render.py's wrap and its hard wrap.
  `caption_breaks_qa.py` checks both tiers (ERROR `split` / `number`); validate.py runs the HTML check on every HTML film.
- **Padding inside bar:** ~1.2% of frame height above and below text.

### Enabled / disabled

Captions are ON by default (`meta.captions: true`). To disable:

```json
"meta": { "captions": false }
```

When disabled, no caption bar is burned into the frame. The `out.srt` sidecar
is **always** written either way, so viewers can still turn on soft subtitles.

### Placement — overlay (DEFAULT) vs a band BELOW the content

`meta.caption_mode` controls WHERE the burned caption sits. The requirement is: the FRAME'S OWN background
fills the whole frame and the subtitle sits DIRECTLY on it — **no separate solid strip/bar for the caption,
no white/black halo** — in a colour that CONTRASTS the frame's real ground, with the LAYOUT keeping content
clear of the caption zone so they never conflict. **`overlay` is the default** because it delivers exactly
that:

- **`"overlay"` (DEFAULT):** **NO strip** — the caption is burned flush at the **very bottom** of the W×H
  content (canvas stays exact 16:9). The ink is **the deck's OWN content colour for each scene's sampled
  bottom ground** — `--fg` on a light/neutral page, `--on-accent` on a saturated/colored/dark fill — so the
  subtitle text MATCHES the frame's content (a red **accent-fill** flood, whose content is white, gets a
  WHITE caption; a cream page gets dark), NOT an independent max-contrast pick (which clashed — a dark
  caption under white-on-red content). The per-glyph OUTLINE is **the frame's OWN sampled ground colour** —
  invisible on the clean caption zone, a subtle hair only where the ground varies, NEVER a white bar. The
  karaoke word is a distinct contrasting accent. The subtitle sits on the frame's own content background.
  **On a photograph (2026-10-31)** "the sampled ground" is not one colour: render.py now measures EVERY pixel under the
  caption's lines over its window (three frames of its Ken Burns move or of the page's capture) and picks the deck ink
  whose 10th-percentile contrast against them is best, outlined (7% of the em) in the ground's own FAR tone — its
  darkest decile under a light ink, its lightest under a dark one: the photo's own shadow tracing each glyph, still
  no strip, no scrim, no white halo; on a flat ground it is the ground itself, invisible. (A 1:1 film's single-median
  pick put a dark ink at 3.01:1 on a bee close-up, outlined in that same brown — its author scrimmed the photos by
  hand.) `scripts/caption_contrast_qa.py <out_dir>` (an HTML-tier delivery gate) reads out.mp4 where render.py
  recorded each caption (`.clips/clip_NN.mp4.captions.json`) and ERRORs when more than 25% of a caption's edge is
  under 3:1 against its ink on some frame of its window (WARN > 10%). The spoken word's highlight is chosen the same
  way (the deck's accents, lightened or darkened with hue kept) and never under the base ink's floor — with no hue
  passing, the word keeps the base ink; the gate judges each spoken word in its own colour. A platform-safe 9:16
  caption is measured on the page band it sits over. The Remotion tier is NOT measured: Film.tsx inks its caption from
  the beat's ground token, and its registers keep the caption band clear (band_debt.json lists the exceptions) — the
  gate says so, and `REMOTION_WHY` in caption_contrast_qa.py says what measuring it would take. **The only rule authors owe it:** keep content out of the bottom caption band (`caption_band_px`: 200 px ≈ 18.5% at 16:9, 257 px on 9:16/1:1/4:5 — keyframe_qa's finding prints the exact edge) (heroes/airy
  beats are fine; a dense bottom-anchored beat must leave the zone clear — `keyframe_qa` gates it). Applies
  to BOTH aspects; a top-anchored 9:16 deck (bottom empty) reads it as the frame's own footer.
- **`"band"` (opt-in alt):** the caption is drawn in a **dedicated strip BELOW the content**, so it never
  overlaps and the canvas grows to `W×(H+band)` (a ~126–138 px strip at 1080p → e.g. 1920×1206). Reach for
  it only when you deliberately want a separate footer region instead of the caption on the frame.
  `meta.caption_band` = `"flush"` (default) **samples each scene's own bottom-edge colour** so the strip
  reads as that page's bottom margin; `"contrast"` = a fixed dark `--fg` subtitle bar. The band uses a
  slightly smaller face; content keeps the full 1080.

`meta.caption_scale` (default 1.0) tunes the caption font in EITHER mode — e.g. `0.9` shrinks it a
touch (and, in band mode, the strip shrinks with it).

```json
"meta": { "captions": true, "caption_mode": "band" }
```

Both modes time captions identically and write the same `out.srt`. `check_av.py` and the
A/V gate are unaffected (the strip changes only the video canvas height, not durations). Works on
BOTH tiers (html/chart + image slides), in 16:9 AND 9:16, and on light OR dark themes (the strip is
`--fg`, the text `--bg`, so contrast is guaranteed). `caption_mode` applies to the **local renderer**;
the optional Remotion tier renders captions its own way and ignores it.

---

### Readability guidelines (caption craft)

Keep each on-screen caption to:
- **≤ ~42 characters per line** (CJK is full-width — far fewer per line).
- **≤ 2 lines** (the renderer draws as many lines as the text needs; `validate.py` warns when a caption wraps past 3).
- **No widows** — don't let the last wrapped line be a single short word
  ("…to the / **future**"). It reads as a typo. `validate.py` warns on this.
- **On screen ≥ ~0.7 s** — a chunk that flashes faster is unreadable.
  `validate.py` warns when a derived segment is too brief.

These are the same rules `scripts/validate.py` enforces as warnings before render,
and `agents/critic-narrative.md` (R7) checks at the script stage. If a caption
trips them, the underlying narration sentence is usually too long — shorten it.

---

### How captions are timed (auto-derived from narration)

Each slide's burned caption **tracks the narration as it's spoken** — it is not one
static block. `render.py` (`_captions_for`) splits the `narration` into sentence-sized
chunks (`_split_caption_chunks`), times them across the slide's audio duration weighted
by length, and burns each chunk only during its own window (an ffmpeg `overlay … enable`
per segment). So the subtitle changes with the voice, sentence by sentence.

If a slide provides an explicit **multi-segment** `captions` array (≥ 2 entries), that
authored track is honoured verbatim instead. A single `captions` entry is treated as
fallback text, not a fixed full-duration line.

The **`.srt` sidecar** (`out.srt`) is always written from the same segments with their
`start`/`end` timings — useful for YouTube auto-captions or subtitle editors.

---

### Authoring captions

#### Option A: Let it default (most common)

Leave `captions: []` in each slide. The full `narration` becomes the single
burned caption and the `.srt` entry.

#### Option B: Explicit per-phrase segments

Add timed entries manually if you want the `.srt` to have fine-grained
timestamps (e.g., for YouTube chapter-level accuracy):

```json
"captions": [
  { "start": 0.0, "end": 4.2, "text": "Here we see the raw undersampled k-space." },
  { "start": 4.2, "end": 9.0, "text": "After reconstruction, artifacts disappear." }
]
```

The burned bar will show both texts joined as one block for the whole slide.
The `.srt` will have two separate entries with exact timing.

---

### Safe-margin notes

| Format | H | Bottom margin | Font size |
|---|---|---|---|

For vertical video (use `--vertical` flag), the caption bar sits higher
above the bottom edge proportionally — safe for mobile display.
The 6% bottom margin avoids the UI chrome on most platforms.

---

## CJK CAPTIONS — published numbers (distilled 2026-08-24)

A Chinese caption is **not** an English caption translated into the same box. The Netflix Timed Text
Style Guide is the only source found that publishes real per-script numbers, and they differ by more
than a factor of two:

| | chars / line | reading speed | source |
|---|---|---|---|
| English (Latin) | ≤ 42 | ≤ **20** chars/sec (adult), 17 (children's) | Netflix TTSG, published |
| Simplified Chinese | ≤ **16** (18 SDH) | ≤ **9** chars/sec (adult), 7 (children's) | Netflix TTSG, published |

So a Chinese line carries roughly **38% of the characters** and **45% of the reading-speed budget** of
the English line it was translated from. Translating an English-density script 1:1 into the same box
produces captions nobody can finish reading — and no width-based "wall of text" check can see it,
because the box is not overflowing.

Absolute bounds, any language: a caption shows for **≥ 0.833 s (5/6 s)** and **≤ 7 s**.

`scripts/validate.py` gates all four of these (`MIN_CAPTION_SECONDS`, `MAX_CAPTION_SECONDS`,
`CPS_CJK`/`CPS_LATIN`, `CJK_CHARS_PER_LINE`), choosing the script per caption from the text itself, so a
mixed deck is judged line by line rather than by `meta.language`.

### Setting CJK type
- **Line-height ≥ 1.7 × font-size.** Han glyphs fill a full em-box; the Latin default of 1.2–1.26 is too
  tight and two lines collide. `Film.tsx` picks 1.7 for a CJK caption and 1.26 for a Latin one, decided
  per caption from its own text. *(W3C clreq / Typotheque, published)*
- **Never apply negative letter-spacing to Han.** It pulls square glyphs into each other. The Latin
  caption keeps its `-0.01em`; a CJK caption is set at `0`.
- Gap between a Han character and adjacent Latin letters or digits: **≤ 0.25 × one CJK character width**.
  *(W3C clreq, published)*
- Latin set at the same nominal size as adjacent Han reads too small and should be scaled up when mixed
  inline — **no numeric factor is published**, so this stays a judgement call, not a gate.

### Two gaps worth knowing
- **WCAG explicitly declines to define the CJK "large text" threshold.** It states that the CJK
  equivalent is not the Latin 18 pt / 14 pt-bold figure, and then gives no number. So a contrast gate
  must not reuse the Latin large-text exemption on a Chinese frame.
- **No source gives a minimum pixel size for Han legibility.** Every source found says only that CJK
  needs more pixels than Latin at the same nominal size — qualitative, with no multiplier. Anyone who
  quotes you a number for this is quoting something unsourced.
