# Promo moves — the shot-level vocabulary of a product film

`assets/html/promo.js` (module `Promo`, load `moments.js` first) holds ~20 tuned, parametric SHOT moves: openings,
transitions, camera, group entrances, interactions and closes. `moments.js` moves ONE element while it changes what it
means; these move a shot. Each is a pure function `(t, o)` returning numbers the page draws in the FILM's own look —
they are a vocabulary, not templates (a 227-shot template library lost blind tests as a patchwork). Compose the film's
shots from these first; improvise a new move only where none of them says what the shot means.

See them: `assets/html/examples/promo_gallery.html` (every move on one clock; `window.promoScenes` lists the spans),
overview `docs/assets/promo_moves.jpg`. Each was learned from a video-shotcraft recipe card (Apache-2.0, NOTICE) and
re-tuned against this skill's floor: a BIG element never grows past its size and shrinks back (rewind_qa), a page
camera lands with constant deceleration and never creeps, blur only on what moves fast. Frames are 30 fps (F = 1/30 s).

Rules baked into the defaults (shotcraft aesthetic-rules): a wordmark / key result holds >= 1 s (R1); a batch speeds
up, then rests 0.5 s (R2); an opening has ONE protagonist and a full >= 3 s arc, interactions run at a human pace (R3,
Q5); a whole-frame impact (crashZoom) is rare, <= 1-2 a film (R4); a flight ends in a real layout slot (Q9); a camera
zooms by laying the page out once at the shot's largest zoom, never by a transform scale-up (Q2). Each technique is
the STAR once per film (P4): a second flip or deal is background or a quieter variant.

## Openings
| move | for | call (defaults) | length · energy | pitfalls | card |
|---|---|---|---|---|---|
| `brandInk` | the first 3 s: the name before the product | `{at, n letters, kicker chars, hold 1.0, exit true}` → cross, letters (1.6→1 + blur 6→0, 3 f apart), glint, kicker (0.7 f/char), group exit | ~2.8 s · low | hold goes to the WORDMARK, not a content card; the kicker rate is for decorative type only | opening/brand-ink-open |
| `spotlightHero` | "this is the product's atom": one card made the protagonist | `{at, card {x,y,w,h}, cam0 {cx,cy,zoom}, zoom 2.0, ry 24, rx 6, shift 105}` → light, pool, cardLight, cam (pageCam pose), lift, beam x2, note, ring | 5.7 s · mid | ONE card; the card-shaped light must come on faster than the pool fades (`hole = min(1, 2.5·cardLight)`) or the page flashes lighter mid-push; the card lifts by shadow, never by scale; the note is self-lit, above the darkness | opening/spotlight-hero-card |
| `materialize` | a quiet, premium wordmark (open or close) | `{at, d 50 f, hold 30 f}` → draw (one progress for EVERY stroke) | ~3.3 s · low | skeleton (single-line) glyph paths with `pathLength="1"`; no per-letter delay (that is a typewriter); wide tracking | opening/letterspace-materialize |

## Transitions
| move | for | call (defaults) | length · energy | pitfalls | card |
|---|---|---|---|---|---|
| `pushStack` | chapter changes as the film's metronome (one feature, one colour) | `{times [...], d 20 f}` → per chapter {y, seam, blur}, `.ready[i]` | 0.67 s a push · mid | one direction for the whole film; saturated grounds; content inside starts after `ready` (12 f), never during the push; 2-4 pushes | transition/bottom-push-stack-wipe |
| `circleIris` | a REAL circle becomes the next scene's chart (avatar → their numbers) | `{at, cx, cy, r0, r1 300, w1 44}` → anchor, halos, ring, iris, old, rim, sweep | 1.3 s pre + 2.4 s · mid-high | one centre constant for everything; the anchor must be a true circle; show the ring's number only once the ring has opened | transition/circle-match-iris |
| `crashZoom` | "look at THIS" — one punch onto a module | `{at, from, to, pre 7 f, back 3.5 %, d 6 f, shake 12, flash 0.3}` → cam, shake, flash, blur | 0.45 s + holds · high | NO rebound variant (breaks the floor); name the target in the wide first (`Moments.lock` brackets); hold the wide >= 1 s and the close-up >= 1.5 s; <= 1-2 a film | camera/crash-zoom-punch |
| `cardFlip` | feature → its result, card by card | `{at, i, stagger 12 f, lift 60}` → ry, z, face, shade, sheen, back | 1 s a card + 40 f hold · mid-high | front and back are a cause/effect pair; the back's number must be there as the back turns into view; <= 4 cards; numbers ≤ ~130 px in a 400 px card | transition/card-flip-reveal |
| `whip` | a fast change of place between two scenes | `{at (mid), d 0.4 (≤ 0.5), dist 1920, dir 1}` → out/in {x, blurX} | 0.4 s · high | both scenes on ONE strip (no cut, no doubled image); horizontal blur only inside the whip (`Promo.blurX` + an feGaussianBlur) | transition/shot-transitions |

## Camera
| move | for | call (defaults) | length · energy | pitfalls | card |
|---|---|---|---|---|---|
| `pageCam` | moving through a real page: push to a heading, pan to a table, tilt to reveal | `{keys [{at, cx, cy, zoom, rx, ry, rz, persp, peak 0.5}]}` → pose; `await pageCam.mount(outer, inner, {raster, pw, ph, keys})` once, `pageCam.draw(outer, pose, {raster})` per frame | any · low-mid | raster = the shot's largest zoom (draw throws past it); `lint` refuses a move under 8 px/frame at its peak; mount primes the raster (else the wide differs between render pages) | PageCam.tsx + aesthetic Q2 |
| `orbitSlab` | a hero screen as an object in a lit space | `{at, d 3.2, ry0 -22, ry1 -8, rx 10, thick 14}` → ry, rx, edge {dx,dy}, sheen, shadow | 3-4 s · low | thickness as an offset solid edge IN the face's plane (stacked translateZ layers flash); constant turntable speed ≥ ~1.2 px/frame at the edge; on a white face the light is SHADING that slides | aesthetic Q7 |

## Groups
| move | for | call (defaults) | length · energy | pitfalls | card |
|---|---|---|---|---|---|
| `dealIn` | "lots of it, flowing in" — a grid filled | `{at, n, slots [{x,y}], pile {x,y}, first 4 f, last 0.4 f, fly 8 f, rest 0.5, press 24}` → cards {x,y offsets from slot, rot, scale, shadow, z, landed}, times, end | 1-2 s + 0.5 s still · high | intervals shrink geometrically (uniform reads as cheap); cards arrive from 0.94 (never past 1); a pile the viewer can see, pressed once before the first deal | ui-entrance/deck-deal-flyin |
| `flyToSlot` | a new item joins the real list | `{at, from {x,y}, rot -6, d 18 f, room px, scale 1.12}` → el, room, done | 0.75 s · mid | the room opens BEFORE it lands; it ends exactly at its slot (offsets 0, scale 1), never floating over the page | aesthetic Q9 |
| `marquee` | a recap of the three feature words, music under | `{at, rows [{speed px/s, unit, dir}], period 42 f, slot 14 f, overlap 2 f, off}` → rows {x, lit, on} | 4-5 s · mid-high | measure `unit` once after fonts; ONE row lit at a time; rows against each other; ceil(W/unit)+3 copies | outro/neon-triple-marquee |

## Interaction
| move | for | call (defaults) | length · energy | pitfalls | card |
|---|---|---|---|---|---|
| `collabCursors` | "the team is here" on a canvas | `{at, cursors [{x,y,from}], stagger [2,7,11,16,22] f, drift {16,10}, draw {who, at, d 1.1, cx, cy, rx, ry}, gather {at, to}}` → cursors {x,y,opacity,tag}, annot {p, head} | 5 s · low-mid | colour = identity for the whole film; drift never over the text being read; the drawing hand is steady | interaction/collab-cursor-moves |
| `themeSwitch` | dark mode as a feature | `{at, d 64 f, angle 15, from 'right'}` → knob, clip (for the DARK copy), edge, p | 2.3 s · mid | the same layout pixel for pixel, a hand-mapped dark palette (never an invert); once per film | interaction/theme-switch-moves |
| `typeAndFilter` | search / filter shown in use | `{at, text, step 3 f, breath 0.45, n, keep [...], floor 0.16, stagger 1 f, rects, collapse 0.5, travel 14 f}` → query, items {opacity, x, y, lift}, responded, done | 3-4 s · mid | human pace (3 f a key) and a breath before the page responds; leavers dim IN PLACE first, matches then take the first real slots | interaction/type-and-filter |
| `toast` | the confirmation after an action | `{at, hold 1.8, dist 36, out true}` → y, scale, opacity, check, settled | 2 s · low | a small element: a ~1 px settle is allowed; the tick draws after it lands; time it on the press it confirms (`Moments.choose`) | — |

## Outros
| move | for | call (defaults) | length · energy | pitfalls | card |
|---|---|---|---|---|---|
| `groupPhoto` | the close: every feature's representative round the wordmark — the film's energy peak | `{at, items [{x,y offset, rot}], stagger 3 f, fly 12 f, word {at, n}, push 0.035}` → crane, items, letters, rule, light, settled | 4-5 s · peak | one item per feature SHOWN earlier, each from its own direction; they step back when the wordmark presses; hold ≥ 1 s; no caption over it | outro/outro-group-photo-launch |
| `logoLockup` | the sign-off: mark collapses, steps aside, wordmark slides in | `{at, d 4.4, from 5.4, shift (word width + gap)/2, n}` → icon {scale, x, heal, swap}, letters, tagline | 4.4 s · mid | the brake bump only on the small icon; the shift starts as the first letter does (no waiting gap); the line fades in whole | outro/logo-shrink-wordmark-lockup |
| `uiToBrand` | "the thing you used IS the brand": UI strips away, the last control becomes the mark | `{at, layers [{cx,cy}], stagger 4 f, hero {from, to}, shift, n}` → layers (Moments.strip), hero {x,y,w,h,r,fill}, mark, shiftX, letters | ~3 s · mid-high | x, y, w, h, radius on ONE curve; the hero only grows to its final size; no other motion during the morph | outro/ui-to-brand-morph, ui-strip-away-outro |

Helpers: `Promo.letters(t, {at, n, gap, d, from, blur})` (the shared letterpress), `Promo.apply(el, s)` (x, y, z, rot,
rx, ry, scale, opacity, blur, brightness, saturate; adds the baseline unlock), `Promo.blurX(el, fe, v)`,
`Promo.land(peak)` (a camera's landing curve).
