# Open work — the director path and voicing a deck

What is known to be wrong or missing on the two paths this skill runs. Each item carries its evidence and what would
close it; strike it through only when that has been run and reported.

The shot library's ledger (sections A-D: baselines, instrument work, peer-library gaps, decided items; the B11, D1
and D4 that `scripts/cjk_type_qa.py`, `scripts/prop_reach.py`, `remotion/src/Film.tsx` and `pipeline-scripts.md`
cite are there) is kept with the classic pipeline on branch `classic-frozen`, `references/open-work.md`.

## Checks

### picture_glide_qa false STEPS on changing light and fast textureless moves (found 2026-11-16)
The director-path film `rebirth/skill_v3_sky` (why the sky is blue) read STEPS on its opening shot: a time-lapse sky
plus a 1.2 s tilt. Measured on the final frames, the horizon eases 0.2 -> 16.4 -> 0.06 px/frame with one change of
acceleration and no step. A control render with nothing moving (sun removed, only the computed sky's colours
changing) still read 0.103 px against the 0.12 px line. The tile tracker reads a colour change as displacement and
cannot follow a fast move over a near-textureless gradient. Fix only with a corpus check (a measurement change is
diffed against the old code on generated cases): candidate fixes are normalising each tile's luma before the phase
correlation, and returning "too little texture" when the tile's gradient energy is below a floor.

### picture_glide_qa reads caption swaps as picture motion (found 2026-11-17)
On the director-path diamond film a slow push-in measured 0.128 px RMS (red) with burned captions and 0.080 (OK) for
the same segment captured without them: the caption band's text changing inside a shot adds to the tile tracker's
residual. Candidate fix (corpus-checked only): exclude the caption band from the tiles, as empty_frame_qa does.
An exact affine render of a fast pan over the dim stone also failed (0.146), the textureless blind spot already
logged above.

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

## Backlog (from the retired HyperFrames notes, 2026-11-16; classic D5)
- 3-4 vetted design presets beyond theme.py's sampled palette, each palette + type scale + spacing + composition +
  a pre-render self-audit.
- A media ledger with each AI or stock asset's source, licence and prompt. Partly there: each picture already has a
  record beside it (imagefetch: licence and credit; imagegen: prompt, provider, pixels) and `film_qc` ("images")
  holds every picture a film page names to a record or to `images_ok.json`; one manifest across a film is missing.
- Dropped from that backlog with the HTML tier: seekable paused-timeline rendering for the HTML pages (the director
  path's `film.html` is already a pure function of `seek(t)`).
