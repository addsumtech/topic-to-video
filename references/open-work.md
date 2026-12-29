# Open work — the director path and voicing a deck

What is known to be wrong or missing on the two paths this skill runs. Each item carries its evidence and what would
close it; strike it through only when that has been run and reported.

The shot library's ledger (sections A-D: baselines, instrument work, peer-library gaps, decided items; the B11, D1
and D4 that `scripts/cjk_type_qa.py`, `scripts/prop_reach.py`, `remotion/src/Film.tsx` and `pipeline-scripts.md`
cite are there) is kept with the classic pipeline on tag `v4.0.0`, `references/open-work.md`.

## Checks

### ~~picture_glide_qa false STEPS on a locked camera under changing light~~ (CLOSED 2026-12-02); a tilt under it and the caption case stay open
Reproduced on the v4.0.0 bench sky film (s02 locked camera, s11 a glow brightening, s19 the sky recomputed: 0.12-0.13
px STEPS). The reading came from tiles that cannot measure a shift: a sky ramp, a beam, a limb band, whose shift along
themselves is the delivery grain; every ridge tile read exactly 0. Fixed at the measure: a tile's step error is
judged only in the directions its structure tensor pins down above the grain (`picture_glide_qa.structure`,
pipeline-scripts.md); the shimmer reading is unchanged. Luma normalisation was not needed. Corpus (old vs new): the
bench sky film FAIL [2, 19] -> OK, the bench promo OK -> OK; every generated staircase, step, creep and stair under
changing light still red. Still open: `rebirth/skill_v3_sky` s01 (time-lapse sky + a 1.2 s tilt, proved smooth on
its frames) 0.178 -> 0.128, still red; the diamond film's slow push with captions (`rebirth/gem_3d` beat 14) 0.128
-> 0.120, still red. The captions are not in the tiles (they stop at 80 % of the height, above the caption home), so
"exclude the caption band" would change nothing; what the caption swap does to that shot is not yet measured.

### picture_glide_qa: a label that appears mid-shot and steps is not judged (found 2026-12-02)
The sky film's s20, rebuilt with its old yaw drift, moved the sun label at a rounded x (1, 2, 1, 2 px a frame). Its
tiles are textured for under 80 % of the span, so neither the old nor the new check judges them (the old red there
came from the limb bands' grain, not the label). Judging a tile on its longest textured stretch caught it (0.46 px)
but also added unverified reds on three other shots (sky s03, s15; WorkBuddy s10), so it was not kept. Until a
corpus says otherwise, a label placed at a computed position is set at sub-pixel x (no Math.round) when it moves.

### ink_contrast_qa misses a few unreadable labels beside large coloured shapes (found 2026-11-17)
ChartRace drew '#fff' and pale labels on a warm-paper DNA (unreadable in the render) and still passed
`ink_contrast_qa --only ChartRace`: the gate judges all ink (median mark, share of marks), and the coloured bars
outvote the labels. ChartRace is fixed (fg/dim from the DNA); other library shots may hard-code light TEXT inks the
same way. A type-specific measure (the text boxes' own contrast, e.g. from text_safe_qa's word boxes, against the
light ground) would close it; change it only with a corpus check against the current gate. Until then the director
path renders one frame of a part in the film's look and reads it (director-toolbox.md).

### flash_qa reads a voiced deck's slide dip as a flash (found 2026-12-01)
A two-slide white deck voiced as-is (`references/voice-a-deck.md`, the default 0.2 s `dip` between slides) failed
`deliver.py`'s delivery check on `flash_qa`: the dip's bottom frame (grey 15, the first frame of the next slide) sits
between 55.6 and 55.9, so it is "unlike both neighbours, which agree". The same code on v4.0.0 does it; on a light
deck every slide seam can. Until fixed, waive it by name with the measured frames (`meta.delivery_waivers.flash_qa`)
or set `meta.transition: "none"`. Close it in flash_qa (a run at a planned cut of `_plan.json` whose neighbours both
lie on a monotone ramp to and from it is a dip) or in render.py (end the fade-out on the ground colour), with a test
on a rendered two-slide deck.

### Slow pushes on detailed pictures shimmer (measured 2026-12-01, no fix yet)
A slow push or creep on a detailed photo shimmers: it is in the rendered frames (bilinear resampling as the scale
crawls) and x264's B-frames add to it. Tried and dropped: a sub-frame shutter (averaging 8 sub-frames) moved the
reading from 15.2 % to 14.6 % at 11x the render time; `bframes=0` lowers the encoded reading (to 2.4-3.1 %) but the
Apollo s02 push still reads 3.9 % on lossless frames; no single picture_glide_qa threshold separates a real
bilinear creep (5.9 %) from that shot (5.9 %). Until a fix is measured, hold pictures still or push faster than a
creep (SKILL.md's push guidance stands). Since 2026-12-29 the sharpness is read after a 1 px Gaussian, which takes the
grain and the B-frames out of the reading, not the creep: the five slow pushes still named in the Costco film read 2.6-6.4 %
on their own frames, the same with the grain added (three of them tried), and 0.9 under to 1.0 over that once encoded. Evidence: `film_work/bench/mb/` (compare.jpg, enc/table.txt).

## Backlog (from the retired HyperFrames notes, 2026-11-16; classic D5)
- 3-4 vetted design presets beyond theme.py's sampled palette, each palette + type scale + spacing + composition +
  a pre-render self-audit.
- A media ledger with each AI or stock asset's source, licence and prompt. Partly there: each picture already has a
  record beside it (imagefetch: licence and credit; imagegen: prompt, provider, pixels) and `film_qc` ("images")
  holds every picture a film page names to a record or to `images_ok.json`; one manifest across a film is missing.
- Dropped from that backlog with the HTML tier: seekable paused-timeline rendering for the HTML pages (the director
  path's `film.html` is already a pure function of `seek(t)`).
