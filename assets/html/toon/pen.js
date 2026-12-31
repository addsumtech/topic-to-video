/* toon/pen.js — the hand every part of the ink world is drawn with. Load first; the global is Toon.
 *
 * A film page draws with Toon on ONE 2D canvas, every frame a pure function of t. All of it goes through a Pen, so that
 * one light, one distance haze and one line quality reach everything, a bought-in shape and a figure alike:
 *   pen.line(pts, {w, w1, r})        an ink stroke: rounded corners, tapering from w to w1, a little uneven like a brush
 *   pen.shape(parts, {fill, ink, shade, r, smooth})   closed form(s) with one contour round their UNION, a wash of colour,
 *                                    and the side turned from the light darker. parts = one polygon or a list of them
 *   pen.tube(pts, w, {r})            -> the polygon of a limb or sleeve, to hand to shape()
 *   pen.dot(x, y, r, fill, ink)      pen.inside(parts, fn)   drawing kept inside a form (armour, stripes, a window)
 *   pen.text(s, x, y, size, {...})      pen.at(x, y, k, angle, fn)   a frame of its own; lines keep their weight in it
 * Units are the pen's own (a person's height, or metres on a stage), y DOWN, 0 = the ground. Line widths are in the same
 * unit and ease off as things come close (pen.K), so a close-up is not drawn with a broom and a far crowd does not vanish.
 * Modes: 'draw' | 'halo' (a light edge round what follows, to lift it off a busy picture) | 'shadow' (one flat colour).
 */
(function (root) {
  'use strict';
  // Chrome moves a 2D canvas from the graphics chip to the processor once enough of it has been read back (labels and captions
  // ask what lies behind them), and the two draw an edge differently: a hair of every line would change in mid-film, and
  // from one render page to the next. Asked for at the start, it is one of them throughout.
  if (typeof HTMLCanvasElement !== 'undefined' && !HTMLCanvasElement.prototype._toon) { const P = HTMLCanvasElement.prototype, get = P.getContext; P._toon = 1; P.getContext = function (kind, o) { return get.call(this, kind, kind === '2d' ? Object.assign({willReadFrequently: true}, o) : o); }; }
  const TAU = Math.PI * 2, clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), lerp = (a, b, u) => a + (b - a) * u;
  const smooth = (u) => { u = clamp(u); return u * u * (3 - 2 * u); }, out = (u) => 1 - Math.pow(1 - clamp(u), 3), inn = (u) => Math.pow(clamp(u), 2.4);
  const back = (u) => { u = clamp(u); u = .4 * u + .6 * u * u * (3 - 2 * u); const c = 1.9; return 1 + (c + 1) * Math.pow(u - 1, 3) + c * Math.pow(u - 1, 2); };
  const EASE = {smooth, out, in: inn, back, linear: clamp};
  const hash = (n) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
  const noise = (x, s = 0) => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return lerp(hash(i + s * 57), hash(i + 1 + s * 57), u) * 2 - 1; };
  const add = (a, b) => [a[0] + b[0], a[1] + b[1]], sub = (a, b) => [a[0] - b[0], a[1] - b[1]], mul = (a, k) => [a[0] * k, a[1] * k], len = (a) => Math.hypot(a[0], a[1]);
  const rot = ([x, y], a) => [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a)];
  const mix = (a, b, u) => Array.isArray(a) ? a.map((v, i) => lerp(v, b[i], u)) : lerp(a, b, u);
  const need = (o, fn, ...keys) => { for (const k of keys) if (!Number.isFinite((o || {})[k])) throw new Error(`Toon: ${fn}({${keys.join(', ')}, ...}) needs ${k}, a number; got ${JSON.stringify((o || {})[k])}`); };
  const on = (t, a, d = .25) => smooth((t - a) / d);                       // 0 before a, 1 from a + d

  // ---------------------------------------------------------------- colour: [r, g, b] 0..255
  const memo = new Map();
  const rgb = (c) => { if (Array.isArray(c)) return c; if (memo.has(c)) return memo.get(c); if (typeof c !== 'string') throw new Error('Toon: a colour is written #rgb or #rrggbb, got ' + JSON.stringify(c)); const h = c.replace('#', ''), f = h.length === 3 ? h.replace(/./g, '$&$&') : h, v = [0, 2, 4].map((i) => parseInt(f.slice(i, i + 2), 16));
    if (v.some(Number.isNaN)) throw new Error('Toon: a colour is written #rgb or #rrggbb, got ' + c); memo.set(c, v); return v; };
  const css = (c, a = 1) => { const v = rgb(c); return a >= 1 ? `rgb(${v[0] | 0},${v[1] | 0},${v[2] | 0})` : `rgba(${v[0] | 0},${v[1] | 0},${v[2] | 0},${a})`; };
  const blend = (a, b, u) => mix(rgb(a), rgb(b), clamp(u)), times = (a, b) => { a = rgb(a); b = rgb(b); return a.map((v, i) => v * b[i] / 255); };
  const luma = (c) => { const v = rgb(c); return (.2126 * v[0] + .7152 * v[1] + .0722 * v[2]) / 255; };

  // ---------------------------------------------------------------- lines and forms as points
  // a polyline with rounded corners, resampled evenly into n + 1 points
  function sample(pts, r, n) {
    if (pts.length === 2 && n <= 2) return pts;
    const o = [pts[0]];
    for (let i = 1; i < pts.length - 1; i++) {
      const a = pts[i - 1], b = pts[i], c = pts[i + 1], la = len(sub(a, b)), lc = len(sub(c, b));
      const k = Math.min(r, la * (i === 1 ? .92 : .48), lc * (i === pts.length - 2 ? .92 : .48));       // two corners never share a stretch of line
      const p = add(b, mul(sub(a, b), k / (la || 1))), q = add(b, mul(sub(c, b), k / (lc || 1))), m = Math.max(4, Math.min(26, n >> 1));
      for (let j = 0; j <= m; j++) { const u = j / m; o.push(add(add(mul(p, (1 - u) * (1 - u)), mul(b, 2 * u * (1 - u))), mul(q, u * u))); }
    }
    o.push(pts[pts.length - 1]);
    const L = [0]; for (let i = 1; i < o.length; i++) L.push(L[i - 1] + len(sub(o[i], o[i - 1])));
    const R = []; let j = 0;
    for (let i = 0; i <= n; i++) { const s = L[L.length - 1] * i / n; while (j < L.length - 2 && L[j + 1] < s) j++; R.push(mix(o[j], o[j + 1], clamp((s - L[j]) / ((L[j + 1] - L[j]) || 1)))); }
    return R;
  }
  // a smooth curve through the points (Catmull-Rom), n steps a span
  function curve(pts, n = 8, closed) {
    const N = pts.length, at = (i) => closed ? pts[(i + N) % N] : pts[clamp(i, 0, N - 1)], o = [];
    for (let i = 0; i < (closed ? N : N - 1); i++) {
      const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
      for (let j = 0; j < n; j++) { const u = j / n, v = u * u, w = v * u; o.push([0, 1].map((k) => .5 * (2 * b[k] + (c[k] - a[k]) * u + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * v + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * w))); }
    }
    if (!closed) o.push(pts[N - 1]); return o;
  }
  // the outline of a stroke along R with full width w(u): round ends
  function outline(R, w) {
    const n = R.length - 1, l = [], r = [];
    for (let i = 0; i <= n; i++) { const a = R[Math.max(0, i - 1)], b = R[Math.min(n, i + 1)], d = sub(b, a), D = len(d) || 1, k = w(i / n) / 2, N = [-d[1] / D * k, d[0] / D * k]; l.push(add(R[i], N)); r.push(sub(R[i], N)); }
    const cap = (c, p, k) => { const a = Math.atan2(p[1] - c[1], p[0] - c[0]), m = 9, o = []; for (let i = 1; i < m; i++) o.push([c[0] + Math.cos(a - Math.PI * i / m) * k, c[1] + Math.sin(a - Math.PI * i / m) * k]); return o; };
    return [...l, ...cap(R[n], l[n], w(1) / 2), ...r.reverse(), ...cap(R[0], sub(mul(R[0], 2), l[0]), w(0) / 2)];
  }
  const area = (p) => { let s = 0; for (let i = 0, j = p.length - 1; i < p.length; j = i++) s += (p[j][0] - p[i][0]) * (p[j][1] + p[i][1]); return s; };
  // polygon -> path commands, corners rounded by r. A slight turn between two short stretches is a sampled curve, and is drawn as one: no facets at any size
  function trace(P, pts, r) {
    const N = pts.length, q = area(pts) < 0 ? pts.slice().reverse() : pts;                     // one winding, so forms join instead of cutting holes
    let round = 0; for (let i = 0; i < N; i++) round += len(sub(q[i], q[(i + 1) % N])); round /= 20;
    for (let i = 0; i < N; i++) {
      const a = q[(i + N - 1) % N], b = q[i], c = q[(i + 1) % N], la = len(sub(a, b)) || 1, lc = len(sub(c, b)) || 1, short = Math.min(la, lc), k = N > 6 && short < round && (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > .7 * la * lc ? short * .5 : Math.min(r, short * .48); if (k <= 0) { if (i) P.lineTo(...b); else P.moveTo(...b); continue; }
      const p = add(b, mul(sub(a, b), k / la)), e = add(b, mul(sub(c, b), k / lc)); if (i) P.lineTo(...p); else P.moveTo(...p); P.quadraticCurveTo(b[0], b[1], e[0], e[1]);
    }
    P.closePath();
  }

  class Pen {
    // o: {px: pixels per unit, K, light: [x, y] toward the light (y down), tint: colour -> [r,g,b], ink, shadeCol, shade}
    constructor(g, o) { this.g = g; this.mode = 'draw'; this.px = 1; this.K = 1; this.light = [-.6, -.8]; this.tint = rgb; this.ink = '#1f1d1b'; this.shadeCol = '#8f86a8'; this.shade = .55; this.haloW = .02; this.alpha = 1; this.s = 1; Object.assign(this, o); }
    col(c, a = 1) { return this.mode === 'draw' ? css(this.tint(c), a * this.alpha) : this.flat; }
    curve(pts) { return curve(pts, Math.round(clamp(this.steps(pts) / (pts.length - 1), 6, 24))); }
    // a tail, a tusk, a cord: a tapering stroke of colour with its ink round it
    cord(pts, w, w1, o = {}) { this.shape(this.tube(pts, (u) => lerp(w, w1, u), {curve: 1}), Object.assign({ink: .0105, depth: w * .22}, o)); }
    steps(pts) { let L = 0; for (let i = 1; i < pts.length; i++) L += len(sub(pts[i], pts[i - 1])); return Math.round(clamp(L * this.px / 7, 6, 96)); }
    halo(w, col, fn) { if (w <= 0) return; this.mode = 'halo'; this.haloW = w; this.flat = css(this.tint(col)); fn(); this.mode = 'draw'; }
    tube(pts, w, o = {}) { const f = typeof w === 'function' ? w : () => w; return outline(o.curve ? this.curve(pts) : sample(pts, o.r == null ? .04 / this.s : o.r, Math.min(48, Math.max(10, this.steps(pts)))), f); }
    line(pts, o = {}) { if (root.Toon.dry) return this.over && this.over.touch(this.g, [pts]);
      const kk = this.K / this.s, w = (o.w || .016) * kk, w1 = (o.w1 == null ? o.w || .016 : o.w1) * kk, s = o.seed || 0, u7 = o.even ? 0 : .07, bel = o.belly == null ? .10 : o.belly, h = this.mode === 'halo' ? this.haloW * 2 / this.s : 0;
      const R = o.curve ? this.curve(pts) : sample(pts, o.r == null ? .03 / this.s : o.r, this.steps(pts)), g = this.g;
      const q = outline(R, (u) => Math.max(1.1 / this.px, lerp(w, w1, u) * (1 + bel * Math.sin(u * Math.PI)) * (1 + u7 * noise(u * 5 + s * 9, s))) + h);
      g.fillStyle = this.col(o.col || this.ink, o.a); g.beginPath(); g.moveTo(...q[0]); for (let i = 1; i < q.length; i++) g.lineTo(...q[i]); g.closePath(); g.fill();
    }
    dash(pts, o = {}) { if (root.Toon.dry) return this.over && this.over.touch(this.g, [pts]);
      if (this.mode !== 'draw') return; const g = this.g, q = sample(pts, o.r == null ? .03 / this.s : o.r, this.steps(pts)); g.save(); g.strokeStyle = this.col(o.col || this.ink, o.a); g.lineWidth = Math.max(1.2 / this.px, (o.w || .01) * this.K / this.s); g.lineCap = 'round';
      g.setLineDash((o.dash || [.02, .016]).map((v) => v)); g.lineDashOffset = -(o.shift || 0); g.beginPath(); q.forEach((v, i) => i ? g.lineTo(...v) : g.moveTo(...v)); g.stroke(); g.restore();
    }
    path(parts, r, sm) { const P = new Path2D(); for (const p of (typeof parts[0][0] === 'number' ? [parts] : parts)) trace(P, sm ? curve(p, 8, true) : p, sm ? 0 : r); P.parts = parts; return P; }
    // o: {fill, ink: contour width (0 none), inkCol, r: corner radius, smooth, shade: 0..1, depth: how far the shade reaches in, a}
    // over: the stage, on a pen that draws over the finished picture: what it touches is told to the caption (Stage.touch). mass: a pen that
    // leaves silhouettes for Stage.solids: a shape without ink is paint on something, not a thing
    shape(parts, o = {}) { if (root.Toon.dry) { const q = parts.parts || parts; if (this.over && !(q instanceof Path2D)) this.over.touch(this.g, typeof q[0][0] === 'number' ? [q] : q, 1); return; } if (this.mass && o.ink === 0) return;
      const g = this.g, P = parts instanceof Path2D ? parts : this.path(parts, o.r || 0, o.smooth), w = (o.ink == null ? .0125 : o.ink) * this.K / this.s, pw = w ? Math.max(1.1 / this.px, w) : 0;
      g.lineJoin = g.lineCap = 'round';
      if (this.mode !== 'draw') { g.fillStyle = g.strokeStyle = this.flat; const e = pw * 1.6 + (this.mode === 'halo' ? this.haloW * 2 / this.s : 0); if (e) { g.lineWidth = e; g.stroke(P); } if (o.fill !== null || this.mode === 'shadow') g.fill(P); return P; }
      if (pw) { g.strokeStyle = this.col(o.inkCol || this.ink, o.a); g.lineWidth = pw * 1.55; g.stroke(P); g.save(); g.translate(-this.light[0] * pw * .30, -this.light[1] * pw * .30); g.stroke(P); g.restore(); }   // heavier away from the light
      if (o.fill === null) return P;
      const f = o.fill || '#fbf8f0'; if (o.lum) { g.fillStyle = css(mix(rgb(f), this.tint(f), .18), (o.a == null ? 1 : o.a) * this.alpha); g.fill(P); return P; }      // lum: it gives light, so the hour does not darken it
      const sh = (o.shade == null ? 1 : o.shade) * this.shade, d = o.depth == null ? .022 / this.s : o.depth;
      if (sh > .02 && d * this.px > .7) {
        g.fillStyle = this.col(mix(rgb(f), times(f, this.shadeCol), sh), o.a); g.fill(P); g.save(); g.clip(P); g.translate(this.light[0] * d, this.light[1] * d); g.fillStyle = this.col(f, o.a); g.fill(P); g.restore();
      } else { g.fillStyle = this.col(f, o.a); g.fill(P); }
      return P;
    }
    // the light round a lamp or a flame: seen as far as the hour is dark. (x, y) and r in the drawing's own units
    glow(x, y, r, c, a = .5) { if (this.mode !== 'draw' || root.Toon.dry) return; const w = rgb(this.tint('#ffffff')), k = a * clamp((.86 - (w[0] * .3 + w[1] * .59 + w[2] * .11) / 255) / .34); if (k < .02) return; const g = this.g, q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, css(c, k)); q.addColorStop(.35, css(c, k * .42)); q.addColorStop(1, css(c, 0)); g.save(); g.globalCompositeOperation = 'screen'; g.fillStyle = q; g.fillRect(x - r, y - r, r * 2, r * 2); g.restore(); }
    inside(parts, fn, o = {}) { if (this.mass) { const g = this.g; g.save(); g.beginPath(); g.clip(); fn(this); g.restore(); return; } if (this.mode !== 'draw' || root.Toon.dry) return; const g = this.g; g.save(); g.clip(parts instanceof Path2D ? parts : this.path(parts, o.r || 0, o.smooth)); fn(this); g.restore(); }
    oval(x, y, rx, ry, a = 0, n = 20) { const p = []; for (let i = 0; i < n; i++) { const q = i / n * TAU; p.push(add([x, y], rot([Math.cos(q) * rx, Math.sin(q) * ry], a))); } return p; }
    dot(x, y, r, fill, ink = 0) { this.shape(this.oval(x, y, r, r, 0, 14), {fill: fill || this.ink, ink, smooth: 1, shade: 0}); }
    text(s, x, y, size, o = {}) { if (this.mass || root.Toon.dry) { if (!this.mass && !this.over) return; const g = this.g; g.save(); g.font = `${o.weight || ''} 100px ${o.font || this.font || 'sans-serif'}`.trim(); let w = g.measureText(s).width / 100; g.restore(); size = o.max ? Math.min(size, o.max / w) : size; w *= size; const L = o.align === 'left' ? 0 : o.align === 'right' ? 1 : .5, q = [[x - w * L, y - size * .4], [x + w * (1 - L), y - size * .4], [x + w * (1 - L), y + size * .4], [x - w * L, y + size * .4]].map((p) => add([x, y], rot(sub(p, [x, y]), o.rot || 0))); if (this.mass) this.mass.word(g, String(s), q); else this.over.touch(g, [q], 1); return; }      // max: the width it may take; a longer word is set smaller. The hair of a turn: Chrome sets level type on whole pixels, so on a slow camera the words hopped while the drawing glided (the smaller the type, the more it takes)
      if (this.mode === 'shadow') return; const g = this.g; g.save(); if (o.max) { g.font = `${o.weight || ''} 100px ${o.font || this.font || 'sans-serif'}`.trim(); size = Math.min(size, o.max / g.measureText(s).width * 100); } g.translate(x, y); if (this.flipped) g.scale(-1, 1); g.rotate((o.rot || 0) + clamp(.075 / (size * this.px), .0009, .0045)); const k = 100; g.scale(size / k, size / k); g.font = `${o.weight || ''} ${k}px ${o.font || this.font || 'sans-serif'}`.trim(); g.textAlign = o.align || 'center'; g.textBaseline = o.base || 'middle';
      if (this.mode === 'halo') { g.strokeStyle = this.flat; g.lineJoin = 'round'; g.lineWidth = this.haloW * 2 / this.s * k / size; g.strokeText(s, 0, 0); } else { g.fillStyle = this.col(o.col || this.ink, o.a); g.fillText(s, 0, 0); } g.restore();
    }
    at(x, y, k, a, fn) { const g = this.g, px = this.px, s = this.s, L = this.light; g.save(); g.translate(x, y); if (a) { g.rotate(a); this.light = rot(L, -a); } if (k !== 1) { g.scale(k, k); this.px = px * k; this.s = s * k; } fn(this); g.restore(); this.px = px; this.s = s; this.light = L; }
    flip(fn) { const g = this.g, L = this.light; g.save(); g.scale(-1, 1); this.light = [-L[0], L[1]]; this.flipped = !this.flipped; fn(this); g.restore(); this.light = L; this.flipped = !this.flipped; }
  }
  root.Toon = Object.assign(root.Toon || {}, {TAU, clamp, lerp, smooth, out, back, EASE, hash, noise, add, sub, mul, len, rot, mix, need, on, rgb, css, blend, times, luma, sample, curve, outline, Pen,
    INK: '#1f1d1b', PAPER: '#f4efe4', FACE: '#fbf7ec'});
})(typeof window !== 'undefined' ? window : globalThis);
