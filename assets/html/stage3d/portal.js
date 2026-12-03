// portal.js — SCREEN <-> WORLD TRANSITIONS on a device (st.phone / tablet / laptop) whose screen is HTML: the camera
// dives through the display into the live page and back out (DIVE), a page element leaves the screen as a lit card and
// lands back in its slot (EMERGE), a 3D character passes through the glass and lives in the page as the same lit body
// (CROSS), and the whole frame pulls back into a slot of a larger page (REVEAL). Every frame is a pure function of t.
// WHY: probe_creative B (2026-12-03) wrote its dive by hand in ~200 lines: at the glass the mascot swapped to a flat 2D
// gradient twin (the material broke), the portal was two drawn rings, and the device's texture was the only picture of
// the page, so a deep dive could only magnify pixels.
//
//   const st = Stage3D.create({canvas, transparent: true});   // transparent: 3D can stand over the live page
//   const P = await Stage3D.portal(st, laptop, {html, css, size: [1512, 982], fonts});   // the page the device shows
//   const cam = P.track([{t: 0, pose: wide}, {t: 2, region: {x, y, w, h}}, {t: 4, region: r2}, {t: 6, pose: wide}]);
//   const card = await P.emerge('#card-ink', {leave: 7, land: 9.5, path: (t) => ({pos: [..], rot: [..]})});
//   P.cross(bot); P.ripple(3.1, 700, 320);            // a character that may pass through the glass; the glass moment
//   const spot = P.anchor('#cta', {room: 84});        // a surface to stand on: an element's top edge, room above it
//   window.seek = (t) => P.render(t, cam(t), {scroll: y(t)});   // instead of st.render(pose)
//   const back = Stage3D.reveal(filmEl, outerEl, {slot, view, size: [1920, 1080]});   // back(k), k 0..1
//
// DIVE. track(keys): keys are world poses {t, pose: {pos, look, fov}} or page regions {t, region: {x, y, w, h}, fov?}
// (layout px, the frame's aspect: that region fills the frame square on). One camera path runs through all of them
// (st.cameraPath, monotone: one way between keys); from the first to the last key of a run of regions the camera is INSIDE: the real page is shown as a
// DOM layer under the canvas, placed by the exact projection of the display (a homography, so it is pixel-registered to
// the device's picture at every pose) — sharp at any depth, live (scroll it). Near the hand-off the display's brightness
// rises to 1 and the glass reflection fades, so the texture and the layer agree; hand off where the device's canvas
// meets the frame about 1:1 (a laptop canvas at 2x: a region ~960 layout px wide). While inside, a transparent stage
// draws what stands over the page (cards out, characters, P.over(obj)) with the same camera; fog veils both alike.
// EMERGE. The element is cut at its DOM rect: the screen redraws without it (and the layer too) while the card is out,
// so it is never shown twice; the card is a st.card of the element's own pixels (drawn alone at `scale`x), starts
// unlit and flat in its slot (pixel-identical to the screen), comes off the glass, turns lit (shaded, never tinted), joins the caller's
// path(t); before `land` it returns to the slot the same way and the element is back in the page.
// CROSS. The character keeps its lit body. The part in front of the glass renders as usual (clipped at the glass); the
// part behind it is rendered with the same camera and lights into a texture the display composites over the page
// (with the glass's refraction and a soft drop shadow), so it reads as inside the screen. P.inside(char, x, y,
// {height}) gives the pose of a character standing at layout (x, y) inside, `height` layout px tall; P.anchor finds the
// (x, y) of a surface. A character is the film's own design, never a default (the demo's blob is a placeholder).
// Limits: an opaque stage is hidden while inside (no 3D over the page); a character inside the page has no shadow on
// the DOM layer while the camera is inside.
import * as THREE from 'three';
import * as SCR from './screens.js';

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const ease = (x) => { x = clamp01(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const easeOut = (x) => 1 - Math.pow(1 - clamp01(x), 3);
const LAYER = 7;   // the camera layer the inside render sees: the characters and the lights
const UNLOCK = 'matrix(1,0.0009765625,0,1,0,0)';   // a skewY of 1/1024: text off the whole-pixel grid (base.css)
const OVER = 8;    // what stands over the live page while the camera is inside: cards out, characters, P.over(obj)
// a UI card is a picture: the light may shade it, but not tint it. Its lit diffuse keeps the light's luminance and
// drops its colour (white stays white under a warm key; the demo's white template card came off the screen cream,
// rgb 249/246/242); the specular sheen is kept as grey.
const neutralLight = (sh) => {
  sh.fragmentShader = sh.fragmentShader.replace('#include <opaque_fragment>', `{
    const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);
    float gain = dot(totalDiffuse, LUMA) / max(dot(diffuseColor.rgb, LUMA), 1e-4);
    outgoingLight = diffuseColor.rgb * gain + vec3(dot(totalSpecular, LUMA)) + totalEmissiveRadiance;
  }
  #include <opaque_fragment>`);
};

const VERT = `#include <fog_pars_vertex>
varying vec2 vUv;
void main() { vUv = uv; vec4 mvPosition = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mvPosition;
  #include <fog_vertex>
}`;
// the display while something passes through it: the page (refracted by the glass), the inside render over it
const FRAG = `
uniform sampler2D map; uniform vec3 tint; uniform sampler2D inside; uniform float useInside; uniform vec2 res;
uniform vec4 rip; uniform float aspect; uniform vec2 shadowOff; uniform vec2 toFrame;
varying vec2 vUv;
#include <fog_pars_fragment>
// the glass's height around the contact: a dent while the body presses through, then one ring that runs out and dies
float hgt(vec2 p) {
  float r = length(p), s = rip.z;
  float dent = -0.022 * exp(-r * r / 0.012) * smoothstep(-0.3, 0.0, s) * (1.0 - smoothstep(0.02, 0.22, s));
  float x = r - 0.75 * max(s, 0.0);
  float ring = 0.005 * exp(-x * x / 0.0035) * sin(x * 48.0) * exp(-5.5 * max(s, 0.0)) * step(0.0, s);
  return (dent + ring) * rip.w;
}
void main() {
  vec2 p = (vUv - rip.xy) * vec2(aspect, 1.0), e = vec2(0.002, 0.0);
  vec2 g = vec2(hgt(p + e.xy) - hgt(p - e.xy), hgt(p + e.yx) - hgt(p - e.yx)) / 0.004;
  vec2 off = g * 0.05 / vec2(aspect, 1.0);
  vec3 col = texture2D(map, vUv - off).rgb * tint;
  if (useInside > 0.5) {
    vec2 fc = gl_FragCoord.xy / res - 0.35 * off * toFrame;   // the body itself bends less: it is passing through, not under
    float sh = 0.0;
    for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++)
      sh += texture2D(inside, fc - shadowOff + vec2(float(i), float(j)) * shadowOff * 0.6).a;
    col *= 1.0 - 0.26 * sh / 9.0;
    vec4 ins = texture2D(inside, fc);
    vec3 c = ins.rgb / max(ins.a, 1e-4);
    #ifdef TONE_MAPPING
    c = toneMapping(c);
    #endif
    col = mix(col, c, clamp(ins.a, 0.0, 1.0));
  }
  col += vec3(dot(g, normalize(vec2(-0.5, 0.8)))) * 0.55;   // the key light catching the slopes
  gl_FragColor = vec4(max(col, 0.0), 1.0);
  #include <colorspace_fragment>
  #include <fog_fragment>
}`;

async function portal(st, dev, o) {
  o = o || {};
  const ud = dev && dev.userData;
  if (!ud || !ud.device || !ud.displayMesh) throw new Error('Stage3D.portal: give a device (st.phone / tablet / laptop), after await st.ready()');
  if (!o.html || !o.size) throw new Error('Stage3D.portal: give {html, css, size: [layout w, h]} — the page the device shows');
  const T = THREE, [LW, LH] = o.size, css = o.css || '', R = st.renderer, cam = st.camera;
  const scr = ud.canvas.__src || ud.canvas, size = R.getSize(new T.Vector2()), W = size.x, H = size.y;
  const disp = ud.displayMesh, glass = ud.glass, base = disp.material, b0 = base.color.r, g0 = glass.reflectivity;
  const fontsCss = await SCR.fontFaces(o.fonts);
  if (fontsCss && !document.getElementById('__portal_fonts')) {
    const s = document.createElement('style'); s.id = '__portal_fonts'; s.textContent = fontsCss; document.head.appendChild(s);
  }
  // the DOM layer: the same page, placed by the display's projection while the camera is inside. It sits UNDER the
  // canvas: a transparent stage (Stage3D.create({transparent: true})) then draws what stands over the page (cards that
  // are out, characters, P.over(obj)) above it with the same camera; an opaque stage is hidden while inside.
  const cv = R.domElement, host = document.createElement('div'), alpha = R.getContext().getContextAttributes().alpha;
  host.style.cssText = 'position:absolute;left:' + cv.offsetLeft + 'px;top:' + cv.offsetTop + 'px;width:' + W + 'px;height:' + H
    + 'px;overflow:hidden;pointer-events:none;visibility:hidden';
  cv.before(host);
  const root = host.attachShadow({mode: 'open'});
  root.innerHTML = '<style>' + css + '</style><style id="hide"></style><div id="v" style="position:absolute;left:0;top:0;width:' + LW
    + 'px;transform-origin:0 0"><div id="s" class="__ps" style="transform-origin:0 0;transform:' + UNLOCK + '">' + o.html + '</div></div>'
    + '<div id="fog" style="position:absolute;inset:0;opacity:0"></div>';
  const view = root.getElementById('v'), scroller = root.getElementById('s'), hideStyle = root.getElementById('hide'), veil = root.getElementById('fog');
  const hideCss = (sels) => sels.map((s) => s + '{visibility:hidden!important}').join('');
  const markup = (scroll) => '<div class="__ps" style="transform:translateY(' + (-scroll) + 'px)">' + o.html + '</div>';

  // a page element's rect in layout px (unscrolled), measured by the browser on the layer
  const rect = (sel) => {
    const el = scroller.querySelector(sel);
    if (!el) throw new Error('Stage3D.portal: no element ' + sel + ' in the page');
    const tf = view.style.transform; view.style.transform = 'none'; scroller.style.transform = 'none';
    const a = el.getBoundingClientRect(), b = scroller.getBoundingClientRect();
    view.style.transform = tf; scroller.style.transform = UNLOCK;
    return {x: a.left - b.left, y: a.top - b.top, w: a.width, h: a.height, el};
  };

  // the display's projection: layout (x, y) -> frame px, as a CSS matrix3d (column-major), for the camera now. The
  // scroll is folded INTO the matrix (content y - scroll is display y) and the display's window is a clip-path: a
  // translate inside the 3D-transformed layer was rastered at whole pixels and the scrolled page stepped (film_qc glide).
  // The page itself carries the 1/1024 skew that keeps Skia from snapping text to whole pixels (base.css, "THE BASELINE
  // UNLOCK"); the matrix takes it back out, so the page lands exactly where the device showed it.
  const homography = (scroll) => {
    const sp = (x, y) => st.screenPoint(dev, x, y).pos, O = sp(0, 0), ex = sp(1, 0).sub(O), ey = sp(0, 1).sub(O);
    cam.updateMatrixWorld(); const M = new T.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    const f = (v, w) => { const c = new T.Vector4(v.x, v.y, v.z, w).applyMatrix4(M); return [(c.x + c.w) * W / 2, (c.w - c.y) * H / 2, c.w]; };
    const ax = f(ex, 0), ay = f(ey, 0), a0 = f(O, 1), t0 = a0.map((v, i) => v - scroll * ay[i]), sx = ax.map((v, i) => v - ay[i] / 1024);
    return {A: [ax, ay, a0], css: 'matrix3d(' + [sx[0], sx[1], 0, sx[2], ay[0], ay[1], 0, ay[2], 0, 0, 1, 0, t0[0], t0[1], 0, t0[2]].map((v) => v / a0[2]).join(',') + ')'};
  };
  // which layout point a frame pixel shows (the inverse of the homography): the layer must cover the whole frame
  const covers = (A) => {
    const m = new T.Matrix3().set(A[0][0], A[1][0], A[2][0], A[0][1], A[1][1], A[2][1], A[0][2], A[1][2], A[2][2]).invert();
    return [[0, 0], [W, 0], [W, H], [0, H]].every(([X, Y]) => {
      const v = new T.Vector3(X, Y, 1).applyMatrix3(m), x = v.x / v.z, y = v.y / v.z;
      return v.z > 0 && x >= -0.5 && y >= -0.5 && x <= LW + 0.5 && y <= LH + 0.5;
    });
  };

  // the device shows the page from the start: its layout size is registered, so every layout px below (regions, rects,
  // screenPoint) is the page's, not the canvas's
  await SCR.screen(scr, markup(0), {size: [LW, LH], css, fonts: o.fonts, name: o.name || 'portal'}); ud.refresh();
  const emerges = [], crosses = [], ripples = [];
  const P = {layer: host, rect};

  // DIVE: one camera path through world poses and page regions; inside between the first and last of each run of regions
  P.track = (keys, opt) => {
    const ramp = (opt && opt.ramp) || 0.4, runs = [];
    const poses = keys.map((k, i) => {
      if (k.pose) return {t: k.t, ...k.pose, stop: k.stop};
      const r = k.region;
      if (!r) throw new Error('portal.track: key ' + i + ' needs pose or region');
      if (Math.abs(r.w / r.h / (W / H) - 1) > 0.01) throw new Error('portal.track: region ' + i + ' is ' + r.w + 'x' + r.h + '; it must have the frame\'s aspect (' + W + 'x' + H + ') to fill it');
      if (r.x < 0 || r.y < 0 || r.x + r.w > LW || r.y + r.h > LH) throw new Error('portal.track: region ' + i + ' runs off the page (' + LW + 'x' + LH + ')');
      if (i && keys[i - 1].region) runs[runs.length - 1][1] = k.t; else runs.push([k.t, k.t]);
      return {t: k.t, ...st.frameRegion(dev, r, {fill: 1, fov: k.fov || 30}), stop: k.stop};
    });
    const path = st.cameraPath(poses, {monotone: true});   // one way between keys: no dive past a region and back
    return (t) => {
      const p = path(t); let near = 0;
      for (const [a, b] of runs) near = Math.max(near, t >= a && t <= b ? 1 : 1 - Math.min(Math.abs(t - a), Math.abs(t - b)) / ramp);
      return {...p, inside: runs.some(([a, b]) => t >= a && t <= b), near: clamp01(near)};
    };
  };

  // EMERGE: the element as a card of its own pixels, cut from the page while it is out
  P.emerge = async (sel, e) => {
    e = e || {};
    if (!(typeof e.leave === 'number' && typeof e.path === 'function')) throw new Error('portal.emerge: give {leave (s), path: (t) => ({pos, rot | quat, scale})}');
    const land = e.land == null ? Infinity : e.land, lift = e.lift || 0.5, S = e.scale || 4;
    if (!(land - e.leave >= 2 * lift)) throw new Error('portal.emerge: land must come at least 2 x lift after leave');
    const r = rect(sel), X = Math.floor(r.x), Y = Math.floor(r.y), rw = Math.ceil(r.x + r.w) - X, rh = Math.ceil(r.y + r.h) - Y;
    // the element alone at S x: the page laid out whole and shifted by whole layout px, so its pixels are the page's own
    const pic = document.createElement('canvas'); pic.width = rw * S; pic.height = rh * S;
    await SCR.screen(pic, '<div style="position:absolute;left:' + (-X) + 'px;top:' + (-Y) + 'px;width:' + LW + 'px;height:' + LH + 'px">' + markup(0) + '</div>',
      {size: [rw, rh], css: css + '.__ps{visibility:hidden}' + sel + '{visibility:visible!important}', fonts: o.fonts, name: 'emerge ' + sel});
    const bg = getComputedStyle(r.el).backgroundColor, px = st.screenPoint(dev, 0, 0).px, w = rw * px;
    const card = st.card(pic, {width: w, color: e.color || (bg && !/rgba\(0, 0, 0, 0\)|transparent/.test(bg) ? bg : '#ffffff'),
      depth: e.depth || w * 0.02, name: e.name || 'emerge ' + sel});
    await st.ready();
    card.userData.contactOk = true;   // it rests IN the display while it is in its slot
    const face = card.children[1], depth = card.userData.depth;
    for (const m of card.children) { m.material.onBeforeCompile = neutralLight; m.material.needsUpdate = true; m.layers.enable(OVER); }
    // the unlit twin wins over the lit face it lies on (without the offset the face's shadow acne showed in blocks at the cut)
    const flat = new T.Mesh(face.geometry, new T.MeshBasicMaterial({map: face.material.map, transparent: true, toneMapped: false, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4}));
    flat.position.z = face.position.z + 1e-5; flat.renderOrder = 2; flat.layers.enable(OVER); card.add(flat);
    const em = {sel, card, rect: {x: X, y: Y, w: rw, h: rh}, picture: pic, out: (t) => t >= e.leave && t < land};
    const qOf = (p) => (p.quat ? p.quat.clone() : new T.Quaternion().setFromEuler(new T.Euler(...(p.rot || [0, 0, 0]))));
    em.pose = (t, scroll) => {
      const c = st.screenPoint(dev, X + rw / 2, Y + rh / 2 - (scroll || 0)), n = c.normal;
      const slotQ = new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(c.right, c.up, n));
      const w01 = Math.min(clamp01((t - e.leave) / lift), clamp01((land - t) / lift));
      const a = easeOut(w01 / 0.45), b = ease((w01 - 0.25) / 0.75), sz = 0.05 + 0.95 * easeOut(w01 / 0.3);
      const rise = e.rise == null ? 0.15 * w : e.rise, hover = c.pos.clone().addScaledVector(n, rise * a + depth * sz / 2 + px * 0.2);
      const p = e.path(t), to = new T.Vector3(...p.pos), sc = p.scale == null ? 1 : p.scale;
      return {pos: hover.lerp(to, b), quat: slotQ.slerp(qOf(p), b), scale: 1 + (sc - 1) * b, sz, lit: ease(w01 / 0.6)};
    };
    em.place = (t, scroll) => {
      card.visible = em.out(t);
      if (!card.visible) return;
      const q = em.pose(t, scroll);
      card.position.copy(q.pos); card.quaternion.copy(q.quat); card.scale.set(q.scale, q.scale, q.scale * q.sz);
      flat.material.opacity = 1 - q.lit; flat.material.color.setScalar(b0 + (1 - b0) * nearNow); flat.visible = q.lit < 1;
    };
    emerges.push(em);
    return em;
  };

  // CROSS: a character that may pass through the glass
  P.cross = (ch) => {
    if (!ch || !ch.userData.body) throw new Error('portal.cross: give an inflate()d character, after await st.ready()');
    // its own extent at rest (identity placement): how far it reaches behind its feet, how tall it is
    const keep = [ch.position.clone(), ch.quaternion.clone(), ch.scale.clone()];
    ch.position.set(0, 0, 0); ch.quaternion.identity(); ch.scale.set(1, 1, 1); ch.updateMatrixWorld(true);
    const box = new T.Box3().setFromObject(ch);
    ch.position.copy(keep[0]); ch.quaternion.copy(keep[1]); ch.scale.copy(keep[2]); ch.updateMatrixWorld(true);
    const back = Math.max(-box.min.z, box.max.z), height = ch.userData.size[1];
    const mats = []; ch.traverse((m) => { if (m.isMesh) { m.layers.enable(LAYER); m.layers.enable(OVER); for (const x of [].concat(m.material)) mats.push(x); } });
    for (const m of mats) { m.clipShadows = true; m.needsUpdate = true; }
    const c = {ch, mats, back, height};
    crosses.push(c);
    return c;
  };
  // a surface to stand on: the top edge of a page element, measured from the DOM (layout px of the view at `scroll`),
  // `u` of the way along it; with `room` (layout px) the space above it, room wide x room high, must hold no other
  // ink (text, a picture, a filled or bordered box) or it throws: a character set down there would stand in a gap or
  // on top of other words. The minimal anchor; the uikit branch's element anchors replace it when they land.
  P.anchor = (sel, q) => {
    q = q || {}; const r = rect(sel), x = r.x + r.w * (q.u == null ? 0.5 : q.u), y = r.y, room = q.room || 0;
    if (room) {
      const tf = view.style.transform; view.style.transform = 'none'; scroller.style.transform = 'none';
      const b = scroller.getBoundingClientRect(), hits = [];
      const box = {l: x - room * 0.4, r: x + room * 0.4, t: y - room, b: y - 0.5};
      for (const el of scroller.querySelectorAll('*')) {
        if (el === r.el || el.contains(r.el) || r.el.contains(el)) continue;
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || +cs.opacity < 0.05) continue;   // (the layer itself is hidden while outside: not a test)
        const ink = /^(IMG|svg|SVG|INPUT|BUTTON|VIDEO|CANVAS)$/.test(el.tagName) || [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
          || !/rgba\(0, 0, 0, 0\)|transparent/.test(cs.backgroundColor) || cs.backgroundImage !== 'none' || parseFloat(cs.borderTopWidth) > 0;
        if (!ink) continue;
        const e = el.getBoundingClientRect(), l = e.left - b.left, t = e.top - b.top;
        if (l < box.r && l + e.width > box.l && t < box.b && t + e.height > box.t) hits.push(el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).split(' ')[0] : ''));
      }
      view.style.transform = tf; scroller.style.transform = UNLOCK;
      if (hits.length) throw new Error('portal.anchor: no room above ' + sel + ' (' + room + ' px): ' + hits.slice(0, 4).join(', '));
    }
    return {x, y: y - (q.scroll || 0)};
  };
  // where a character stands INSIDE the page: feet at layout (x, y), `height` layout px tall, behind the glass, facing out
  P.inside = (ch, x, y, q) => {
    q = q || {}; const c = crosses.find((k) => k.ch === ch);
    if (!c) throw new Error('portal.inside: call P.cross(character) first');
    const s = st.screenPoint(dev, x, y), scale = (q.height || 80) * s.px / c.height;
    return {pos: s.pos.clone().addScaledVector(s.normal, -(c.back * scale + s.px)), quat: new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(s.right, s.up, s.normal)), scale};
  };
  // anything else the page wants drawn over the live page while the camera is inside (a prop, a pointer)
  P.over = (obj) => { obj.traverse((m) => m.layers.enable(OVER)); return obj; };
  // the glass moment: a dent as something presses through at layout (x, y) around time `at`, then one ring running out
  P.ripple = (at, x, y, q) => { ripples.push({at, x, y, amp: (q && q.amp) == null ? 1 : q.amp}); return P; };

  let rt = null, pmat = null, nearNow = 0;
  const plane = new T.Plane();
  const insideRender = (needed) => {
    if (!rt) {
      const d = R.getDrawingBufferSize(new T.Vector2());
      rt = new T.WebGLRenderTarget(d.x, d.y, {samples: 4, type: T.HalfFloatType});
    }
    const keepBg = st.scene.background, keepMask = cam.layers.mask, keepTarget = R.getRenderTarget(), cc = R.getClearColor(new T.Color()), ca = R.getClearAlpha();
    const recv = [];
    st.scene.traverse((m) => { if (m.isLight) m.layers.enable(LAYER); });
    for (const c of needed) c.ch.traverse((m) => { if (m.isMesh) { recv.push([m, m.receiveShadow]); m.receiveShadow = false; } });
    plane.negate();                       // keep what is BEHIND the glass
    st.scene.background = null; cam.layers.set(LAYER);
    R.setRenderTarget(rt); R.setClearColor(0x000000, 0); R.clear(); R.render(st.scene, cam);
    R.setRenderTarget(keepTarget); R.setClearColor(cc, ca);
    cam.layers.mask = keepMask; st.scene.background = keepBg; plane.negate();
    for (const [m, v] of recv) m.receiveShadow = v;
  };
  const glassMaterial = () => {
    if (!pmat) pmat = new T.ShaderMaterial({vertexShader: VERT, fragmentShader: FRAG, toneMapped: true, fog: true,
      polygonOffset: base.polygonOffset, polygonOffsetFactor: base.polygonOffsetFactor, polygonOffsetUnits: base.polygonOffsetUnits,
      uniforms: {...T.UniformsUtils.clone(T.UniformsLib.fog), map: {value: null}, tint: {value: new T.Color()}, inside: {value: null}, useInside: {value: 0}, res: {value: new T.Vector2()},
        rip: {value: new T.Vector4(0, 0, -9, 0)}, aspect: {value: 1}, shadowOff: {value: new T.Vector2()}, toFrame: {value: new T.Vector2(1, 1)}}});
    return pmat;
  };

  // one frame: the page's state, the layer or the device, the cards, the characters; then the stage renders
  P.render = async (t, pose, opt) => {
    opt = opt || {}; const scroll = opt.scroll || 0, inside = !!pose.inside;
    disp.material = base;                // the device's own display (screenPoint reads its picture) until the glass is needed
    nearNow = pose.near || 0;
    const hidden = emerges.filter((e) => e.out(t)).map((e) => e.sel);
    base.color.setScalar(b0 + (1 - b0) * nearNow); glass.reflectivity = g0 * (1 - nearNow);
    st.toScreen([0, 0, 0], pose);        // aims the camera at the pose (nothing drawn)
    for (const e of emerges) e.place(t, scroll);
    if (inside) {
      const h = homography(scroll);
      if (!covers(h.A)) throw new Error('portal: at ' + t.toFixed(3) + ' s the camera is inside but the display does not cover the frame (a region key near the page edge, or a pose between regions that tilts off it)');
      hideStyle.textContent = hideCss(hidden); view.style.transform = h.css; host.style.visibility = 'visible';
      view.style.clipPath = 'polygon(0 ' + scroll + 'px, ' + LW + 'px ' + scroll + 'px, ' + LW + 'px ' + (scroll + LH) + 'px, 0 ' + (scroll + LH) + 'px)';
      // the stage's fog on the page as on the display: three mixes it over the output colour by the view depth
      const f = st.scene.fog, dep = st.toScreen(st.screenPoint(dev, LW / 2, LH / 2).pos)[2];
      veil.style.opacity = !f ? 0 : f.isFogExp2 ? 1 - Math.exp(-f.density * f.density * dep * dep)
        : Math.min(1, Math.max(0, (dep - f.near) / (f.far - f.near))) ** 2 * (3 - 2 * Math.min(1, Math.max(0, (dep - f.near) / (f.far - f.near))));
      if (f) veil.style.background = '#' + f.color.getHexString();
      if (!alpha) { cv.style.visibility = 'hidden'; return; }   // an opaque stage cannot draw over the page
      cv.style.visibility = '';
      for (const c of crosses) for (const m of c.mats) m.clippingPlanes = null;
      st.scene.traverse((m) => { if (m.isLight) m.layers.enable(OVER); });
      const keepBg = st.scene.background, keepMask = cam.layers.mask, ca = R.getClearAlpha();
      st.scene.background = null; cam.layers.set(OVER); R.setClearAlpha(0);
      try { return st.render(pose); } finally { cam.layers.mask = keepMask; st.scene.background = keepBg; R.setClearAlpha(ca); }
    }
    host.style.visibility = 'hidden'; cv.style.visibility = '';
    await SCR.screen(scr, markup(scroll), {size: [LW, LH], css: css + hideCss(hidden), fonts: o.fonts, name: o.name || 'portal'});
    ud.refresh();
    // the glass plane and the characters at it
    const s0 = st.screenPoint(dev, 0, 0), n = s0.normal; plane.setFromNormalAndCoplanarPoint(n, s0.pos.clone().addScaledVector(n, s0.px * 0.05));
    const inv = disp.matrixWorld.clone().invert(), at = [];
    for (const c of crosses) {
      const bb = new T.Box3().setFromObject(c.ch), ctr = bb.getCenter(new T.Vector3()), rad = bb.getSize(new T.Vector3()).length() / 2;
      const loc = ctr.clone().applyMatrix4(inv), dist = plane.distanceToPoint(ctr), f = st.screenPoint(dev, LW, LH).pos.clone().applyMatrix4(inv);
      const engaged = c.ch.visible && dist < rad && Math.abs(loc.x) <= Math.abs(f.x) + rad && Math.abs(loc.y) <= Math.abs(f.y) + rad;
      for (const m of c.mats) m.clippingPlanes = engaged ? [plane] : null;
      if (engaged) at.push(c);
    }
    R.localClippingEnabled = R.localClippingEnabled || at.length > 0;
    const rp = ripples.filter((r) => t >= r.at - 0.3 && t <= r.at + 1.2).pop();
    if (at.length || rp) {
      if (at.length) insideRender(at);
      const m = glassMaterial(), u = m.uniforms, sz = ud.display ? [ud.display.w, ud.display.h] : [1, 1];
      // m.map too: st.screenPoint reads the display's picture off its material
      u.map.value = m.map = base.map; u.tint.value.copy(base.color); u.aspect.value = sz[0] / sz[1];
      u.useInside.value = at.length ? 1 : 0; u.inside.value = rt && rt.texture; if (rt) u.res.value.set(rt.width, rt.height);
      u.rip.value.set(rp ? rp.x / LW : 0, rp ? 1 - rp.y / LH : 0, rp ? t - rp.at : -9, rp ? rp.amp : 0);
      // the drop shadow's offset (a few layout px down and right, in frame units) and uv -> frame for the refraction
      const a = st.toScreen(st.screenPoint(dev, LW / 2, LH / 2).pos), b = st.toScreen(st.screenPoint(dev, LW / 2 + 4, LH / 2 + 7).pos);
      const c0 = st.toScreen(s0.pos), c1 = st.toScreen(st.screenPoint(dev, LW, LH).pos);
      u.shadowOff.value.set((b[0] - a[0]) / W, -(b[1] - a[1]) / H); u.toFrame.value.set(Math.abs(c1[0] - c0[0]) / W, Math.abs(c1[1] - c0[1]) / H);
      disp.material = m;
    } else disp.material = base;
    return st.render(pose);
  };
  return P;
}

// REVEAL: the frame pulls back into a slot of a larger page. `inner` is the element holding the film's frame (the stage's
// canvas and any layers over it, size W x H), `outer` the larger page laid out at its own layout px (behind inner);
// `slot` {x, y, w, h, radius} the rect in outer's layout the frame lands in (the frame's aspect), `view` the region of
// outer the frame shows at the end (the frame's aspect). reveal(...)(k): k 0 = the frame as it was, 1 = pulled back;
// the zoom is geometric about the one point that stays still, so it reads as one camera pulling straight back.
function reveal(inner, outer, o) {
  const [W, H] = o.size, sl = o.slot, vw = o.view;
  for (const [n, r] of [['slot', sl], ['view', vw]]) if (!r || Math.abs(r.w / r.h / (W / H) - 1) > 0.01) throw new Error('Stage3D.reveal: ' + n + ' {x, y, w, h} must have the frame\'s aspect (' + W + 'x' + H + ')');
  const s = vw.w / sl.w, F = Math.abs(s - 1) < 1e-6 ? null : [(vw.x - s * sl.x) / (1 - s), (vw.y - s * sl.y) / (1 - s)];
  inner.style.transformOrigin = outer.style.transformOrigin = '0 0';
  return (k) => {
    k = clamp01(k);
    if (k === 0) { inner.style.transform = inner.style.clipPath = ''; outer.style.visibility = 'hidden'; return; }
    const g = Math.pow(s, k), V = F ? [F[0] + (sl.x - F[0]) * g, F[1] + (sl.y - F[1]) * g, sl.w * g] : [sl.x + (vw.x - sl.x) * k, sl.y + (vw.y - sl.y) * k, sl.w];
    const z = W / V[2], a = sl.w / W * z;
    outer.style.visibility = 'visible';
    outer.style.transform = 'matrix(' + z + ',0,0,' + z + ',' + (-V[0] * z) + ',' + (-V[1] * z) + ')';
    inner.style.transform = 'matrix(' + a + ',0,0,' + a + ',' + (sl.x - V[0]) * z + ',' + (sl.y - V[1]) * z + ')';
    inner.style.clipPath = 'inset(0 round ' + ((sl.radius || 0) * W / sl.w * ease(k / 0.2)) + 'px)';
  };
}

export {portal, reveal};
