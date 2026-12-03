// emit.js — a swarm: N objects leave a source (points, a device's screen, a region) and fly to a DESIGNED end state,
// every frame a pure function of t (Stage3D.rng for every choice, no state between frames). WHY: a hand-written burst
// (probe_creative A, 2026-12-03) ended on an even scatter, cropped bubbles at the frame's top, left the phone's screen
// blank and flew thin slabs with no contact. Here the end state is composed in the FRAME (inside the title-safe area,
// off the hero's silhouette, sizes by importance, a focal cluster), the objects can be the screen's own elements cut
// out at their exact rects and corner radii, and thousands of simple items go through one InstancedMesh.
//
//   const S = Stage3D.emit;
//   const els = await S.elements({html, css, size: [393, 852]}, ['[data-m="3"]', ...]);   // real rects + pictures
//   const cards = els.map((e) => S.card(st, e, {px: start.px}));                          // exact outline, thickness
//   const from = S.fromScreen(st, phone, els.map((e) => e.rect), {depth: cards[0].userData.depth});
//   const to = S.constellation(st, cards.map((c, i) => ({w: c.userData.size[0], h: c.userData.size[1], weight: W[i]})),
//                              {cam: END, px: [900, 1500], avoid: [phone], depth: [4.2, 5.4]});
//   const sw = S.swarm({objects: cards, from, to: to.ends, start: 1, stagger: {each: 0.07, accel: [0.12, 0.04]}});
//   S.shadows(st, sw, {y: 0});
//   window.seek = (t) => { sw.apply(t); st.render(path(t)); };
import * as THREE from 'three';
import {ExtrudeGeometry} from './extrude_r169.js';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {fontFaces, inlineRefs} from './screens.js';

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const easeOutCubic = (x) => 1 - Math.pow(1 - clamp01(x), 3);
const easeOutQuint = (x) => 1 - Math.pow(1 - clamp01(x), 5);
const easeInOut = (x) => { x = clamp01(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const V3 = (p) => (p && p.isVector3 ? p.clone() : new THREE.Vector3(...p));
function rng(seed) {   // mulberry32, as Stage3D.rng
  let a = (seed >>> 0) || 1;
  return () => { a = (a + 0x6D2B79F5) >>> 0; let r = Math.imul(a ^ (a >>> 15), 1 | a);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; };
}
const pose = (pos, quat, scale) => ({pos: V3(pos), quat: quat ? quat.clone() : new THREE.Quaternion(), scale: scale == null ? 1 : scale});

// ---------------------------------------------------------------------------------------------------------------
// SOURCES: where each object starts, as poses {pos, quat, scale}. A pose's +z is its face's outward normal.

// the face's orientation of a device / panel / card (st.screenPoint's right, up, normal)
const faceQuat = (sp) => new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(sp.right, sp.up, sp.normal));

// layout-px rects {x, y, w, h} of a device's display (the elements a screen shows) -> a start pose at each rect's
// centre, lying on the glass (lifted by depth / 2, each card's own half thickness: a number or one per rect), turned as the face is. `px` on the
// result: world size of one layout px, the scale to build cards at (S.card(st, el, {px})).
function fromScreen(st, dev, rects, o) {
  o = o || {};
  const out = rects.map((r, k) => {
    const sp = st.screenPoint(dev, r.x + r.w / 2, r.y + r.h / 2), d = Array.isArray(o.depth) ? o.depth[k] : o.depth || 0;
    return pose(sp.pos.clone().addScaledVector(sp.normal, d / 2 + (o.gap == null ? 0.0005 : o.gap)), faceQuat(sp), 1);
  });
  out.px = st.screenPoint(dev, 0, 0).px;
  return out;
}
// n points spread over a layout-px rect of a device's display (a burst out of the screen's content area)
function fromRegion(st, dev, rect, n, o) {
  o = o || {}; const r = rng(o.seed == null ? 1 : o.seed), out = [];
  for (let i = 0; i < n; i++) {
    const sp = st.screenPoint(dev, rect.x + r() * rect.w, rect.y + r() * rect.h);
    out.push(pose(sp.pos.clone().addScaledVector(sp.normal, o.gap == null ? 0.002 : o.gap), faceQuat(sp), o.scale));
  }
  return out;
}
// n points in a world box (or from a list of points) -> start poses facing +z
function fromBox(min, max, n, o) {
  o = o || {}; const r = rng(o.seed == null ? 1 : o.seed), a = V3(min), b = V3(max), out = [];
  for (let i = 0; i < n; i++) out.push(pose([a.x + r() * (b.x - a.x), a.y + r() * (b.y - a.y), a.z + r() * (b.z - a.z)], o.quat, o.scale));
  return out;
}

// ---------------------------------------------------------------------------------------------------------------
// REAL SCREEN ELEMENTS AS OBJECTS. The screen's markup (the same {html, css, size, fonts} given to Stage3D.screen) is
// laid out by the browser; each selector's element gives its exact rect (layout px), its four corner radii, its body
// colour, its font size, and its own picture (the element alone, everything else hidden, at `scale` px per layout px).
// An ARRAY of selectors is ONE object made of those elements (a bubble with its sender's avatar): its rect is their
// union, `parts` each one's rect, radii and colour, and its picture shows them all. An element the screen does not show
// whole is refused (o.whole: false only to measure, e.g. rows scrolled out of view).

async function elements(spec, sels, o) {
  o = o || {}; const [w, h] = spec.size, scale = o.scale || 6;
  const fontsCss = await fontFaces(spec.fonts), css = await inlineRefs(spec.css || ''), body = await inlineRefs(spec.html);
  if (!document.getElementById('__s3d_fonts')) { const s = document.createElement('style'); s.id = '__s3d_fonts'; document.head.appendChild(s); }
  const fs = document.getElementById('__s3d_fonts'); if (fontsCss && !fs.textContent.includes(fontsCss)) fs.textContent += fontsCss;
  const host = document.createElement('div');
  // transparent, not hidden: an element's own visibility is read below (a hidden host would make every one hidden)
  host.style.cssText = 'position:fixed;left:0;top:0;width:' + w + 'px;height:' + h + 'px;opacity:0;pointer-events:none;z-index:-1;overflow:hidden';
  document.body.appendChild(host);
  const sh = host.attachShadow({mode: 'open'});
  sh.innerHTML = '<style>:host{all:initial}' + css + '</style><div id="__r" style="width:' + w + 'px;height:' + h + 'px;position:relative;overflow:hidden">' + body + '</div>';
  await document.fonts.ready;
  const R = sh.getElementById('__r').getBoundingClientRect(), out = [];
  for (const entry of sels) {
    const parts = [];
    for (const sel of (Array.isArray(entry) ? entry : [entry])) {
      const all = sh.querySelectorAll(sel);
      if (all.length !== 1) { host.remove(); throw new Error('Stage3D.emit.elements: "' + sel + '" matches ' + all.length + ' elements of the screen (it must name one)'); }
      const el = all[0], b = el.getBoundingClientRect(), cs = getComputedStyle(el);
      const rect = {x: b.left - R.left, y: b.top - R.top, w: b.width, h: b.height};
      // an element the screen does not show whole (scrolled out, under a bar) cannot leave the screen from there
      let vx0 = b.left, vy0 = b.top, vx1 = b.right, vy1 = b.bottom;
      for (let e = el.parentElement; e && e.id !== '__r'; e = e.parentElement) { if (getComputedStyle(e).overflow === 'visible') continue;
        const q = e.getBoundingClientRect(); vx0 = Math.max(vx0, q.left); vy0 = Math.max(vy0, q.top); vx1 = Math.min(vx1, q.right); vy1 = Math.min(vy1, q.bottom); }
      if (o.whole !== false && (Math.max(0, vx1 - vx0) * Math.max(0, vy1 - vy0) < 0.98 * b.width * b.height || cs.visibility === 'hidden')) { host.remove();
        throw new Error('Stage3D.emit.elements: "' + sel + '" is not shown whole on the screen (scrolled out, clipped or hidden): an object cannot leave from there'); }
      const rad = (v) => { const s = String(v).split(' ')[0]; const n = parseFloat(s) || 0;
        return Math.min(s.endsWith('%') ? n / 100 * Math.min(rect.w, rect.h) : n, rect.w / 2, rect.h / 2); };
      parts.push({sel, rect, radii: [rad(cs.borderTopLeftRadius), rad(cs.borderTopRightRadius), rad(cs.borderBottomRightRadius), rad(cs.borderBottomLeftRadius)],
        font: parseFloat(cs.fontSize) || 0});
    }
    const x0 = Math.min(...parts.map((q) => q.rect.x)), y0 = Math.min(...parts.map((q) => q.rect.y));
    const rect = {x: x0, y: y0, w: Math.max(...parts.map((q) => q.rect.x + q.rect.w)) - x0, h: Math.max(...parts.map((q) => q.rect.y + q.rect.h)) - y0};
    out.push({sel: Array.isArray(entry) ? entry.join(' + ') : entry, rect, radii: parts[0].radii, font: parts[0].font, parts});
  }
  host.remove();
  // each picture: the whole screen laid out again inside an SVG whose viewBox is the object's rect, every other
  // element hidden (visibility, so the layout does not move)
  for (const e of out) {
    const root = document.createElement('div'); root.setAttribute('xmlns', 'http://www.w3.org/1999/xhtml');
    root.setAttribute('style', 'width:' + w + 'px;height:' + h + 'px;overflow:hidden;position:relative;margin:0');
    root.setAttribute('data-emit-root', '');
    root.innerHTML = '<style>' + fontsCss + css + '[data-emit-root] *{visibility:hidden !important}[data-emit-root] [data-emit-on],'
      + '[data-emit-root] [data-emit-on] *{visibility:visible !important}</style>' + body;
    for (const q of e.parts) root.querySelector(q.sel).setAttribute('data-emit-on', '');
    const cw = Math.max(2, Math.round(e.rect.w * scale)), ch = Math.max(2, Math.round(e.rect.h * scale));
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + cw + '" height="' + ch + '" viewBox="' + e.rect.x + ' ' + e.rect.y + ' ' + e.rect.w + ' ' + e.rect.h
      + '"><foreignObject x="0" y="0" width="' + w + '" height="' + h + '">' + new XMLSerializer().serializeToString(root) + '</foreignObject></svg>';
    const im = new Image(); im.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); await im.decode();
    const c = document.createElement('canvas'); c.width = cw; c.height = ch; const g = c.getContext('2d', {willReadFrequently: true});
    g.drawImage(im, 0, 0, cw, ch);
    // each part's body colour: its own fill at the middle of its top and bottom edges (padding, never its text)
    const px = (x, y) => g.getImageData(Math.round(x), Math.round(y), 1, 1).data, m = Math.max(1, Math.round(scale * 1.5));
    for (const q of e.parts) {
      const cx = (q.rect.x - e.rect.x + q.rect.w / 2) * scale, a = px(cx, (q.rect.y - e.rect.y) * scale + m), z = px(cx, (q.rect.y - e.rect.y + q.rect.h) * scale - 1 - m);
      q.bg = 'rgb(' + [0, 1, 2].map((k) => Math.round((a[k] + z[k]) / 2)).join(',') + ')';
    }
    e.bg = e.parts[0].bg; e.canvas = c; e.scale = scale;
  }
  return out;
}

// a rounded rectangle with its own radius at each corner [tl, tr, br, bl], centred, y up
function rr4(w, h, r) {
  const [tl, tr, br, bl] = r.map((v) => Math.max(1e-5, Math.min(v, w / 2 - 1e-6, h / 2 - 1e-6)));
  const s = new THREE.Shape(), x0 = -w / 2, y0 = -h / 2, x1 = w / 2, y1 = h / 2;
  s.moveTo(x0 + bl, y0); s.lineTo(x1 - br, y0); s.absarc(x1 - br, y0 + br, br, -Math.PI / 2, 0, false);
  s.lineTo(x1, y1 - tr); s.absarc(x1 - tr, y1 - tr, tr, 0, Math.PI / 2, false);
  s.lineTo(x0 + tl, y1); s.absarc(x0 + tl, y1 - tl, tl, Math.PI / 2, Math.PI, false);
  s.lineTo(x0, y0 + bl); s.absarc(x0 + bl, y0 + bl, bl, Math.PI, Math.PI * 1.5, false);
  return s;
}

// an element (from elements()) as a physical card at `px` world units per layout px: for each of its parts a slab with
// that part's exact outline (its four radii) and a thickness (`depth`, default 9 % of the first part's height: a bubble
// reads as an object, not a sheet) in its own colour, one face over them all with the picture (lit, with `glow` of its
// own light so a UI colour stays true). One object: registered with the stage like st.card (contacts(), pictures()).
// userData: size [w, h], depth, kind 'panel', rect (layout px), text (the world size of its font, for a reading floor),
// setDim(k) (k = 1 as drawn, < 1 darker: a card kept as background texture).
function card(st, el, o) {
  o = o || {};
  if (!(o.px > 0)) throw new Error('Stage3D.emit.card: give px, the world size of one layout px (fromScreen(...).px or st.screenPoint(dev, 0, 0).px)');
  const k = o.px, w = el.rect.w * k, h = el.rect.h * k, parts = el.parts || [{rect: el.rect, radii: el.radii, bg: el.bg}];
  const d = o.depth || 0.09 * parts[0].rect.h * k, rough = o.roughness == null ? 0.42 : o.roughness;
  const g = new THREE.Group(), slabs = [], shapes = [];
  for (const q of parts) {
    const pw = q.rect.w * k, ph = q.rect.h * k, rad = q.radii.map((r) => r * k), b = Math.min(d * 0.3, Math.min(...rad) * 0.9 + 1e-5);
    const cx = (q.rect.x - el.rect.x + q.rect.w / 2) * k - w / 2, cy = h / 2 - (q.rect.y - el.rect.y + q.rect.h / 2) * k;
    const sg = new ExtrudeGeometry(rr4(pw - 2 * b, ph - 2 * b, rad.map((r) => Math.max(1e-4, r - b))),
      {depth: Math.max(1e-6, d - 2 * b), bevelEnabled: true, bevelThickness: b, bevelSize: b, bevelSegments: 4, curveSegments: 16});
    sg.translate(cx, cy, -(d - 2 * b) / 2); sg.computeVertexNormals();
    const slab = new THREE.Mesh(sg, new THREE.MeshStandardMaterial({color: o.color || q.bg, roughness: rough}));
    slab.castShadow = true; slab.receiveShadow = true; slab.userData.base = slab.material.color.clone(); slabs.push(slab);
    shapes.push({sh: rr4(pw, ph, rad), cx, cy});
  }
  const fg = mergeShapes(shapes), uv = fg.attributes.uv, p = fg.attributes.position;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, p.getY(i) / h + 0.5);
  const tex = new THREE.CanvasTexture(el.canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = st.renderer.capabilities.getMaxAnisotropy();
  const glow = o.glow == null ? 0.25 : o.glow;
  const face = new THREE.Mesh(fg, new THREE.MeshStandardMaterial({map: tex, transparent: true, roughness: rough,
    emissive: glow ? '#ffffff' : '#000000', emissiveMap: glow ? tex : null, emissiveIntensity: glow}));
  face.position.z = d / 2 + Math.max(1e-5, d * 0.01); face.receiveShadow = true;
  g.add(...slabs, face);
  const setDim = (v) => { g.userData.dim = v; face.material.color.setScalar(v); face.material.emissiveIntensity = glow * v;
    for (const sl of slabs) sl.material.color.copy(sl.userData.base).multiplyScalar(v); };
  g.name = o.name || el.sel;
  g.userData = {kind: 'panel', size: [w, h], depth: d, rect: el.rect, tex, text: (el.font || 0) * k, dim: 1, setDim, emitted: true};
  st.scene.add(g); st.adopt(g);
  return g;
}
// several outlines (each centred on its own [cx, cy]) as one flat geometry
function mergeShapes(list) {
  const pos = [], idx = [];
  for (const {sh, cx, cy} of list) {
    const geo = new THREE.ShapeGeometry(sh, 16), a = geo.attributes.position, base = pos.length / 3;
    for (let i = 0; i < a.count; i++) pos.push(a.getX(i) + cx, a.getY(i) + cy, 0);
    const ix = geo.index.array; for (let i = 0; i < ix.length; i++) idx.push(ix[i] + base);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(pos.map((_, i) => (i % 3 === 2 ? 1 : 0)), 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(new Array(pos.length / 3 * 2).fill(0), 2)); g.setIndex(idx);
  return g;
}

// thousands of simple items in ONE draw: an InstancedMesh (default a small rounded slab w x h x d), each item's colour
// picked from `colors` by the seed; shadows both ways. Its instances are posed by a swarm.
function instanced(st, n, o) {
  o = o || {}; const sz = o.size || [0.06, 0.035, 0.008];
  const geo = o.geometry || new RoundedBoxGeometry(sz[0], sz[1], sz[2], 2, Math.min(sz[1] / 2 - 1e-4, o.radius == null ? sz[1] * 0.45 : o.radius));
  const mat = o.material || new THREE.MeshStandardMaterial({roughness: o.roughness == null ? 0.4 : o.roughness, metalness: 0});
  const m = new THREE.InstancedMesh(geo, mat, n); m.castShadow = o.shadows !== false; m.receiveShadow = o.shadows !== false;
  m.frustumCulled = false;   // the instances move every frame; the mesh's own bounds would cull them wrongly
  const r = rng(o.seed == null ? 3 : o.seed), cols = (o.colors || ['#ffffff']).map((c) => new THREE.Color(c));
  for (let i = 0; i < n; i++) m.setColorAt(i, cols[Math.floor(r() * cols.length) % cols.length]);
  m.userData.size = [sz[0], sz[1]]; st.scene.add(m);
  return m;
}

// ---------------------------------------------------------------------------------------------------------------
// END STATES. Each returns poses (and, for the frame-composed ones, the frame rects they were composed to).

// COMPOSE in the frame: rectangles of given pixel sizes placed for a picture, not scattered. Rules: every rect inside
// the safe area (title-safe 90 % by default, less `pad` px: room for the idle float) and off the `keepOut` boxes (a hero's silhouette) by `gap`; at least `gap`
// between rects, growing outward (`air`); the heaviest items placed first, nearest the focus (a focal cluster), each
// next one kept close to those placed (`cohesion`) so the group reads as one shape, and beside at least TWO of them
// within `reach` x the air (no orphan sticking out of the cluster's edge) wherever the frame allows; mode 'orbit' lays
// them round `center` at `radius` instead, in weight order from `angle`. Deterministic; throws when an item cannot fit.
function compose(items, o) {
  o = o || {}; const W = o.width || 1920, H = o.height || 1080, safe = o.safe == null ? 0.9 : o.safe, gap = o.gap == null ? 28 : o.gap;
  const pad = o.pad || 0, sx0 = W * (1 - safe) / 2 + pad, sy0 = H * (1 - safe) / 2 + pad, sx1 = W - sx0, sy1 = H - sy0;
  const keep = (o.keepOut || []).map((b) => ({x0: b.x0 - gap, y0: b.y0 - gap, x1: b.x1 + gap, y1: b.y1 + gap}));
  const F = o.focus || [W * 0.62, H * 0.42], air = o.air == null ? 0.8 : o.air, coh = o.cohesion == null ? 1 : o.cohesion;
  const order = items.map((it, i) => i).sort((a, b) => (items[b].weight || 0) - (items[a].weight || 0) || a - b);
  const r = rng(o.seed == null ? 5 : o.seed), step = o.step || 10, placed = [], out = new Array(items.length);
  const jit = []; for (let y = sy0; y <= sy1; y += step) for (let x = sx0; x <= sx1; x += step) jit.push([x + (r() - 0.5) * step, y + (r() - 0.5) * step]);
  const edge = (a, b) => Math.hypot(Math.max(0, a.x0 - b.x1, b.x0 - a.x1), Math.max(0, a.y0 - b.y1, b.y0 - a.y1));
  order.forEach((i, k) => {
    const it = items[i], hw = it.w / 2, hh = it.h / 2, g = gap * (1 + air * k / Math.max(1, items.length - 1));
    let best = null, bc = Infinity, best2 = null, bc2 = Infinity;
    const need = o.mode === 'orbit' ? 0 : Math.min(2, placed.length), reach = o.reach == null ? 2 : o.reach;
    for (const [cx, cy] of jit) {
      const R = {x0: cx - hw, y0: cy - hh, x1: cx + hw, y1: cy + hh};
      if (R.x0 < sx0 || R.y0 < sy0 || R.x1 > sx1 || R.y1 > sy1) continue;
      if (keep.some((b) => R.x0 < b.x1 && R.x1 > b.x0 && R.y0 < b.y1 && R.y1 > b.y0)) continue;
      let near = Infinity, bad = false, nb = 0;
      for (const q of placed) { const e = edge(R, q); if (e < Math.max(g, q.g)) { bad = true; break; } near = Math.min(near, e);
        if (e <= reach * Math.max(g, q.g)) nb++; }
      if (bad || (o.accept && !o.accept(i, R))) continue;
      let c;
      if (o.mode === 'orbit') {
        const C = o.center || [W / 2, H / 2], rad = o.radius || Math.min(W, H) * 0.38, a0 = o.angle == null ? -Math.PI / 2 : o.angle;
        const ta = a0 + (o.sweep == null ? Math.PI * 2 : o.sweep) * k / items.length, ang = Math.atan2(cy - C[1], cx - C[0]);
        let da = Math.abs(ang - ta) % (Math.PI * 2); if (da > Math.PI) da = Math.PI * 2 - da;
        c = Math.abs(Math.hypot(cx - C[0], cy - C[1]) - rad) + da * rad * 0.6;
      } else {
        c = Math.hypot(cx - F[0], cy - F[1]) * (0.6 + (it.weight || 0));
        if (placed.length) c += coh * Math.max(0, near - g * 1.6) * 2;
      }
      if (nb >= need) { if (c < bc) { bc = c; best = R; } } else if (c < bc2) { bc2 = c; best2 = R; }
    }
    best = best || best2;
    if (!best) throw new Error('Stage3D.emit.compose: item ' + i + ' (' + Math.round(it.w) + ' x ' + Math.round(it.h) + ' px) does not fit the safe area '
      + 'with ' + Math.round(g) + ' px of air beside the ' + placed.length + ' placed before it: give smaller sizes, fewer items or less gap');
    best.g = g; placed.push(best); out[i] = {x: best.x0, y: best.y0, w: it.w, h: it.h};
  });
  return out;
}

// a camera pose's frame of reference (the camera as render(pose) would aim it), without drawing
function camFrame(st, cam) {
  st.toScreen([0, 0, 0], cam); const c = st.camera; c.updateMatrixWorld();
  return {pos: c.position.clone(), quat: c.quaternion.clone(), fwd: c.getWorldDirection(new THREE.Vector3()),
    right: new THREE.Vector3().setFromMatrixColumn(c.matrixWorld, 0), up: new THREE.Vector3().setFromMatrixColumn(c.matrixWorld, 1),
    tan: Math.tan(c.fov * Math.PI / 360), aspect: c.aspect};
}
// a frame pixel (x, y) at distance d in front of the camera -> its world point
function unproject(st, cf, x, y, d) {
  const W = st.renderer.domElement.clientWidth || st.renderer.domElement.width, H = st.renderer.domElement.clientHeight || st.renderer.domElement.height;
  const nx = (x / W) * 2 - 1, ny = 1 - (y / H) * 2;
  return cf.pos.clone().addScaledVector(cf.fwd, d).addScaledVector(cf.right, nx * d * cf.tan * cf.aspect).addScaledVector(cf.up, ny * d * cf.tan);
}
// the frame box of what `obj` shows from the pose `cam` (its bounding box's 8 corners projected)
function frameBox(st, obj, cam) {
  st.toScreen([0, 0, 0], cam); obj.updateWorldMatrix(true, true);
  const bb = new THREE.Box3().setFromObject(obj), b = {x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity};
  for (let i = 0; i < 8; i++) { const [x, y] = st.toScreen([i & 1 ? bb.max.x : bb.min.x, i & 2 ? bb.max.y : bb.min.y, i & 4 ? bb.max.z : bb.min.z]);
    b.x0 = Math.min(b.x0, x); b.y0 = Math.min(b.y0, y); b.x1 = Math.max(b.x1, x); b.y1 = Math.max(b.y1, y); }
  return b;
}

// A CONSTELLATION for the end camera `cam`: items [{w, h, weight, text?}] (world size at scale 1, weight 0..1, text =
// the world size of its words' font, a card's userData.text) composed in the frame (compose's rules; o.avoid = objects
// whose silhouettes stay clear, o.keepOut = extra frame boxes, e.g. the caption band) at px[0]..px[1] frame px per world
// unit by weight, then put back into the world at depth[1]..depth[0] (heavier = nearer: the layers part as the camera
// moves), facing the camera with a small seeded tilt (`tilt` rad), never below `floor` (world y).
// READ OR TEXTURE, nothing in between (promo-shotcraft 9): an item with words and weight >= read.weight is sized so its
// words are at least read.px (32) frame px; the rest are held at read.texture (0.55) of that or less, set back behind
// them (read.back) and dimmed to read.dim (0.72: still their own white or blue, lower in contrast) at the end (their
// pose's `dim`; the swarm fades it in): background, visibly so. read: false = off.
// -> {ends, rects, cam}.
function constellation(st, items, o) {
  o = o || {}; const cf = camFrame(st, o.cam), H = st.renderer.domElement.clientHeight || st.renderer.domElement.height;
  const W = st.renderer.domElement.clientWidth || st.renderer.domElement.width;
  const px = o.px || [600, 1000], dep = o.depth || [4, 5], r = rng(o.seed == null ? 9 : o.seed), tilt = o.tilt == null ? 0.12 : o.tilt;
  const rd = o.read === false ? null : {px: 32, weight: 0.5, texture: 0.55, dim: 0.72, back: 0.15, ...(o.read || {})};
  const reads = items.map((it) => !rd || !(it.text > 0) ? null : (it.weight || 0) >= rd.weight);
  const k = items.map((it, i) => { const k0 = px[0] + (px[1] - px[0]) * clamp01(it.weight || 0);
    return reads[i] === true ? Math.max(k0, rd.px * 1.03 / it.text) : reads[i] === false ? Math.min(k0, rd.texture * rd.px / it.text) : k0; });
  // texture items stand behind the farthest read one (read.back, a share of the far depth): a layer of their own
  const d = items.map((it, i) => (reads[i] === false ? dep[1] * (1 + rd.back) : dep[1] + (dep[0] - dep[1]) * clamp01(it.weight || 0)));
  const keepOut = (o.keepOut || []).concat((o.avoid || []).map((ob) => frameBox(st, ob, o.cam)));
  const floor = o.floor == null ? -Infinity : o.floor;
  const rects = compose(items.map((it, i) => ({w: it.w * k[i], h: it.h * k[i], weight: it.weight})), {...o, width: W, height: H, keepOut, pad: o.pad == null ? 16 : o.pad,
    accept: (i, R) => unproject(st, cf, (R.x0 + R.x1) / 2, R.y1, d[i]).y > floor + 0.02 && (!o.accept || o.accept(i, R))});
  const ends = items.map((it, i) => {
    const R = rects[i], c = unproject(st, cf, R.x + R.w / 2, R.y + R.h / 2, d[i]);
    const sc = R.w / H * 2 * d[i] * cf.tan / it.w;   // the frame width R.w at distance d
    const q = cf.quat.clone().multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler((r() - 0.5) * tilt, (r() - 0.5) * 2 * tilt, (r() - 0.5) * tilt * 0.5)));
    const e = pose(c, q, sc); if (reads[i] === false) e.dim = rd.dim;
    return e;
  });
  return {ends, rects, cam: o.cam};
}

// A PILE on `base` (world [x, y, z]): items lying face up, one on another (`thick` apart), each turned and offset a
// little by the seed, the offsets shrinking toward the top (a stack settles inward). Pair it with an accelerating
// stagger and the 'ballistic' path: the pile-up quickens, then rests.
function pile(n, o) {
  o = o || {}; const b = V3(o.base || [0, 0, 0]), th = o.thick || 0.01, r = rng(o.seed == null ? 11 : o.seed), sc = o.scatter == null ? 0.03 : o.scatter;
  const out = [];
  for (let i = 0; i < n; i++) {
    const f = 1 - 0.6 * i / Math.max(1, n - 1);
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, (r() - 0.5) * (o.turn == null ? 0.5 : o.turn) * f));
    out.push(pose([b.x + (r() - 0.5) * 2 * sc * f, b.y + th * (i + 0.5), b.z + (r() - 0.5) * 2 * sc * f], q, o.scale));
  }
  return out;
}

// n points sampled evenly INSIDE a shape: {text, font} (a number, a word, a glyph), or a canvas / image (its opaque
// pixels: a logo), laid in the world plane of `quat` (default facing +z) centred on `center`, `width` wide.
// lattice: the row pitch over the column pitch (e.g. 0.6 for pills): the points sit on a brick lattice (rows offset
// by half a pitch), its pitch and phase solved so exactly n centres fall inside: aligned items that fill the shape
// cleanly and line its outline (a settled figure reads crisp). Without it: a jittered grid (each point in the middle
// 60 % of its cell: no two closer than 0.4 cell), its cell solved the same way.
// The result also carries `pitch` ([x, y] world: size the items from it), each point's `uv` (its pixel on the shape's
// mask) and `mask` ({canvas, pitch: [x, y] in mask px}).
function shape(src, n, o) {
  o = o || {}; const res = o.res || 512; let c = src;
  if (src && src.text != null) {
    c = document.createElement('canvas'); const g0 = c.getContext('2d'); g0.font = src.font || '800 200px sans-serif';
    const m = g0.measureText(src.text), asc = m.actualBoundingBoxAscent, des = m.actualBoundingBoxDescent;
    const tw = m.actualBoundingBoxLeft + m.actualBoundingBoxRight, k = res / Math.max(tw, asc + des);
    c.width = Math.ceil(tw * k) + 4; c.height = Math.ceil((asc + des) * k) + 4;
    const g = c.getContext('2d'); g.font = src.font || '800 200px sans-serif'; g.setTransform(k, 0, 0, k, 2 + m.actualBoundingBoxLeft * k, 2 + asc * k);
    g.fillStyle = '#000'; g.fillText(src.text, 0, 0);
  } else if (src instanceof HTMLImageElement) {
    const k = res / Math.max(src.naturalWidth, src.naturalHeight); c = document.createElement('canvas');
    c.width = Math.round(src.naturalWidth * k); c.height = Math.round(src.naturalHeight * k); c.getContext('2d').drawImage(src, 0, 0, c.width, c.height);
  }
  const cw = c.width, ch = c.height, a = c.getContext('2d', {willReadFrequently: true}).getImageData(0, 0, cw, ch).data;
  const inside = (x, y) => { const xi = Math.floor(x), yi = Math.floor(y); return xi >= 0 && yi >= 0 && xi < cw && yi < ch && a[(yi * cw + xi) * 4 + 3] > 127; };
  let area = 0; for (let i = 3; i < a.length; i += 4) if (a[i] > 127) area++;
  if (!area) throw new Error('Stage3D.emit.shape: the shape has no opaque pixels');
  const L = o.lattice || 0;
  // the points for cell s at phase (fx, fy) of a cell
  const sample = (s, fx, fy) => { const r = rng(o.seed == null ? 13 : o.seed), pts = [], sy = L ? s * L : s;
    for (let j = 0, y = fy * sy; y < ch; j++, y += sy) for (let x = (fx + (L && j % 2 ? 0.5 : 0)) * s; x < cw; x += s) {
      const px = L ? x : x + s * 0.6 * (r() - 0.5), py = L ? y : y + s * 0.6 * (r() - 0.5);
      if (inside(px, py)) pts.push([px, py]); }
    return pts; };
  // the cell s whose count crosses n (the count falls as s grows), by bisection; then a fine search of s and phase
  // for exactly n
  let lo = 0.2, hi = Math.sqrt(area / n / (L || 1)) * 3;
  for (let it = 0; it < 40; it++) { const m = (lo + hi) / 2; if (sample(m, 0.5, 0.5).length >= n) lo = m; else hi = m; }
  let pts = null, cell = lo, over = null;
  search: for (let k = 0; k <= 160; k++) for (const sg of [1, -1]) { const sc = lo * (1 + sg * k * 0.0004);
    for (let ph = 0; ph < 25; ph++) { const p = sample(sc, 0.5 + 0.2 * ((ph % 5) - 2), 0.5 + 0.2 * (Math.floor(ph / 5) - 2));
      if (p.length === n) { pts = p; cell = sc; break search; }
      if (p.length > n && (!over || p.length < over.p.length)) over = {p, sc}; } }
  if (!pts) {
    if (!over) throw new Error('Stage3D.emit.shape: could not place ' + n + ' points (raise res)');
    // a few too many: drop those with the fewest neighbours inside (the outline's loosest), evenly
    cell = over.sc; const sy = L ? cell * L : cell, nbr = (x, y) => [[cell, 0], [-cell, 0], [cell / 2, sy], [-cell / 2, sy], [cell / 2, -sy], [-cell / 2, -sy]]
      .reduce((m, [dx, dy]) => m + (inside(x + dx, y + dy) ? 1 : 0), 0);
    const order = over.p.map((q, i) => [nbr(q[0], q[1]), i]).sort((x, y) => x[0] - y[0] || x[1] - y[1]), drop = new Set(order.slice(0, over.p.length - n).map((e) => e[1]));
    pts = over.p.filter((q, i) => !drop.has(i));
  }
  const q = o.quat ? o.quat.clone() : new THREE.Quaternion(), R = new THREE.Vector3(1, 0, 0).applyQuaternion(q), U = new THREE.Vector3(0, 1, 0).applyQuaternion(q);
  const C = V3(o.center || [0, 0, 0]), k = (o.width || 1) / cw;
  const out = pts.map(([x, y]) => { const e = pose(C.clone().addScaledVector(R, (x - cw / 2) * k).addScaledVector(U, (ch / 2 - y) * k), q, o.scale); e.uv = [x, y]; return e; });
  out.pitch = [cell * k, (L ? cell * L : cell) * k]; out.mask = {canvas: c, pitch: [cell, L ? cell * L : cell]};
  return out;
}

// a STREAM past the camera: n items flowing from `from` (world) along `dir` for `length`, on lanes around the axis
// kept `clear` of the middle (nothing flies through the lens), each at its own phase: at(t) -> poses, scale fading in
// over the first tenth and out over the last. Endless, a pure function of t.
function stream(n, o) {
  o = o || {}; const A = V3(o.from || [0, 0, -10]), dir = V3(o.dir || [0, 0, 1]).normalize(), L = o.length || 12, speed = o.speed || 2;
  const ref = Math.abs(dir.y) > 0.9 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
  const ux = new THREE.Vector3().crossVectors(dir, ref).normalize(), uy = new THREE.Vector3().crossVectors(ux, dir).normalize();
  const r = rng(o.seed == null ? 17 : o.seed), clear = o.clear == null ? 0.6 : o.clear, spread = o.spread || 2.5;
  const lanes = []; for (let i = 0; i < n; i++) { const a = r() * Math.PI * 2, rad = clear + (spread - clear) * Math.sqrt(r());
    lanes.push({ox: Math.cos(a) * rad, oy: Math.sin(a) * rad * (o.flat == null ? 0.6 : o.flat), ph: r(), sp: 0.8 + 0.4 * r(), roll: (r() - 0.5) * 0.8}); }
  const q0 = o.quat ? o.quat.clone() : new THREE.Quaternion();
  return {at: (t) => lanes.map((l) => { const s = ((l.ph + t * speed * l.sp / L) % 1 + 1) % 1;
    const p = A.clone().addScaledVector(dir, s * L).addScaledVector(ux, l.ox).addScaledVector(uy, l.oy);
    const q = q0.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), l.roll + s * 0.6));
    return {pos: p, quat: q, scale: (o.scale || 1) * Math.min(1, s / 0.1, (1 - s) / 0.1), u: 1, on: true}; })};
}

// pair starts with ends by place (both ordered along a Morton curve over their spread), so neighbours fly to
// neighbours and the swarm does not cross itself -> ends reordered
function assign(starts, ends) {
  const key = (P) => { const bb = new THREE.Box3(); P.forEach((p) => bb.expandByPoint(p.pos)); const s = bb.getSize(new THREE.Vector3());
    // the two widest axes of the set
    const ax = ['x', 'y', 'z'].sort((a, b) => s[b] - s[a]).slice(0, 2);
    return P.map((p, i) => { let m = 0; const u = Math.floor(1023 * (p.pos[ax[0]] - bb.min[ax[0]]) / (s[ax[0]] || 1)), v = Math.floor(1023 * (p.pos[ax[1]] - bb.min[ax[1]]) / (s[ax[1]] || 1));
      for (let b = 0; b < 10; b++) m |= ((u >> b) & 1) << (2 * b) | ((v >> b) & 1) << (2 * b + 1); return [m, i]; }).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((e) => e[1]); };
  if (starts.length !== ends.length) throw new Error('Stage3D.emit.assign: ' + starts.length + ' starts and ' + ends.length + ' ends');
  const so = key(starts), eo = key(ends), out = new Array(ends.length);
  so.forEach((si, k) => { out[si] = ends[eo[k]]; });
  return out;
}

// ---------------------------------------------------------------------------------------------------------------
// THE SWARM: from -> to over time.
//   objects (Object3D[]) or mesh (an InstancedMesh, e.g. instanced()); from / to: poses (one each per item; a single
//   start pose is shared; an end's `dim` fades in over the flight); start (s); stagger: seconds between items, or
//   {each, accel: [first, last] (intervals shrinking from first to last: a pile-up that quickens), order: 'index' |
//   'reverse' | 'random' | 'farthest' (longest flights first: the far places fill before the near ones they would
//   cross)} or an array of start times; dur (s, or [min, max] by seed); path: 'bezier' (lift along the
//   start's face normal by `lift`, then curve in along the end's normal from `arrive`), 'ballistic' (thrown under
//   `gravity` [x, y, z] to land exactly), 'spring' (released toward the end with `damping` 0..1, 1 = no overshoot;
//   `freq` Hz); spin (rad of roll in flight, by seed); float: {amp (world), period (s), turn (rad)}: the idle drift
//   after arrival; before: 'hide' (default) | 'show'.
//   clear: {st, cam: (t) => pose, margin: 5, delays: [0, 0.06, 0.12, 0.2, 0.3, 0.45, 0.6]} (bezier, objects): NO CARD PASSES BEHIND
//   ANOTHER. Each card's route is chosen from a few lifts, bows (an arc to either side of the straight line as the
//   camera sees it) and durations, and only if none clears, a slightly later start, so that seen through the film's
//   camera at every frame of its flight it overlaps no other card; up to four passes, each card re-choosing against
//   the others. sw.starts then holds the chosen starts (a screen that hides each element as its card leaves reads
//   them); sw.conflicts counts the cards that still come within `margin` px of another (their boxes may still be apart).
//   sw.at(t) -> [{pos, quat, scale, u (0..1 flight), on, dim}] (pure); sw.apply(t) poses the objects / instances.
function swarm(o) {
  const n = o.objects ? o.objects.length : o.mesh ? o.mesh.count : o.to.length;
  if (o.to.length !== n) throw new Error('Stage3D.emit.swarm: ' + n + ' items but ' + o.to.length + ' end poses');
  const from = o.from.length === 1 ? Array(n).fill(o.from[0]) : o.from;
  if (from.length !== n) throw new Error('Stage3D.emit.swarm: ' + n + ' items but ' + from.length + ' start poses');
  const r = rng(o.seed == null ? 21 : o.seed), t0 = o.start || 0;
  // start times
  let T;
  if (Array.isArray(o.stagger)) T = o.stagger.slice();
  else {
    const s = typeof o.stagger === 'object' && o.stagger ? o.stagger : {each: o.stagger || 0}, idx = [...Array(n).keys()];
    // 'farthest': the longest flights first, so a card never has to cross the places already filled nearer its start
    if (s.order === 'farthest') idx.sort((x, y) => o.to[y].pos.distanceTo(from[y].pos) - o.to[x].pos.distanceTo(from[x].pos) || x - y);
    else if (s.order === 'reverse') idx.reverse(); else if (s.order === 'random') for (let i = n - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [idx[i], idx[j]] = [idx[j], idx[i]]; }
    T = new Array(n); let acc = 0;
    idx.forEach((it, k) => { T[it] = t0 + acc;
      const f = n > 1 ? k / (n - 1) : 1; acc += s.accel ? s.accel[0] * Math.pow(s.accel[1] / s.accel[0], f) : (s.each || 0); });
  }
  const D = from.map(() => (Array.isArray(o.dur) ? o.dur[0] + r() * (o.dur[1] - o.dur[0]) : o.dur || 1.2));
  const spin = from.map(() => (r() - 0.5) * 2 * (o.spin || 0)), ph = from.map(() => [r() * 6.283, r() * 6.283, r() * 6.283]);
  const path = o.path || 'bezier', lift = o.lift == null ? 0.3 : o.lift, arrive = o.arrive == null ? 0.25 : o.arrive;
  const G = V3(o.gravity || [0, -9.8, 0]), zeta = o.damping == null ? 1 : o.damping, om = 2 * Math.PI * (o.freq || 1.2);
  const ease = o.ease || easeOutQuint, Z = new THREE.Vector3(0, 0, 1), UP = new THREE.Vector3(0, 1, 0);
  const fl = o.float || null;
  // each item's route: a lift multiplier, a bow (share of the flight's length the curve bends to one side of the
  // straight line, across it as the film's camera sees it) and a duration multiplier; the default is the plain route
  const V = from.map(() => ({lift: 1, bow: 0, dur: 1, delay: 0}));
  // the bow's side: across the line as the clearing camera sees it at the landing (else the world's up, made square to it)
  const look = (i) => { if (!o.clear) return null; o.clear.st.toScreen([0, 0, 0], o.clear.cam(T[i] + D[i])); return o.clear.st.camera.getWorldDirection(new THREE.Vector3()); };
  const bowDir = from.map((a, i) => { const d = o.to[i].pos.clone().sub(a.pos), L = d.length(); if (L < 1e-9) return new THREE.Vector3();
    d.divideScalar(L); const f = look(i), b = f ? new THREE.Vector3().crossVectors(f, d) : UP.clone().addScaledVector(d, -UP.dot(d));
    return b.lengthSq() < 1e-9 ? new THREE.Vector3() : b.normalize().multiplyScalar(L); });
  const one = (i, t, v) => {
    const a = from[i], b = o.to[i], Ti = T[i] + (v.delay || 0), Di = D[i] * (v.dur || 1), u = (t - Ti) / Di, dim0 = a.dim == null ? 1 : a.dim, dim1 = b.dim == null ? 1 : b.dim;
    if (u <= 0) return {pos: a.pos.clone(), quat: a.quat.clone(), scale: a.scale, u: 0, on: u === 0 || o.before === 'show', dim: dim0};
    const k = ease(u), n0 = Z.clone().applyQuaternion(a.quat), n1 = Z.clone().applyQuaternion(b.quat);
    let p;
    if (path === 'ballistic') {
      const Dt = Di, tau = Math.min(u, 1) * Dt, v0 = b.pos.clone().sub(a.pos).addScaledVector(G, -0.5 * Dt * Dt).divideScalar(Dt);
      p = a.pos.clone().addScaledVector(v0, tau).addScaledVector(G, 0.5 * tau * tau);
    } else if (path === 'spring') {
      // x'' = -om^2 x - 2 zeta om x', x(0) = a - b, x'(0) = lift * om along the start normal; the last 15 % of the
      // flight eases any residual to zero, so it lands exactly at u = 1
      const tau = Math.min(u, 1) * Di, x0 = a.pos.clone().sub(b.pos), v0 = n0.clone().multiplyScalar(lift * om);
      let x;
      if (zeta >= 1) { const e = Math.exp(-om * tau); x = x0.clone().multiplyScalar(e * (1 + om * tau)).addScaledVector(v0, tau * e); }
      else { const wd = om * Math.sqrt(1 - zeta * zeta), e = Math.exp(-zeta * om * tau);
        x = x0.clone().multiplyScalar(e * (Math.cos(wd * tau) + zeta * om / wd * Math.sin(wd * tau))).addScaledVector(v0, e * Math.sin(wd * tau) / wd); }
      const land = 1 - easeInOut((u - 0.85) / 0.15);
      p = b.pos.clone().addScaledVector(x, u >= 1 ? 0 : land);
    } else {
      // it leaves straight out along its face's normal; the bow bends only the approach, into its place
      const P1 = a.pos.clone().addScaledVector(n0, lift * v.lift), P2 = b.pos.clone().addScaledVector(n1, arrive).addScaledVector(bowDir[i], v.bow);
      const s = k, s1 = 1 - s;
      p = a.pos.clone().multiplyScalar(s1 * s1 * s1).addScaledVector(P1, 3 * s1 * s1 * s).addScaledVector(P2, 3 * s1 * s * s).addScaledVector(b.pos, s * s * s);
    }
    const q = a.quat.clone().slerp(b.quat, easeInOut(Math.min(1, u * 1.15)));
    if (spin[i]) q.multiply(new THREE.Quaternion().setFromAxisAngle(Z, spin[i] * Math.sin(Math.PI * clamp01(u))));
    const sc = a.scale + (b.scale - a.scale) * easeOutCubic(Math.min(1, u * 1.1));
    // idle float after arrival: a slow drift in the end pose's own plane, ramping in, never a jump
    if (fl && u > 1) {
      const ta = t - Ti - Di, ramp = easeInOut(ta / 0.8), w = 2 * Math.PI / (fl.period || 4), A = (fl.amp || 0.01) * ramp;
      const R = new THREE.Vector3(1, 0, 0).applyQuaternion(b.quat), U = new THREE.Vector3(0, 1, 0).applyQuaternion(b.quat);
      p.addScaledVector(R, A * (Math.sin(w * ta + ph[i][0]) - Math.sin(ph[i][0]))).addScaledVector(U, A * 0.8 * (Math.sin(w * 0.83 * ta + ph[i][1]) - Math.sin(ph[i][1])));
      const turn = fl.turn == null ? 0.04 : fl.turn;
      if (turn) q.multiply(new THREE.Quaternion().setFromAxisAngle(UP, turn * ramp * (Math.sin(w * 0.7 * ta + ph[i][2]) - Math.sin(ph[i][2]))));
    }
    return {pos: p, quat: q, scale: sc, u: clamp01(u), on: true, dim: dim0 + (dim1 - dim0) * easeInOut(u)};
  };
  const at = (t) => { const out = new Array(n); for (let i = 0; i < n; i++) out[i] = one(i, t, V[i]); return out; };
  const sw = {n, starts: T, durs: D, at, shadows: null, objects: o.objects, conflicts: 0};
  if (o.clear && o.objects && path === 'bezier') {
    const c = o.clear, st = c.st, m = c.margin == null ? 5 : c.margin, fps = c.fps || 20;
    const size = o.objects.map((ob) => ob.userData.size), dep = o.objects.map((ob) => ob.userData.depth || 0);
    // each sampled frame's projection, once (the camera path is fixed): world -> frame px without aiming the camera
    const W = st.renderer.domElement.clientWidth || st.renderer.domElement.width, H = st.renderer.domElement.clientHeight || st.renderer.domElement.height;
    const PM = new Map(), proj = (t) => { const key = Math.round(t * 1e4); if (!PM.has(key)) { st.toScreen([0, 0, 0], c.cam(t)); const cm = st.camera;
      cm.updateMatrixWorld(); PM.set(key, new THREE.Matrix4().multiplyMatrices(cm.projectionMatrix, cm.matrixWorldInverse)); } return PM.get(key); };
    const P = new THREE.Vector3();
    const box = (s, i, M) => { const [w, h] = size[i], b = {x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity};
      for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { P.set(x * w / 2, y * h / 2, dep[i] / 2).multiplyScalar(s.scale).applyQuaternion(s.quat).add(s.pos).applyMatrix4(M);
        const sx = (P.x + 1) / 2 * W, sy = (1 - P.y) / 2 * H;
        b.x0 = Math.min(b.x0, sx); b.y0 = Math.min(b.y0, sy); b.x1 = Math.max(b.x1, sx); b.y1 = Math.max(b.y1, sy); }
      return b; };
    const ov = (A, B) => Math.max(0, Math.min(A.x1, B.x1) - Math.max(A.x0, B.x0) + 2 * m) * Math.max(0, Math.min(A.y1, B.y1) - Math.max(A.y0, B.y0) + 2 * m);
    const VARS = [], delays = c.delays || [0, 0.06, 0.12, 0.2, 0.3, 0.45, 0.6];
    // routes first; a later start only when no route clears (c.delays: the waits it may add, s)
    for (const dl of delays) for (const dr of [1, 0.8, 1.25]) for (const l of [1, 0.5, 1.6])
      for (const bw of [0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9, 1.2, -1.2]) VARS.push({lift: l, bow: bw, dur: dr, delay: dl});
    // the plainest route that clears wins: the smallest bow first, then lift and duration nearest the plain ones
    VARS.sort((x, y) => x.delay - y.delay || Math.abs(x.bow) - Math.abs(y.bow) || Math.abs(x.lift - 1) - Math.abs(y.lift - 1) || Math.abs(x.dur - 1) - Math.abs(y.dur - 1));
    const order = [...Array(n).keys()].sort((x, y) => T[x] - T[y] || x - y), dmax = Math.max(0, ...delays);
    const times = (i) => { const ts = [], e = T[i] + dmax + D[i] * 1.25; for (let t = T[i]; t <= e + 1e-9; t += 1 / fps) ts.push(t); return ts; };
    // what card i overlaps with route v, against the others' boxes `fr` (fixed while it chooses); stops past `stop`
    const others = (i) => times(i).map((t) => { const M = proj(t); return {t, M, boxes: [...Array(n).keys()].filter((j) => j !== i)
      .map((j) => { const sj = one(j, t, V[j]); return sj.on ? box(sj, j, M) : null; }).filter(Boolean)}; });
    const overlap = (i, v, fr, stop) => { let tot = 0;
      for (const f of fr) { const si = one(i, f.t, v); if (!si.on) continue; const bi = box(si, i, f.M);
        for (const bj of f.boxes) tot += ov(bi, bj); if (tot >= stop) break; }
      return tot; };
    for (let pass = 0; pass < 6; pass++) {
      let changed = false;
      for (const i of order) {
        const fr = others(i); let best = V[i], bc = overlap(i, V[i], fr, Infinity);
        if (bc > 0) for (const v of VARS) { const tot = overlap(i, v, fr, bc); if (tot < bc) { bc = tot; best = v; if (!tot) break; } }
        if (best !== V[i]) { V[i] = best; changed = true; }
      }
      if (!changed) break;
    }
    const cost = (i) => overlap(i, V[i], others(i), Infinity);
    sw.conflicts = order.reduce((a, i) => a + (cost(i) > 0 ? 1 : 0), 0);
    sw.routes = V; sw.durs = D.map((d, i) => d * V[i].dur); sw.starts = T.map((t, i) => t + V[i].delay);
  }
  const M = new THREE.Matrix4(), S = new THREE.Vector3();
  sw.apply = (t) => {
    const s = at(t);
    if (o.objects) o.objects.forEach((ob, i) => { ob.visible = s[i].on; ob.position.copy(s[i].pos); ob.quaternion.copy(s[i].quat); ob.scale.setScalar(s[i].scale);
      if (ob.userData.setDim && ob.userData.dim !== s[i].dim) ob.userData.setDim(s[i].dim);
      // a card still lying on the glass it came from is not two panels fighting for one place
      if (ob.userData.emitted) ob.userData.contactOk = s[i].u < 0.06; });
    else if (o.mesh) { for (let i = 0; i < n; i++) { M.compose(s[i].pos, s[i].quat, S.setScalar(s[i].on ? s[i].scale : 0)); o.mesh.setMatrixAt(i, M); }
      o.mesh.instanceMatrix.needsUpdate = true; }
    if (sw.shadows) sw.shadows(s);
    return s;
  };
  return sw;
}

// SOFT CONTACT SHADOWS on a floor at world height y: one soft dark ellipse under each item (one draw for all), as big
// as the item's footprint, growing and fading as it rises (`fade`: the height where it is gone) — what tells the eye an
// object is near a surface or resting on it. size: the item's [w, h] at scale 1 (default its userData.size).
function shadows(st, sw, o) {
  o = o || {}; const n = sw.n, y = o.y || 0, fade = o.fade || 0.6, op = o.opacity == null ? 0.45 : o.opacity;
  const geo = new THREE.PlaneGeometry(1, 1); geo.rotateX(-Math.PI / 2);
  const alpha = new THREE.InstancedBufferAttribute(new Float32Array(n), 1); geo.setAttribute('aAlpha', alpha);
  const mat = new THREE.ShaderMaterial({transparent: true, depthWrite: false, uniforms: {col: {value: new THREE.Color(o.color || '#000000')}},
    vertexShader: 'attribute float aAlpha; varying float vA; varying vec2 vUv; void main() { vA = aAlpha; vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform vec3 col; varying float vA; varying vec2 vUv; void main() { float r = length(vUv * 2.0 - 1.0); float f = 1.0 - smoothstep(0.15, 1.0, r); gl_FragColor = vec4(col, vA * f * f); }'});
  const mesh = new THREE.InstancedMesh(geo, mat, n); mesh.frustumCulled = false; mesh.renderOrder = -1; st.scene.add(mesh);
  const size = (i) => o.size || (sw.objects && sw.objects[i].userData.size) || [0.1, 0.1];
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), E = new THREE.Euler(), P = new THREE.Vector3(), S = new THREE.Vector3();
  sw.shadows = (s) => {
    for (let i = 0; i < n; i++) {
      const h = Math.max(0, s[i].pos.y - y), [w, d] = size(i), k = s[i].scale, g = 1 + 1.5 * h / fade;
      E.setFromQuaternion(s[i].quat, 'YXZ'); Q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), E.y);
      M.compose(P.set(s[i].pos.x, y + 0.0015, s[i].pos.z), Q, S.set(w * k * 1.15 * g, 1, Math.max(d, w * 0.5) * k * 1.15 * g));
      mesh.setMatrixAt(i, M); alpha.array[i] = s[i].on ? op * Math.max(0, 1 - h / fade) : 0;
    }
    mesh.instanceMatrix.needsUpdate = true; alpha.needsUpdate = true;
  };
  return mesh;
}

// where each object's face lands in the frame from the pose `cam`: [{x0, y0, x1, y1}] in CSS px (a check that a
// layout keeps every card inside the safe area, also while it floats)
function rects(st, objs, cam) {
  st.toScreen([0, 0, 0], cam);
  return objs.map((ob) => { ob.updateWorldMatrix(true, false); const [w, h] = ob.userData.size, z = (ob.userData.depth || 0) / 2, b = {x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity};
    for (const [x, yy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { const [sx, sy] = st.toScreen(new THREE.Vector3(x * w / 2, yy * h / 2, z).applyMatrix4(ob.matrixWorld));
      b.x0 = Math.min(b.x0, sx); b.y0 = Math.min(b.y0, sy); b.x1 = Math.max(b.x1, sx); b.y1 = Math.max(b.y1, sy); }
    return b; });
}

export {fromScreen, fromRegion, fromBox, elements, card, instanced, compose, constellation, pile, shape, stream, assign, swarm, shadows, rects, frameBox};
