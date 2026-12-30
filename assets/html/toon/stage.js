/* toon/stage.js — one place, one light, one camera: what puts a figure IN a picture instead of on it. After people.js.
 *
 *   const s = new Toon.Stage(g, {W: 1920, H: 1080, font: 'Kai'});
 *   s.begin(t, {light: 'dusk', cam: {x: 0, tall: .45}});         // tall = how much of the frame's height a 1.7 m person fills
 *   Toon.places.sky(s); Toon.places.ridge(s, {z: 400, h: 90}); Toon.places.ground(s, {col: '#9aa66a', marks: 'grass'});
 *   s.person(cao, perf, {x: -1.2, z: 0});  s.beast('horse', gait, {x: 2, z: 3});  s.put({x: 4, z: 6}, (pen) => ...);
 *   s.end();                                                      // shadows first, then everything far to near
 * The world is in METRES: x right, z away from the viewer (0 = where the subject stands, negative = nearer), heights up.
 * Everything put on the stage gets its size, its place on the ground, what hides what, its cast shadow, its share of the
 * distance haze and of the light (sun, or a lamp near it) from the stage. Nothing is scaled or tinted by hand, so a new
 * place is a new background and never a new figure.
 * cam: {x, at: the height looked at (m), y: where in the frame that height lands (0..1), eye: the eye's height (m), tall,
 *   lens: 1.6 (longer = flatter), z: how far in the camera has walked (m)}. s.cam.mix(a, b, u) goes between two. A larger tall walks the camera in (parallax);
 *   view: {x, y, zoom} moves over the finished picture, a photograph's or a map's own move.
 * Drawn words are never mirrored; pen units in put() are metres, y DOWN from the ground under (x, z).
 */
(function (root) {
  'use strict';
  const T = root.Toon, {TAU, clamp, lerp, smooth, noise, hash, add, sub, mul, len, rot, mix, rgb, css, blend, times, luma, Pen} = T;
  // sky top/middle/horizon · sun [across 0..1, height over the horizon as a share of the frame, radius, colour, glow] · dir = toward the light (y down)
  // amb multiplies every colour · haze and reach (m) = the distance · shade: how dark the turned side is · cast: metres of shadow per metre of height [x, z] and its strength
  const LIGHT = {
    day: {sky: ['#7fb4d6', '#b7d8e4', '#e9eede'], sun: null, dir: [-.6, -.8], amb: '#ffffff', haze: '#d3e2e4', reach: 260, shade: .50, shadeCol: '#8f88ae', cast: [.55, .95, .27], shadow: '#3b3f63'},
    noon: {sky: ['#5fa6d3', '#a3cfe2', '#dfeadf'], sun: null, dir: [-.25, -.97], amb: '#fffdf4', haze: '#d5e4e2', reach: 320, shade: .42, shadeCol: '#8a86ac', cast: [.18, .45, .30], shadow: '#343a5c'},
    dawn: {sky: ['#8fa9c9', '#e8c3b4', '#fbe3bd'], sun: [.74, .045, 46, '#fff3cf', '#ffd58f'], dir: [.86, -.5], amb: '#ffeadb', haze: '#f3d3bd', reach: 240, shade: .58, shadeCol: '#8477a0', cast: [-1.25, -1.0, .30], shadow: '#5a4a72'},
    dusk: {sky: ['#4a4f7c', '#c9766b', '#f6b56e'], sun: [.70, .035, 58, '#ffe3a0', '#ff9a55'], dir: [.90, -.42], amb: '#f7d0ae', haze: '#e0936f', reach: 190, shade: .66, shadeCol: '#6f5a8e', cast: [-1.45, -1.1, .36], shadow: '#3f2c55'},
    overcast: {cloud: '#d3d6d3', sky: ['#a9b2b6', '#c4c9c7', '#dcdcd2'], sun: null, dir: [-.3, -.95], amb: '#eef0ec', haze: '#cfd2cc', reach: 120, shade: .34, shadeCol: '#8c8c9c', cast: [.10, .22, .22], shadow: '#4b4d59'},
    storm: {cloud: '#717b86', sky: ['#39424f', '#566270', '#8a9294'], sun: null, dir: [-.4, -.9], amb: '#b9c2c9', haze: '#7b868d', reach: 80, shade: .45, shadeCol: '#5b6078', cast: [.12, .22, .26], shadow: '#20242f'},
    night: {cloud: '#31406a', sky: ['#121a35', '#1f2c4f', '#3a4a6b'], sun: [.24, .30, 34, '#f3efdc', '#9fb2d6'], stars: 1, dir: [-.7, -.7], amb: '#7f8fbf', haze: '#33436a', reach: 90, shade: .55, shadeCol: '#4a4f86', cast: [.8, .7, .34], shadow: '#0a0f22', edge: '#c9d4ee'},
    snow: {ground: '#e8edf0', sky: ['#b9c6d2', '#d6dee3', '#eef0ee'], sun: null, dir: [-.5, -.86], amb: '#f3f7fb', haze: '#e3e9ec', reach: 90, shade: .42, shadeCol: '#8b98bd', cast: [.40, .7, .20], shadow: '#7f90b5'},
    desert: {ground: '#dcb877', sky: ['#6fa9c6', '#cfd9c6', '#f5e0b4'], sun: null, dir: [-.5, -.86], amb: '#fff4dc', haze: '#f0dcb4', reach: 210, shade: .50, shadeCol: '#a07f8e', cast: [.45, .8, .30], shadow: '#7a5568'},
    indoor: {sky: ['#d9cbb0', '#d9cbb0', '#d9cbb0'], sun: null, dir: [-.55, -.83], amb: '#fff6e6', haze: '#cdbd9f', reach: 60, shade: .46, shadeCol: '#927f92', cast: [.35, .35, .22], shadow: '#4d3f4a'},
    lamplit: {sky: ['#2a2230', '#3a2d34', '#4a3630'], sun: null, dir: [.3, -.9], amb: '#a98a86', haze: '#3a2c33', reach: 26, shade: .62, shadeCol: '#4a3a5c', cast: [.2, .3, .42], shadow: '#140e18', edge: '#f4cf95'},
    sea: {ground: '#c4b88c', sky: ['#5fb3bd', '#2f7f98', '#1d5878'], sun: null, dir: [-.3, -.95], amb: '#c4e2e6', haze: '#2f7f98', reach: 34, shade: .55, shadeCol: '#3f6a92', cast: [.1, .2, .16], shadow: '#0f3350', edge: '#d6f0ee'},      // under water: places.deep
    space: {ground: '#a5a2ad', sky: ['#080c1e', '#0f1734', '#1a2650'], sun: null, stars: 1, dir: [-.75, -.55], amb: '#e4e9f6', haze: '#16204a', reach: 1e6, shade: .85, shadeCol: '#4a4f86', cast: [0, 0, 0], shadow: '#000000', edge: '#c9d4ee'},      // places.space
    paper: {sky: null, sun: null, dir: [-.6, -.8], amb: '#ffffff', haze: '#f4efe4', reach: 1e6, shade: .50, shadeCol: '#a59db4', cast: [.35, .55, .16], shadow: '#7f7688', flat: 1},
  };
  const canvas = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };

  class Stage {
    constructor(g, o = {}) {
      if (g.canvas.dataset) g.canvas.dataset.placeholderOk = 'a drawn scene: a blank sign or a window is part of the drawing';      // placeholder_qa judges app screens
      this.g = g; this.W = o.W || g.canvas.width; this.H = o.H || g.canvas.height; this.font = o.font || 'sans-serif'; this.paper = o.paper || T.PAPER; this.sh = canvas(this.W, this.H); this.sg = this.sh.getContext('2d'); this.report = null; this.grain = o.grain == null ? .5 : o.grain;
      const n = 256, c = canvas(n, n), q = c.getContext('2d'), d = q.createImageData(n, n); for (let i = 0; i < n * n; i++) { const v = 128 + (hash(i * 1.37) - .5) * 60 + (hash((i % n >> 1) + (i / n >> 1) * 131.3) - .5) * 46; d.data[i * 4] = d.data[i * 4 + 1] = d.data[i * 4 + 2] = v; d.data[i * 4 + 3] = 255; } q.putImageData(d, 0, 0); this.tooth = c;
    }
    begin(t, o = {}) {
      const g = this.g, H = this.H, C = Object.assign({x: 0, at: .95, y: .50, eye: 1.15, tall: .45, lens: 1.6}, o.cam); this.t = t; T.used = new Set();
      const name = o.light || 'day', L = typeof name === 'string' ? LIGHT[name] : Object.assign({}, LIGHT[name.from || 'day'], name); if (!L) throw new Error('Toon: no light "' + name + '"; there are ' + Object.keys(LIGHT).join(' '));
      this.L = L; this.cam = C; this.lamps = o.lamps || []; this.q = []; this.k0 = C.tall * H / 1.7; this.D0 = C.lens * H / this.k0; this.dist = this.D0 - (C.z || 0); this.feet = C.y * H + C.at * this.k0; this.hor = this.feet - C.eye * this.k0; this.eye = C.eye; this.view = Object.assign({x: 0, y: 0, zoom: 1}, o.view); this.people = []; this.beasts = []; this.floors = []; this.waters = []; this.notes = []; this.labels = []; this.wind = o.wind || 0; T.stage = this; if (T.dry) return;
      g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.fillStyle = css(L.sky ? L.sky[2] : this.paper); g.fillRect(0, 0, this.W, H); this.base(g); this.sg.setTransform(1, 0, 0, 1, 0, 0); this.sg.clearRect(0, 0, this.W, H);
    }
    base(g) { const v = this.view, z = v.zoom; g.setTransform(z, 0, 0, z, this.W / 2 - z * (this.W / 2 + v.x), this.H / 2 - z * (this.H / 2 + v.y)); }
    k(z = 0) { return this.k0 * this.D0 / Math.max(.25, this.dist + z); }                 // pixels per metre at depth z
    X(x, z = 0) { return this.W / 2 + (x - this.cam.x) * this.k(z); }
    Y(y, z = 0) { return this.hor + (this.eye - y) * this.k(z); }                            // y = metres above the ground
    at(x, y, z) { return [this.X(x, z), this.Y(y, z)]; }
    span(z, pad = .06) { const w = this.W * (.5 + pad) / this.view.zoom / this.k(z), c = this.cam.x + this.view.x / this.k(z); return [c - w, c + w]; }       // the metres of x in frame at depth z
    far(z) { z -= this.cam.z || 0; return z <= 0 ? 0 : Math.min(.84, 1 - Math.exp(-z / this.L.reach)); }
    lamp(x, z, y = .9) { let b = null, w = 0; for (const l of this.lamps) { const d = Math.hypot(x - l.x, (z - (l.z || 0)) * .8, (y - (l.y || 1)) * .6), v = (l.a == null ? 1 : l.a) * Math.exp(-(d * d) / ((l.r || 4) * (l.r || 4))); if (v > w) { w = v; b = l; } } return b && {l: b, w: Math.min(1, w)}; }
    tint(x, z, y) { const L = this.L, f = this.far(z), p = this.lamp(x, z, y), amb = p ? mix(rgb(L.amb), rgb(p.l.col || '#ffd9a0'), p.w) : rgb(L.amb); return (c) => f ? blend(times(c, amb), L.haze, f) : times(c, amb); }
    // the pen for scenery at depth z: metres, quieter lines than a figure's, thinner with distance
    pen(z = 0, x = this.cam.x, o = {}) {
      const L = this.L, k = this.k(z), px = 3.1 * Math.pow(this.k0 / 286, .42) * Math.pow(k / this.k0, .52) * (o.weight || 1), p = this.lamp(x, z);
      return new Pen(this.g, Object.assign({px: k, K: px / .85 / (.0125 * k), light: p && p.w > .25 ? unit([p.l.x - x, -((p.l.y || 1) - .9) - .35]) : L.dir, tint: this.tint(x, z), ink: L.ink || T.INK, shade: L.shade, shadeCol: L.shadeCol, font: this.font, fine: k > 42}, o));
    }
    // drawn at once, in metres with x = 0 the world's own: skies, ridges, grounds; far to near is the caller's order
    layer(z, fn, o) { if (T.dry) return; const g = this.g; g.save(); g.translate(this.X(0, z), this.Y(0, z)); const k = this.k(z); g.scale(k, k); fn(this.pen(z, this.cam.x, o), this); g.restore(); }
    // a thing that stands on the ground. o: {x, z, y: lifted, h: its height for the light, shadow: 0 for none, halo, flip, order}
    put(o, fn) { this.q.push(Object.assign({x: 0, z: 0, y: 0}, o, {fn})); }
    person(who, perf, o = {}) {
      if (!who || !who.b) throw new Error('Stage.person: the first argument is a Toon.person({...})'); const tall = o.tall || who.tall || 1.7, t = this.t, x = typeof o.x === 'function' ? o.x(t) : o.x || 0, z = typeof o.z === 'function' ? o.z(t) : o.z || 0, rec = {id: o.id || who.id || '', key: uid(who), x, z, tall, props: o.props, on: o.on || ''};
      if (T.dry) { rec.J = T.figurePose(who, perf, t, o.props); }
      this.put(Object.assign({}, o, {x, z, person: rec, tallness: tall}), (pen) => {
        pen.at(0, 0, tall, 0, () => { const h = pen.px; pen.s = 1; pen.K = Math.pow(620 / h, .45); pen.fine = h > 105; const J = T.figure(pen, who, perf, t, Object.assign({wind: this.wind}, o, {flip: o.flip})); if (pen.mode === 'draw') { rec.J = J; rec.h = h; } });
      });
      return rec;
    }
    beast(kind, perf, o = {}) { const t = this.t, x = typeof o.x === 'function' ? o.x(t) : o.x || 0; const q = typeof perf === 'function' ? perf(t) : perf || {}, G = FOURS[q.gait]; this.beasts.push({kind, x, z: o.z || 0, y: o.y || 0, h: o.h || (BEASTS[kind] || {}).h || 1, id: o.id || '', falls: G && (q.w == null ? 1 : q.w) > .3 ? G.ph.reduce((v, p) => v + Math.floor((q.phase || 0) + p + 1e-6), 0) : null}); this.put(Object.assign({}, o, {x}), (pen) => T.beast(pen, kind, perf, t, o)); }
    // many of them: rows with a little disorder. o: {x: [a, b], z: [a, b], gap (m), who(i), perf(i, t), flip, props(i), move: metres walked at t}
    crowd(o) {
      const g = o.gap || .9, rows = Math.max(1, Math.round((o.z[1] - o.z[0]) / (o.rowGap || g * 1.15))), n = Math.max(1, Math.round((o.x[1] - o.x[0]) / g)); let i = 0;
      for (let r = 0; r <= rows; r++) for (let c = 0; c <= n; c++) {
        const s = r * 131 + c * 17 + (o.seed || 0), dis = o.loose == null ? .22 : o.loose, x = o.x[0] + (c + (r % 2) * .5) * g + (hash(s) - .5) * g * dis * 2 + (o.move || 0), z = o.z[0] + (rows ? r / rows : 0) * (o.z[1] - o.z[0]) + (hash(s + 7) - .5) * g * dis; i++;
        const [a, b] = this.span(z, .03); if (x < a - 1.3 || x > b + 1.3 || (o.keep && !o.keep(x, z, i))) continue; const who = typeof o.who === 'function' ? o.who(i, hash(s + 3)) : o.who, off = hash(s + 11);
        this.person(who, (t) => o.perf(t + off * (o.stagger == null ? 1 : o.stagger), i, off), Object.assign({crowd: 1}, o, {x, z, y: 0, props: typeof o.props === 'function' ? o.props(i, off) : o.props}));
      }
    }
    end(o = {}) {
      if (T.dry) { for (const e of this.q) if (e.person) { e.person.h = this.k(e.z) * e.tallness * this.view.zoom; this.people.push(Object.assign(e.person, this.boxOf(e))); } return; }
      const g = this.g, L = this.L, H = this.H, q = this.q.sort((a, b) => (b.z - a.z) || (a.order || 0) - (b.order || 0));
      if (L.cast && L.cast[2] > 0) {      // the shadow each thing really casts, from its own pose
        const sg = this.sg; for (const e of q) {
          if (e.shadow === 0 || this.far(e.z) > .8) continue; const k = this.k(e.z), p = this.lamp(e.x, e.z), near = p && p.w > .3; let sx = L.cast[0], sz = L.cast[1]; if (near) { const dx = e.x - p.l.x, dz = e.z - (p.l.z || 0), h = Math.max(.7, p.l.y || 1); sx = clamp(dx / h * .7, -1.3, 1.3); sz = clamp(dz / h * .7, -1.1, 1.1); if (Math.abs(sz) < .35) sz = sz < 0 ? -.35 : .35; }
          const hh = e.tallness || e.h || 1.7, zz = Math.max(e.z + hh * sz, -this.dist * .6), kk = this.k(zz); let cy = this.eye * (k - kk) / hh; cy = (cy < 0 ? -1 : 1) * Math.max(Math.abs(cy), k * .05); const cx = ((e.x + hh * sx - this.cam.x) * kk - (e.x - this.cam.x) * k) / hh;      // where the top's shadow really lands, in perspective
          sg.save(); this.base(sg); sg.transform(k, 0, -cx, cy, this.X(e.x, e.z), this.Y(0, e.z)); const pen = new Pen(sg, {px: k, K: 1, mode: 'shadow', flat: css(L.shadow), font: this.font, light: [0, -1]}); if (e.y) sg.translate(0, -e.y); if (e.flip && !e.person) sg.scale(-1, 1); e.fn(pen); sg.restore(); }
        g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = L.cast[2]; if (this.onGround) this.onGround(g); g.drawImage(this.sh, 0, 0); g.restore();
      }
      for (const l of this.lamps) if (l.pool !== 0) this.glow(l.x, 0, l.z || 0, (l.r || 4) * .9, l.col || '#ffd9a0', .30 * (l.a == null ? 1 : l.a), .32);
      for (const e of q) {
        if (this.dist + e.z < .35) continue; const k = this.k(e.z), pen = this.pen(e.z, e.x, {weight: e.weight}), v = this.view.zoom; g.save(); this.base(g); g.translate(this.X(e.x, e.z), this.Y(e.y, e.z)); g.scale(k, k); pen.px = k * v; if (e.person) this.behind(e, pen);
        const run = () => e.flip && !e.person ? pen.flip(() => e.fn(pen)) : e.fn(pen), hw = e.halo != null ? e.halo : e.person && !e.crowd ? (L.halo || 0) : 0; if (hw) pen.halo(hw, e.haloCol || L.edge || this.paper, run); run(); g.restore();
        if (e.person) this.people.push(Object.assign(e.person, this.boxOf(e)));
      }
      for (const l of this.lamps) if (l.glow !== 0) this.glow(l.x, l.y || 1, l.z || 0, (l.r || 4) * .55, l.col || '#ffd9a0', .34 * (l.a == null ? 1 : l.a), 1);
      if (o.over) o.over(this); if (this.grain && !o.clean) this.finish(o.edge);
    }
    glow(x, y, z, r, col, a, flat = 1) { if (T.dry) return; const g = this.g, c = this.at(x, y, z), R = r * this.k(z); g.save(); g.globalCompositeOperation = 'screen'; g.translate(c[0], c[1]); g.scale(1, flat); const q = g.createRadialGradient(0, 0, 0, 0, 0, R); q.addColorStop(0, css(col, a)); q.addColorStop(.35, css(col, a * .45)); q.addColorStop(1, css(col, 0)); g.fillStyle = q; g.fillRect(-R, -R, 2 * R, 2 * R); g.restore(); }
    // the sheet it is all drawn on: a little tooth, the same everywhere, so ink, wash and pictures share one surface
    finish() { const g = this.g; g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'soft-light'; g.globalAlpha = .16 * this.grain; g.fillStyle = g.createPattern(this.tooth, 'repeat'); g.fillRect(0, 0, this.W, this.H); g.restore(); }
    // ---- what a check reads (scripts/toon_qa.py, Toon.frame()): where everyone is, what they stand on, and what is behind them, asked before they are drawn
    frame() {
      const v = this.view, S = (x, y) => [v.zoom * (x - this.W / 2 - v.x) + this.W / 2, v.zoom * (y - this.H / 2 - v.y) + this.H / 2], n = (p) => p.map((q) => Math.round(q * 10) / 10);
      const people = this.people.map((r) => { const J = r.J, f = r.flip ? -1 : 1, xs = [r.head[0] - r.headR * 1.5, r.head[0] + r.headR * 1.5, ...r.hands.map((q) => q[0]), ...r.elbows.map((q) => q[0]), ...r.feet.map((q) => q[0])], ys = [r.head[1] - r.headR * 1.9, ...r.hands.map((q) => q[1]), ...r.feet.map((q) => q[1])];
        const pr = r.props || {}, sh = ['l', 'r'].find((k) => pr[k] && T.ARMED[typeof pr[k] === 'string' ? pr[k] : pr[k].kind]), plain = sh && J.p && J.p.back < .5 && (J.p.prof > .42 || (J.p.prof < .3 && Math.abs(J.p.yaw) < .4));      // half turned, either reading is right
         return {id: r.id, shieldRight: plain ? T.rightHand(J.p, r.flip) === sh : null, key: r.key, x: r.x, z: r.z, y: r.y, on: r.on, flip: r.flip, tall: r.tall, crowd: r.crowd, head: n(r.head), headR: r.headR, hands: r.hands.map(n), feet: r.feet.map(n), step: [J.fl, J.fr].map((q) => r.x + f * q[0] * r.tall), lift: r.lift, over: r.over, joints: r.crowd ? [] : T.anatomy(J, r.y > .02 || !!r.on), px: r.px, box: n([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]), pose: [J.head, J.hl, J.hr, J.fl, J.fr, J.hip].flat().map((q) => Math.round(q * 1e4) / 1e4), face: J.p ? [J.p.squeeze, J.p.open, J.p.smile, J.p.brow, J.p.yaw, J.p.pitch, J.p.eye].map((q) => Math.round(q * 1e3) / 1e3) : [], bg: r.bg || null, halo: !!(r.halo != null ? r.halo : this.L.halo)}; });
      const beasts = this.beasts.map((b) => { const k = this.k(b.z), c = S(this.X(b.x, b.z), this.Y(b.y, b.z)), H = b.h * k * v.zoom; return {kind: b.kind, id: b.id, z: b.z, h: b.h, falls: b.falls, box: n([c[0] - H * 1.05, c[1] - H * 1.9, c[0] + H * 1.25, c[1]])}; });
      return {t: this.t, W: this.W, H: this.H, people, beasts, floors: this.floors, waters: this.waters, labels: this.labels, notes: this.notes.map((q) => ({kind: q.kind, box: n(q.box)})), year: T.year == null ? null : T.year, late: T.late ? T.late(T.year, T.where) : []};
    }
    boxOf(e) { const r = e.person, J = r.J, h = r.h / this.view.zoom, v = this.view, f = e.flip ? -1 : 1, X = this.X(e.x, e.z), Y = this.Y(e.y, e.z), S = (p) => { const x = X + f * p[0] * h, y = Y + p[1] * h; return [v.zoom * (x - this.W / 2 - v.x) + this.W / 2, v.zoom * (y - this.H / 2 - v.y) + this.H / 2]; }; return {head: S(J.head), headR: J.R * r.h, hands: [S(J.hl), S(J.hr)], elbows: [S(J.el), S(J.er)], feet: [S(J.fl), S(J.fr)], lift: J.p ? [-J.p.fl[1], -J.p.fr[1]] : [0, 0], over: J.over, px: r.h, flip: !!e.flip, halo: e.halo, crowd: !!e.crowd, z: e.z, y: e.y || 0, bg: r.bg}; }
    behind(e, pen) { if (!this.report || e.crowd) return; const g = this.g, m = g.getTransform(), h = (e.tallness || 1.7) * pen.px, x0 = m.e, y0 = m.f, w = h * .30, X = clamp(x0 - w / 2, 0, this.W - 2) | 0, Y = clamp(y0 - h, 0, this.H - 2) | 0, wd = Math.max(1, Math.min(this.W - X, w | 0)), hd = Math.max(1, Math.min(this.H - Y, h * .55 | 0)), d = g.getImageData(X, Y, wd, hd).data; let s = 0, s2 = 0, n = 0; for (let i = 0; i < d.length; i += 4 * 7) { const l = (.2126 * d[i] + .7152 * d[i + 1] + .0722 * d[i + 2]) / 255; s += l; s2 += l * l; n++; } e.person.bg = [s / n, Math.sqrt(Math.max(0, s2 / n - (s / n) * (s / n)))]; }
  }
  const uid = (who) => (who.id || '') + '#' + (who.sig || '');      // the same person from frame to frame, even when the page makes them anew in every seek
  const unit = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l]; };
  Stage.mix = (a, b, u) => { const o = {}, D = {x: 0, z: 0, at: .95, y: .50, eye: 1.15, tall: .45, lens: 1.6}; for (const k in D) { const p = a[k] == null ? D[k] : a[k], q = b[k] == null ? D[k] : b[k]; o[k] = k === 'tall' || k === 'lens' ? Math.exp(lerp(Math.log(p), Math.log(q), u)) : lerp(p, q, u); } return o; };

  // ---------------------------------------------------------------- four legs. Unit = the height at the shoulder; it faces right
  const BEASTS = {
    horse: {h: 1.45, col: '#8a5a3a', mane: '#33231c', bl: 1, bd: 1, neck: [.80, -1.44], neckW: [.40, .21], head: [.36, .30, .15], ears: 1, tail: 'hair', leg: .085, hoof: '#33231c', sit: [-.02, -.98]},
    donkey: {h: 1.1, col: '#9a938c', mane: '#4a4440', bl: .96, bd: 1.06, neck: [.76, -1.34], neckW: [.38, .22], head: [.36, .32, .17], ears: 2.1, tail: 'tuft', leg: .080, hoof: '#33302e', muzzle: '#e6dfd2', sit: [-.05, -1]},
    ox: {h: 1.35, col: '#7d5a42', mane: null, bl: 1.10, bd: 1.32, dip: -.05, neck: [.80, -.96], neckW: [.62, .46], head: [.30, .38, .25], horns: 1, ears: .8, tail: 'tuft', leg: .115, hoof: '#33231c', muzzle: '#cdb09a', sit: [-.05, -1.04]},
    cow: {h: 1.35, col: '#f3ede0', mane: null, bl: 1.10, bd: 1.32, dip: -.03, neck: [.80, -.98], neckW: [.58, .42], head: [.30, .38, .24], horns: .6, ears: .9, tail: 'tuft', leg: .105, hoof: '#33302e', muzzle: '#e6b3a6', patch: '#3a3431', sit: [-.05, -1.02]},
    pig: {h: .7, col: '#e8a99c', mane: null, bl: 1.12, bd: 1.42, dip: -.08, neck: [.58, -.86], neckW: [.62, .52], head: [.34, .22, .28], ears: 1.1, snout: 1, tail: 'curl', leg: .110, hoof: '#8a5a50', sit: [0, -1]},
    goat: {h: .75, col: '#d9cbb4', mane: null, bl: .90, bd: 1.04, neck: [.68, -1.26], neckW: [.34, .20], head: [.30, .32, .16], horns: 1, ears: .9, goatee: 1, tail: 'up', leg: .070, hoof: '#3a3431', sit: [0, -1]},
    elephant: {h: 2.7, gaits: ['walk', 'amble'], col: '#8f8b92', mane: null, bl: .92, bd: 1.32, dip: -.13, neck: [.64, -1.10], neckW: [.60, .50], head: [.20, .62, .30], trunk: 1, tail: 'tuft', leg: .175, pad: 1, hoof: '#8f8b92', sit: [.27, -1.20]},
    camel: {h: 1.9, col: '#c79a63', mane: '#8a6238', bl: .92, bd: .96, neck: [.92, -1.32], neckW: [.30, .17], head: [.30, .10, .13], ears: .6, hump: 1, tail: 'tuft', leg: .070, hoof: '#8a6238', sit: [-.05, -1.18]},
    dog: {h: .55, col: '#b98a55', mane: null, bl: .96, bd: .94, neck: [.62, -1.24], neckW: [.40, .34], head: [.34, .12, .25], ears: 1.6, floppy: 1, tail: 'up', leg: .115, hoof: '#a87a48', sit: [0, -1]},
    wolf: {h: .75, col: '#7d7f86', mane: null, bl: 1.04, bd: .94, neck: [.72, -1.12], neckW: [.46, .32], head: [.38, .16, .22], ears: 1.3, tail: 'brush', leg: .095, hoof: '#6b6d74', sit: [0, -1]},
    lion: {h: 1.05, col: '#d9a75a', mane: '#8a5230', bl: 1.10, bd: .98, neck: [.66, -1.12], neckW: [.46, .36], head: [.26, .14, .27], ears: .9, ruff: 1, tail: 'tuft', leg: .115, hoof: '#c9964a', sit: [0, -1]},
    deer: {h: 1.1, col: '#a9744a', mane: null, bl: .92, bd: .86, neck: [.76, -1.48], neckW: [.28, .15], head: [.30, .28, .12], ears: 1, antlers: 1, tail: 'tuft', leg: .060, hoof: '#33231c', sit: [0, -1]},
    sheep: {h: .75, col: '#efe9da', mane: null, bl: .96, bd: 1.25, neck: [.62, -1.04], neckW: [.40, .28], head: [.26, .42, .15], ears: .7, wool: 1, faceCol: '#3a3431', tail: 'tuft', leg: .075, hoof: '#3a3431', sit: [0, -1]},
  };
  // amble: a walk made fast, as an elephant does it: never all four feet off the ground, about 24 km/h at most (Hutchinson et al., Nature 422:493, 2003)
  const FOURS = {stand: null, walk: {ph: [0, .25, .5, .75], duty: .63, stride: .56, lift: .12, bob: .012, rock: .010, step: .95}, amble: {ph: [0, .25, .5, .75], duty: .40, stride: .54, lift: .12, bob: .014, rock: .012, step: .50}, trot: {ph: [0, .5, .5, 0], duty: .48, stride: .62, lift: .20, bob: .035, rock: .010, step: .66}, gallop: {ph: [0, .10, .46, .58], duty: .30, stride: .86, lift: .30, bob: .060, rock: .085, step: .46}};
  const canGo = (kind, n) => { const q = (BEASTS[kind] || {}).gaits; if (q && FOURS[n] && !q.includes(n)) throw new Error('Toon: ' + kind + ' does not ' + n + '; it can ' + q.join(' ')); };
  // perf(t) -> {gait, phase, w: how much, rear: 0..1, down: head lowered 0..1, x}; o: {col, h, saddle: colour, reins, armour, rider(pen)}
  function beast(pen, kind, perf, t, o = {}) {
    const B = Object.assign({}, BEASTS[kind], o.look), f = typeof perf === 'function' ? perf : () => perf || {}; if (!BEASTS[kind]) throw new Error('Toon: no beast "' + kind + '"; there are ' + Object.keys(BEASTS).join(' '));
    const s = Object.assign({gait: 'walk', phase: 0, w: 0, rear: 0, down: 0}, f(t)), G = FOURS[s.gait]; if (G === undefined) throw new Error('Toon: no four-legged gait "' + s.gait + '"; there are ' + Object.keys(FOURS).join(' ')); canGo(kind, s.gait); const w = G ? s.w : 0, c = s.phase - Math.floor(s.phase), H = o.h || B.h;
    pen.at(0, 0, H, 0, () => {
      const px = pen.px; pen.s = 1; pen.K = Math.pow(560 / px, .45) * .92; pen.fine = px > 90; const col = o.col || B.col, mane = o.mane || B.mane, bob = G ? w * G.bob * Math.sin(c * TAU * (s.gait === 'gallop' ? 1 : 2)) : .004 * Math.sin(t * 2.1), a = -.95 * s.rear + (G ? w * G.rock * Math.sin(c * TAU + 1.2) : 0), hip = [-.40 * B.bl, -.70], piv = add(hip, [0, bob]);
      const R = (p) => add(piv, rot(sub([p[0] * B.bl, p[1]], hip), a)), foot = (ph) => { if (!G) return [0, 0]; ph -= Math.floor(ph); if (ph < G.duty) return [lerp(G.stride / 2, -G.stride / 2, ph / G.duty) * w, 0]; const u = (ph - G.duty) / (1 - G.duty); return [lerp(-G.stride / 2, G.stride / 2, smooth(u)) * w, -G.lift * Math.sin(u * Math.PI) * w]; };
      const leg = (j, i, far) => { const front = i >= 2, q = G ? foot(c + G.ph[i]) : [0, 0], root = R(j), base = [j[0] * B.bl + (front ? .02 : -.05) + (far ? .05 : 0), -.05]; let ft = add(base, q); if (front && s.rear > .02) ft = mix(ft, add(root, rot([.26, .20 + (far ? .10 : 0)], a * .3)), smooth(s.rear)); const L = Math.abs(j[1]) - .05, [kn, f2] = T.ik(root, ft, L * .50, L * .54, front ? -.55 : .75), W = B.leg;
        pen.shape([pen.tube([root, kn, f2], (u) => lerp(W * (front ? 1.7 : 2.3), W * .80, Math.min(1, u * 1.5)), {r: .10})], {fill: far ? times(col, '#a79fb0') : col, ink: .0118, depth: .014, shade: far ? 0 : 1}); const lift = clamp(-q[1] * 4); if (B.pad) { for (const e of [-.05, 0, .05]) pen.line([add(f2, [e - .015, .035]), add(f2, [e, .012]), add(f2, [e + .015, .035])], {w: .007, even: 1, r: .01}); } else pen.shape(pen.tube([add(f2, [0, -.012]), add(f2, rot([.028, .040], lift * .9))], (u) => W * lerp(.86, 1.18, u), {r: .01}), {fill: B.hoof, ink: .009, depth: .006}); };
      if (B.tail === 'curl') { const r = R([-.62, -.84]), q = []; for (let i = 0; i <= 16; i++) { const e = i / 16 * 7.5; q.push(add(r, [-.02 - i * .008 + .035 * Math.sin(e), -.02 - .035 * Math.cos(e)])); } pen.line(q, {w: .046, w1: .034, even: 1, r: .02}); pen.line(q, {w: .026, w1: .014, even: 1, r: .02, col: times(col, '#efd6d2')}); }
      if (B.tail === 'brush') { const r = R([-.58, -.88]); pen.shape(pen.tube([r, add(r, [-.16, .10]), add(r, [-.20 + .03 * Math.sin(t * 2), .40])], (u) => .07 + .11 * Math.sin(u * 2.6), {curve: 1}), {fill: col, ink: .0110}); }
      if (B.tail === 'hair' || B.tail === 'tuft') { const r = R([-.60, -.90]), sw = .05 * Math.sin(t * 2.3) + (G ? w * .05 * Math.sin(c * TAU) : 0), back = G ? w * (s.gait === 'gallop' ? .42 : .14) : 0; if (B.tail === 'hair') pen.shape(pen.tube([r, add(r, [-.13 - back * .7, .10 - back * .1]), add(r, [-.14 - back + sw, .56 - back * .75])], (u) => .055 + .10 * Math.sin(u * 2.7), {curve: 1}), {fill: mane, ink: .0105}); else { pen.cord([r, add(r, [-.08 - back * .4, .15]), add(r, [-.07 + sw, .42])], B.pad ? .050 : .036, B.pad ? .026 : .020, {fill: col}); if (pen.fine) pen.shape(pen.oval(r[0] - .07 + sw, r[1] + .46, .035, .06, 0, 10), {fill: mane || times(col, '#6b5b58'), ink: .008, smooth: 1}); } }
      if (B.tail === 'up') { const r = R([-.58, -.88]); pen.cord([r, add(r, [-.18, -.10]), add(r, [-.20 + .06 * Math.sin(t * 14), -.34])], .082, .038, {fill: col}); }
      leg([-.42, -.66], 1, 1); leg([.36, -.64], 3, 1);
      const bd = B.bd, top = -1.0, body = [[.30, top], [0, top + (B.dip == null ? .045 : B.dip)], [-.36, top + .005], [-.60, -.86], [-.62, -.68], [-.42, -.56 + (1 - bd) * -.1], [-.05, -.50 * (2 - bd)], [.32, -.52 * (2 - bd)], [.54, -.64], [.56, -.82], [.46, -.96]].map(R), poll = add(R([.48, -.94]), rot(mix(sub(B.neck, [.48, -.94]), [.46, .10], s.down), a * .85)), nb = R([.38, -.82]);
      const neck = pen.tube([nb, add(mix(nb, poll, .55), rot([-.03, -.03], a)), poll], (u) => lerp(B.neckW[0], B.neckW[1], u), {curve: 1}), parts = [T.curve(body, 6, true), neck]; if (B.hump) parts.push(T.curve([[-.40, -.94], [-.26, -1.20], [-.10, -1.32], [.06, -1.20], [.20, -.94]].map(R), 6));
      if (B.wool) { for (let i = 0; i < 15; i++) { const e = i / 15 * TAU; parts.push(pen.oval(...R([Math.cos(e) * .58, -.76 + Math.sin(e) * .25]), .12, .11, 0, 14)); } }
      if (mane && !B.hump) { const n = [], m = 7; for (let i = 0; i <= m; i++) { const u = i / m, p = mix(add(nb, rot([-.10, -.16], a)), add(poll, rot([-.02, -.10], a)), u), lift = (.055 + .05 * Math.sin(u * 3)) * (1 + (G ? w * .6 : 0)); n.push(add(p, rot([-lift * 1.5 - .02 * Math.sin(t * 6 + i), -.01 + .02 * (i % 2)], a))); } pen.shape([...n, add(poll, [.03, .02]), nb], {fill: mane, ink: .0105, r: .03}); }
      pen.shape(parts, {fill: col, ink: .0125, depth: .045}); if (B.patch) pen.inside(parts, () => { for (const [x, y, u, v] of [[-.34, -.92, .22, .17], [.16, -.66, .20, .16], [.58, -.98, .13, .15]]) pen.shape(pen.oval(...R([x, y]), u, v, .3, 9), {fill: B.patch, ink: 0, smooth: 1, shade: 0}); });
      if (o.saddle && pen.fine !== undefined) { const q = [[.20, -1.02], [-.24, -1.0], [-.27, -.64], [.21, -.64]].map(R); pen.shape(q, {fill: o.saddle, ink: .010, r: .03}); pen.line([[.18, -.67], [-.24, -.67]].map(R), {w: .022, even: 1, col: o.saddleTrim || '#d9b45b'}); pen.shape(pen.tube([[.18, -1.06], [-.02, -1.0], [-.24, -1.09]].map(R), .075, {curve: 1}), {fill: '#5b3a28', ink: .010}); }
      if (o.howdah) { const q = [[.26, -1.10], [-.36, -1.10], [-.40, -1.46], [.30, -1.46]].map(R); pen.shape(q, {fill: o.howdah, ink: .0115, r: .01}); pen.line([[.27, -1.24], [-.37, -1.24]].map(R), {w: .010}); }
      const [hl, hd, hw] = B.head, ha = Math.atan2(hd, hl) + a * .7 + s.down * .55 + (B.trunk ? 0 : .10), at = (x, y) => add(poll, rot([x, y], ha)), HL = Math.hypot(hl, hd), fc = B.faceCol || col;
      if (B.trunk) { const sw = .06 * Math.sin(t * 1.7); pen.shape(pen.tube([add(poll, [.16, .20]), add(poll, [.40, .52]), add(poll, [.40 + sw, .82]), add(poll, [.52 + sw, .96])], (u) => lerp(.26, .09, Math.min(1, u * 1.25)), {curve: 1}), {fill: col, ink: .0125, depth: .02}); pen.shape(pen.oval(poll[0] + .10, poll[1] + .10, .27, .30, 0, 16), {fill: col, ink: .0125, smooth: 1, depth: .03}); pen.cord([add(poll, [.20, .34]), add(poll, [.40, .48]), add(poll, [.60, .37])], .050, .012, {fill: '#f7f1df'}); pen.shape([[-.10, -.16], [-.30, -.14], [-.42, .12], [-.30, .40], [-.10, .42], [.02, .18]].map((p) => add(poll, add(p, [.02 * Math.sin(t * 3), 0]))), {fill: times(col, '#ece6ec'), ink: .0115, r: .10}); pen.dot(poll[0] + .20, poll[1] + .04, .020); }
      else {
        if (B.ruff) { const c0 = at(HL * .18, 0), q = []; for (let i = 0; i < 26; i++) { const e = i / 26 * TAU, k = (i % 2 ? .40 : .34) + .012 * Math.sin(t * 3 + i); q.push(add(c0, [Math.cos(e) * k, Math.sin(e) * k])); } pen.shape(q, {fill: mane, ink: .0115, r: .04, depth: .03}); }
        if (!B.floppy) for (const k of B.ears ? [1, 0] : []) pen.shape([at(-.05 + k * .06, -hw * .42), at(-.02 + k * .06, -hw * .42 - .13 * B.ears), at(.05 + k * .06, -hw * .40)], {fill: k ? times(fc, '#b9b0bd') : fc, ink: .009, r: .008});
        if (B.horns) for (const k of [1, 0]) { const n = B.horns, b = at(.03 + k * .07, -hw * .44); pen.shape(pen.tube([b, add(b, [.01 + k * .03, -.14 * n]), add(b, [.10 * n + k * .03, -.25 * n])], (u) => lerp(.050, .010, u), {r: .1}), {fill: '#efe6cf', ink: .009, depth: .008}); } if (B.antlers) for (const k of [1, 0]) { const b = at(.0 + k * .06, -hw * .4); pen.line([b, add(b, [-.06, -.18]), add(b, [.02 + k * .05, -.38])], {w: .020, w1: .008, r: .06, col: '#7b5635'}); pen.line([add(b, [-.05, -.17]), add(b, [.08, -.26])], {w: .014, w1: .007, col: '#7b5635'}); }
        const hs = [at(-.06, -hw * .55), at(HL * .55, -hw * .50), at(HL * .98, -hw * .36), at(HL * 1.02, hw * .30), at(HL * .62, hw * .44), at(HL * .20, hw * .78), at(-.06, hw * .60)]; pen.shape(hs, {fill: fc, ink: .0118, r: .055, depth: .02}); if (B.muzzle) pen.inside(hs, () => { const c0 = at(HL * .94, -hw * .02); pen.shape(pen.oval(c0[0], c0[1], hw * .52, hw * .44, ha, 14), {fill: B.muzzle, ink: .007, smooth: 1, shade: 0}); }, {r: .055}); if (B.snout) { const c0 = at(HL * 1.02, -hw * .02); pen.shape(pen.oval(c0[0], c0[1], .055, .095, ha, 14), {fill: times(col, '#f0d6d2'), ink: .010, smooth: 1, shade: 0}); for (const k of [-1, 1]) { const q = at(HL * 1.02, -hw * .02 + k * .035); pen.dot(q[0], q[1], .011); } } if (B.goatee) { const c0 = at(HL * .66, hw * .40); pen.shape([c0, add(c0, [.02, .17]), add(c0, [.08, .01])], {fill: col, ink: .009, r: .01}); } if (B.floppy) { const c0 = at(.02, -hw * .42); pen.shape([c0, add(c0, [-.10, .06]), add(c0, [-.10, .27]), add(c0, [.01, .27]), add(c0, [.05, .08])], {fill: times(col, '#c9b3b0'), ink: .010, r: .05, depth: .015}); } const e = at(HL * .26, -hw * .16); pen.dot(e[0], e[1], .019 * (kind === 'dog' ? 1.6 : 1), B.faceCol ? '#f4efe4' : null); const nose = kind === 'dog' || kind === 'wolf' || kind === 'lion', n = at(HL * (nose ? .99 : .93), -hw * (nose ? .28 : .06)); if (!B.snout) pen.dot(n[0], n[1], nose ? .034 : .011); if (mane && !B.hump && pen.fine) pen.shape([at(-.05, -hw * .52), at(.06, -hw * .72), at(.17, -hw * .40), at(.05, -hw * .30)], {fill: mane, ink: .008, r: .02});
        if (o.reins !== 0 && o.saddle) { const c0 = '#4a2c1e', m = at(HL * .80, hw * .30), nose = at(HL * .70, -hw * .48), ck = at(HL * .10, hw * .10), hand = o.rein || (o.rider && o.rider.hand ? add(R(B.sit), o.rider.hand(H, t)) : R([.17, -1.17])); pen.line([nose, m], {w: .013, even: 1, col: c0}); pen.line([m, ck], {w: .012, even: 1, col: c0}); pen.line([m, add(mix(m, hand, .5), [0, .07]), hand], {w: .0095, even: 1, r: .1, col: c0}); }
      }
      leg([-.42, -.68], 0, 0); if (o.rider) { const st = R(B.sit); pen.at(st[0], st[1], 1, a * .55, () => o.rider(pen, H, t)); } leg([.36, -.66], 2, 0);
    });
  }
  // a rider for beast(): o.rider = Toon.rider(who, perf, {props}) — seated, the near leg down the flank; the beast's own time moves it
  const rider = (who, perf, t0, o0) => { const own = typeof t0 === 'number', o = o0 || (own ? {} : t0) || {}, f = typeof perf === 'function' ? perf : () => T.P(perf), seat = (q) => { const p = Object.assign({}, f(q)); p.hy += who.b.leg * .985 + .012; p.fl = [.060, .175]; p.fr = [.075, .185]; p.kl = p.kr = -1; p.astride = 1; if (Math.abs(p.yaw) < .05) p.yaw = .75; return p; };
    const fn = (pen, H, t) => pen.at(0, 0, (who.tall || 1.7) / H, 0, () => { pen.s = 1; pen.K = Math.pow(620 / pen.px, .45); pen.fine = pen.px > 105; T.figure(pen, who, seat, own ? t0 : t, o); }); fn.hand = (H, t) => mul(T.skeleton(seat(own ? t0 : t), who.b).hl, (who.tall || 1.7) / H); return fn; };
  const paces = (name) => { const G = FOURS[name]; return G.stride / G.duty; };            // shoulder-heights per cycle
  // like Toon.go for four legs: goBeast({kind, gait, x0, x1, t0}) -> {x(t), perf(t), t1}
  const goBeast = (o) => { T.need(o, 'goBeast', 'x0', 'x1', 't0'); const n = o.gait || ((BEASTS[o.kind || 'horse'] || {}).gaits || ['trot']).slice(-1)[0], G = FOURS[n]; if (!G) throw new Error('Toon: goBeast needs a gait: walk trot gallop, amble for an elephant'); canGo(o.kind || 'horse', n); const H = o.h || BEASTS[o.kind || 'horse'].h, per = paces(n) * H, D = Math.abs(o.x1 - o.x0), d = Math.sign(o.x1 - o.x0) || 1, v = per / G.step, e0 = o.keep ? 0 : Math.min(G.step, D / v), t1 = o.t1 == null ? o.t0 + D / v + e0 : o.t1, T0 = t1 - o.t0, e = o.keep ? 0 : Math.min(G.step, T0 / 2), V = D / (T0 - e);
    const x = (t) => { const q = clamp(t - o.t0, 0, T0); return o.x0 + d * V * (q < e ? q * q / (2 * e) : q <= T0 - e ? q - e / 2 : T0 - e - (T0 - q) * (T0 - q) / (2 * e)); };      // keep: already moving when we first see it
    return {t1, dir: d, x, perf: (t) => Object.assign({gait: n, phase: Math.abs(x(t) - o.x0) / per, w: o.keep ? 1 : T.on(t, o.t0, e) * (1 - T.on(t, t1 - e, e))}, o.pose)}; };
  T.frame = () => T.stage ? T.stage.frame() : null;      // the frame just drawn, as data; Toon.dry = true: seek() then works out where everyone is and draws nothing
  Object.assign(T, {LIGHT, Stage, BEASTS, FOURS, beast, rider, goBeast, unit});
})(typeof window !== 'undefined' ? window : globalThis);
