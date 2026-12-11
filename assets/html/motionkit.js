/* motionkit.js — DATA, MAPS AND TEXTURE moves for a narrated film, in explainer.js's house style: each move is a PURE
 * function of the film's time t (seconds) and its options, returning numbers and SVG path data that the page draws in
 * the FILM's look (no colour, font or size baked in). The same t is always the same picture, in any order of seeks.
 * It wraps two vendored libraries, used ONLY for their pure maths: D3 7.9.2 (assets/html/d3/: scales and nice ticks,
 * d3-shape curves, d3-geo) and simplex-noise 4.0.3 (assets/html/simplex-noise/, seeded). NEVER d3-transition,
 * d3-timer, d3.select(...).transition() or anything else that runs on the browser's clock; never Math.random.
 * references/explainer-moves.md ("Data, maps, texture") is the catalogue; examples/motion_kit_gallery.html runs each.
 *
 *   chart(t, o)   bars rising to their values ON the words that say them, or a line (and its area) drawing on, over
 *                 d3's nice ticks; the line is curveMonotoneX (never overshoots a data point between two)
 *   trace(t, o)   a recorder: traces (a seismogram, an ECG, a sound wave) written by a pen at constant speed, each
 *                 mark (an arrival, a beat) named once the pen has passed it
 *   globe(t, o)   an orthographic globe (clipAngle 90) turning to a place, graticule, land, great-circle arcs drawn on
 *                 (d3.geoInterpolate), a ring band (MotionKit.band) and points with their visibility
 *   ease(u)       the film ease: constant acceleration for 30 % of the move, then constant DECELERATION to rest (two
 *                 exact quadratics; GSAP's 'film' CustomEase in gsapseek.js is the same curve)
 *   helpers       land(geojson) (rewound once for d3-geo), band(center, r0, r1) (area-checked), rng(seed) (mulberry32),
 *                 noise(seed) -> Promise<field(x, y, px)> (simplex, seeded, nothing finer than MIN_PX)
 *
 * Usage: <script src="d3/d3.min.js"></script><script src="motionkit.js"></script> (copy d3/ and simplex-noise/ next
 *        to it), then in filmReady: K.land = MotionKit.land(await (await fetch('land.geojson')).json());
 *        const field = await MotionKit.noise(23); and inside window.seek(t): const g = MotionKit.globe(t, {...});
 *        globeSea.setAttribute('d', g.sphere); ... The noise module is ESM: a dynamic import, which a file:// page
 *        refuses — serve over http (film_frames.py does). ease and rng need no library.
 */
(function (root) {
  'use strict';
  var node = typeof module !== 'undefined' && module.exports;
  var d3 = node ? require('./d3/d3.min.js') : root.d3;
  var BASE = node ? null : (document.currentScript && document.currentScript.src) || root.location.href;
  var F = 1 / 30, MIN_PX = 60, DEG = Math.PI / 180;
  function clamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
  function seg(t, a, b) { return b <= a ? (t >= a ? 1 : 0) : clamp01((t - a) / (b - a)); }
  function need(who) { if (!d3) throw new Error('MotionKit.' + who + ': load d3/d3.min.js before motionkit.js'); }
  function req(o, keys, who) {
    if (!o) throw new Error('MotionKit.' + who + ': options are required');
    keys.forEach(function (k) { if (o[k] == null) throw new Error('MotionKit.' + who + ': "' + k + '" is required'); });
  }
  function ascending(times, who) {
    for (var i = 1; i < times.length; i++) if (!(times[i] > times[i - 1])) throw new Error('MotionKit.' + who + ': times must rise (' + times.join(', ') + ')');
  }
  function r1(v) { return Math.round(v * 10) / 10; }

  // ---- ease: the film's landing -----------------------------------------------------------------------------------
  // velocity rises linearly to a peak at 30 % and falls LINEARLY to zero: the landing spends ~2 frames under a pixel a
  // frame. A cubic-out tail crawled under 0.9 px a frame for ~15 frames as a globe landed and picture_glide_qa read
  // 24 % shimmer (motion-kit gallery, 2026-12-11). Same family as Promo.land(0.3).
  function ease(u) { u = clamp01(u); return u < 0.3 ? u * u / 0.3 : 1 - (1 - u) * (1 - u) / 0.7; }

  // ---- a path measured by length (d3 emits beziers; sampled to a polyline, so a head can ride it) -----------------
  function measured(gen, data) {
    var pts = [], cur = null;
    gen.context({
      moveTo: function (x, y) { cur = [x, y]; pts.push(cur); },
      lineTo: function (x, y) { cur = [x, y]; pts.push(cur); },
      bezierCurveTo: function (a, b, c, d, x, y) {
        var p = cur;
        for (var k = 1; k <= 24; k++) {
          var s = k / 24, m = 1 - s;
          pts.push([m * m * m * p[0] + 3 * m * m * s * a + 3 * m * s * s * c + s * s * s * x,
                    m * m * m * p[1] + 3 * m * m * s * b + 3 * m * s * s * d + s * s * s * y]);
        }
        cur = [x, y];
      },
      closePath: function () {}
    })(data);
    gen.context(null);
    var cum = [0];
    for (var i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    var L = cum[cum.length - 1];
    function at(u) {
      var s = clamp01(u) * L, i = d3.bisectLeft(cum, s);
      if (i <= 0) return { x: pts[0][0], y: pts[0][1] };
      var f = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1), p = pts[i - 1], q = pts[i];
      return { x: p[0] + (q[0] - p[0]) * f, y: p[1] + (q[1] - p[1]) * f };
    }
    return { d: gen(data), length: L, at: at };
  }

  // ---- chart ------------------------------------------------------------------------------------------------------
  // o: {values (required), box {x, y, w, h} (required, the plot area in px), kind ('bars' | 'line'), labels (one per
  //   value), ticks (5), top (the axis' top value; default max * 1.08, then niced), decimals (0);
  //   bars: times [word start per value] (required), d (0.6 s: the rise, ending ON the word), padding (0.42);
  //   line: at (required), d (2.4 s: the draw-on), ramp (60 px: a point's label fades in as the head passes)}
  // -> {ticks [{value, y, text}], base (y of 0), bars [{x, w, cx, y, h, value, text, label, show, landed}]}
  //  | {ticks, base, line (d; give the path pathLength="1", stroke-dasharray "1 1", dashoffset 1 - draw),
  //     area (d; clip it at clip px), draw, clip, head {x, y, on}, points [{x, y, value, text, reached}]}
  // Lay the axis out ONCE from the ticks (they do not change with t); a value never passes the number it is said as.
  function chart(t, o) {
    need('chart'); req(o, ['values', 'box'], 'chart');
    var v = o.values, b = o.box, n = v.length, dec = o.decimals || 0, kind = o.kind || 'bars';
    var y = d3.scaleLinear([0, o.top == null ? d3.max(v) * 1.08 : o.top], [b.y + b.h, b.y]).nice();
    var fmt = y.tickFormat(o.ticks || 5);
    var ticks = y.ticks(o.ticks || 5).map(function (k) { return { value: k, y: y(k), text: fmt(k) }; });
    var lab = function (i) { return o.labels ? o.labels[i] : String(i); };
    if (kind === 'bars') {
      req(o, ['times'], 'chart');
      if (o.times.length !== n) throw new Error('MotionKit.chart: one time per value (' + o.times.length + ' for ' + n + ')');
      ascending(o.times, 'chart');
      var x = d3.scaleBand(d3.range(n), [b.x, b.x + b.w]).paddingInner(o.padding == null ? 0.42 : o.padding).paddingOuter(0.25);
      var d = o.d == null ? 0.6 : o.d;
      return { ticks: ticks, base: y(0), bars: v.map(function (val, i) {
        var s = o.times[i], u = ease(seg(t, s - d, s)), cur = val * u, top = y(cur);
        return { x: x(i), w: x.bandwidth(), cx: x(i) + x.bandwidth() / 2, y: top, h: y(0) - top, value: cur,
                 text: cur.toFixed(dec), label: lab(i), show: seg(t, s - d, s - d + 5 * F), landed: t >= s };
      }) };
    }
    if (kind !== 'line') throw new Error('MotionKit.chart: kind is "bars" or "line", not ' + kind);
    req(o, ['at'], 'chart');
    var X = d3.scaleLinear([0, n - 1], [b.x, b.x + b.w]), idx = d3.range(n);
    var line = measured(d3.line(function (i) { return X(i); }, function (i) { return y(v[i]); }).curve(d3.curveMonotoneX), idx);
    var area = d3.area(function (i) { return X(i); }, y(0), function (i) { return y(v[i]); }).curve(d3.curveMonotoneX)(idx);
    var u = ease(seg(t, o.at, o.at + (o.d == null ? 2.4 : o.d))), h = line.at(u), ramp = o.ramp || 60;
    return { ticks: ticks, base: y(0), line: line.d, area: area, draw: u, clip: h.x,
             head: { x: h.x, y: h.y, on: u > 0 && u < 1 ? 1 : 0 },
             points: v.map(function (val, i) { return { x: X(i), y: y(val), value: val, text: val.toFixed(dec), label: lab(i),
                                                         reached: clamp01((h.x - X(i) + 2) / ramp) }; }) };
  }

  // ---- trace: a recorder ------------------------------------------------------------------------------------------
  // o: {series [[samples], ...] (required, evenly spaced over span), span [s0, s1] (required, the data's time, s),
  //   box {x, y, w, h} (required), at (required), d (required: the pen's run, s), range ([-1, 1]: the value axis),
  //   marks [data times] (an arrival, a beat), ticks (6), ramp (40 px)}
  // -> {paths [d per series], pen {x, on}, clip (px: clip every trace at x <= clip), ticks [{value, x}],
  //     marks [{x, opacity}]}
  // The pen moves at CONSTANT speed (a flow: the record IS time), so its speed reads as the data's own clock.
  function trace(t, o) {
    need('trace'); req(o, ['series', 'span', 'box', 'at', 'd'], 'trace');
    var b = o.box, s0 = o.span[0], s1 = o.span[1], rg = o.range || [-1, 1];
    var X = d3.scaleLinear([s0, s1], [b.x, b.x + b.w]), Y = d3.scaleLinear(rg, [b.y + b.h, b.y]);
    var paths = o.series.map(function (vals) {
      var k = (s1 - s0) / (vals.length - 1);
      return d3.line(function (q, i) { return X(s0 + i * k); }, function (q) { return Y(q); })(vals);
    });
    var u = seg(t, o.at, o.at + o.d), x = X(s0 + (s1 - s0) * u), ramp = o.ramp || 40;
    return { paths: paths, pen: { x: x, on: u > 0 && u < 1 ? 1 : 0 }, clip: x,
             ticks: X.ticks(o.ticks || 6).map(function (s) { return { value: s, x: X(s) }; }),
             marks: (o.marks || []).map(function (s) { return { x: X(s), opacity: clamp01((x - X(s)) / ramp) }; }) };
  }

  // ---- globe ------------------------------------------------------------------------------------------------------
  // o: {cx, cy, r (required, px), from ([lon, lat] at the centre before the first turn; default the first turn's to),
  //   turns [{at, d (1.7 s), to [lon, lat]}] (the place brought to the centre, the shorter way round), land
  //   (MotionKit.land), band (MotionKit.band), arcs [{from, to, at, d (1.6 s)}] (great circles drawn on),
  //   points [[lon, lat]], precision (0.2)}
  // -> {centre [lon, lat], sphere, graticule, land, band (d; '' when hidden), arcs [{d, draw, head {x, y, visible}}],
  //     points [{x, y, visible}]}
  // Draw order: sea (sphere), graticule, land, band, arcs, limb (sphere again, stroked). A point is visible when it
  // is on the near side with a small margin; hide its label with it.
  var GRAT = null;
  function wrap(a) { return ((a + 540) % 360) - 180; }
  function globe(t, o) {
    need('globe'); req(o, ['cx', 'cy', 'r'], 'globe');
    var turns = o.turns || [];
    ascending(turns.map(function (k) { return k.at; }), 'globe');
    var c0 = o.from || (turns[0] && turns[0].to) || [0, 0], lon = c0[0], lat = c0[1], prev = c0;
    turns.forEach(function (k) {
      var u = ease(seg(t, k.at, k.at + (k.d == null ? 1.7 : k.d)));
      lon += wrap(k.to[0] - prev[0]) * u; lat += (k.to[1] - prev[1]) * u; prev = k.to;
    });
    var P = d3.geoOrthographic().scale(o.r).translate([o.cx, o.cy]).clipAngle(90)
              .precision(o.precision == null ? 0.2 : o.precision).rotate([-lon, -lat]);
    var path = d3.geoPath(P), centre = [wrap(lon), lat];
    function vis(p) { return d3.geoDistance(p, centre) < Math.PI / 2 - 0.05; }
    if (!GRAT) GRAT = d3.geoGraticule10();
    return {
      centre: centre, sphere: path({ type: 'Sphere' }), graticule: path(GRAT) || '',
      land: o.land ? path(o.land) || '' : '', band: o.band ? path(o.band) || '' : '',
      arcs: (o.arcs || []).map(function (a) {
        var u = ease(seg(t, a.at, a.at + (a.d == null ? 1.6 : a.d))), ip = d3.geoInterpolate(a.from, a.to), hp = ip(u), xy = P(hp);
        return { d: u > 0 ? path({ type: 'LineString', coordinates: d3.range(65).map(function (i) { return ip(u * i / 64); }) }) || '' : '',
                 draw: u, head: { x: xy[0], y: xy[1], visible: vis(hp) && u > 0 } };
      }),
      points: (o.points || []).map(function (p) { var xy = P(p); return { x: xy[0], y: xy[1], visible: vis(p) }; })
    };
  }

  // land(geojson) -> the same features, each polygon wound the way d3-geo reads it (clockwise exterior). GeoJSON (RFC
  // 7946, Natural Earth) winds the other way, and d3-geo then fills "everything but" the polygon: the whole sphere
  // turns land. A polygon whose area is over a hemisphere is reversed. Call once (filmReady), not per frame.
  function land(geo) {
    need('land');
    var rev = function (rings) { return rings.map(function (r) { return r.slice().reverse(); }); };
    var fix = function (rings) { return d3.geoArea({ type: 'Polygon', coordinates: rings }) > 2 * Math.PI ? rev(rings) : rings; };
    var feats = geo.type === 'FeatureCollection' ? geo.features : [geo];
    return { type: 'FeatureCollection', features: feats.map(function (f) {
      var g = f.geometry, c = g.type === 'Polygon' ? fix(g.coordinates) : g.type === 'MultiPolygon' ? g.coordinates.map(fix) : g.coordinates;
      return { type: 'Feature', properties: f.properties || {}, geometry: { type: g.type, coordinates: c } };
    }) };
  }

  // band(center, r0, r1) -> a Polygon: every place between r0 and r1 degrees of angular distance from center (a ring
  // round an epicentre, a shadow zone, a range). r0 = 0 is a disc. Its area is CHECKED against the spherical zone's
  // 2 pi (cos r0 - cos r1): a ring wound the wrong way fills the rest of the sphere and draws a plausible but wrong
  // shape, so it throws instead.
  function band(center, r0, r1) {
    need('band');
    if (!(r0 >= 0 && r1 > r0 && r1 < 180)) throw new Error('MotionKit.band: need 0 <= r0 < r1 < 180 (' + r0 + ', ' + r1 + ')');
    var cap = function (r) { return d3.geoCircle().center(center).radius(r).precision(1)().coordinates[0]; };
    var g = { type: 'Polygon', coordinates: r0 > 0 ? [cap(r1), cap(r0).slice().reverse()] : [cap(r1)] };
    var want = 2 * Math.PI * (Math.cos(r0 * DEG) - Math.cos(r1 * DEG)), got = d3.geoArea(g);
    if (Math.abs(got - want) > 0.02 * Math.max(1, want)) throw new Error('MotionKit.band: area ' + got.toFixed(3) + ' sr, the zone is ' + want.toFixed(3));
    return g;
  }

  // ---- seeded randomness and noise --------------------------------------------------------------------------------
  // rng(seed) -> a function returning [0, 1), the same sequence for the same seed (mulberry32). Never Math.random.
  function rng(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var q = Math.imul(a ^ a >>> 15, 1 | a);
      q = q + Math.imul(q ^ q >>> 7, 61 | q) ^ q;
      return ((q ^ q >>> 14) >>> 0) / 4294967296;
    };
  }
  // noise(seed) -> Promise<field>, field(x, y, px) in [-1, 1]: 2D simplex noise whose features are ~px wide. LOW AND
  // MID FREQUENCY ONLY: px below MIN_PX (60) throws — fine grain shimmers under any camera move and the encoder, and
  // reads as a generated texture. Sample it ONCE (filmReady) into a canvas or into geometry (a flow field's
  // streamlines); per frame, move what was built (a dash offset by t), never re-roll it.
  var mod = null;
  function noise(seed) {
    if (seed == null) throw new Error('MotionKit.noise: a seed is required');
    if (!mod) {
      mod = node ? import(require('url').pathToFileURL(require('path').join(__dirname, 'simplex-noise', 'simplex-noise.js')).href)
                 : import(new URL('simplex-noise/simplex-noise.js', BASE).href);
    }
    return mod.then(function (m) {
      var n2 = m.createNoise2D(rng(seed));
      return function (x, y, px) {
        if (!(px >= MIN_PX)) throw new Error('MotionKit.noise: features of ' + px + ' px are grain; ' + MIN_PX + ' px or wider');
        return n2(x / px, y / px);
      };
    }, function (e) {
      throw new Error('MotionKit.noise: simplex-noise did not load (' + e.message + '); serve the page over http and copy simplex-noise/ next to motionkit.js');
    });
  }

  var api = { F: F, MIN_PX: MIN_PX, ease: ease, chart: chart, trace: trace, globe: globe, land: land, band: band, rng: rng, noise: noise };
  if (node) module.exports = api;
  else root.MotionKit = api;
})(this);
