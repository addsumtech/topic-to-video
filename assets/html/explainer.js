/* explainer.js — SHOT-LEVEL moves for narrated explainers: the moves an explainer keeps reaching for (a process told
 * step by step, a number that changes as it is said, a zoom through nested scales, a before and after, a cause and its
 * effect, a labelled diagram, a whole taken apart and put back, a cutaway, a time line) — tuned once here instead of
 * improvised per film. promo.js is the product film's shot layer; this is the explainer's. Every function is a PURE
 * function of the film's time t (seconds): the same t is always the same picture, in any order of seeks (SKILL.md
 * step 6). A move returns numbers (states, positions, clip paths, path data); the page draws them in the FILM's look:
 * no colour, font or size is baked in. references/explainer-moves.md is the catalogue.
 *
 *   SEQUENCE   chain(t, o)        a process: its steps light in order ON the words that name them; each link draws in
 *                                 the moment before its step and arrives on the word (the route is visible from the start)
 *              quantity(t, o)     a value that changes WITH the voice: a counter, a gauge needle, a bar, landing on the
 *                                 spoken word (lining, tabular figures: the page sets them, the text is fixed-decimal)
 *              scrub(t, o)        a time line: a playhead moves to each date as it is said, events light as it passes,
 *                                 the axis pans when the span is longer than the frame
 *   SCALE      scaleZoom(t, o)    one continuous zoom through nested scales (powers of ten), no cut: constant speed in
 *                                 log scale, each level drawn at its own home size, a scale bar that reads the zoom
 *   RELATION   compare(t, o)      before / after: a divider sweeps in from the right and rests at the split, the two
 *                                 states side by side in reading order (the same-object morph is Moments.morph)
 *              causeEffect(t, o)  an arrow draws from the cause to the effect; the effect reacts when the head arrives
 *              flow(t, o)         things moving along a route at a constant speed (a current, packets, a supply line)
 *   ANATOMY    callouts(t, o)     leader-line labels to the parts of a diagram, laid out so no label overlaps another
 *                                 or the diagram; each appears on the word that names its part
 *              split(t, o)        whole -> parts: the parts move apart along their own directions and hold
 *              merge(t, o)        parts -> whole: the parts come together and meet as solids (a contact, then still)
 *              peel(t, o)         a cutaway: the whole object, then ONE wedge swings open and its layers show as rings
 *                                 in the cut face, named outermost to core on their words; the outline stays whole
 *   helpers    path(pts, o) (a measured route: {d, length, at(u)}), edge(rect, toward), cues(timeline, words)
 *
 * NOT HERE, because it exists: a map route (geo.js + Moments.carry), typeset maths that moves (math.js), a keyword
 * that performs or a number counting while ONE word is spoken (Moments.perform), a screen's two real states morphed
 * (Moments.morph), an odometer roll and SVG draw-on / shape morph (gsapseek.js roll, trace, reshape), a page camera
 * (Promo.pageCam), a photo that moves in 3D (depthphoto.js), particles (accents.js).
 *
 * The rules baked into the defaults, this skill's measured floors and taste rules:
 *   - ON THE WORD: a step lights, a value lands, a head arrives, a label appears on the word that names it
 *     (timeline.json through Moments.wordTime / Explainer.cues), never ahead of it; travel happens in the moment
 *     BEFORE the word so the word is the landing, not the start.
 *   - Landings decelerate to rest (Promo.land: constant deceleration, no long creeping tail) and never pass their
 *     target: a value never overshoots the number it is about to be said as; a big element never grows past its size
 *     and shrinks back (rewind_qa). Overshoot only on small things (a dot, a pin) and tiny.
 *   - Nothing that is read moves slowly: a move is decisive or it holds. Constant speed only for flows (the linear
 *     exception, like a marquee). Moving type carries the baseline unlock (Promo.apply, Promo.UNLOCK).
 *   - The whole is visible before its parts act: a chain's route, a diagram, a time line are on screen at their floor
 *     and come alive in order, so the viewer always knows where they are.
 *   - Labels sit on the frame's own ground beside what they name, never over it (callouts), and are content, not
 *     furniture: no running section labels.
 *   - Things meet as solids: an arrow stops at its target's edge (a constant gap), merged parts land exactly in place.
 * They are starting points: judge them on the rendered frames of THIS film.
 * Usage: <script src="moments.js"></script><script src="promo.js"></script><script src="explainer.js"></script>, then
 *        inside window.seek(t): const c = Explainer.chain(t, {times: Explainer.cues(timeline, ['collect', 'clean'])});
 *        (explainer.js uses Moments' easings and Promo's landing curve and apply.)
 */
(function (root) {
  'use strict';
  var node = typeof module !== 'undefined' && module.exports;
  var M = node ? require('./moments.js') : root.Moments, P = node ? require('./promo.js') : root.Promo;
  if (!M || !P) throw new Error('explainer.js: load moments.js and promo.js first');
  var F = M.F, E = M.E, seg = M.seg, lerp = M.lerp, bezier = M.bezier, spring = M.spring, land = P.land;
  var W = 1920, H = 1080;
  function clamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
  function req(o, keys, who) {
    for (var i = 0; i < keys.length; i++) if (o == null || o[keys[i]] == null) throw new Error('explainer.' + who + ': option "' + keys[i] + '" is required');
  }
  function ascending(times, who) {
    for (var i = 1; i < times.length; i++) if (!(times[i] > times[i - 1])) throw new Error('explainer.' + who + ': times must rise (' + times[i - 1] + ' then ' + times[i] + ')');
  }
  var C = {
    draw: bezier(0.45, 0, 0.2, 1),       // a line drawn by a sure hand: a calm start, a decisive arrival
    lit: E.outCubic,                     // a step / label coming on
    arrive: land(0.35)                   // a value, a playhead, a divider landing ON its word
  };

  // ---- cues: the start of each word on the voice's clock ---------------------------------------------------------------
  // words: ['collect', 'clean', ...] or [['it', 2], ...] (the n-th occurrence) -> [s ...] (Moments.wordTime's `at`)
  function cues(timeline, words) {
    return words.map(function (w) { return Array.isArray(w) ? M.wordTime(timeline, w[0], w[1]).at : M.wordTime(timeline, w).at; });
  }

  // ---- path: a route measured by its length ---------------------------------------------------------------------------
  // pts: [[x, y], ...] (straight runs) — or two points with o.bend (px: the curve's sag, + to the left of travel) -> a
  // cubic. -> {d (SVG path data; draw it with pathLength="1" and stroke-dashoffset = 1 - drawn), length (px),
  // at(u) -> {x, y, angle (deg)} at the fraction u of the LENGTH (not of the curve's parameter: a head moving on u moves
  // at the speed it is given, not faster on the straight parts)}
  function path(pts, o) {
    o = o || {};
    var samples = pts, d;
    if (pts.length === 2 && o.bend) {
      var a = pts[0], b = pts[1], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1;
      var nx = dy / L, ny = -dx / L, k = o.bend;                       // left of travel on screen (y down)
      var c1 = [a[0] + dx / 3 + nx * k * 1.33, a[1] + dy / 3 + ny * k * 1.33], c2 = [a[0] + 2 * dx / 3 + nx * k * 1.33, a[1] + 2 * dy / 3 + ny * k * 1.33];
      samples = [];
      for (var i = 0; i <= 64; i++) {
        var s = i / 64, u = 1 - s;
        samples.push([u * u * u * a[0] + 3 * u * u * s * c1[0] + 3 * u * s * s * c2[0] + s * s * s * b[0],
                      u * u * u * a[1] + 3 * u * u * s * c1[1] + 3 * u * s * s * c2[1] + s * s * s * b[1]]);
      }
      d = 'M' + f1(a) + ' C' + f1(c1) + ' ' + f1(c2) + ' ' + f1(b);
    } else {
      d = pts.map(function (p, j) { return (j ? 'L' : 'M') + f1(p); }).join(' ');
    }
    var cum = [0];
    for (var j = 1; j < samples.length; j++) cum.push(cum[j - 1] + Math.hypot(samples[j][0] - samples[j - 1][0], samples[j][1] - samples[j - 1][1]));
    var len = cum[cum.length - 1];
    function at(u) {
      var s = clamp01(u) * len, lo = 0, hi = cum.length - 1;
      while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (cum[mid] < s) lo = mid; else hi = mid; }
      var p = samples[lo], q = samples[hi], seglen = cum[hi] - cum[lo], f = seglen > 0 ? (s - cum[lo]) / seglen : 0;
      return { x: lerp(p[0], q[0], f), y: lerp(p[1], q[1], f), angle: Math.atan2(q[1] - p[1], q[0] - p[0]) * 180 / Math.PI };
    }
    return { d: d, length: len, at: at };
  }
  function f1(p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }

  // ---- edge: where the ray from a rect's centre toward a point leaves the rect (an arrow starts and stops at edges) ----
  function edge(r, toward) {
    var cx = r.x + r.w / 2, cy = r.y + r.h / 2, dx = toward[0] - cx, dy = toward[1] - cy;
    var k = Math.min(dx ? (r.w / 2) / Math.abs(dx) : Infinity, dy ? (r.h / 2) / Math.abs(dy) : Infinity);
    if (!isFinite(k)) return [cx, cy];
    return [cx + dx * k, cy + dy * k];
  }

  // ---- arrive: a value that travels between keyed values and lands ON each key's time (quantity, scrub, compare) ----
  // keys: [{at, value, d}] ascending; before the first key: `from`. Each travel takes d (clipped so it never starts
  // before the previous key landed) and ENDS at the key's time. -> {value, moving, key (index of the last landed, -1)}
  function arrive(t, keys, from, d0) {
    var v = from, key = -1, moving = false;
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i], prevAt = i ? keys[i - 1].at : -Infinity, d = Math.min(k.d == null ? d0 : k.d, k.at - prevAt);
      if (t >= k.at) { v = k.value; key = i; continue; }
      if (t > k.at - d) { v = lerp(v, k.value, C.arrive(seg(t, k.at - d, k.at))); moving = true; }
      break;
    }
    return { value: v, moving: moving, key: key };
  }

  // ==== SEQUENCE ========================================================================================================

  // ---- chain: a process told step by step -------------------------------------------------------------------------------
  // o: {times: [s ...] (step i lights at times[i]: the start of the word that names it, Explainer.cues), link (0.5 s: the
  //   link INTO step i draws in the link before times[i], clipped to the gap since step i-1), floor (0.32: a step not yet
  //   reached is there at this emphasis — the route is read before it is walked), lit (6 f), handoff (10 f: the accent
  //   leaves a step once the next one lights)}
  // -> {steps: [{emphasis (floor..1: its ink), lit (0..1), accent (0..1: the step being said now carries the accent; a
  //    passed step keeps full ink without it)}], links: [{draw (0..1), head (0..1 along the link: where a travelling dot
  //    sits, null before and after the draw)}], focus (a fractional step index: where a camera or a long strip centres;
  //    it arrives on each step's word on Promo.land), current (index of the newest lit step, -1)}
  // A passed step never dims back to the floor: the chain builds up, and its finished state is the whole process lit.
  function chain(t, o) {
    req(o, ['times'], 'chain');
    var T = o.times, n = T.length, link = o.link == null ? 0.5 : o.link, fl = o.floor == null ? 0.32 : o.floor;
    var litD = o.lit || 6 * F, hand = o.handoff || 10 * F, steps = [], links = [], cur = -1;
    ascending(T, 'chain');
    for (var i = 0; i < n; i++) {
      var lit = seg(t, T[i], T[i] + litD, C.lit);
      var leave = i + 1 < n ? seg(t, T[i + 1], T[i + 1] + hand, E.inOutSine) : 0;
      if (t >= T[i]) cur = i;
      steps.push({ emphasis: lerp(fl, 1, lit), lit: lit, accent: lit * (1 - leave) });
      if (i > 0) {
        var a = T[i] - Math.min(link, T[i] - T[i - 1]), dr = seg(t, a, T[i], C.draw);
        links.push({ draw: dr, head: dr > 0 && dr < 1 ? dr : null });
      }
    }
    var focus = 0;
    for (var j = 1; j < n; j++) {
      var s = T[j] - Math.min(link, T[j] - T[j - 1]);
      focus += C.arrive(seg(t, s, T[j]));
    }
    return { steps: steps, links: links, focus: focus, current: cur };
  }

  // ---- quantity: a value that changes with the voice ---------------------------------------------------------------------
  // o: {keys: [{at (s: the word the value is SAID on), value, d (0.7 s: it travels in the d before the word)}], from (the
  //   value before the first key: 0), decimals (0), min (0), max (the largest key value): the fill's range, a0, a1 (deg,
  //   -120 / 120: the needle's angle at min / max)}
  // -> {value, text (value.toFixed(decimals): set it in lining, tabular figures, so its width does not change as it
  //    counts), fill (0..1 of min..max: a bar's length, a gauge's arc), angle (deg: a needle), moving, key (-1 or the
  //    index of the value now held)}
  // It never passes the value it is about to be said as (no overshoot: the number IS the claim), and lands on the
  // word with constant deceleration (the last digits do not creep). Hold each value >= ~0.6 s before the next travel.
  function quantity(t, o) {
    req(o, ['keys'], 'quantity');
    var ks = o.keys, dec = o.decimals || 0;
    ascending(ks.map(function (k) { return k.at; }), 'quantity');
    var a = arrive(t, ks, o.from || 0, 0.7);
    var lo = o.min || 0, hi = o.max == null ? Math.max.apply(null, ks.map(function (k) { return k.value; })) : o.max;
    var r = Math.round(a.value * Math.pow(10, dec)) / Math.pow(10, dec), fill = clamp01((a.value - lo) / ((hi - lo) || 1));
    return { value: a.value, text: (r === 0 ? 0 : r).toFixed(dec), fill: fill,
             angle: lerp(o.a0 == null ? -120 : o.a0, o.a1 == null ? 120 : o.a1, fill), moving: a.moving, key: a.key };
  }

  // ---- scrub: a time line --------------------------------------------------------------------------------------------------
  // o: {keys: [{at (s: the word that says the date), value (the date, any number: a year, a day), d (0.8 s)}], from (the
  //   playhead's value before the first key: range[0]), range: [v0, v1] (the axis), view (the span visible at once:
  //   range's span = no pan), x0, x1 (px: the axis on screen: 160, 1760), events: [values], step (a tick every step:
  //   default a 1-2-5 step giving ~8 ticks in the view)}
  // -> {head: {value, x}, pan (px: translate an axis drawn ONCE for the whole range at `scale`), scale (px per unit),
  //    ticks: [{value, x}] (the whole range, screen x after the pan), events: [{x, passed (0..1: lit once the head
  //    reaches it)}], moving}
  // The view follows the head (centred, clamped to the range), so the pan moves only while the head moves. A reverse
  // scrub unlights what it goes back over: the picture always says where the head is.
  function scrub(t, o) {
    req(o, ['keys', 'range'], 'scrub');
    var v0 = o.range[0], v1 = o.range[1], view = o.view || (v1 - v0), x0 = o.x0 == null ? 160 : o.x0, x1 = o.x1 == null ? 1760 : o.x1;
    ascending(o.keys.map(function (k) { return k.at; }), 'scrub');
    var a = arrive(t, o.keys, o.from == null ? v0 : o.from, 0.8);
    var sc = (x1 - x0) / view, start = Math.max(v0, Math.min(v1 - view, a.value - view / 2)), pan = -(start - v0) * sc;
    var X = function (v) { return x0 + (v - v0) * sc + pan; };
    var step = o.step || nice(view / 8), ticks = [];
    for (var v = Math.ceil(v0 / step - 1e-9) * step; v <= v1 + 1e-9; v += step) ticks.push({ value: Math.round(v / step) * step, x: X(Math.round(v / step) * step) });
    var ramp = view * 0.015;
    return { head: { value: a.value, x: X(a.value) }, pan: pan, scale: sc, ticks: ticks,
             events: (o.events || []).map(function (e) { return { x: X(e), passed: clamp01((a.value - e) / ramp + 1) }; }),
             moving: a.moving };
  }
  function nice(v) {                                  // the 1-2-5 step at or below v
    var k = Math.pow(10, Math.floor(Math.log(v) / Math.LN10 + 1e-9)), m = v / k;
    return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * k;
  }

  // ==== SCALE ===========================================================================================================

  // ---- scaleZoom: powers of ten, one continuous move ------------------------------------------------------------------
  // o: {levels: [{span (the world width the frame shows at this level, in one unit for all levels: drives the scale bar),
  //   anchor: {x, y} (this level's centre in its PARENT's home px; not on level 0), at (s: the camera is home at this
  //   level), stop (true: the camera rests here; the first and last always do)}], fade: [in0, in1, out0, out1] (on
  //   the CHILD's scale, whatever the ratio between levels: a child fades in as its scale goes in0 -> in1, inside its
  //   parent's frame; the parent fades out as the child goes out0 -> out1, i.e. only once the child nearly covers
  //   the frame, so the zoom never loses its context: 0.05, 0.25, 0.7, 1), w, h}
  // -> {levels: [{scale, x, y, opacity}] (each level is a full-frame layer laid out at its HOME size: transform-origin
  //    0 0, translate(x, y) scale(scale)), span (the world width across the frame now), level (fractional), bar: {value
  //    (a 1-2-5 length in world units), px (its length on screen now)}, moving}
  // The camera moves at a constant speed in LOG scale between stops (each tenfold takes the same time: a zoom that
  // slowed at every level would read as a series of cuts) and decelerates to rest at stops. The next level's anchor
  // slides to the frame centre in step with the zoom (in log progress), so the thing being zoomed into never swings
  // out and back. Each level is a vector layer drawn at its own scale: never one picture scaled up 1000x. Draw a level
  // with a transparent ground: the film's one ground stays behind every scale.
  function scaleZoom(t, o) {
    req(o, ['levels'], 'scaleZoom');
    var Lv = o.levels, n = Lv.length, w = o.w || W, h = o.h || H, fd = o.fade || [0.05, 0.25, 0.7, 1];
    ascending(Lv.map(function (l) { return l.at; }), 'scaleZoom');
    for (var q = 1; q < n; q++) if (!Lv[q].anchor) throw new Error('explainer.scaleZoom: level ' + q + ' needs an anchor (its centre in level ' + (q - 1) + ')');
    // fractional level: a monotone cubic through (at_i, i), at rest (slope 0) at stops and both ends
    var L, at = Lv.map(function (l) { return l.at; });
    if (t <= at[0]) L = 0; else if (t >= at[n - 1]) L = n - 1;
    else {
      var i = 0; while (t > at[i + 1]) i++;
      var sl = function (k) {
        if (k === 0 || k === n - 1 || Lv[k].stop) return 0;
        var d0 = 1 / (at[k] - at[k - 1]), d1 = 1 / (at[k + 1] - at[k]); return 2 * d0 * d1 / (d0 + d1);   // harmonic mean
      };
      var hh = at[i + 1] - at[i], s = (t - at[i]) / hh, m0 = sl(i) * hh, m1 = sl(i + 1) * hh;
      L = i + (s * s * s - 2 * s * s + s) * m0 + (-2 * s * s * s + 3 * s * s) + (s * s * s - s * s) * m1;
    }
    var k = Math.min(n - 2, Math.floor(L)), u = n > 1 ? L - k : 0;
    if (n === 1) { k = 0; u = 0; }
    var S = n > 1 ? Math.exp(lerp(Math.log(Lv[k].span), Math.log(Lv[k + 1].span), u)) : Lv[0].span;
    // each level's home frame -> level 0's frame: p0 = A + p * R
    var A = [{ x: 0, y: 0 }], R = [1];
    for (var j = 1; j < n; j++) {
      var r = Lv[j].span / Lv[j - 1].span, an = Lv[j].anchor;
      R.push(R[j - 1] * r);
      A.push({ x: A[j - 1].x + (an.x - w / 2 * r) * R[j - 1], y: A[j - 1].y + (an.y - h / 2 * r) * R[j - 1] });
    }
    // the camera in level k's home px: the child's anchor reaches the centre in step with the log zoom
    var zk = Lv[k].span / S, c = { x: w / 2, y: h / 2 };
    if (n > 1) { var an1 = Lv[k + 1].anchor; c = { x: an1.x - (an1.x - w / 2) * (1 - u) / zk, y: an1.y - (an1.y - h / 2) * (1 - u) / zk }; }
    var C0 = { x: A[k].x + c.x * R[k], y: A[k].y + c.y * R[k] }, Z0 = Lv[0].span / S, out = [];
    var scs = R.map(function (r) { return r * Z0; });
    for (var m = 0; m < n; m++) {
      var sc = scs[m], x = (A[m].x - C0.x) * Z0 + w / 2, y = (A[m].y - C0.y) * Z0 + h / 2;
      if (Math.abs(sc - 1) < 1e-9 && Math.abs(x) < 1e-6 && Math.abs(y) < 1e-6) { sc = 1; x = 0; y = 0; }   // home: exactly untransformed
      var op = (m === 0 ? 1 : seg(sc, fd[0], fd[1], E.inOutSine)) * (m === n - 1 ? 1 : 1 - seg(scs[m + 1], fd[2], fd[3], E.inOutSine));
      out.push({ scale: sc, x: x, y: y, opacity: op });
    }
    var bv = nice(0.15 * S);
    return { levels: out, span: S, level: L, bar: { value: bv, px: bv / S * w }, moving: L !== Math.round(L) };
  }

  // ==== RELATION ========================================================================================================

  // ---- compare: before | after ----------------------------------------------------------------------------------------------
  // o: {at (the divider starts), d (0.9 s), split (0.5: where it rests, a fraction of w), complete (s, optional: it goes on
  //   to show the after state whole), w}
  // -> {x (px: the divider), clip (CSS clip-path for the AFTER layer, drawn over the before one), divider (0..1
  //    opacity: on only while it is inside the frame), before, after (0..1: each side's label, on while its side is
  //    wide enough to carry it), moving}
  // Before on the left, after on the right (the order they are read in); the divider enters from the right edge and
  // rests at the split with constant deceleration — no overshoot past it and back (a divider that wobbles reads as a
  // slider being dragged, not as a comparison). The two states are the SAME frame (layout, scale, viewpoint): only
  // what changed differs. For one object changing in place, use Moments.morph or GsapSeek.reshape instead.
  function compare(t, o) {
    req(o, ['at'], 'compare');
    var w = o.w || W, d = o.d || 0.9, sp = o.split == null ? 0.5 : o.split;
    var p = C.arrive(seg(t, o.at, o.at + d)), f = lerp(1, sp, p);
    if (o.complete != null) f = lerp(f, 0, C.arrive(seg(t, o.complete, o.complete + d)));
    var x = f * w;
    return { x: x, clip: 'inset(0 0 0 ' + x.toFixed(2) + 'px)', divider: f > 0.002 && f < 0.998 ? 1 : 0,
             before: seg(f, 0.18, 0.3), after: seg(1 - f, 0.18, 0.3), moving: (p > 0 && p < 1) || (o.complete != null && t > o.complete && t < o.complete + d) };
  }

  // ---- causeEffect: an arrow from a cause to its effect, the effect reacting on arrival ---------------------------------
  // o: {at (s: the arrow starts, as the cause is said), hit (s: the head reaches the effect, on the effect's word;
  //   at + 0.6), from: {x, y, w, h}, to: {x, y, w, h} (the two things' boxes), bend (px: 0 straight; + curves left of
  //   travel), gap (12 px: the arrow's ends stop this far from both boxes), push (10 px: how far the effect is knocked
  //   along the arrow on arrival)}
  // -> {d (the arrow's path data), draw (0..1), head: {x, y, angle (deg), opacity}, arrived, effect: {x, y (px: the
  //    knock, back to exactly 0 in 12 f), on (0..1: the effect's new state, e.g. lit, from the arrival on), flash (0..1:
  //    a transient accent at the hit, gone in 14 f), ring: {grow (0..1), opacity}}}
  // The arrow is drawn by a sure hand (a calm start, a decisive arrival), stops at the effect's edge — never through it
  // — and the effect does nothing before the head arrives (an effect that reacts early breaks the causality being
  // shown). The knock is a translation, not a growth: a big thing never swells past its size.
  function causeEffect(t, o) {
    req(o, ['at', 'from', 'to'], 'causeEffect');
    var hit = o.hit == null ? o.at + 0.6 : o.hit, gap = o.gap == null ? 12 : o.gap, a = o.from, b = o.to;
    var ca = [a.x + a.w / 2, a.y + a.h / 2], cb = [b.x + b.w / 2, b.y + b.h / 2], bend = o.bend || 0;
    var dx = cb[0] - ca[0], dy = cb[1] - ca[1], dl = Math.hypot(dx, dy) || 1, nx = dy / dl, ny = -dx / dl;
    var p0 = edge(a, [ca[0] + dx / 3 + nx * bend, ca[1] + dy / 3 + ny * bend]), p1 = edge(b, [ca[0] + 2 * dx / 3 + nx * bend, ca[1] + 2 * dy / 3 + ny * bend]);
    var ux = p1[0] - p0[0], uy = p1[1] - p0[1], ul = Math.hypot(ux, uy) || 1;
    var s0 = [p0[0] + ux / ul * gap, p0[1] + uy / ul * gap], s1 = [p1[0] - ux / ul * gap, p1[1] - uy / ul * gap];
    var pa = path([s0, s1], { bend: bend }), dr = seg(t, o.at, hit, C.draw), hd = pa.at(dr), dt = t - hit;
    var end = pa.at(1), back = pa.at(0.97), ex = end.x - back.x, ey = end.y - back.y, el = Math.hypot(ex, ey) || 1;
    var knock = dt < 0 ? 0 : (o.push == null ? 10 : o.push) * (seg(dt, 0, 2 * F, E.outQuad) - seg(dt, 2 * F, 12 * F, E.outCubic));
    return { d: pa.d, draw: dr, head: { x: hd.x, y: hd.y, angle: hd.angle, opacity: t > o.at ? 1 : 0 }, arrived: t >= hit,
             effect: { x: ex / el * knock, y: ey / el * knock, on: seg(t, hit, hit + 4 * F, E.outCubic),
                       flash: dt < 0 ? 0 : 1 - seg(dt, 0, 14 * F, E.outQuad), ring: { grow: seg(t, hit, hit + 16 * F, E.outCubic), opacity: dt < 0 ? 0 : 0.7 * (1 - seg(dt, 0, 16 * F)) } } };
  }

  // ---- flow: things moving along a route ----------------------------------------------------------------------------------
  // o: {pts, bend (path's options), at (s: the first one enters), stop (s, optional: none enter after), speed (px/s, 240),
  //   spacing (px, 72), fade (px at each end they fade over, 36)}
  // -> [{id (the k-th to enter: key elements by it), x, y, angle, opacity}] for the ones on the route now.
  // Constant speed (a flow is the linear exception) and constant spacing, so the eye reads a rate; keep the speed
  // >= ~4 px a frame (slower small things shimmer) and the spacing wide enough to count. More flow is more of them
  // (a smaller spacing), not a faster blur.
  function flow(t, o) {
    req(o, ['pts', 'at'], 'flow');
    var pa = path(o.pts, o), L = pa.length, v = o.speed || 240, sp = o.spacing || 72, fd = o.fade == null ? 36 : o.fade;
    var run = (t - o.at) * v, out = [];
    if (run < 0) return out;
    var kMax = Math.floor(run / sp), kMin = Math.max(0, Math.ceil((run - L) / sp));
    if (o.stop != null) kMax = Math.min(kMax, Math.floor((o.stop - o.at) * v / sp));
    for (var k = kMin; k <= kMax; k++) {
      var s = run - k * sp, q = pa.at(s / L);
      out.push({ id: k, x: q.x, y: q.y, angle: q.angle, opacity: Math.min(1, s / fd, (L - s) / fd) });
    }
    return out;
  }

  // ==== ANATOMY =========================================================================================================

  // ---- callouts: leader-line labels to the parts of a diagram ---------------------------------------------------------------
  // o: {parts: [{x, y (the point ON the part the leader starts from), w, h (the label's measured size), at (s: the word
  //   that names the part), side ('left' | 'right': default the side of the body the point is on)}], body: {x, y, w, h}
  //   (the diagram: labels never enter it), margin (56 px from the body to the label column), gap (18 px between
  //   labels), pad (48 px from the frame's edges), elbow (28 px: the leader's last run is horizontal, into the label),
  //   w, h}
  // -> {labels: [{x, y (top-left), side, opacity, dy (px: it rises into place)}], leaders: [{pts, d, draw (0..1)}],
  //    dots: [{x, y, scale, opacity}], focus: [0..1 per part: 1 while it is the part being named]}
  // Layout (callouts.layout(o), the same every frame): two columns beside the body; on each side the labels keep their
  // parts' top-to-bottom order (leaders never cross inside a column) and sit as close to level with their parts as they
  // can without overlapping — overlapping neighbours are pushed apart as a group, centred on where they wanted to be.
  // Each part: its dot lands (small: a tiny settle), its leader draws out from the part, its label arrives as the leader
  // reaches it — on the word. Labels stay once named (the diagram builds up).
  function callouts(t, o) {
    var lay = callouts.layout(o), labels = [], leaders = [], dots = [], focus = [];
    var order = o.parts.map(function (p, i) { return i; }).sort(function (a, b) { return o.parts[a].at - o.parts[b].at; });
    for (var i = 0; i < o.parts.length; i++) {
      var p = o.parts[i], at = p.at, Ly = lay[i];
      var rank = order.indexOf(i), next = rank + 1 < order.length ? o.parts[order[rank + 1]].at : Infinity;
      var lab = seg(t, at + 8 * F, at + 18 * F, C.lit);
      labels.push({ x: Ly.x, y: Ly.y, side: Ly.side, opacity: lab, dy: 12 * (1 - lab) });
      leaders.push({ pts: Ly.pts, d: Ly.d, draw: seg(t, at + 2 * F, at + 12 * F, E.outCubic) });
      dots.push({ x: p.x, y: p.y, scale: t < at ? 0 : spring(t - at, { damping: 14, stiffness: 260 }), opacity: seg(t, at, at + 3 * F) });
      focus.push(seg(t, at, at + 6 * F) * (1 - seg(t, next, next + 8 * F)));
    }
    return { labels: labels, leaders: leaders, dots: dots, focus: focus };
  }
  callouts.layout = function (o) {
    req(o, ['parts', 'body'], 'callouts');
    var b = o.body, mg = o.margin == null ? 56 : o.margin, gap = o.gap == null ? 18 : o.gap, pad = o.pad == null ? 48 : o.pad;
    var el = o.elbow == null ? 28 : o.elbow, h = o.h || H, w = o.w || W, out = [];
    ['left', 'right'].forEach(function (side) {
      var items = [];
      o.parts.forEach(function (p, i) {
        req(p, ['x', 'y', 'w', 'h', 'at'], 'callouts part ' + i);
        var sd = p.side || (p.x < b.x + b.w / 2 ? 'left' : 'right');
        if (sd === side) items.push({ i: i, p: p, ideal: p.y - p.h / 2 });
      });
      items.sort(function (a, c) { return a.p.y - c.p.y || a.i - c.i; });
      // clusters: overlapping neighbours merge and sit centred on their ideal places (least squares), inside the frame
      var cl = [];
      items.forEach(function (it) {
        cl.push({ items: [it], top: it.ideal, height: it.p.h });
        for (;;) {
          var last = cl[cl.length - 1];
          last.top = Math.max(pad, Math.min(h - pad - last.height, last.top));
          if (cl.length < 2) break;
          var prev = cl[cl.length - 2];
          if (prev.top + prev.height + gap <= last.top + 1e-9) break;
          cl.pop();
          var its = prev.items.concat(last.items), off = 0, sum = 0;
          its.forEach(function (x) { sum += x.ideal - off; off += x.p.h + gap; });
          cl[cl.length - 1] = { items: its, top: sum / its.length, height: off - gap };
        }
      });
      cl.forEach(function (c) {
        var y = c.top;
        c.items.forEach(function (it) {
          var p = it.p, lx = side === 'right' ? b.x + b.w + mg : b.x - mg - p.w, ly = y + p.h / 2;
          var ex = side === 'right' ? lx - 8 : lx + p.w + 8, kx = side === 'right' ? ex - el : ex + el;
          var pts = [[p.x, p.y], [kx, ly], [ex, ly]];
          out[it.i] = { x: lx, y: y, side: side, pts: pts, d: path(pts).d };
          y += p.h + gap;
        });
      });
      if (items.length && (cl[0].top < pad - 1e-6 || cl[cl.length - 1].top + cl[cl.length - 1].height > h - pad + 1e-6))
        throw new Error('explainer.callouts: the ' + side + ' column does not fit in the frame: fewer or smaller labels, or move some to the other side');
    });
    for (var i = 0; i < out.length; i++) if (out[i].x < 0 || out[i].x + o.parts[i].w > w)
      throw new Error('explainer.callouts: label ' + i + ' falls outside the frame: move the body or shorten the label');
    return out;
  };

  // ---- split / merge: whole -> parts, parts -> whole --------------------------------------------------------------------
  // split o: {at, parts: [{dx, dy}] (each part's offset when apart: a direction it would come away in, e.g. out from the
  //   whole's centre), stagger (2 f), d (18 f), crack (6 f: the seams open by 4 % first, the whole still reading as one)}
  // -> {parts: [{x, y, apart (0..1)}], done}. The parts hold apart (label them now: callouts).
  // merge o: {at, parts: [{dx, dy}] (where each STARTS, offset from its place in the whole), stagger (3 f), d (16 f)}
  // -> {parts: [{x, y, landed}], dip (the whole's scale: a 1 % contact dip as the last part lands), seam (0..1: the
  //    joins, visible while the parts meet, gone 0.4 s after the whole is complete), done}
  // A merging part comes in fast and brakes hard in its last frames (Promo.land(0.75)), stopping exactly at its place,
  // never through it and back (things meet as solids); the whole registers the contact once, with the last part. Order the parts so the last to
  // land is the one that completes the whole (the keystone).
  function split(t, o) {
    req(o, ['at', 'parts'], 'split');
    var st = o.stagger == null ? 2 * F : o.stagger, d = o.d || 18 * F, cr = o.crack == null ? 6 * F : o.crack, out = [];
    for (var i = 0; i < o.parts.length; i++) {
      var p = o.parts[i], s = o.at + cr + i * st, q = 0.04 * seg(t, o.at, o.at + cr, E.outQuad);
      var g = lerp(q, 1, land(0.3)(seg(t, s, s + d)));
      out.push({ x: p.dx * g, y: p.dy * g, apart: g });
    }
    return { parts: out, done: o.at + cr + (o.parts.length - 1) * st + d };
  }
  function merge(t, o) {
    req(o, ['at', 'parts'], 'merge');
    var st = o.stagger == null ? 3 * F : o.stagger, d = o.d || 16 * F, n = o.parts.length, out = [], close = land(0.75);
    for (var i = 0; i < n; i++) {
      var s = o.at + i * st, g = 1 - close(seg(t, s, s + d));
      out.push({ x: o.parts[i].dx * g, y: o.parts[i].dy * g, landed: t >= s + d });
    }
    var done = o.at + (n - 1) * st + d;
    return { parts: out, dip: M.land(t, { at: done }), seam: t < o.at ? 0 : 1 - seg(t, done + 0.4, done + 0.4 + 10 * F), done: done };
  }

  // ---- peel: a cutaway — the object opened, its layers shown as rings in the cut ------------------------------------------
  // o: {at (s: the cut opens), times: [s ...] (layer i, OUTERMOST first, is revealed in the cut face on its word), cx, cy
  //   (px: the object's centre), r (px: its outer radius), from (deg: the cut's fixed edge; 0 = right, 90 = down, -90 =
  //   up: -90), angle (deg: the wedge removed, 90: a quarter), d (20 f: the cut swings open), floor (0.22: a ring not
  //   yet named shows faintly — the cut face is never a hole), lit (8 f), far (px: past anything clipped, 2400)}
  // -> {open (0..1), a0, a1 (deg: the wedge now), surface: {clip} (CSS clip-path in FRAME px for the object's intact
  //    exterior: everything but the wedge), face: {clip} (the wedge only: put the cross-section under it — every layer
  //    as a ring, a full-frame element), layers: [{lit (0..1), emphasis (floor..1)}], outline: {d} (the object's
  //    silhouette OUTSIDE the wedge: always drawn, a full circle before the cut), cuts: {d, opacity} (the two straight
  //    edges of the cut), done}
  // The object is seen whole first; ONE wedge is cut away like a door swinging open from a fixed edge (a cut that grows
  // from nothing reads as damage), and the cut face shows every layer as a ring, outermost first, each brought to full
  // colour on the word that names it (callouts). Outside the wedge the outline never breaks: it is the same object,
  // opened. Give each ring enough thickness to read (a 1 % shell shows as a line: thicken it and say so, or leave it
  // out).
  function peel(t, o) {
    req(o, ['at', 'times', 'cx', 'cy', 'r'], 'peel');
    ascending(o.times, 'peel');
    var a0 = o.from == null ? -90 : o.from, A = o.angle || 90, d = o.d || 20 * F, R = o.far || 2400, fl = o.floor == null ? 0.22 : o.floor;
    var op = seg(t, o.at, o.at + d, C.draw), a1 = a0 + A * op, cx = o.cx, cy = o.cy;
    function pt(r, a) { a = a * Math.PI / 180; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; }
    function arc(r, from, span, px) {             // points every <= 2 deg (chord error < 0.06 px at r = 300)
      var N = Math.max(2, Math.ceil(span / 2)), out = [];
      for (var k = 0; k <= N; k++) { var q = pt(r, from + span * k / N); out.push(px ? q[0].toFixed(1) + 'px ' + q[1].toFixed(1) + 'px' : q); }
      return out;
    }
    var cut = a1 - a0 > 0.05, c = cx.toFixed(1) + 'px ' + cy.toFixed(1) + 'px';
    var surface = cut ? 'polygon(' + [c].concat(arc(R, a1, 360 - (a1 - a0), true)).join(', ') + ')' : 'none';
    var face = cut ? 'polygon(' + [c].concat(arc(R, a0, a1 - a0, true)).join(', ') + ')' : 'polygon(0 0, 0 0, 0 0)';
    var ol = arc(o.r, a1, 360 - (a1 - a0)), e0 = pt(o.r, a0), e1 = pt(o.r, a1);
    var layers = o.times.map(function (s) { var l = seg(t, s, s + (o.lit || 8 * F), C.lit); return { lit: l, emphasis: lerp(fl, 1, l) }; });
    return { open: op, a0: a0, a1: a1, surface: { clip: surface }, face: { clip: face }, layers: layers,
             outline: { d: ol.map(function (q, k) { return (k ? 'L' : 'M') + f1(q); }).join(' ') + (cut ? '' : ' Z') },
             cuts: { d: 'M' + f1(e0) + ' L' + f1([cx, cy]) + ' L' + f1(e1), opacity: cut ? 1 : 0 },
             done: Math.max(o.at + d, o.times[o.times.length - 1] + (o.lit || 8 * F)) };
  }

  var api = { F: F, W: W, H: H, cues: cues, path: path, edge: edge,
              chain: chain, quantity: quantity, scrub: scrub, scaleZoom: scaleZoom,
              compare: compare, causeEffect: causeEffect, flow: flow,
              callouts: callouts, split: split, merge: merge, peel: peel };
  if (node) module.exports = api;
  else root.Explainer = api;
})(this);
