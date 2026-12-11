# Explainer moves — the shot-level vocabulary of a narrated explainer

`assets/html/explainer.js` (module `Explainer`; load `moments.js` and `promo.js` first) holds 11 tuned, parametric
moves for what explainers keep reaching for: a process told step by step, a number that changes as it is said, a time
line, a zoom through nested scales, a before and after, a cause and its effect, a flow, a labelled diagram, a whole
taken apart and put together, a cutaway. `promo.js` is the product film's shot layer; this is the explainer's. Each is a
pure function `(t, o)` returning numbers (states, positions, clip paths, path data) that the page draws in the FILM's
own look — no colour, font or size is baked in. Compose an explainer's recurring moves from these first; improvise only
where none of them says what the shot means, and the subject's own moment, found by looking at it, beats any of them.

See them: `assets/html/examples/explainer_gallery.html` (every move on one clock; `window.explainerScenes` lists the
spans; each scene's word clock is a small `timeline.json`-shaped object read through `Explainer.cues`), overview
`docs/assets/explainer_moves.jpg` (one row per move, stills at 30 / 55 / 92 % of it). Frames are 30 fps (F = 1/30 s).

Rules baked into the defaults: **on the word** — a step lights, a value lands, a head arrives, a label appears on the
start of the word that names it (`Explainer.cues(timeline, words)` / `Moments.wordTime`), the travel happening in the
moment before so the word is the landing; landings decelerate to rest (`Promo.land`) and never pass their target (a
number never overshoots what it is about to be said as; a big thing never grows past its size and back: rewind_qa);
nothing that is read creeps — decisive or still, constant speed only for flows; the whole is on screen before its parts
act (a chain's route, a diagram, an axis at their floor); labels sit on the frame's own ground beside what they name,
never over it, and are content, not running furniture; things meet as solids (an arrow stops at its target's edge,
merged parts land exactly in place). Digits: lining figures everywhere, tabular on a number that changes
(`font-variant-numeric: lining-nums tabular-nums`), so a counter's width holds.

**Not here, because it exists:** a map route (`geo.js` + `Moments.carry`), maths that moves (`math.js`), a keyword
that performs or a number counting while ONE word is spoken (`Moments.perform`), a screen's two real states
(`Moments.morph`), an odometer roll and SVG draw-on / shape morph (`GsapSeek.roll`, `trace`, `reshape`), a page camera
(`Promo.pageCam`), a photo moving in 3D (`depthphoto.js`), particles (`accents.js`); charts, a recorder trace, a globe and seeded noise are `motionkit.js` (last section).

## Sequence
| move | for | call (defaults) | length · energy | pitfalls |
|---|---|---|---|---|
| `chain` | a process: "first …, then …, then …" | `{times [word starts], link 0.5, floor 0.32, lit 6 f, handoff 10 f}` → steps {emphasis, lit, accent}, links {draw, head}, focus, current | as long as the line · low-mid | the route is visible at its floor from the start; the link INTO a step arrives on that step's word; a passed step keeps full ink and loses only the accent (the chain builds up); `focus` drives a camera along a long chain |
| `quantity` | a value that changes WITH the voice: a counter, a gauge, a bar, a level | `{keys [{at, value, d 0.7}], from 0, decimals 0, min 0, max, a0 -120, a1 120}` → value, text, fill, angle, moving, key | 0.7 s a change + holds · mid | lands ON the word it is said on, never overshoots it; hold each value ≥ ~0.6 s; set the text in lining tabular figures; a count during ONE word is `Moments.perform('count')` |
| `scrub` | a time line: "in week two … by week twenty" | `{keys [{at, value, d 0.8}], range [v0, v1], view, from, x0 160, x1 1760, events [...], step}` → head {value, x}, pan, scale, ticks, events {x, passed} | 0.8 s a move · low-mid | lay the axis out ONCE for the whole range and translate it by `pan` (the view follows the head, so it pans only while the head moves); events light when the head reaches them and unlight if it goes back |

## Scale
| move | for | call (defaults) | length · energy | pitfalls |
|---|---|---|---|---|
| `scaleZoom` | powers of ten: from a whole into its smallest part (or out) without a cut | `{levels [{span, anchor {x, y} in the parent's home px, at, stop}], fade [0.05, 0.25, 0.7, 1]}` → levels {scale, x, y, opacity} (transform-origin 0 0), span, level, bar {value, px}, moving | ~2 s a level · mid | each level is a full-frame VECTOR layer laid out at its home size (no `will-change` on it: it re-rasters sharp at every scale; never one bitmap scaled 1000×); transparent grounds so the film's one ground stays; constant speed in log scale between stops; draw the anchor in the parent (a frame, a highlight) so the eye knows where it is going; the scale bar's 1-2-5 length is honest only if the spans are |

## Relation
| move | for | call (defaults) | length · energy | pitfalls |
|---|---|---|---|---|
| `compare` | before | after, side by side in reading order | `{at, d 0.9, split 0.5, complete}` → x, clip (for the AFTER layer, over the before), divider, before, after (label opacities), moving | 0.9 s + hold · low | the two states are the SAME frame (layout, scale, viewpoint), only what changed differs; it rests at the split without passing it; one object changing in place is `Moments.morph` / `GsapSeek.reshape`, not a wipe |
| `causeEffect` | "X, and so Y": the consequence reacts when the cause reaches it | `{at, hit (at + 0.6), from {x,y,w,h}, to {x,y,w,h}, bend 0, gap 12, push 10}` → d, draw, head {x, y, angle, opacity}, arrived, effect {x, y, on, flash, ring} | 0.6-2 s · mid | `at` on the cause's word, `hit` on the effect's; nothing on the effect moves before `hit`; the knock is a translation along the arrow (never a swell); the arrow stops at the edge, never through it |
| `flow` | a current, packets, a supply line: a rate you can see | `{pts, bend, at, stop, speed 240 px/s, spacing 72, fade 36}` → [{id, x, y, angle, opacity}] | continuous · low | constant speed and spacing (key elements by `id`); ≥ ~4 px a frame (slower small things shimmer); more flow = smaller spacing, not a blur |

## Anatomy
| move | for | call (defaults) | length · energy | pitfalls |
|---|---|---|---|---|
| `callouts` | naming the parts of a diagram, one per word | `{parts [{x, y (on the part), w, h (measured label), at, side}], body {x,y,w,h}, margin 56, gap 18, pad 48, elbow 28}` → labels {x, y, side, opacity, dy}, leaders {pts, d, draw}, dots, focus; `callouts.layout(o)` | ~0.6 s a part · low | measure the labels after fonts load (filmReady) and call `layout` there once: it THROWS when a column cannot fit; labels keep their parts' top-to-bottom order per side and never overlap each other, the body or the frame; anchor a part where it is visible |
| `split` | whole → parts ("it is made of …") | `{at, parts [{dx, dy}], stagger 2 f, d 18 f, crack 6 f}` → parts {x, y, apart}, done | ~1 s · mid | the seams open first (4 %) so it reads as one thing coming apart; offsets along each part's own direction, out from the centre; label the parts once apart (`callouts`) |
| `merge` | parts → whole ("together they make …") | `{at, parts [{dx, dy} start offsets], stagger 3 f, d 16 f}` → parts {x, y, landed}, dip, seam, done | ~0.9 s · mid | each part brakes hard into exactly its place (never through it and back); the whole dips 1 % once, as the last (keystone) part lands; seams fade 0.4 s after |
| `peel` | a cutaway: what is inside a layered thing | `{at, times [word starts, outermost first], cx, cy, r, from -90, angle 90, d 20 f, floor 0.22}` → open, surface {clip}, face {clip}, layers {lit, emphasis}, outline {d}, cuts {d, opacity}, done | 0.7 s cut + ~0.6 s a layer · mid | the object is seen whole first; ONE wedge (a quarter) swings open like a door; under `face.clip` draw the cross-section with every layer as a flat ring (its cut face, a tone apart from the lit exterior under `surface.clip`), faint until named, then full on its word (`callouts` on the rings); the outline outside the wedge never breaks — the same object, opened; a 1 % shell shows as a line: thicken it and say so |

Helpers: `Explainer.cues(timeline, words)` (word starts; `[word, n]` for the n-th occurrence), `Explainer.path(pts,
{bend})` → `{d, length, at(u)}` (a route measured by length: a head moves on it at the speed it is given),
`Explainer.edge(rect, toward)` (where a ray from a box's centre leaves it). `Promo.apply(el, s)` writes a state with
the baseline unlock; `Promo.UNLOCK` goes on moving type.

## Data, maps, texture (`motionkit.js`)
`assets/html/motionkit.js` (module `MotionKit`; load `d3/d3.min.js` first) — the same contract, built on D3's pure maths
and seeded simplex noise. Demo: `examples/motion_kit_gallery.html`, overview `docs/assets/motion_kit.jpg`; commands and
gotchas: director-toolbox "Data, maps and texture".

| move | for | call (defaults) | length · energy | pitfalls |
|---|---|---|---|---|
| `chart` | numbers said aloud: bars, or a trend line | bars `{values, box {x,y,w,h}, times [word starts], labels, d 0.6, ticks 5, top, decimals 0, padding 0.42}` → ticks {value, y, text}, base, bars {x, w, cx, y, h, value, text, label, show, landed}; line `{kind 'line', values, box, at, d 2.4, ramp 60}` → ticks, base, line, area, draw, clip, head {x, y, on}, points {x, y, value, text, reached} | 0.6 s a bar · 2.4 s a line · mid | each bar ends its rise ON its word and never passes its value; axis laid out once from `ticks`; the line is curveMonotoneX (no bump between points) — draw it with `pathLength="1"` and dashoffset `1 - draw`, clip the area at `clip`; name a point when `reached` |
| `trace` | a recording: a seismogram, an ECG, a sound wave, predicted vs recorded | `{series [[samples]], span [s0, s1], box, at, d, range [-1, 1], marks [data times], ticks 6, ramp 40}` → paths, pen {x, on}, clip, ticks {value, x}, marks {x, opacity} | the pen's run · low | the pen moves at CONSTANT speed (the record is time); clip every trace at `clip`; marks are named after the pen passes them, never before; demo data says so on screen |
| `globe` | where on Earth: turn to a place, a route, a zone round a point | `{cx, cy, r, from [lon, lat], turns [{at, d 1.7, to}], land, band, arcs [{from, to, at, d 1.6}], points, precision 0.2}` → centre, sphere, graticule, land, band, arcs {d, draw, head}, points {x, y, visible} | 1.7 s a turn · mid | land from `MotionKit.land` (rewound once) and band from `MotionKit.band(center, r0, r1)` (area-checked, throws) in filmReady; turns go the short way and land on the film ease (no creeping tail); hide a point's label when `visible` is false; a flat regional map is `geo.js` |

Helpers: `MotionKit.ease(u)` (the film ease: GSAP's `'film'`, without GSAP), `MotionKit.rng(seed)` (mulberry32: any
seeded layout; never `Math.random`), `MotionKit.noise(seed)` → `Promise<field(x, y, px)>` (simplex; px ≥ 60, sample once
in filmReady, move what was built per frame; http only — an ES module).
