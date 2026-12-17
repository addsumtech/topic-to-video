// product.js — the Cinematic Product Look's moves (assets/looks/README.md). They are PARAMETERS, never compositions:
// where the product stands, what each shot sees and what it is about stay the film designer's. Every function is
// SEEK-PURE: the same t gives the same pose, in any call order (no state carried between frames). Units are the
// scene's (a glTF product in metres); times in seconds.
//
//   ProductKit.beats.grid({bpm, offset_s}, until)   beat times (beats.json's grid, scripts/beatgrid.py)
//   ProductKit.beats.cuts(starts, beats, {fps})      each cut on the frame at or one frame before its nearest beat
//   ProductKit.beats.shot(t, cuts)                   {i, start, local}: which shot t is in
//   ProductKit.glide(u, ramp)                        constant speed between eased ends (no speed corner), 0..1
//   ProductKit.moves.reveal / macroPass / orbit / spin    camera poses {pos, look, fov, focus} (+ light level)
//   ProductKit.explode(parts, {axis, anchor, fixed}) the product's real parts apart along an axis: set(t, {...})
//   ProductKit.split(mesh)                           a mesh's separate real pieces (connected components)
//   ProductKit.light(st)                             the light's level (reveal's `light`): set(k), k x as placed
//   ProductKit.brand(hex, Look)                      the brand colour, refused under 3:1 on the film's ground
//   ProductKit.lens(Look, {framing, mm, f, metresPerUnit, format})   a framing's lens, tuned focal length / f-number
//   ProductKit.screen(image, layout, rects)          a real screenshot as {html, css, size} + selectors, for
//                                                    Stage3D.emit.elements: real UI elements cut out at their rects
(function (root, factory) {
  const K = factory();
  if (typeof module === 'object' && module.exports) module.exports = K; else root.ProductKit = K;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const clamp01 = (u) => (u < 0 ? 0 : u > 1 ? 1 : u);
  // a dolly's ease (Stage3D.moves.ease): at rest at both ends, no jolt
  const ease = (u) => { u = clamp01(u); return u * u * u * (10 + u * (-15 + 6 * u)); };
  const need = (ok, msg) => { if (!ok) throw new Error('ProductKit.' + msg); };
  const add = (a, b, s = 1) => a.map((x, i) => x + s * b[i]), sub = (a, b) => a.map((x, i) => x - b[i]);
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => Math.sqrt(dot(a, a));
  const unit = (a) => { const n = norm(a); need(n > 1e-12, 'a zero-length direction'); return a.map((x) => x / n); };
  const lerp3 = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);
  const pose = (pos, look, fov) => ({pos: [...pos], look: [...look], fov, focus: norm(sub(pos, look))});
  const phase = (t, duration, start) => { need(duration > 0, 'duration is seconds > 0, not ' + duration); return (t - (start || 0)) / duration; };

  // CONSTANT SPEED BETWEEN EASED ENDS: the share of the travel done at u (0..1). The speed rises over the first `ramp`
  // of the time with a smooth (sinusoidal) acceleration, holds, and falls the same way, so a turntable or a pass along
  // a detail moves steadily and still starts and stops at rest with no speed corner (no picture stepping).
  function glide(u, ramp) {
    const r = ramp == null ? 0.25 : ramp;
    need(r > 0 && r <= 0.5, 'glide: ramp is a share of the move in (0, 0.5], not ' + r);
    u = clamp01(u);
    const v = 1 / (1 - r);                                 // the cruise speed (travel 1 over the move)
    // distance over a ramp of length r: v * (s - r/pi * sin(pi s / r)) / 2, at its end v r / 2
    const ramped = (s) => v * (s - r / Math.PI * Math.sin(Math.PI * s / r)) / 2;
    if (u < r) return ramped(u);
    if (u > 1 - r) return 1 - ramped(1 - u);
    return v * r / 2 + v * (u - r);
  }

  // ------------------------------------------------------------------------------------------------------- beats
  const beats = {
    // beat times from beats.json's grid {bpm, offset_s} (scripts/beatgrid.py), up to `until` seconds
    grid(g, until) {
      need(g && g.bpm > 0, 'beats.grid: give {bpm, offset_s}');
      need(until > 0, 'beats.grid: give until (seconds)');
      const p = 60 / g.bpm, o = g.offset_s || 0, out = [];
      for (let k = Math.ceil(-o / p - 1e-9); o + k * p <= until + 1e-9; k++) out.push(o + k * p);
      return out;
    },
    // each cut moved to its nearest beat, on the frame AT or one frame BEFORE it (editors cut picture early; the ear
    // forgives sound late: beatgrid.py). The first cut (0) stays. Refused: two cuts on one beat, or a shot left shorter
    // than `min` seconds (default 1): the edit asked for a beat the music does not have.
    cuts(starts, bs, o) {
      o = o || {}; const fps = o.fps || 30, min = o.min == null ? 1 : o.min;
      need(Array.isArray(bs) && bs.length > 1, 'beats.cuts: give the beat times');
      const out = starts.map((s, i) => {
        if (i === 0 && s === 0) return 0;
        let b = bs[0]; for (const x of bs) if (Math.abs(x - s) < Math.abs(b - s)) b = x;
        return Math.floor(b * fps + 1e-6) / fps;
      });
      for (let i = 1; i < out.length; i++)
        need(out[i] - out[i - 1] >= min - 1e-9, 'beats.cuts: shot ' + (i - 1) + ' would last ' + (out[i] - out[i - 1]).toFixed(2) + ' s on the beat grid (min ' + min + ' s); move its cut');
      return out;
    },
    // which shot t is in, and the time inside it
    shot(t, cuts) {
      let i = 0; while (i + 1 < cuts.length && t >= cuts[i + 1] - 1e-9) i++;
      return {i, start: cuts[i], local: t - cuts[i]};
    },
  };

  // ------------------------------------------------------------------------------------------------------- moves
  const moves = {
    // a dolly in by `by` (toward look) while the light rises from light[0] to light[1] of its placed level, on one ease
    reveal(t, o) {
      const k = ease(phase(t, o.duration, o.start)), d = sub(o.look, o.pos);
      need(o.by < norm(d), 'moves.reveal: by ' + o.by + ' would reach or pass look');
      const c = pose(add(o.pos, unit(d), o.by * k), o.look, o.fov), L = o.light || [1, 1];
      c.light = L[0] + (L[1] - L[0]) * k;
      return c;
    },
    // along a detail: the camera from `from` to `to`, its aim from look[0] to look[1], at constant speed between eased
    // ends; focus stays on the aim (the surface the pass reads)
    macroPass(t, o) {
      need(Array.isArray(o.look) && o.look.length === 2, 'moves.macroPass: look is [start aim, end aim]');
      const k = glide(phase(t, o.duration, o.start), o.ramp);
      return pose(lerp3(o.from, o.to, k), lerp3(o.look[0], o.look[1], k), o.fov);
    },
    // round `look` about the vertical through it by `degrees` (default a full turn), constant angular speed between
    // eased ends
    orbit(t, o) {
      const deg = o.degrees == null ? 360 : o.degrees, th = deg * Math.PI / 180 * glide(phase(t, o.duration, o.start), o.ramp);
      const up = unit(o.up || [0, 1, 0]), v = sub(o.pos, o.look), c = Math.cos(th), s = Math.sin(th), kv = cross(up, v);
      return pose(add(o.look, v.map((x, i) => x * c + kv[i] * s + up[i] * dot(up, v) * (1 - c))), o.look, o.fov);
    },
    // the same profile as an angle (radians) for the product itself on a turntable: the light stays where it was placed
    spin(t, o) {
      return (o.turns == null ? 1 : o.turns) * 2 * Math.PI * glide(phase(t, o.duration, o.start), o.ramp);
    },
  };

  // ----------------------------------------------------------------------------------------------------- explode
  // The product's REAL parts (its model's own meshes / groups, Object3Ds) apart along `axis` (world), in their stacking
  // order: each part's offset is its rank along the axis (by its centre) counted from the `anchor` part, so parts
  // stacked along the axis separate without crossing; `fixed` parts stay with the anchor (a strap, a base). `steps`
  // (one per part) overrides the ranks when the real assembly order differs. The axis is taken in the model's frame and
  // rest positions are read ONCE here (the model may turn afterwards; the parts follow it); set(t)
  // writes position = rest + axis x step x distance x ease(t): a function of t alone.
  function explode(parts, o) {
    o = o || {};
    need(Array.isArray(parts) && parts.length > 1, 'explode: give the product\'s parts (two or more Object3Ds)');
    need(o.anchor != null && parts.includes(o.anchor), 'explode: anchor is one of the parts (the one that stays)');
    const ax = unit(o.axis || [0, 0, 1]), fixed = new Set(o.fixed || []);
    const Box = (p) => {   // the part's centre along the axis, from its geometry
      p.updateMatrixWorld(true); let lo = Infinity, hi = -Infinity;
      p.traverse((m) => { if (!m.geometry) return; const P = m.geometry.getAttribute('position'), e = m.matrixWorld.elements;
        for (let i = 0; i < P.count; i++) { const x = P.getX(i), y = P.getY(i), z = P.getZ(i);
          const w = [e[0] * x + e[4] * y + e[8] * z + e[12], e[1] * x + e[5] * y + e[9] * z + e[13], e[2] * x + e[6] * y + e[10] * z + e[14]];
          const s = dot(w, ax); if (s < lo) lo = s; if (s > hi) hi = s; } });
      need(lo <= hi, 'explode: part ' + (p.name || p.type) + ' has no geometry');
      return (lo + hi) / 2; };
    let steps = o.steps;
    if (!steps) {
      const moving = parts.filter((p) => !fixed.has(p) || p === o.anchor).map((p) => ({p, c: Box(p)})).sort((a, b) => a.c - b.c);
      const a = moving.findIndex((m) => m.p === o.anchor), rank = new Map(moving.map((m, i) => [m.p, i - a]));
      steps = parts.map((p) => (fixed.has(p) ? 0 : rank.get(p)));
    }
    need(steps.length === parts.length, 'explode: one step per part');
    const rest = parts.map((p) => p.position.clone()), parentAxis = parts.map((p) => {
      // the axis in each part's parent frame (a part inside a scaled or turned model)
      const par = p.parent; if (!par) return ax;
      par.updateMatrixWorld(true); const e = par.matrixWorld.elements;
      const inv = [[e[0], e[1], e[2]], [e[4], e[5], e[6]], [e[8], e[9], e[10]]];   // columns of the parent's basis
      const s2 = inv.map((c) => dot(c, c));
      return inv.map((c, i) => dot(c, ax) / s2[i]);
    });
    return {
      steps,
      // {start, duration, distance (world units a step), stagger (s between ranks), back: [start, duration] to close}
      set(t, s) {
        need(s && s.distance > 0, 'explode.set: give {start, duration, distance}');
        parts.forEach((p, i) => {
          const lag = (s.stagger || 0) * Math.abs(steps[i]);
          let k = ease(phase(t, s.duration, (s.start || 0) + lag));
          if (s.back) k *= 1 - ease(phase(t, s.back[1], s.back[0] + (s.stagger || 0) * (Math.max(...steps.map(Math.abs)) - Math.abs(steps[i]))));
          const d = steps[i] * s.distance * k, v = parentAxis[i];
          p.position.set(rest[i].x + v[0] * d, rest[i].y + v[1] * d, rest[i].z + v[2] * d);
        });
      },
      rest,
    };
  }

  // A model often merges separate real pieces into one mesh by material (a camera's lens elements and its viewfinder
  // windows: one "glass" primitive). split(mesh) gives back its pieces: the mesh's connected components (triangles
  // joined by a shared vertex POSITION, so seams of UV or normal do not cut a piece), each a mesh with the same material
  // in the same place under the same parent; the original is removed. Pick the pieces a part is made of from these.
  function split(mesh, o) {
    o = o || {};
    need(mesh && mesh.isMesh && mesh.geometry, 'split: give a mesh');
    need(!Object.keys(mesh.geometry.morphAttributes).length && !mesh.isSkinnedMesh && !mesh.isInstancedMesh, 'split: a plain mesh (no morphs, skin or instances)');
    for (const A of Object.values(mesh.geometry.attributes)) need(!A.isInterleavedBufferAttribute, 'split: interleaved attributes are not handled');
    const g = mesh.geometry, P = g.getAttribute('position'), n = P.count;
    const idx = g.index ? g.index.array : Array.from({length: n}, (_, i) => i);
    const q = o.weld || 1e-6, key = new Map(), weld = new Int32Array(n);   // vertices at one position are one vertex
    for (let i = 0; i < n; i++) {
      const k = Math.round(P.getX(i) / q) + ',' + Math.round(P.getY(i) / q) + ',' + Math.round(P.getZ(i) / q);
      if (!key.has(k)) key.set(k, i); weld[i] = key.get(k);
    }
    const par = new Int32Array(n).map((_, i) => i), find = (x) => { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; };
    const join = (a, b) => { a = find(weld[a]); b = find(weld[b]); if (a !== b) par[a] = b; };
    for (let t = 0; t < idx.length; t += 3) { join(idx[t], idx[t + 1]); join(idx[t], idx[t + 2]); }
    const tris = new Map();
    for (let t = 0; t < idx.length; t += 3) { const r = find(weld[idx[t]]); if (!tris.has(r)) tris.set(r, []); tris.get(r).push(idx[t], idx[t + 1], idx[t + 2]); }
    if (tris.size < 2) return [mesh];
    const parent = mesh.parent, out = [];
    let c = 0;
    for (const list of tris.values()) {
      // the piece's own vertices only (its bounds are its own; a clone with a cut index keeps every vertex)
      const remap = new Map(), used = [];
      for (const v of list) if (!remap.has(v)) { remap.set(v, used.length); used.push(v); }
      const sub = new g.constructor();
      for (const [name, A] of Object.entries(g.attributes)) {
        const k = A.itemSize, arr = new A.array.constructor(used.length * k);
        used.forEach((v, j) => { for (let e = 0; e < k; e++) arr[j * k + e] = A.array[v * k + e]; });
        sub.setAttribute(name, new A.constructor(arr, k, A.normalized));
      }
      sub.setIndex(list.map((v) => remap.get(v))); sub.computeBoundingBox(); sub.computeBoundingSphere();
      const m = new mesh.constructor(sub, mesh.material);
      m.name = (mesh.name || 'part') + '#' + c++; m.castShadow = mesh.castShadow; m.receiveShadow = mesh.receiveShadow;
      m.position.copy(mesh.position); m.quaternion.copy(mesh.quaternion); m.scale.copy(mesh.scale);
      if (parent) parent.add(m); out.push(m);
    }
    if (parent) parent.remove(mesh);
    return out;
  }

  // ------------------------------------------------------------------------------------------------- light, brand
  // the light's level: set(k) is every source on the stage (the rig's soft boxes, the HDRI, the probe's room they light)
  // at k x its level when bound (after applyLook). Rendering is linear before the tone map, so that is exactly the
  // exposure x k: set as the renderer's tone-mapping exposure (agx.js and the finish read it), never by touching the
  // lights, so the probe and the HDRI (which the stage re-captures at their own level) rise with them. A pure f(k).
  function light(st) {
    const base = st.renderer.toneMappingExposure;
    need(base > 0, 'light: bind after Look.applyLook');
    return {set(k) { need(k >= 0, 'light.set: k >= 0'); st.renderer.toneMappingExposure = base * k; }};
  }

  const lumin = (h) => {
    const m = /^#([0-9a-f]{6})$/i.exec(h); need(m, 'brand: a colour is #rrggbb, not ' + h);
    const c = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255).map((x) => (x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4)));
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  };
  const contrast = (a, b) => { const [x, y] = [lumin(a), lumin(b)].sort((p, q) => p - q); return (y + 0.05) / (x + 0.05); };
  // the product's brand colour as the film's signal: refused under 3:1 on the film's ground (WCAG 2.x 1.4.11, non-text)
  function brand(hex, Look, o) {
    const g = Look.data.palette.ground.hex, min = (o && o.min) || 3, c = contrast(hex, g);
    need(c >= min, 'brand: ' + hex + ' is ' + c.toFixed(2) + ':1 on the ground ' + g + ' (min ' + min + ':1); use the brand\'s darker or lighter variant, or the low_key preset');
    return hex;
  }

  // a framing's lens with the focal length and f-number tuned per shot (a real lens: 24-135 mm, f/1.4-22)
  function lens(Look, o) {
    const F = Object.assign({}, Look.data.lens.framings[o.framing || 'hero'], o.mm ? {mm: o.mm} : {}, o.f ? {f: o.f} : {});
    need(F.mm >= 24 && F.mm <= 135, 'lens: mm is 24-135, not ' + F.mm);
    need(F.f >= 1.4 && F.f <= 22, 'lens: f is f/1.4-22, not ' + F.f);
    need(o.metresPerUnit > 0, 'lens: give {metresPerUnit} (the scene\'s scale)');
    const fm = Look.data.formats[o.format || '16:9'];
    need(fm, 'lens: format is one of ' + Object.keys(Look.data.formats).join(', '));
    return {fov: 2 * Math.atan(fm.sensor_mm[1] / 2 / F.mm) * 180 / Math.PI, lens: F.mm / 1000 / (2 * F.f) / o.metresPerUnit, mm: F.mm, f: F.f};
  }

  // ------------------------------------------------------------------------------------------------------ screen
  // A REAL SCREENSHOT as a screen spec: `image` (its url) laid over `layout` [w, h] CSS px (the page's own layout size:
  // a 3024 x 1964 capture of a 1512 x 982 page), and `rects` {name: {x, y, w, h, r}} of real UI elements measured on
  // the page when it was captured. Gives {html, css, size} for Stage3D.screen / Stage3D.emit.elements and `sel(name)`,
  // so emit cuts each element out of the screenshot at its exact rect and corner radius: the card shows the real pixels.
  function screen(image, layout, rects) {
    const [w, h] = layout;
    need(!/["'()\s]/.test(image), 'screen: the image url may not hold quotes, brackets or spaces');
    need(w > 0 && h > 0, 'screen: layout is the page\'s [w, h] in CSS px');
    // the pictures go in the CSS (inlined there as data urls by Stage3D), never in a style attribute
    let html = '<div class="pk-shot"></div>', css = '.pk-shot,[data-pk]{position:absolute;background-image:url(' + image + ');background-size:'
      + w + 'px ' + h + 'px;background-repeat:no-repeat}.pk-shot{left:0;top:0;width:' + w + 'px;height:' + h + 'px}';
    for (const [name, r] of Object.entries(rects || {})) {
      need(/^[a-z][a-z0-9_-]*$/i.test(name), 'screen: a rect name is a word, not ' + name);
      need(r.x >= 0 && r.y >= 0 && r.x + r.w <= w + 0.5 && r.y + r.h <= h + 0.5, 'screen: rect ' + name + ' lies outside the screenshot');
      html += '<div data-pk="' + name + '"></div>';
      css += '[data-pk="' + name + '"]{left:' + r.x + 'px;top:' + r.y + 'px;width:' + r.w + 'px;height:' + r.h + 'px;border-radius:' + (r.r || 0)
        + 'px;background-position:' + (-r.x) + 'px ' + (-r.y) + 'px}';
    }
    return {html, css, size: [w, h], sel: (name) => '[data-pk="' + name + '"]'};
  }

  return {ease, glide, beats, moves, explode, split, light, brand, contrast, lens, screen};
});
