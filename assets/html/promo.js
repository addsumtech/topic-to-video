/* promo.js — SHOT-LEVEL moves for product promo films: the tuned openings, transitions, camera moves, group entrances,
 * interactions and closes a product film is made of. moments.js moves ONE element while it changes what it means;
 * these move a SHOT (a camera, a scene, a batch, a lockup). Every function is a PURE function of the film's time t
 * (seconds): the same t is always the same picture (SKILL.md step 6). A move returns numbers (style objects and
 * values); the page draws them in its OWN look. These are a vocabulary of tuned moves, not templates: combine them inside
 * the film's design, re-skinned in the product's type, colour and materials. references/promo-moves.md is the catalogue.
 *
 *   OPENINGS     brandInk(t, o)       a crosshair is inked, the wordmark is pressed letter by letter, a kicker types; holds 1 s
 *                spotlightHero(t, o)  the lights go down, a spotlight finds ONE card, the camera pushes in, it lifts, is
 *                                     traced by a beam, and reseats (a complete >= 3 s arc)
 *                materialize(t, o)    every stroke of a single-line wordmark grows at once and closes on one frame
 *   TRANSITIONS  pushStack(t, o)      the next chapter, ground and all, pushes the last one out the top
 *                circleIris(t, o)     an iris opens from a real circle's centre; the new scene's ring continues that circle
 *                crashZoom(t, o)      a 6-frame punch from the wide to the target, stopping dead (a decaying shake + flash)
 *                cardFlip(t, o)       a feature card turns over (anticipation, flip, settle) to show its result
 *                whip(t, o)           a fast lateral pan to the next scene, <= 0.5 s, the blur only inside the whip
 *   CAMERA       pageCam(t, o)        a page camera: keyed pan/push/tilt, laid out ONCE at the shot's largest zoom
 *                orbitSlab(t, o)      a lit slab of UI turning slowly on a dark stage (thickness drawn in its own plane)
 *   GROUPS       dealIn(t, o)         a batch dealt from a pile into its grid slots, faster and faster, then still
 *                flyToSlot(t, o)      one element flies in from the air and ENDS in a real layout slot that opens for it
 *                marquee(t, o)        rows of words scrolling against each other, lit one row at a time
 *   INTERACTION  collabCursors(t, o)  named coloured cursors arrive, drift like hands, one draws an annotation, they gather
 *                themeSwitch(t, o)    a toggle flips and a diagonal edge sweeps the same UI from light into dark
 *                typeAndFilter(t, o)  a query typed at a human pace; the leavers dim IN PLACE, the matches take the top slots
 *                toast(t, o)          a small confirmation slides in with a tiny settle, its tick draws, it leaves
 *   OUTROS       groupPhoto(t, o)     a representative of each feature flies in from its own direction round the wordmark
 *                logoLockup(t, o)     a big mark collapses to its icon, steps aside, the wordmark slides in, the line fades in
 *                uiToBrand(t, o)      the UI strips away (Moments.strip) and the one control left becomes the mark
 *   helpers      letters(t, o) (the letterpress used by the wordmarks), apply(el, s), pageCam.mount/draw/lint,
 *                land(peak) (a camera's landing curve)
 *
 * Timings are in frames at 30 fps (F = 1/30 s) where they were tuned in frames. Starting values come from
 * video-shotcraft's shot recipe cards (github.com/Vincentwei1021/video-shotcraft, Apache-2.0; see NOTICE), each move
 * naming its card, with this skill's own measured rules over them:
 *   - THE FLOOR (rewind_qa): a BIG element never grows past its size and shrinks back. Overshoot only on small things
 *     (a cursor, a toast, an icon under ~200 px) and tiny; big things settle, or land with a 1-1.5 % dip (Moments.land).
 *     So crashZoom has no rebound, cards lift without growing, and fly-ins arrive from LARGER (shrink-only).
 *   - A camera lands with constant deceleration (land(peak)), never on a craft curve's long tail, and either holds or
 *     moves decisively (>= 8 px a frame at its peak): a sub-pixel creep on a sharp page shimmers (PageCam.tsx, measured).
 *   - A page camera lays the page out ONCE at the shot's largest zoom (CSS zoom, layout-level) and moves it with one 3D
 *     transform at a scale <= 1: setting CSS zoom per frame re-lays the page out and its type trembles (measured
 *     2026-11-13), and a transform scale-up rasterises small and blurs (shotcraft Q2).
 *   - No idle sine floats on UI cards (they read as the frame shaking); blur only on what is moving fast, never on a
 *     held picture; a transform carries the 1/1024 baseline unlock (base.css) so moving type glides.
 *   - Rules baked into the defaults (shotcraft aesthetic-rules): a wordmark / key result holds >= 1 s (R1); a batch
 *     arrives faster and faster, then rests 0.5 s (R2); an opening has ONE protagonist and a full arc >= 3 s (R3/Q5);
 *     interactions run at a human pace (3 f a character, a breath before the page responds); a whole-frame impact
 *     (crashZoom's shake and flash) is rare: <= 1-2 per film (R4); flights end in real layout slots (Q9).
 * They are starting points: judge them on the rendered frames of THIS film.
 * Usage: <script src="moments.js"></script><script src="promo.js"></script>, then inside window.seek(t):
 *        Promo.apply(el, Promo.toast(t, {at: 4.2}));   (moments.js must load first: promo.js uses its easings)
 */
(function (root) {
  'use strict';
  var M = (typeof module !== 'undefined' && module.exports) ? require('./moments.js') : root.Moments;
  if (!M) throw new Error('promo.js: load moments.js first (<script src="moments.js"> before promo.js)');
  var F = M.F, E = M.E, seg = M.seg, lerp = M.lerp, bezier = M.bezier, spring = M.spring;
  var W = 1920, H = 1080;
  var UNLOCK = 'matrix(1,0.0009765625,0,1,0,0)';           // a skewY of 1/1024 (base.css "THE BASELINE UNLOCK")
  function clamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
  function req(o, keys, who) {
    for (var i = 0; i < keys.length; i++) if (o == null || o[keys[i]] == null) throw new Error('promo.' + who + ': option "' + keys[i] + '" is required');
  }
  var C = {
    letter: bezier(0.2, 0.7, 0.2, 1),       // a letter pressed into place: fast in, soft stop
    iris: bezier(0.62, 0, 0.32, 1),         // the iris widening past the ring
    flip: bezier(0.55, 0, 0.3, 1),          // a card's turn
    deal: bezier(0.3, 0, 0.2, 1),           // a dealt card's flight
    sweep: bezier(0.25, 0, 0.35, 1),        // the theme edge
    human: bezier(0.45, 0.05, 0.4, 1),      // a hand drawing a stroke
    write: bezier(0.45, 0, 0.55, 1),        // materialize: a hand's even stroke, softer at both ends
    fly: bezier(0.2, 0.9, 0.3, 1)           // groupPhoto: a decisive arrival
  };
  C.push = land(0.1);                       // pushStack: fast in, constant deceleration to rest, 95 % at 12 f of 20
                                            // (the card's bezier(.12,.9,.2,1) over 26 f left the old chapter's last
                                            // sliver creeping out at the top for ~10 frames)
  function inOutCubic(p) { p = clamp01(p); return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; }
  function inOutQuint(p) { p = clamp01(p); return p < 0.5 ? 16 * Math.pow(p, 5) : 1 - Math.pow(-2 * p + 2, 5) / 2; }

  // ---- land: a camera's landing curve (remotion/src/promo/PageCam.tsx) ----------------------------------------------
  // velocity is a sine bump on a warped clock that peaks at `peak` (0.05-0.9 of the move) and falls LINEARLY to rest:
  // the landing spends 1-2 frames under a pixel a frame instead of a craft curve's 10-15 (a creep that shimmers).
  function land(peak) {
    var q = Math.log(0.5) / Math.log(Math.min(0.9, Math.max(0.05, peak == null ? 0.5 : peak)));
    return function (p) { p = clamp01(p); return p === 1 ? 1 : (1 - Math.cos(Math.PI * Math.pow(p, q))) / 2; };
  }

  // ---- letters: the letterpress (brandInk, groupPhoto, uiToBrand) -------------------------------------------------
  // o: {at, n, gap (3 f), d (12 f), from (1.6: the scale a letter is pressed from), blur (6 px)}
  // -> [{scale, blur, opacity}] per letter. Shrink-only (a letter never passes its size). Origin: centre bottom.
  function letters(t, o) {
    var out = [], gap = o.gap == null ? 3 * F : o.gap, d = o.d || 12 * F, s0 = o.from || 1.6, b = o.blur == null ? 6 : o.blur;
    for (var i = 0; i < o.n; i++) {
      var s = o.at + i * gap, p = seg(t, s, s + d, C.letter);
      out.push({ scale: lerp(s0, 1, p), blur: b * (1 - p), opacity: clamp01(seg(t, s, s + d) * 2.5) });
    }
    return out;
  }
  function lettersEnd(o) { return o.at + (o.n - 1) * (o.gap == null ? 3 * F : o.gap) + (o.d || 12 * F); }

  // ==== OPENINGS ======================================================================================================

  // ---- brandInk (shotcraft opening/brand-ink-open) --------------------------------------------------------------------
  // o: {at, n (letters in the wordmark), kicker (characters in the line under it, 0 = none), hold (1.0 s, R1: never
  //   less), exit (true: rise 40 px, shrink 12 %, fade in 7 f — faster than the entrance; false: it stays)}
  // -> {cross: {v, h (0..1 drawn: dashoffset = 1 - v), opacity}, letters: [...], glint: {x (0..1 along the word),
  //    opacity}, kicker: {chars, caret (bool)}, group: {y, scale, opacity}, settled, out, end}
  // The crosshair is drawn and gone before the word settles (left in, it fights the wordmark). The kicker types at
  // 0.7 f a character: decorative small type only (a line meant to be READ types at 3 f, typeAndFilter).
  function brandInk(t, o) {
    req(o, ['at', 'n'], 'brandInk');
    var at = o.at, hold = Math.max(1, o.hold == null ? 1 : o.hold), kn = o.kicker || 0;
    var L = { at: at + 10 * F, n: o.n, gap: 3 * F, d: 12 * F };
    var lEnd = lettersEnd(L), k0 = at + 28 * F, kEnd = k0 + kn * 0.7 * F;
    var settled = Math.max(lEnd, kEnd), out = settled + hold, g = o.exit === false ? 0 : seg(t, out, out + 7 * F, E.inCubic);
    var gx = seg(t, lEnd - 10 * F, lEnd + 6 * F, E.inOutSine);
    return {
      cross: { v: seg(t, at, at + 9 * F, E.outCubic), h: seg(t, at + 8 * F, at + 18 * F, E.outCubic),
               opacity: 1 - seg(t, at + 24 * F, at + 34 * F) },
      letters: letters(t, L),
      glint: { x: gx, opacity: Math.sin(Math.PI * gx) * 0.9 },
      kicker: { chars: kn ? Math.max(0, Math.min(kn, Math.floor((t - k0) / (0.7 * F)))) : 0,
                caret: t >= k0 && t < out && (t < kEnd + 6 * F || Math.floor((t - kEnd) / (8 * F)) % 2 === 0) },
      group: { y: -40 * g, scale: 1 - 0.12 * g, opacity: 1 - g },
      settled: settled, out: out, end: o.exit === false ? out : out + 7 * F
    };
  }

  // ---- spotlightHero (shotcraft opening/spotlight-hero-card) -----------------------------------------------------------
  // ONE protagonist (Q5) and a complete arc (R3): the lights go down on the page, a spotlight wanders three stations and
  // locks on the card (34 f), the round pool becomes a card-shaped light while the camera pushes in from the left
  // (40-58 f), the card lifts (no growth: its shadow grows and softens, Moments.lift without the scale), a beam traces its
  // outline twice (fast and bright, then slow and faint), the annotation comes up, the card reseats (124-142 f) with a
  // 1 % dip and a ring of light, and the poster holds 30 f. 172 f = 5.7 s.
  // o: {at, card: {x, y, w, h} (page px), cam0: {cx, cy, zoom} (the wide), zoom (2.0), ry (24 deg), rx (6),
  //   shift (105 page px: the focus sits LEFT of the card's centre so the card lands right, the note left),
  //   stations: [[x, y] x3] (where the light wanders first; default: three points across the page)}
  // -> {light (0..1 the pool's power), dark (0..0.94 outside the light), pool: {x, y, r}, cardLight (0..1 round pool ->
  //    card-shaped hole), cam: pose for pageCam.draw, lift: {y, shadow: {alpha, blur, dx, dy}}, dip (scale), beam:
  //    [{head (0..1 round the outline), len, opacity, width}] x2, note: {opacity, y, mark}, ring: {grow, opacity},
  //    locked, settled, end}
  function spotlightHero(t, o) {
    req(o, ['at', 'card', 'cam0'], 'spotlightHero');
    var a = o.at, c = o.card, f = function (n) { return a + n * F; };
    var ccx = c.x + c.w / 2, ccy = c.y + c.h / 2;
    var st = o.stations || [[ccx - 640, ccy - 220], [ccx + 520, ccy + 160], [ccx - 260, ccy + 260]];
    var pts = [st[0], st[0], st[1], st[2], [ccx, ccy]], keys = [f(4), f(10), f(17), f(24), f(32)], px = pts[0][0], py = pts[0][1];
    for (var i = 1; i < pts.length; i++) {                  // smooth legs with a 2-3 f pause at each station
      var p = seg(t, keys[i - 1] + 2 * F, keys[i], E.inOutSine);
      if (t >= keys[i - 1]) { px = lerp(pts[i - 1][0], pts[i][0], p); py = lerp(pts[i - 1][1], pts[i][1], p); }
    }
    // the breaker: on in 5 f, a dip to 62 %, steady; a 6 % pulse on the lock
    var light = t < f(1) ? 0 : t < f(6) ? seg(t, f(1), f(6), E.outQuad) : t < f(9) ? lerp(1, 0.62, seg(t, f(6), f(9)))
              : lerp(0.62, 1, seg(t, f(9), f(14), E.outCubic));
    light *= 1 + 0.06 * Math.sin(Math.PI * seg(t, f(32), f(38)));
    var push = land(0.4)(seg(t, f(40), f(58)));
    var z1 = o.zoom || 2.0, sh = o.shift == null ? 105 : o.shift;
    var cam = { cx: lerp(o.cam0.cx, ccx - sh, push), cy: lerp(o.cam0.cy, ccy - 10, push), zoom: lerp(o.cam0.zoom, z1, push),
                rx: lerp(0, o.rx == null ? 6 : o.rx, push), ry: lerp(0, o.ry == null ? 24 : o.ry, push), rz: 0, persp: 1400 };
    var h = seg(t, f(56), f(66), E.outCubic) * (1 - seg(t, f(124), f(142), E.inOutSine));
    var lf = M.lift(h);
    var beam = [{ head: seg(t, f(68), f(82), E.inOutSine), len: 0.16, width: 5, opacity: t >= f(68) && t < f(84) ? 1 - seg(t, f(80), f(84)) : 0 },
                { head: seg(t, f(88), f(108), E.inOutSine), len: 0.16, width: 3.5, opacity: t >= f(88) && t < f(111) ? 0.62 * (1 - seg(t, f(106), f(111))) : 0 }];
    return {
      light: light, dark: t < f(1) ? 0.94 : lerp(0.9, 0.94, seg(t, f(30), f(40))),
      pool: { x: px, y: py, r: lerp(400, 300, seg(t, f(4), f(32), E.inOutSine)) },
      cardLight: seg(t, f(38), f(58), E.inOutSine), cam: cam,
      lift: { y: lf.y, shadow: lf.ambient }, dip: M.land(t, { at: f(142) }), beam: beam,
      note: { opacity: seg(t, f(72), f(86), E.outCubic), y: 24 * (1 - seg(t, f(72), f(90), E.outCubic)), mark: seg(t, f(90), f(102), E.outCubic) },
      ring: { grow: seg(t, f(142), f(156), E.outCubic), opacity: t < f(142) ? 0 : 0.8 * (1 - seg(t, f(142), f(156))) },
      locked: f(32), settled: f(142), end: f(172)
    };
  }

  // ---- materialize (shotcraft opening/letterspace-materialize) -------------------------------------------------------
  // o: {at (the strokes start), d (50 f; < 30 f the drawing is not seen, > 80 f drags), hold (30 f min)}
  // -> {draw (0..1, the SAME for every stroke: pathLength="1", stroke-dashoffset = 1 - draw), settled, end}
  // Every stroke of a single-line (skeleton) wordmark starts on one frame and closes on one frame: per-letter delays
  // turn it into a typewriter. The glyphs are skeleton paths (a font's outline traced twice reads wrong); wide set
  // (~0.6 em tracking), thin strokes, the only motion in the frame.
  function materialize(t, o) {
    req(o, ['at'], 'materialize');
    var d = o.d || 50 * F;
    return { draw: seg(t, o.at, o.at + d, C.write), settled: o.at + d, end: o.at + d + Math.max(30 * F, o.hold || 0) };
  }

  // ==== TRANSITIONS ===================================================================================================

  // ---- pushStack (shotcraft transition/bottom-push-stack-wipe) -------------------------------------------------------
  // o: {times: [s, ...] (when push i starts: chapter i+1 comes up), d (20 f), h (1080, the frame's height)}
  // -> [{y (px), seam (0..1: the shadow at the incoming edge), blur (px, vertical, only while it moves), visible}] per
  //    chapter (times.length + 1 chapters). ONE formula moves both screens: y_i = (1 - in_i) * h - in_{i+1} * h, so the
  //    old and new move rigidly together (any speed difference reads as one sliding through the other). Content inside a
  //    chapter is pinned to the chapter; start its own motion after `ready[i]` (12 f in, ~95 % landed), never inside
  //    the 20 f push. 2-4 pushes, one direction for the whole film (it is a metronome), each chapter its own saturated
  //    ground.
  function pushStack(t, o) {
    req(o, ['times'], 'pushStack');
    var d = o.d || 20 * F, h = o.h || H, n = o.times.length + 1, out = [];
    function pin(i) { return i === 0 ? 1 : seg(t, o.times[i - 1], o.times[i - 1] + d, C.push); }
    function speed(i) {                                 // px a frame of chapter i
      var a = i === 0 ? 0 : o.times[i - 1], b = o.times[i];
      var v = 0;
      if (i > 0 && t > a && t < a + d) v = Math.max(v, h * (C.push(seg(t + F / 2, a, a + d)) - C.push(seg(t - F / 2, a, a + d))));
      if (b != null && t > b && t < b + d) v = Math.max(v, h * (C.push(seg(t + F / 2, b, b + d)) - C.push(seg(t - F / 2, b, b + d))));
      return v;
    }
    for (var i = 0; i < n; i++) {
      var y = (1 - pin(i)) * h - (i + 1 < n ? pin(i + 1) : 0) * h;
      var moving = i > 0 && t > o.times[i - 1] && t < o.times[i - 1] + d;
      out.push({ y: y, seam: moving ? 1 - seg(t, o.times[i - 1] + d * 0.6, o.times[i - 1] + d) : 0,
                 blur: Math.min(8, speed(i) * 0.06), visible: y < h && y > -h });
    }
    out.ready = o.times.map(function (s) { return s + 12 * F; });
    return out;
  }

  // ---- circleIris (shotcraft transition/circle-match-iris) -----------------------------------------------------------
  // The iris opens from the centre of a REAL circle in the old scene (an avatar, an icon) and the new scene's ring
  // continues that circle: avatar -> that person's chart. One centre for everything (compute it once, never twice).
  // o: {at (the iris opens), cx, cy, r0 (the anchor's radius), r1 (300: the ring's radius), w1 (44: its stroke),
  //   w, h (the frame)}
  // -> {anchor: {scale}, halos: [{r, opacity}] x2, ring: {r, width, solid (1 -> 0: solid colour -> track colour)},
  //    iris (px: the new scene's clip-path circle radius), old: {scale (about cx, cy), brightness}, rim (0..1),
  //    sweep (0..1: the ring's arc, a slow start and a long tail, starts 13 f after the open), done}
  // Before `at`: two small pulses on the anchor and two halos (the eye finds the centre), then a 7 f wind-up to 0.9.
  // The anchor is small, so its pulses may pass its size; the old scene only grows (1.03 -> 1.22) and darkens as the
  // new one covers it — it never comes back.
  function circleIris(t, o) {
    req(o, ['at', 'cx', 'cy', 'r0'], 'circleIris');
    var a = o.at, w = o.w || W, h = o.h || H;
    var far = Math.max(Math.hypot(o.cx, o.cy), Math.hypot(w - o.cx, o.cy), Math.hypot(o.cx, h - o.cy), Math.hypot(w - o.cx, h - o.cy)) * 1.1;
    var pulse = 0.16 * (Math.sin(Math.PI * seg(t, a - 30 * F, a - 20 * F)) + Math.sin(Math.PI * seg(t, a - 18 * F, a - 8 * F)));
    var wind = seg(t, a - 7 * F, a, E.outQuad), scale = (1 + pulse) * lerp(1, 0.9, wind);
    var halos = [a - 30 * F, a - 18 * F].map(function (s) {
      var p = seg(t, s, s + 22 * F, E.outCubic);
      return { r: o.r0 * lerp(1, 2.6, p), opacity: t < s || p >= 1 ? 0 : 0.7 * (1 - p) };
    });
    var r1 = o.r1 || 300, w1 = o.w1 || 44, q = seg(t, a, a + 28 * F, E.outExpo);
    var r0 = o.r0 * 0.9 / 2;                              // the solid disk = a ring whose stroke is its diameter
    var ring = { r: lerp(r0, r1, q), width: lerp(o.r0 * 0.9, w1, q), solid: 1 - seg(t, a + 4 * F, a + 22 * F) };
    var irisR = t < a ? 0 : ring.r + ring.width / 2 + far * seg(t, a + 7 * F, a + 37 * F, C.iris);
    return { anchor: { scale: t < a ? scale : 0 }, halos: halos, ring: ring, iris: irisR,
             old: { scale: lerp(1.03, 1.22, seg(t, a, a + 34 * F, E.inQuad)) * (t < a ? 1 / 1.03 * lerp(1, 1.03, seg(t, a - 40 * F, a, E.inOutSine)) : 1),
                    brightness: lerp(1, 0.45, seg(t, a, a + 34 * F, E.inQuad)) },
             rim: t < a ? 0 : 1 - seg(t, a + 6 * F, a + 20 * F),
             sweep: seg(t, a + 13 * F, a + 71 * F, bezier(0.4, 0, 0.12, 1)), done: a + 37 * F };
  }

  // ---- crashZoom (shotcraft camera/crash-zoom-punch, the "stop dead" variant) -----------------------------------------
  // o: {at (the punch starts), from: {cx, cy, zoom}, to: {cx, cy, zoom} (the target fills ~60-75 % of the frame),
  //   pre (7 f wind-up), back (0.035: the wind-up pulls back 3.5 %), d (6 f; > 10 f it is just a push), shake (12 px),
  //   tau (1.8 f), flash (0.3)}
  // -> {cam: pose (for pageCam.draw, layer laid out at to.zoom), shake: {x, y}, flash (0..1 warm exposure), blur (px,
  //    ONLY during the 6 punch frames), landed}
  // NO REBOUND: the card's other variant (overshoot and spring back) breaks this skill's floor — a full frame grown past
  // its size and shrunk back. Hold the wide >= 1 s before (it must be read to be punched out of) and the close-up
  // >= 1.5 s after. A whole-frame impact: <= 1-2 per film (R4).
  function crashZoom(t, o) {
    req(o, ['at', 'from', 'to'], 'crashZoom');
    var a = o.at, d = o.d || 6 * F, pre = o.pre == null ? 7 * F : o.pre, fz = o.from.zoom * (1 - (o.back == null ? 0.035 : o.back) * seg(t, a - pre, a, E.outCubic));
    var p = seg(t, a, a + d), u = p * p * p;                // ease-in: the fastest frame is the last one, then it stops
    var zoom = t < a ? fz : fz * Math.pow(o.to.zoom / fz, u);
    var k = (zoom - fz) / (o.to.zoom - fz || 1);            // the centre converges on the same curve as the push
    var cam = { cx: lerp(o.from.cx, o.to.cx, t < a ? 0 : k), cy: lerp(o.from.cy, o.to.cy, t < a ? 0 : k), zoom: zoom, rx: 0, ry: 0, rz: 0, persp: 1400 };
    var dt = t - (a + d), amp = (o.shake == null ? 12 : o.shake) * Math.exp(-dt / (o.tau || 1.8 * F));
    var on = dt >= 0 && dt < 8 * F;
    return { cam: cam, shake: { x: on ? amp * Math.sin(dt * 2 * Math.PI * 13) : 0, y: on ? amp * 0.7 * Math.cos(dt * 2 * Math.PI * 17) : 0 },
             flash: dt >= 0 ? (o.flash == null ? 0.3 : o.flash) * Math.exp(-dt / (8 * F / 3)) : 0,
             blur: t > a && t < a + d ? 4 * p * p : 0, landed: a + d };
  }

  // ---- cardFlip (shotcraft transition/card-flip-reveal) -------------------------------------------------------------
  // o: {at (the first card), i (this card), stagger (12 f; <= 4 cards), lift (60 px)}
  // -> {ry (deg: put the BACK face pre-rotated 180 with backface-visibility hidden), z (px, inside a perspective ~1600),
  //    face ('front' | 'back'), shade (0..0.55 darkening of the face as it turns away), sheen: {x (0..1 across the
  //    face), opacity} (a band of light at the thin moment, peaking at 90 deg: lighting, not a glint), back: {scale,
  //    opacity, labelOpacity, labelY} (the number is there as soon as the back turns into view — an empty back reads as
  //    missing — and lands 1.08 -> 1 as it settles; its label 4 f after the settle), settled}
  // 4 f wind-up to -10 deg, a 16 f turn to 194, a spring (damping 15) back to 180. The two faces are a pair: the
  // feature on the front, ITS result on the back. Hold >= 40 f after the last card.
  function cardFlip(t, o) {
    req(o, ['at'], 'cardFlip');
    var s = o.at + (o.i || 0) * (o.stagger == null ? 12 * F : o.stagger), ry;
    var pf = seg(t, s + 4 * F, s + 20 * F);
    if (t < s + 4 * F) ry = -10 * seg(t, s, s + 4 * F, E.outQuad);
    else if (t < s + 20 * F) ry = lerp(-10, 194, C.flip(pf));
    else ry = 194 - 14 * spring(t - (s + 20 * F), { damping: 15, stiffness: 210 });
    var th = ((ry % 360) + 360) % 360, c = Math.cos(th * Math.PI / 180);
    var sx = th >= 56 && th <= 124 ? (th - 56) / 68 : null;
    var b0 = s + 20 * F, bv = s + 11 * F;                 // the back face turns into view at ~11 f (90 deg)
    return { ry: ry, z: (o.lift == null ? 60 : o.lift) * Math.sin(Math.PI * pf), face: c >= 0 ? 'front' : 'back',
             shade: 0.55 * (1 - Math.abs(c)), sheen: { x: sx == null ? 0 : sx, opacity: sx == null ? 0 : 0.8 * (1 - Math.abs(sx - 0.5) * 2) },
             back: { scale: lerp(1.08, 1, seg(t, bv, b0 + 10 * F, E.outCubic)), opacity: seg(t, bv, bv + 3 * F),
                     labelOpacity: seg(t, b0 + 4 * F, b0 + 10 * F), labelY: 14 * (1 - seg(t, b0 + 4 * F, b0 + 14 * F, E.outCubic)) },
             settled: s + 30 * F };
  }

  // ---- whip (a whip pan; shotcraft transition/shot-transitions' vocabulary) ------------------------------------------
  // o: {at (the middle of the whip: both scenes half in frame), d (0.4 s; <= 0.5), dist (1920), dir (1: the new scene
  //   comes from the right), maxBlur (48 px)}
  // -> {out: {x, blurX}, in: {x, blurX}, u (0..1)}. The two scenes sit side by side on one strip that moves on ONE
  //    in-out curve (no cut, no doubled image); blurX is a HORIZONTAL blur (an SVG feGaussianBlur stdDeviation="blurX 0":
  //    Promo.blurX) that follows the speed and is exactly 0 outside the whip. Hold both ends still.
  function whip(t, o) {
    req(o, ['at'], 'whip');
    var d = Math.min(0.5, o.d || 0.4), dist = o.dist || W, dir = o.dir || 1, a = o.at - d / 2;
    var u = seg(t, a, a + d), x = -dir * dist * inOutQuint(u);
    var v = u > 0 && u < 1 ? dist * Math.abs(inOutQuint(seg(t + F / 2, a, a + d)) - inOutQuint(seg(t - F / 2, a, a + d))) : 0;
    var b = Math.min(o.maxBlur == null ? 48 : o.maxBlur, v * 0.12);
    b = b < 0.5 ? 0 : b;
    return { out: { x: x, blurX: b }, in: { x: x + dir * dist, blurX: b }, u: u };
  }

  // ==== CAMERA ========================================================================================================

  // ---- pageCam (shotcraft template PageCam.tsx + aesthetic Q2; this skill's raster rule) ------------------------------
  // o: {keys: [{at, cx, cy, zoom, rx, ry, rz (deg), persp (1400), peak (0.5: where the move into THIS key is fastest;
  //   0.12 snappy, 0.38 swift, 0.5 smooth)}]} -> pose {cx, cy, zoom, rx, ry, rz, persp, moving}: the page point (cx, cy)
  //   at the frame's centre at `zoom` screen px per page px.
  // Set it up once in filmReady: await Promo.pageCam.mount(outer, inner, {raster: the shot's largest zoom, pw, ph (the
  // page's size)}) — inner gets
  // CSS zoom = raster ONCE (the page is laid out and rasterised at the close-up's density) and outer will-change:
  // transform (the raster is pinned in every render tab). Each frame: Promo.pageCam.draw(outer, pose, {raster}) writes
  // ONE transform at scale zoom/raster <= 1. Promo.pageCam.lint(keys) throws on a move that creeps (< 8 px a frame at its
  // peak): a page camera holds or moves decisively.
  function pageCam(t, o) {
    req(o, ['keys'], 'pageCam');
    var k = o.keys, i = 0;
    if (t <= k[0].at) return pose(k[0], k[0], 0, false);
    while (i < k.length - 1 && t > k[i + 1].at) i++;
    if (i >= k.length - 1) return pose(k[k.length - 1], k[k.length - 1], 0, false);
    var p = land(k[i + 1].peak)(seg(t, k[i].at, k[i + 1].at));
    return pose(k[i], k[i + 1], p, p > 0 && p < 1);
  }
  function pose(a, b, p, moving) {
    function g(f, dv) { return lerp(a[f] == null ? dv : a[f], b[f] == null ? dv : b[f], p); }
    var za = a.zoom || 1, zb = b.zoom || 1;
    return { cx: g('cx', 960), cy: g('cy', 540), zoom: za * Math.pow(zb / za, p), rx: g('rx', 0), ry: g('ry', 0), rz: g('rz', 0),
             persp: g('persp', 1400), moving: moving };
  }
  pageCam.lint = function (keys, o) {
    o = o || {}; var bad = [];
    for (var i = 1; i < keys.length; i++) {
      var a = keys[i - 1], b = keys[i], n = Math.max(1, (b.at - a.at) / F), za = a.zoom || 1, zb = b.zoom || 1, zm = Math.max(za, zb);
      var travel = Math.hypot((b.cx || 960) - (a.cx || 960), (b.cy || 540) - (a.cy || 540)) * zm + Math.abs(zb - za) / zm * Math.hypot(W, H) / 2 +
                   (Math.abs((b.rx || 0) - (a.rx || 0)) + Math.abs((b.ry || 0) - (a.ry || 0)) + Math.abs((b.rz || 0) - (a.rz || 0))) * Math.PI / 180 * W / 2;
      var peak = travel / n * 2;
      if (travel > 0.5 && peak < (o.creep || 8)) bad.push('key ' + i + ' (' + a.at.toFixed(2) + '-' + b.at.toFixed(2) + ' s): peak ' + peak.toFixed(1) + ' px/frame');
    }
    if (bad.length) throw new Error('promo.pageCam: a move creeps (< 8 px a frame at its peak; a sharp page shimmers): ' + bad.join('; ') +
                                    ' — make it shorter or larger, or hold');
    return true;
  };
  // mount returns a Promise: await it in filmReady with the camera's scene displayed. It paints ONE frame at scale 1 (the
  // raster's own size) first: Chrome keeps the largest raster scale a layer has been drawn at, so a page whose first
  // frame was the wide (scale 0.33) rasterised it differently from a page that had drawn the close-up before — the wide
  // differed between render pages (0.1 % of pixels, measured on the gallery's crashZoom). Primed, every page agrees.
  pageCam.mount = function (outer, inner, o) {
    req(o, ['raster'], 'pageCam.mount');
    if (o.keys) pageCam.lint(o.keys);
    inner.style.position = 'absolute'; inner.style.left = '0'; inner.style.top = '0'; inner.style.transformOrigin = '0 0';
    inner.style.zoom = String(o.raster); inner.style.transform = UNLOCK;           // laid out ONCE at the raster
    outer.style.position = 'absolute'; outer.style.left = '0'; outer.style.top = '0'; outer.style.willChange = 'transform';
    outer.style.width = (o.pw || W) * o.raster + 'px'; outer.style.height = (o.ph || H) * o.raster + 'px';
    if (outer.parentNode) outer.parentNode.style.perspectiveOrigin = (o.w || W) / 2 + 'px ' + (o.h || H) / 2 + 'px';
    pageCam.draw(outer, { cx: (o.pw || W) / 2, cy: (o.ph || H) / 2, zoom: o.raster, rx: 0, ry: 0, rz: 0, persp: 1400 }, o);
    if (typeof requestAnimationFrame === 'undefined') return Promise.resolve();
    return new Promise(function (res) { requestAnimationFrame(function () { requestAnimationFrame(function () { res(); }); }); });
  };
  pageCam.draw = function (outer, P, o) {
    var r = o.raster, s = P.zoom / r, w = o.w || W, h = o.h || H, dx = (o.dx || 0), dy = (o.dy || 0);
    if (s > 1.0001) throw new Error('promo.pageCam: zoom ' + P.zoom.toFixed(3) + ' past the raster ' + r + ' (mount with the shot\'s largest zoom)');
    if (outer.parentNode) outer.parentNode.style.perspective = (P.persp || 1400) * P.zoom + 'px';
    outer.style.transformOrigin = P.cx * r + 'px ' + P.cy * r + 'px';
    outer.style.transform = 'translate3d(' + (w / 2 - P.cx * r + dx) + 'px,' + (h / 2 - P.cy * r + dy) + 'px,0) rotateY(' + P.ry + 'deg) rotateX(' +
      P.rx + 'deg) rotateZ(' + P.rz + 'deg) scale3d(' + s + ',' + s + ',1)';
  };
  // a page point -> its place on screen under a FLAT pose (no tilt): for overlays drawn outside the camera
  pageCam.toScreen = function (P, x, y, o) { o = o || {}; return { x: (o.w || W) / 2 + (x - P.cx) * P.zoom, y: (o.h || H) / 2 + (y - P.cy) * P.zoom }; };

  // ---- orbitSlab (shotcraft aesthetic Q7, camera/depth-layer-moves) ---------------------------------------------------
  // o: {at, d (3.2 s), ry0 (-22), ry1 (-8) (deg), rx (10), thick (14 px), ramp (10 f)}
  // -> {ry, rx, edge: {dx, dy} (the slab's thickness as an offset solid edge drawn IN the face's plane, e.g. a box-shadow
  //    with no blur: stacked translateZ layers flash when they re-sort), sheen: {x (0..1 across the face), opacity},
  //    shadow: {dx, blur, alpha} (the contact shadow on the floor, a separate element), moving}
  // A slow turntable at a CONSTANT speed between 10 f ramps (an object shot, not a craft ease); keep the sweep at >= ~1.2 px
  // a frame at the slab's edge (a slower turn shimmers its type). One light from the upper right: the sheen slides
  // across as the face turns towards it. A slab of real UI, never an extruded chart.
  function orbitSlab(t, o) {
    req(o, ['at'], 'orbitSlab');
    var d = o.d || 3.2, r = Math.min(o.ramp || 10 * F, d / 3), v = 1 / (d - r);   // trapezoid velocity, area 1
    var x = clamp01((t - o.at) / d) * d, u;
    if (x < r) u = v * x * x / (2 * r);
    else if (x < d - r) u = v * (r / 2 + (x - r));
    else { var y = d - x; u = 1 - v * y * y / (2 * r); }
    var ry = lerp(o.ry0 == null ? -22 : o.ry0, o.ry1 == null ? -8 : o.ry1, u), rx = o.rx == null ? 10 : o.rx, T = o.thick == null ? 14 : o.thick;
    var rad = Math.PI / 180, sx = clamp01(0.5 - ry / 40);
    return { ry: ry, rx: rx, edge: { dx: -T * Math.sin(ry * rad), dy: T * Math.sin(rx * rad) },
             sheen: { x: sx, opacity: 0.16 + 0.1 * Math.cos((sx - 0.5) * Math.PI) },
             shadow: { dx: ry * 3, blur: 60, alpha: 0.5 }, moving: u > 0 && u < 1 };
  }

  // ==== GROUPS ========================================================================================================

  // ---- dealIn (shotcraft ui-entrance/deck-deal-flyin + aesthetic R2) ----------------------------------------------------
  // o: {at (the first card leaves), n, slots: [{x, y}] (each card's REAL place in the layout), pile: {x, y} (where the
  //   deck sits), first (4 f between the first two), last (0.4 f between the last two), fly (8 f), rest (0.5 s), press
  //   (24 px: the pile's wind-up before the first deal)}
  // -> {cards: [{x, y (px offset from the card's slot: 0 when landed), rot, scale, shadow (0..1 lifted), z (stacking),
  //    landed}], times: [cue s ...], end (the last lands + rest: R2's still beat)}
  // Intervals shrink geometrically (hard acceleration, R2: a uniform stagger reads as cheap). The card arrives from
  // slightly SMALLER (0.94 -> 1, never past its size) on a flight arc (its shadow), and lands with a 1 % dip.
  function dealIn(t, o) {
    req(o, ['at', 'n', 'slots', 'pile'], 'dealIn');
    var n = o.n, first = o.first || 4 * F, last = o.last || 0.4 * F, fly = o.fly || 8 * F, cues = [], c = o.at;
    for (var i = 0; i < n; i++) { cues.push(c); c += first * Math.pow(last / first, n > 2 ? i / (n - 2) : 1); }
    var press = (o.press == null ? 24 : o.press) * (seg(t, o.at - 10 * F, o.at, E.outQuad) - seg(t, o.at, o.at + 6 * F, E.outQuad));
    var cards = [];
    for (var k = 0; k < n; k++) {
      var s = o.slots[k], q = seg(t, cues[k], cues[k] + fly, C.deal), arc = q < 1 ? Math.sin(Math.PI * q) : 0;
      var rot0 = (((k * 7) % 9) - 4) * 0.75, sy = -k * 1.5 + (t < cues[k] ? press : 0);   // the pile has height
      cards.push({ x: (o.pile.x - s.x) * (1 - q), y: (o.pile.y + sy - s.y) * (1 - q) - 40 * arc, rot: rot0 * (1 - q),
                   scale: lerp(0.94, 1, q) * M.land(t, { at: cues[k] + fly }), shadow: arc, z: t < cues[k] ? 2 * n - k : n + k,
                   landed: t >= cues[k] + fly });
    }
    return { cards: cards, times: cues, end: cues[n - 1] + fly + (o.rest == null ? 0.5 : o.rest) };
  }

  // ---- flyToSlot (shotcraft aesthetic Q9; ui-entrance/row-embed) ---------------------------------------------------------
  // o: {at, from: {x, y} (px offset from the slot where it starts: e.g. up and out of frame), rot (deg at the start, -6),
  //   d (18 f), room (px the layout opens for it), from scale (1.12: from the air, nearer the camera)}
  // -> {el: {x, y, rot, scale, shadow (0..1)}, room (px: the gap the neighbours make, opened BEFORE it lands), done}
  // It ENDS in a real layout slot (x = y = rot = 0, scale 1 exactly) and the layout makes room first, so it embeds
  // rather than floats; shrink-only arrival, a 1 % contact dip.
  function flyToSlot(t, o) {
    req(o, ['at', 'from'], 'flyToSlot');
    var d = o.d || 18 * F, t0 = o.at + 4 * F, q = seg(t, t0, t0 + d, C.deal);
    return { el: { x: o.from.x * (1 - q), y: o.from.y * (1 - q), rot: (o.rot == null ? -6 : o.rot) * (1 - q),
                   scale: lerp(o.scale || 1.12, 1, q) * M.land(t, { at: t0 + d }), shadow: 1 - q },
             room: (o.room || 0) * seg(t, o.at, o.at + 12 * F, E.travel), done: t0 + d };
  }

  // ---- marquee (shotcraft outro/neon-triple-marquee) ----------------------------------------------------------------------
  // o: {at, rows: [{speed (px/s), unit (px: one copy's width incl. its gap), dir (1 = leftwards, -1 = rightwards)}],
  //   period (42 f), slot (14 f), overlap (2 f), off (s: the rows go out one by one from here; optional)}
  // -> [{x (px: translateX of the row; copies at k * unit), lit (0..1: the lit row), on (0..1: powered)}]
  // Constant speed (marquees are the linear exception), rows against each other, ONE row lit at a time (all three lit
  // reads as a sign gone wrong): each lit slot flickers in (0.6, 0.25, full), holds, eases out in 5 f, the next row
  // overlapping 2 f so there is never a dark beat. Lay ceil(1920 / unit) + 3 copies.
  function marquee(t, o) {
    req(o, ['at', 'rows'], 'marquee');
    var per = o.period || 42 * F, sl = o.slot || 14 * F, ov = o.overlap == null ? 2 * F : o.overlap, out = [];
    for (var r = 0; r < o.rows.length; r++) {
      var R = o.rows[r], s = Math.max(0, t - o.at) * R.speed, m = s % R.unit, dir = R.dir || (r % 2 ? -1 : 1);
      var c = ((t - o.at - r * sl) % per + per) % per, lit = 0;
      if (t >= o.at + r * sl && c < sl + ov) {
        if (c < F) lit = 0.6; else if (c < 2 * F) lit = 0.25;
        else if (c < 5 * F) lit = seg(c, 2 * F, 5 * F, E.outCubic);
        else lit = 1 - seg(c, sl + ov - 5 * F, sl + ov, E.inCubic);
      }
      // power on / off: stutters of 3 frames per state — a 1-2 frame state between two agreeing frames IS a flash
      // to flash_qa (a blocking delivery gate), and reads as a glitch rather than a tube striking
      var ig = o.at + r * 5 * F, on = t < ig ? 0 : t < ig + 3 * F ? 0.55 : t < ig + 6 * F ? 0.15 : 1;
      if (o.off != null) { var go = o.off + r * 6 * F; if (t >= go) on = t < go + 3 * F ? 0.25 : t < go + 6 * F ? 0.7 : 0; }
      out.push({ x: dir > 0 ? -m : m - R.unit, lit: lit * on, on: on });
    }
    return out;
  }

  // ==== INTERACTION ===================================================================================================

  // ---- collabCursors (shotcraft interaction/collab-cursor-moves) --------------------------------------------------------
  // o: {at, cursors: [{x, y (where it settles), from: {x, y} (optional: default off the nearer side)}], stagger
  //   ([2, 7, 11, 16, 22] f), drift ({x: 16, y: 10} px), draw: {who, at, d (1.1 s), cx, cy, rx, ry, turns (1.08), a0 (deg)}
  //   (one cursor circles something), gather: {at, to: [{x, y}]} (they close round the result, drift down to 25 %)}
  // -> {cursors: [{x, y, opacity, tag: {opacity, y}}], annot: {p (0..1 drawn), head: {x, y}}}
  // Entrances on a soft spring (a slight landing: cursors are small); the name tag arrives 10 f later (a person
  // introduces themselves once they stop); two-frequency drift (one frequency reads as a pendulum), never over the
  // content being read; the drawing hand is steady (no drift). Colour = identity: never change a person's colour.
  function collabCursors(t, o) {
    req(o, ['at', 'cursors'], 'collabCursors');
    var st = o.stagger || [2, 7, 11, 16, 22].map(function (f) { return f * F; }), dr = o.drift || { x: 16, y: 10 };
    var D = o.draw, G = o.gather, out = [], annot = { p: 0, head: null };
    var gp = G ? seg(t, G.at, G.at + 28 * F, E.swift) : 0;
    if (D) {
      var dp = seg(t, D.at, D.at + (D.d || 1.1), C.human), ang = ((D.a0 == null ? -100 : D.a0) * Math.PI / 180) + 2 * Math.PI * (D.turns || 1.08) * dp;
      annot = { p: dp, head: { x: D.cx + D.rx * Math.cos(ang), y: D.cy + D.ry * Math.sin(ang) } };
    }
    for (var i = 0; i < o.cursors.length; i++) {
      var c = o.cursors[i], ti = o.at + (st[i] == null ? i * 5 * F : st[i]);
      var from = c.from || { x: c.x + (c.x < W / 2 ? -760 : 760), y: c.y + 260 };
      var s = t < ti ? 0 : spring(t - ti, { damping: 15, stiffness: 80 });
      var x = lerp(from.x, c.x, s), y = lerp(from.y, c.y, s), f = (t - o.at) / F, ph = i * 1.7 + 0.4;
      var amp = clamp01(s) * (1 - 0.75 * gp);
      if (D && D.who === i) {
        var s0 = { x: D.cx + D.rx * Math.cos((D.a0 == null ? -100 : D.a0) * Math.PI / 180), y: D.cy + D.ry * Math.sin((D.a0 == null ? -100 : D.a0) * Math.PI / 180) };
        var go = seg(t, D.at - 18 * F, D.at, E.swift), back = seg(t, D.at + (D.d || 1.1), D.at + (D.d || 1.1) + 12 * F);
        amp *= (1 - go) + back;                                    // a steady hand while it draws
        if (t >= D.at) { x = annot.head.x; y = annot.head.y; } else { x = lerp(x, s0.x, go); y = lerp(y, s0.y, go); }
      }
      if (G && G.to[i]) { x = lerp(x, G.to[i].x, gp); y = lerp(y, G.to[i].y, gp); }
      x += amp * dr.x * (0.6 * Math.sin(0.055 * f + ph) + 0.4 * Math.sin(0.021 * f + 2 * ph));
      y += amp * dr.y * (0.6 * Math.cos(0.047 * f + ph * 1.3) + 0.4 * Math.sin(0.018 * f + ph));
      var tp = seg(t, ti + 10 * F, ti + 18 * F, E.outCubic);
      out.push({ x: x, y: y, opacity: t < ti ? 0 : seg(t, ti, ti + 3 * F), tag: { opacity: tp, y: 12 * (1 - tp) } });
    }
    return { cursors: out, annot: annot };
  }

  // ---- themeSwitch (shotcraft interaction/theme-switch-moves, A theme-sweep-toggle) -------------------------------------
  // o: {at (the toggle is pressed), d (64 f), angle (15 deg), from ('right' | 'left'), w, h, over (400)}
  // -> {knob (0..1 the toggle's thumb, a stiff spring), clip (a clip-path polygon for the DARK copy, drawn over the light
  //    one), edge: {x (px at mid-height), angle (deg), opacity} (the bright boundary line), p (0..1), done}
  // The SAME layout in both themes, pixel for pixel (any difference reads as another page); the dark copy is a hand
  // mapped palette, never a filter invert. The edge starts at the frame's corner on the toggle's side 2 f after the
  // press, so the toggle is visibly the cause. Once per film: it is a feature, not a transition.
  function themeSwitch(t, o) {
    req(o, ['at'], 'themeSwitch');
    var w = o.w || W, h = o.h || H, ov = o.over == null ? 400 : o.over, ang = (o.angle == null ? 15 : o.angle), tn = Math.tan(ang * Math.PI / 180);
    var s0 = o.at + 2 * F, p = seg(t, s0, s0 + (o.d || 64 * F), C.sweep), right = o.from !== 'left';
    // the boundary x(y) = X + (y - h/2) * tn; it starts with zero dark area (through the top corner) and ends past the far corner
    var X0 = right ? w + (h / 2) * tn : -(h / 2) * tn, X1 = right ? -(h / 2) * tn - ov * 0.2 : w + (h / 2) * tn + ov * 0.2;
    var X = lerp(X0, X1, p), top = X + (-ov - h / 2) * tn, bot = X + (h + ov - h / 2) * tn, far = right ? w + ov : -ov;
    var clip = t < s0 ? 'polygon(0 0, 0 0, 0 0)' : 'polygon(' + top + 'px ' + (-ov) + 'px, ' + far + 'px ' + (-ov) + 'px, ' + far + 'px ' + (h + ov) + 'px, ' +
      bot + 'px ' + (h + ov) + 'px)';
    return { knob: t < o.at ? 0 : spring(t - o.at, { damping: 16, stiffness: 260 }), clip: clip,
             edge: { x: X, angle: right ? ang : -ang, opacity: p > 0 && p < 1 ? Math.min(1, p * 12, (1 - p) * 8) : 0 }, p: p,
             done: s0 + (o.d || 64 * F) };
  }

  // ---- typeAndFilter (shotcraft interaction/type-and-filter) ------------------------------------------------------------
  // o: {at, text, step (3 f a character: the unhurried rate), seed, breath (0.45 s between the last key and the page
  //   responding), n (items), keep: [indices that match], floor (0.16), stagger (1 f, in reading order), dim (6 f),
  //   rects: [{x, y}] (each item's layout place: the matches travel to the FIRST rects), collapse (0.5 s after the dim;
  //   false = no collapse), travel (14 f)}
  // -> {query: {shown, caret, done}, items: [{opacity, x, y (px offset from the item's own place), lift (0..1)}],
  //    responded (s: the dim starts), done}
  // The leavers dim IN PLACE first (a leaver that moves reads as the page reloading), then — once the eye has read
  // which stayed — they go and the matches travel to the top slots on one curve (real slots, Q9).
  function typeAndFilter(t, o) {
    req(o, ['at', 'text', 'n', 'keep'], 'typeAndFilter');
    var ty = M.type(t, { at: o.at, text: o.text, step: o.step || 3 * F, seed: o.seed || 7 });
    var r0 = ty.end + (o.breath == null ? 0.45 : o.breath), st = o.stagger == null ? F : o.stagger, dim = o.dim || 6 * F;
    var keep = {}, rank = 0, li = 0, items = [], nLeave = o.n - o.keep.length, fl = o.floor == null ? 0.16 : o.floor;
    for (var j = 0; j < o.keep.length; j++) keep[o.keep[j]] = true;
    var c0 = o.collapse === false ? null : r0 + nLeave * st + dim + (o.collapse == null ? 0.5 : o.collapse), tv = o.travel || 14 * F;
    for (var i = 0; i < o.n; i++) {
      if (keep[i]) {
        var q = c0 == null || !o.rects ? 0 : seg(t, c0, c0 + tv, E.travel), A = o.rects ? o.rects[i] : null, B = o.rects ? o.rects[rank] : null;
        items.push({ opacity: 1, x: A ? (B.x - A.x) * q : 0, y: A ? (B.y - A.y) * q : 0, lift: Math.sin(Math.PI * q) });
        rank++;
      } else {
        var s = r0 + li * st, op = lerp(1, fl, seg(t, s, s + dim, E.outCubic));
        if (c0 != null) op *= 1 - seg(t, c0, c0 + 6 * F, E.outQuad);
        items.push({ opacity: op, x: 0, y: 0, lift: 0 });
        li++;
      }
    }
    return { query: { shown: ty.shown, caret: ty.caret, done: ty.done }, items: items, responded: r0,
             done: c0 == null ? r0 + nLeave * st + dim : c0 + tv };
  }

  // ---- toast ------------------------------------------------------------------------------------------------------------
  // o: {at, hold (1.8 s), dist (36 px: it rises from below), out (true)}
  // -> {y, scale, opacity, check (0..1 the tick drawn), settled, end}. A small element, so a small settle is allowed: it
  // overshoots its rest by ~1 px and comes back (outBack, s 1.2); its scale only grows to 1. Settled after 12 f.
  function toast(t, o) {
    req(o, ['at'], 'toast');
    var a = o.at, p = seg(t, a, a + 12 * F), dist = o.dist == null ? 36 : o.dist;
    var out = a + (o.hold == null ? 1.8 : o.hold), g = o.out === false ? 0 : seg(t, out, out + 8 * F, E.inCubic);
    return { y: dist * (1 - E.outBack(p, 1.2)) + 12 * g, scale: lerp(0.94, 1, E.outCubic(p)),
             opacity: seg(t, a, a + 5 * F) * (1 - g), check: seg(t, a + 9 * F, a + 19 * F, E.outCubic),
             settled: a + 12 * F, end: o.out === false ? out : out + 8 * F };
  }

  // ==== OUTROS ========================================================================================================

  // ---- groupPhoto (shotcraft outro/outro-group-photo-launch + aesthetic Q8) ---------------------------------------------
  // o: {at, items: [{x, y (px offset it starts from, each from its OWN direction, 360-500 px out), rot (deg, its final
  //   tilt within +-5)}], stagger (3 f), fly (12 f), word: {at (s), n (letters)}, push (0.035)}
  // -> {crane: {rx, scale} (the whole group: perspective(1400px) rotateX + scale; drops 4 deg and 1.06 -> 1 over 40 f,
  //    then a slow push from rest), items: [{x, y, rot, scale, blur, opacity, saturate}], letters: [...], rule (0..1),
  //    light (0..1 the stage light behind the wordmark), settled}
  // The film's energy peak: every feature shown has a representative here. Items arrive LARGER (1.12 -> 1) and spin
  // down to their tilt, a speed blur in flight only, a 1.5 % contact press; as the wordmark presses they step back
  // (opacity 0.88, saturate 0.92) to let it lead. The wordmark then holds >= 1 s (R1).
  function groupPhoto(t, o) {
    req(o, ['at', 'items', 'word'], 'groupPhoto');
    var a = o.at, st = o.stagger || 3 * F, fly = o.fly || 12 * F, wa = o.word.at;
    var e1 = seg(t, a, a + 40 * F, E.outCubic), e2 = seg(t, a + 36 * F, a + 36 * F + 3.0, E.inOutSine);
    var back = seg(t, wa, wa + 8 * F, E.outCubic), items = [];
    for (var i = 0; i < o.items.length; i++) {
      var it = o.items[i], s = a + 4 * F + i * st, q = seg(t, s, s + fly, C.fly);
      var v = Math.hypot(it.x, it.y) * Math.abs(C.fly(seg(t + F / 2, s, s + fly)) - C.fly(seg(t - F / 2, s, s + fly)));
      var dip = t < s + fly ? 1 : t < s + fly + 2 * F ? lerp(1, 0.985, seg(t, s + fly, s + fly + 2 * F)) : lerp(0.985, 1, seg(t, s + fly + 2 * F, s + fly + 8 * F, E.outCubic));
      items.push({ x: it.x * (1 - q), y: it.y * (1 - q), rot: (it.rot || 0) + 2 * ((it.rot || 0) + (i % 2 ? 9 : -9)) * (1 - q),
                   scale: lerp(1.12, 1, q) * dip, blur: q > 0 && q < 1 ? Math.min(12, v * 0.3) : 0,
                   opacity: seg(t, s, s + 3 * F) * lerp(1, 0.88, back), saturate: lerp(1, 0.92, back) });
    }
    var L = { at: wa, n: o.word.n, gap: 1.8 * F, d: 8 * F };
    return { crane: { rx: 4 * (1 - e1), scale: lerp(1.06, 1, e1) + (o.push == null ? 0.035 : o.push) * e2 }, items: items,
             letters: letters(t, L), rule: seg(t, wa + 16 * F, wa + 28 * F, E.outCubic),
             light: t < wa ? 0 : t < wa + 8 * F ? 0.5 * seg(t, wa, wa + 8 * F) : lerp(0.5, 0.25, seg(t, wa + 8 * F, wa + 16 * F)),
             settled: lettersEnd(L) };
  }

  // ---- logoLockup (shotcraft outro/logo-shrink-wordmark-lockup) ----------------------------------------------------------
  // o: {at, d (4.4 s: the whole lockup), from (5.4: the mark's starting scale), shift (px: how far the icon steps left
  //   = half the wordmark's width + gap), n (letters)}
  // -> {icon: {scale, x, heal (0..1: the show ring closes and whitens), swap (0..1: the clean ring -> the real mark,
  //    on the brake, already at its final size)}, letters: [{x (em), opacity}], tagline (0..1), settled}
  // The mark collapses from 5.4x on an in-out curve and brakes (+4 %, sin, while it is small: allowed), it is clean by
  // the time it lands, steps aside as the first letter starts (no waiting gap), the letters slide in in the first 70 %,
  // the line fades in whole (it is a footnote, not the star). Hold the lockup >= 1 s.
  function logoLockup(t, o) {
    req(o, ['at', 'n'], 'logoLockup');
    var T = o.d || 4.4, u = (t - o.at) / T, n = o.n, out = [];
    var sc = 1 + ((o.from || 5.4) - 1) * (1 - inOutCubic(seg(u, 0.02, 0.28))) + 0.04 * Math.sin(Math.PI * seg(u, 0.26, 0.37));
    for (var i = 0; i < n; i++) {
      var s = 0.46 + i * (0.24 / n), p = seg(u, s, s + 0.1, E.outCubic);
      out.push({ x: 0.3 * (1 - p), opacity: p });
    }
    return { icon: { scale: sc, x: -(o.shift || 0) * inOutCubic(seg(u, 0.34, 0.47)), heal: seg(u, 0.1, 0.28), swap: seg(u, 0.24, 0.32) },
             letters: out, tagline: seg(u, 0.72, 0.84, E.outCubic), settled: o.at + 0.84 * T };
  }

  // ---- uiToBrand (shotcraft outro/ui-to-brand-morph B, ui-strip-away-outro; built on Moments.strip) --------------------
  // o: {at, layers: [{cx, cy}] (each layer's centre, outermost first), stagger (4 f), centre ({x: 960, y: 540}),
  //   hero: {from: {x, y, w, h, r}, to: {x, y, w, h, r}} (the one control left: a send button, an app icon -> the mark),
  //   shift (px the mark steps left for the wordmark), n (letters)}
  // -> {layers: [{opacity, x, y}] (Moments.strip, pushed OUTWARD from the centre), hero: {x, y, w, h, r, fill (0..1
  //    to the brand colour)}, mark (0..1: the mark's own drawing inside the hero), shiftX, letters: [...], settled}
  // The UI evaporates from the edges inward; the control that is left travels and reshapes into the mark on ONE curve
  // (x, y, w, h and radius together: interpolated apart they come apart mid-way), only ever growing to its final size.
  function uiToBrand(t, o) {
    req(o, ['at', 'layers', 'hero', 'n'], 'uiToBrand');
    var st = o.stagger || 4 * F, cn = o.centre || { x: W / 2, y: H / 2 }, ly = [];
    for (var i = 0; i < o.layers.length; i++) {
      var s = M.strip(t, { at: o.at, layer: i, stagger: st }), L = o.layers[i];
      var vx = L.cx - cn.x, vy = L.cy - cn.y, k = Math.hypot(vx, vy) || 1;
      ly.push({ opacity: s.opacity, x: vx / k * 90 * s.push, y: vy / k * 90 * s.push + 30 * s.push });
    }
    var t0 = o.at + o.layers.length * st + 14 * F, q = seg(t, t0, t0 + 20 * F, E.travel), A = o.hero.from, B = o.hero.to;
    var t1 = t0 + 26 * F, sh = seg(t, t1, t1 + 18 * F, E.travel);
    var L2 = { at: t1 + 10 * F, n: o.n, gap: 2.4 * F, d: 12 * F, from: 1.5, blur: 10 };
    return { layers: ly, hero: { x: lerp(A.x, B.x, q), y: lerp(A.y, B.y, q), w: lerp(A.w, B.w, q), h: lerp(A.h, B.h, q),
                                 r: lerp(A.r, B.r, q), fill: seg(t, t0, t0 + 8 * F) },
             mark: seg(t, t0 + 14 * F, t0 + 24 * F, E.outCubic), shiftX: -(o.shift || 0) * sh, letters: letters(t, L2),
             settled: lettersEnd(L2) };
  }

  // ---- apply / blurX ----------------------------------------------------------------------------------------------------
  // s: {x, y, z (px), rot, rx, ry (deg), scale, sx, sy, opacity, blur (px), brightness, saturate} (any subset). The
  // transform carries the 1/1024 baseline unlock (moving type glides instead of stepping a whole pixel).
  function apply(el, s) {
    var tr = '';
    if (s.x != null || s.y != null || s.z != null) tr += 'translate3d(' + (s.x || 0) + 'px,' + (s.y || 0) + 'px,' + (s.z || 0) + 'px) ';
    if (s.ry != null) tr += 'rotateY(' + s.ry + 'deg) ';
    if (s.rx != null) tr += 'rotateX(' + s.rx + 'deg) ';
    if (s.rot != null) tr += 'rotate(' + s.rot + 'deg) ';
    if (s.scale != null) tr += 'scale(' + s.scale + ') ';
    if (s.sx != null || s.sy != null) tr += 'scale(' + (s.sx == null ? 1 : s.sx) + ',' + (s.sy == null ? 1 : s.sy) + ') ';
    if (tr) el.style.transform = tr + UNLOCK;
    if (s.opacity != null) el.style.opacity = String(s.opacity);
    var fl = '';
    if (s.blur != null && s.blur > 0.01) fl += 'blur(' + s.blur.toFixed(2) + 'px) ';
    if (s.brightness != null && s.brightness !== 1) fl += 'brightness(' + s.brightness + ') ';
    if (s.saturate != null && s.saturate !== 1) fl += 'saturate(' + s.saturate + ')';
    if (s.blur != null || s.brightness != null || s.saturate != null) el.style.filter = fl || 'none';
    return el;
  }
  // a horizontal-only blur: fe is an <feGaussianBlur> inside an SVG <filter>; el gets filter:url(#id) only while blurred
  function blurX(el, fe, v) {
    fe.setAttribute('stdDeviation', v.toFixed(2) + ' 0');
    el.style.filter = v > 0 ? 'url(#' + fe.parentNode.id + ')' : 'none';
  }

  var api = { F: F, W: W, H: H, UNLOCK: UNLOCK, land: land, letters: letters,
              brandInk: brandInk, spotlightHero: spotlightHero, materialize: materialize,
              pushStack: pushStack, circleIris: circleIris, crashZoom: crashZoom, cardFlip: cardFlip, whip: whip,
              pageCam: pageCam, orbitSlab: orbitSlab,
              dealIn: dealIn, flyToSlot: flyToSlot, marquee: marquee,
              collabCursors: collabCursors, themeSwitch: themeSwitch, typeAndFilter: typeAndFilter, toast: toast,
              groupPhoto: groupPhoto, logoLockup: logoLockup, uiToBrand: uiToBrand,
              apply: apply, blurX: blurX };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Promo = api;
})(this);
