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
// colour, and its own picture (the element alone, everything else hidden, at `scale` px per layout px).

async function elements(spec, sels, o) {
  o = o || {}; const [w, h] = spec.size, scale = o.scale || 6;
  const fontsCss = await fontFaces(spec.fonts), css = await inlineRefs(spec.css || ''), body = await inlineRefs(spec.html);
  if (!document.getElementById('__s3d_fonts')) { const s = document.createElement('style'); s.id = '__s3d_fonts'; document.head.appendChild(s); }
  const fs = document.getElementById('__s3d_fonts'); if (fontsCss && !fs.textContent.includes(fontsCss)) fs.textContent += fontsCss;
  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;left:0;top:0;width:' + w + 'px;height:' + h + 'px;visibility:hidden;pointer-events:none;z-index:-1;overflow:hidden';
  document.body.appendChild(host);
  const sh = host.attachShadow({mode: 'open'});
  sh.innerHTML = '<style>:host{all:initial}' + css + '</style><div id="__r" style="width:' + w + 'px;height:' + h + 'px;position:relative;overflow:hidden">' + body + '</div>';
  await document.fonts.ready;
  const R = sh.getElementById('__r').getBoundingClientRect(), out = [];
  for (const sel of sels) {
    const all = sh.querySelectorAll(sel);
    if (all.length !== 1) { host.remove(); throw new Error('Stage3D.emit.elements: "' + sel + '" matches ' + all.length + ' elements of the screen (it must name one)'); }
    const el = all[0], b = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const rect = {x: b.left - R.left, y: b.top - R.top, w: b.width, h: b.height};
    const rad = (v) => { const s = String(v).split(' ')[0]; const n = parseFloat(s) || 0;
      return Math.min(s.endsWith('%') ? n / 100 * Math.min(rect.w, rect.h) : n, rect.w / 2, rect.h / 2); };
    const radii = [rad(cs.borderTopLeftRadius), rad(cs.borderTopRightRadius), rad(cs.borderBottomRightRadius), rad(cs.borderBottomLeftRadius)];
    out.push({sel, rect, radii});
  }
  host.remove();
  // each element's picture: the whole screen laid out again inside an SVG whose viewBox is the element's rect, every
  // other element hidden (visibility, so the layout does not move)
  for (const e of out) {
    const root = document.createElement('div'); root.setAttribute('xmlns', 'http://www.w3.org/1999/xhtml');
    root.setAttribute('style', 'width:' + w + 'px;height:' + h + 'px;overflow:hidden;position:relative;margin:0');
    root.setAttribute('data-emit-root', '');
    root.innerHTML = '<style>' + fontsCss + css + '[data-emit-root] *{visibility:hidden !important}[data-emit-root] [data-emit-on],'
      + '[data-emit-root] [data-emit-on] *{visibility:visible !important}</style>' + body;
    root.querySelector(e.sel).setAttribute('data-emit-on', '');
    const cw = Math.max(2, Math.round(e.rect.w * scale)), ch = Math.max(2, Math.round(e.rect.h * scale));
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="' + cw + '" height="' + ch + '" viewBox="' + e.rect.x + ' ' + e.rect.y + ' ' + e.rect.w + ' ' + e.rect.h
      + '"><foreignObject x="0" y="0" width="' + w + '" height="' + h + '">' + new XMLSerializer().serializeToString(root) + '</foreignObject></svg>';
    const im = new Image(); im.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg); await im.decode();
    const c = document.createElement('canvas'); c.width = cw; c.height = ch; const g = c.getContext('2d', {willReadFrequently: true});
    g.drawImage(im, 0, 0, cw, ch);
    // the body colour: the element's own fill at the middle of its top and bottom edges (padding, never its text)
    const px = (x, y) => g.getImageData(Math.round(x), Math.round(y), 1, 1).data, m = Math.max(1, Math.round(scale * 1.5));
    const a = px(cw / 2, m), z = px(cw / 2, ch - 1 - m);
    e.bg = 'rgb(' + [0, 1, 2].map((k) => Math.round((a[k] + z[k]) / 2)).join(',') + ')';
    e.canvas = c; e.scale = scale;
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

// an element (from elements()) as a physical card at `px` world units per layout px: a slab with the element's exact
// outline (its four radii) and a thickness (`depth`, default 9 % of its height: a bubble reads as an object, not a
// sheet), body in its own colour, its picture on the face (lit, with `glow` of its own light so a UI colour stays true).
// userData: size [w, h], depth, kind 'panel', rect (layout px). Added to the scene; place it by its pose.
function card(st, el, o) {
  o = o || {};
  if (!(o.px > 0)) throw new Error('Stage3D.emit.card: give px, the world size of one layout px (fromScreen(...).px or st.screenPoint(dev, 0, 0).px)');
  const w = el.rect.w * o.px, h = el.rect.h * o.px, d = o.depth || 0.09 * h, rad = el.radii.map((r) => r * o.px), b = Math.min(d * 0.3, Math.min(...rad) * 0.9 + 1e-5);
  const g = new THREE.Group();
  const inner = rr4(w - 2 * b, h - 2 * b, rad.map((r) => Math.max(1e-4, r - b)));
  const sg = new ExtrudeGeometry(inner, {depth: Math.max(1e-6, d - 2 * b), bevelEnabled: true, bevelThickness: b, bevelSize: b, bevelSegments: 4, curveSegments: 16});
  sg.translate(0, 0, -(d - 2 * b) / 2); sg.computeVertexNormals();
  const rough = o.roughness == null ? 0.42 : o.roughness;
  const slab = new THREE.Mesh(sg, new THREE.MeshStandardMaterial({color: o.color || el.bg, roughness: rough}));
  slab.castShadow = true; slab.receiveShadow = true;
  const fg = new THREE.ShapeGeometry(rr4(w, h, rad), 16), uv = fg.attributes.uv, p = fg.attributes.position;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, p.getY(i) / h + 0.5);
  const tex = new THREE.CanvasTexture(el.canvas); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = st.renderer.capabilities.getMaxAnisotropy();
  const glow = o.glow == null ? 0.25 : o.glow;
  const face = new THREE.Mesh(fg, new THREE.MeshStandardMaterial({map: tex, transparent: true, roughness: rough,
    emissive: glow ? '#ffffff' : '#000000', emissiveMap: glow ? tex : null, emissiveIntensity: glow}));
  face.position.z = d / 2 + Math.max(1e-5, d * 0.01); face.receiveShadow = true;
  g.add(slab, face);
  g.name = o.name || el.sel; g.userData = {kind: 'panel', size: [w, h], depth: d, rect: el.rect, tex};
  st.scene.add(g);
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
// next one kept close to those placed (`cohesion`) so the group reads as one shape; mode 'orbit' lays them round
// `center` at `radius` instead, in weight order from `angle`. Deterministic; throws when an item cannot fit.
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
    let best = null, bc = Infinity;
    for (const [cx, cy] of jit) {
      const R = {x0: cx - hw, y0: cy - hh, x1: cx + hw, y1: cy + hh};
      if (R.x0 < sx0 || R.y0 < sy0 || R.x1 > sx1 || R.y1 > sy1) continue;
      if (keep.some((b) => R.x0 < b.x1 && R.x1 > b.x0 && R.y0 < b.y1 && R.y1 > b.y0)) continue;
      let near = Infinity, bad = false;
      for (const q of placed) { const e = edge(R, q); if (e < Math.max(g, q.g)) { bad = true; break; } near = Math.min(near, e); }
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
      if (c < bc) { bc = c; best = R; }
    }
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

// A CONSTELLATION for the end camera `cam`: items [{w, h, weight, off?}] (world size at scale 1, weight 0..1) composed in the
// frame (compose's rules; o.avoid = objects whose silhouettes stay clear, o.keepOut = extra frame boxes, e.g. the
// caption band) at px[0]..px[1] frame px per world unit by weight, then put back into the world at depth[1]..depth[0]
// (heavier = nearer: the layers part as the camera moves), facing the camera with a small seeded tilt (`tilt` rad),
// never below `floor` (world y). -> {ends, rects, cam}.
function constellation(st, items, o) {
  o = o || {}; const cf = camFrame(st, o.cam), H = st.renderer.domElement.clientHeight || st.renderer.domElement.height;
  const W = st.renderer.domElement.clientWidth || st.renderer.domElement.width;
  const px = o.px || [600, 1000], dep = o.depth || [4, 5], r = rng(o.seed == null ? 9 : o.seed), tilt = o.tilt == null ? 0.12 : o.tilt;
  const k = items.map((it) => px[0] + (px[1] - px[0]) * clamp01(it.weight || 0));
  const d = items.map((it) => dep[1] + (dep[0] - dep[1]) * clamp01(it.weight || 0));
  const keepOut = (o.keepOut || []).concat((o.avoid || []).map((ob) => frameBox(st, ob, o.cam)));
  const floor = o.floor == null ? -Infinity : o.floor;
  const rects = compose(items.map((it, i) => ({w: it.w * k[i], h: it.h * k[i], weight: it.weight})), {...o, width: W, height: H, keepOut, pad: o.pad == null ? 16 : o.pad,
    accept: (i, R) => unproject(st, cf, (R.x0 + R.x1) / 2, R.y1, d[i]).y > floor + 0.02 && (!o.accept || o.accept(i, R))});
  const ends = items.map((it, i) => {
    const R = rects[i], c = unproject(st, cf, R.x + R.w / 2, R.y + R.h / 2, d[i]);
    const sc = R.w / H * 2 * d[i] * cf.tan / it.w;   // the frame width R.w at distance d
    const q = cf.quat.clone().multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler((r() - 0.5) * tilt, (r() - 0.5) * 2 * tilt, (r() - 0.5) * tilt * 0.5)));
    // `off`: where the object's own origin sits from the item's box centre (an avatar beside a bubble widens the box)
    if (it.off) c.addScaledVector(new THREE.Vector3(1, 0, 0).applyQuaternion(q), it.off[0] * sc).addScaledVector(new THREE.Vector3(0, 1, 0).applyQuaternion(q), it.off[1] * sc);
    return pose(c, q, sc);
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
// Sampling is a jittered grid (each point within the middle 60 % of its cell: no two closer than 0.4 cell, no lines)
// whose cell is solved so exactly n points land inside.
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
  const sample = (s) => { const r = rng(o.seed == null ? 13 : o.seed), pts = [];
    for (let y = 0; y < ch; y += s) for (let x = 0; x < cw; x += s) { const px = x + s * (0.5 + 0.6 * (r() - 0.5)), py = y + s * (0.5 + 0.6 * (r() - 0.5)); if (inside(px, py)) pts.push([px, py]); }
    return pts; };
  // the cell size s that gives at least n points (the count falls as s grows): bisection, then the surplus dropped
  // evenly along the scan order
  let lo = 0.2, hi = Math.sqrt(area / n) * 3, pts = null;
  for (let it = 0; it < 30; it++) { const s = (lo + hi) / 2, p = sample(s); if (p.length >= n) { lo = s; pts = p; } else hi = s; }
  if (!pts) pts = sample(lo);
  if (pts.length < n) throw new Error('Stage3D.emit.shape: could not place ' + n + ' points (raise res)');
  const keep = []; for (let i = 0; i < n; i++) keep.push(pts[Math.floor(i * pts.length / n)]);
  const q = o.quat ? o.quat.clone() : new THREE.Quaternion(), R = new THREE.Vector3(1, 0, 0).applyQuaternion(q), U = new THREE.Vector3(0, 1, 0).applyQuaternion(q);
  const C = V3(o.center || [0, 0, 0]), k = (o.width || 1) / cw;
  return keep.map(([x, y]) => pose(C.clone().addScaledVector(R, (x - cw / 2) * k).addScaledVector(U, (ch / 2 - y) * k), q, o.scale));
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
//   start pose is shared); start (s); stagger: seconds between items, or {each, accel: [first, last] (intervals
//   shrinking from first to last: a pile-up that quickens), order: 'index' | 'reverse' | 'random'} or an array of start
//   times; dur (s, or [min, max] by seed); path: 'bezier' (lift along the start's face normal by `lift`, then curve in
//   along the end's normal from `arrive`), 'ballistic' (thrown under `gravity` [x, y, z] to land exactly), 'spring'
//   (released toward the end with `damping` 0..1, 1 = no overshoot; `freq` Hz); spin (rad of roll in flight, by seed);
//   float: {amp (world), period (s), turn (rad)}: the idle drift after arrival; before: 'hide' (default) | 'show'.
//   sw.at(t) -> [{pos, quat, scale, u (0..1 flight), on}] (pure); sw.apply(t) poses the objects / instances.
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
    if (s.order === 'reverse') idx.reverse(); else if (s.order === 'random') for (let i = n - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [idx[i], idx[j]] = [idx[j], idx[i]]; }
    T = new Array(n); let acc = 0;
    idx.forEach((it, k) => { T[it] = t0 + acc;
      const f = n > 1 ? k / (n - 1) : 1; acc += s.accel ? s.accel[0] * Math.pow(s.accel[1] / s.accel[0], f) : (s.each || 0); });
  }
  const D = from.map(() => (Array.isArray(o.dur) ? o.dur[0] + r() * (o.dur[1] - o.dur[0]) : o.dur || 1.2));
  const spin = from.map(() => (r() - 0.5) * 2 * (o.spin || 0)), ph = from.map(() => [r() * 6.283, r() * 6.283, r() * 6.283]);
  const path = o.path || 'bezier', lift = o.lift == null ? 0.3 : o.lift, arrive = o.arrive == null ? 0.25 : o.arrive;
  const G = V3(o.gravity || [0, -9.8, 0]), zeta = o.damping == null ? 1 : o.damping, om = 2 * Math.PI * (o.freq || 1.2);
  const ease = o.ease || easeOutQuint, Z = new THREE.Vector3(0, 0, 1);
  const fl = o.float || null;
  const at = (t) => {
    const out = new Array(n);
    for (let i = 0; i < n; i++) {
      const a = from[i], b = o.to[i], u = (t - T[i]) / D[i];
      if (u <= 0) { out[i] = {pos: a.pos.clone(), quat: a.quat.clone(), scale: a.scale, u: 0, on: u === 0 || o.before === 'show'}; continue; }
      const k = ease(u), n0 = Z.clone().applyQuaternion(a.quat), n1 = Z.clone().applyQuaternion(b.quat);
      let p;
      if (path === 'ballistic') {
        const Dt = D[i], tau = Math.min(u, 1) * Dt, v0 = b.pos.clone().sub(a.pos).addScaledVector(G, -0.5 * Dt * Dt).divideScalar(Dt);
        p = a.pos.clone().addScaledVector(v0, tau).addScaledVector(G, 0.5 * tau * tau);
      } else if (path === 'spring') {
        // x'' = -om^2 x - 2 zeta om x', x(0) = a - b, x'(0) = lift * om along the start normal; the last 15 % of the
        // flight eases any residual to zero, so it lands exactly at u = 1
        const tau = Math.min(u, 1) * D[i] * 1.0, x0 = a.pos.clone().sub(b.pos), v0 = n0.clone().multiplyScalar(lift * om);
        let x;
        if (zeta >= 1) { const e = Math.exp(-om * tau); x = x0.clone().multiplyScalar(e * (1 + om * tau)).addScaledVector(v0, tau * e); }
        else { const wd = om * Math.sqrt(1 - zeta * zeta), e = Math.exp(-zeta * om * tau);
          x = x0.clone().multiplyScalar(e * (Math.cos(wd * tau) + zeta * om / wd * Math.sin(wd * tau))).addScaledVector(v0, e * Math.sin(wd * tau) / wd); }
        const land = 1 - easeInOut((u - 0.85) / 0.15);
        p = b.pos.clone().addScaledVector(x, u >= 1 ? 0 : land);
      } else {
        const P1 = a.pos.clone().addScaledVector(n0, lift), P2 = b.pos.clone().addScaledVector(n1, arrive), s = k, s1 = 1 - s;
        p = a.pos.clone().multiplyScalar(s1 * s1 * s1).addScaledVector(P1, 3 * s1 * s1 * s).addScaledVector(P2, 3 * s1 * s * s).addScaledVector(b.pos, s * s * s);
      }
      const q = a.quat.clone().slerp(b.quat, easeInOut(Math.min(1, u * 1.15)));
      if (spin[i]) q.multiply(new THREE.Quaternion().setFromAxisAngle(Z, spin[i] * Math.sin(Math.PI * clamp01(u))));
      const sc = a.scale + (b.scale - a.scale) * easeOutCubic(Math.min(1, u * 1.1));
      // idle float after arrival: a slow drift in the end pose's own plane, ramping in, never a jump
      if (fl && u > 1) {
        const ta = t - T[i] - D[i], ramp = easeInOut(ta / 0.8), w = 2 * Math.PI / (fl.period || 4), A = (fl.amp || 0.01) * ramp;
        const R = new THREE.Vector3(1, 0, 0).applyQuaternion(b.quat), U = new THREE.Vector3(0, 1, 0).applyQuaternion(b.quat);
        p.addScaledVector(R, A * (Math.sin(w * ta + ph[i][0]) - Math.sin(ph[i][0]))).addScaledVector(U, A * 0.8 * (Math.sin(w * 0.83 * ta + ph[i][1]) - Math.sin(ph[i][1])));
        q.multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), (fl.turn == null ? 0.04 : fl.turn) * ramp * (Math.sin(w * 0.7 * ta + ph[i][2]) - Math.sin(ph[i][2]))));
      }
      out[i] = {pos: p, quat: q, scale: sc, u: clamp01(u), on: true};
    }
    return out;
  };
  const M = new THREE.Matrix4(), S = new THREE.Vector3(), sw = {n, starts: T, durs: D, at, shadows: null, objects: o.objects};
  sw.apply = (t) => {
    const s = at(t);
    if (o.objects) o.objects.forEach((ob, i) => { ob.visible = s[i].on; ob.position.copy(s[i].pos); ob.quaternion.copy(s[i].quat); ob.scale.setScalar(s[i].scale); });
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
