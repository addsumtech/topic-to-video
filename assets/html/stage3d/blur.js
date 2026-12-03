// MOTION BLUR for the 3D stage (st.motion, st.shoot in src.js): a camera's shutter. Each frame is sub-frames spread
// over the shutter (180 degrees: half a frame's time), rendered in linear light and averaged in a half-float buffer,
// then tone mapped by the finish (finish.js), as a real exposure is. A pure function of t: the page gives pose(t),
// which sets the scene at any time (sub-frame times included) and returns the camera; no clock, no history.
//
// ADAPTIVE: the stage first poses the scene at the shutter's open, middle and close and measures how far every object
// (the corners of each mesh's own box) and the camera (a grid at the focus distance) travel on screen. The sub-frame
// count keeps the copies of the fastest thing at most STEP px apart (no strobing); nothing fast, one sub-frame: the
// frame is EXACTLY the stage without motion blur, at no cost.
// SHARP PICTURES: a top-level object that carries a picture or text (a textured face, userData.crisp) and moves slower
// than HOLD / 2 px a frame is held at its middle-of-the-shutter place ON SCREEN in every sub-frame (it rides with the
// camera), so it stays as sharp as without blur; from HOLD / 2 to HOLD its streak grows from none to its full length
// (a card braking into its slot softens into focus, it does not snap); faster, it streaks. userData.sharp = true /
// false on the object forces it either way. Where all sub-frames agree with the middle one (a held picture, a still room), the frame keeps the
// stage's own unblurred pixels: they are identical with blur on or off.
import * as THREE from 'three';
import {FullScreenQuad} from 'three/examples/jsm/postprocessing/Pass.js';

export const MOTION = {shutter: 180, fps: 30, max: 31};
export const STEP = 2;    // px (at 1080p): the most two sub-frame copies of one edge may lie apart
export const TINY = 0.02;    // of the frame's height: an object whose longest side is shorter (a speck, a spark) never sets the count
export const HOLD = 12;   // px a frame (at 1080p): a picture or text moving slower is held, fully under HOLD / 2

const VS = 'precision highp float; attribute vec3 position; attribute vec2 uv; varying vec2 vUv;'
  + ' void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';
const raw = (fs, uniforms, blend) => new THREE.RawShaderMaterial({vertexShader: VS, uniforms, depthTest: false, depthWrite: false,
  fragmentShader: 'precision highp float; varying vec2 vUv;\n' + fs, transparent: !!blend, blending: blend ? THREE.CustomBlending : THREE.NoBlending,
  ...(blend || {})});

// what a viewer reads: a textured face (a screenshot, a display, a card, a label) or a surface marked crisp
export const readable = (O) => { let r = false;
  O.traverse((m) => { if (r || !m.isMesh) return; const ms = Array.isArray(m.material) ? m.material : [m.material];
    if (ms.some((x) => x && x.map) || (m.userData && m.userData.crisp === true)) r = true; });
  return r; };
// a real picture: a face that shows an image unlit (a panel's or device's display) or any textured face of a panel
export const picture = (O) => { let r = false;
  O.traverse((m) => { if (r || !m.isMesh) return; const ms = Array.isArray(m.material) ? m.material : [m.material];
    if (ms.some((x) => x && x.map && (x.toneMapped === false || O.userData.kind === 'panel'))) r = true; });
  return r; };

export function makeMotion(renderer, scene, camera, W, H) {
  const K = 1080 / H;
  let P = null, T = null, last = null;
  const quad = new FullScreenQuad(null);
  const pass = (mat, target) => { quad.material = mat; renderer.setRenderTarget(target); quad.render(renderer); };
  const addM = raw('uniform sampler2D t; uniform float w; void main() { gl_FragColor = texture2D(t, vUv) * w; }', {t: {value: null}, w: {value: 1}},
    {blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor});
  // how far a sub-frame strays from the middle one, roughly in display steps (sqrt of linear light), kept as a max
  const diffM = raw(`uniform sampler2D t, r; void main() { vec3 d = abs(sqrt(max(texture2D(t, vUv).rgb, 0.0)) - sqrt(max(texture2D(r, vUv).rgb, 0.0)));
    gl_FragColor = vec4(max(d.r, max(d.g, d.b))); }`, {t: {value: null}, r: {value: null}},
  {blendEquation: THREE.MaxEquation, blendEquationAlpha: THREE.MaxEquation});
  // the averaged frame over the stage's own one, only where the sub-frames differ (else the canvas keeps its pixels)
  const outM = raw(`uniform sampler2D t, d; void main() { gl_FragColor = vec4(texture2D(t, vUv).rgb, smoothstep(1.0 / 255.0, 4.0 / 255.0, texture2D(d, vUv).r)); }`,
    {t: {value: null}, d: {value: null}},
    {blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendEquationAlpha: THREE.MaxEquation});

  // screen points (CSS px) of every visible mesh's box corners, by mesh; and the camera's grid at depth `dist`
  const box = new THREE.Vector3(), v = new THREE.Vector3();
  const points = () => {
    scene.updateMatrixWorld(); camera.updateMatrixWorld(); const out = new Map();
    for (const O of scene.children) {
      if (!O.visible) continue;
      O.traverseVisible((m) => {
        if (!m.isMesh || !m.geometry) return;
        if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
        const b = m.geometry.boundingBox, p = new Float32Array(16);
        for (let i = 0; i < 8; i++) {
          box.set(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z).applyMatrix4(m.matrixWorld);
          v.copy(box).applyMatrix4(camera.matrixWorldInverse);
          if (v.z >= -camera.near) { p[2 * i] = NaN; continue; }
          box.project(camera); p[2 * i] = box.x * W / 2; p[2 * i + 1] = -box.y * H / 2;
        }
        out.set(m, [O, p]);
      });
    }
    return out;
  };
  const grid = (dist) => { const g = []; camera.updateMatrixWorld();
    for (const x of [-0.8, 0, 0.8]) for (const y of [-0.8, 0, 0.8]) {
      v.set(x, y, 0.5).unproject(camera).sub(camera.position).normalize();
      g.push(camera.position.clone().addScaledVector(v, dist)); }
    return g; };
  const onGrid = (g) => g.map((q) => { v.copy(q).project(camera); return [v.x * W / 2, -v.y * H / 2]; });
  // a segment's length in px at 1080p, if one of its ends is near the frame (an off-frame floor corner says nothing)
  const IN = 1.2, inside = (q) => Math.abs(q[0]) < IN * W / 2 && Math.abs(q[1]) < IN * H / 2, seg = (a, b) => {
    if (!(a[0] === a[0] && b[0] === b[0])) return 0;
    if (!inside(a) && !inside(b)) return 0;
    const c = (q) => [Math.max(-1.5 * W / 2, Math.min(1.5 * W / 2, q[0])), Math.max(-1.5 * H / 2, Math.min(1.5 * H / 2, q[1]))];
    a = c(a); b = c(b); return Math.hypot(a[0] - b[0], a[1] - b[1]) * K; };

  const api = {
    set(m) {
      if (m == null) { P = null; return; }
      for (const k of Object.keys(m)) if (!(k in MOTION)) throw new Error('Stage3D.motion: ' + k + ' is not an option (' + Object.keys(MOTION).join(', ') + ')');
      P = {...MOTION, ...m}; if (P.max < 1) throw new Error('Stage3D.motion: max is at least 1');
    },
    get on() { return !!P; },
    // the last frame: per top-level object its speed (px a frame at 1080p), whether it was held sharp, and the sub-frames
    get last() { return last; },
    // one frame at t. aim(c) poses the camera; draw(c) is the stage's own frame onto the canvas; finish(src, target) tone
    // maps a linear frame through the finish into target
    shoot(t, pose, aim, draw, finish) {
      const S = P.shutter / 360 / P.fps, at = [t - S / 2, t + S / 2, t];
      const look = (c) => { aim(c); camera.updateMatrixWorld(); };
      const cs = [], pts = [];
      for (const tk of at) { const c = pose(tk); look(c); cs.push(c); pts.push(points()); }
      const c = cs[2], dist = c.focus != null ? c.focus : camera.position.distanceTo(new THREE.Vector3(...(c.look || [0, 2, 0])));
      // how far each object travels on screen over the shutter (open -> middle -> close)
      const travel = new Map();
      for (const [m, [O, p]] of pts[2]) {
        const a = pts[0].get(m), b = pts[1].get(m), r = travel.get(O) || {d: 0, seen: false, box: [Infinity, Infinity, -Infinity, -Infinity]};
        for (let i = 0; i < 8; i++) { const q = [p[2 * i], p[2 * i + 1]];
          r.seen = r.seen || inside(q);
          if (q[0] === q[0]) { r.box[0] = Math.min(r.box[0], q[0]); r.box[1] = Math.min(r.box[1], q[1]); r.box[2] = Math.max(r.box[2], q[0]); r.box[3] = Math.max(r.box[3], q[1]); }
          r.d = Math.max(r.d, (a ? seg([a[1][2 * i], a[1][2 * i + 1]], q) : 0) + (b ? seg(q, [b[1][2 * i], b[1][2 * i + 1]]) : 0)); }
        travel.set(O, r);
      }
      const g = grid(dist); let cam = 0;
      { look(cs[0]); const g0 = onGrid(g); look(cs[1]); const g1 = onGrid(g); look(c); const gm = onGrid(g);
        for (let i = 0; i < g.length; i++) cam = Math.max(cam, seg(g0[i], gm[i]) + seg(gm[i], g1[i])); }
      const per = (d) => d / (P.shutter / 360);   // travel over the shutter -> px a frame
      const objs = [], held = [];
      let fast = 0;
      // held: still (under half a pixel over the shutter), or a picture or text slower than HOLD. An object with no corner
      // in the frame (a floor around the camera) moves as the camera does. What does not set the count (userData.noBlurDrive,
      // a spinning accent, or smaller than TINY on screen) never streaks by its own motion, so it looks the same in every frame.
      const cut = (x, h) => Math.max(-h / 2, Math.min(h / 2, x));
      for (const [O, r] of travel) {
        // f: the share of its own motion an object shows through the shutter (0 held, 1 free)
        const d = r.seen ? r.d : cam, s = O.userData.sharp, v = per(d);
        const size = r.seen ? Math.max(cut(r.box[2], W) - cut(r.box[0], W), cut(r.box[3], H) - cut(r.box[1], H)) : H;
        const drives = !O.userData.noBlurDrive && size >= TINY * H;
        // one that does not drive keeps its middle-of-the-shutter place in the WORLD: its own spin is frozen, the camera's
        // move still streaks it with the room (a whip); the rest that is held keeps its place ON SCREEN
        const world = s !== true && s !== false && d >= 0.5 && !drives;
        const f = s === true || world || (s !== false && d < 0.5) ? 0 : s === false || !readable(O) ? 1 : Math.min(1, Math.max(0, (v - HOLD / 2) / (HOLD / 2)));
        objs.push({O, speed: v, held: f === 0, f});
        if (f < 1) held.push({O, mat: O.matrixWorld.clone(), visible: O.visible, f, world});
        fast = Math.max(fast, d * f);
      }
      let N = Math.min(P.max, Math.max(1, Math.ceil(fast / STEP)));
      if (N % 2 === 0) N = N + 1 <= P.max ? N + 1 : N - 1;   // odd: the middle of the shutter is one of the sub-frames
      last = {N, objs, camera: per(cam), frac: P.shutter / 360};
      if (N === 1) { draw(c); return; }

      // the sub-frames at the frame's own size, not the supersampled one (pixelRatio 2): what they show is blurred, and
      // every pixel that does not move comes from the stage's own frame (measured: 4x less time a sub-frame at PR 2)
      if (!T) {
        const one = (s) => new THREE.WebGLRenderTarget(W, H, {type: THREE.HalfFloatType, samples: s, depthBuffer: !!s});
        T = {ref: one(4), one: one(4), sum: one(0), diff: one(0), out: new THREE.WebGLRenderTarget(W, H)};
      }
      const camC = camera.matrixWorld.clone(), camCi = camera.matrixWorldInverse.clone();
      const cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), ac = renderer.autoClear;
      renderer.setClearColor(0x000000, 0);
      renderer.setRenderTarget(T.sum); renderer.clear(); renderer.setRenderTarget(T.diff); renderer.clear();
      renderer.setClearColor(cc, ca); renderer.autoClear = true;
      const mid = (N - 1) / 2, order = [mid, ...[...Array(N).keys()].filter((k) => k !== mid)];
      const saved = held.map(({O}) => [O.matrixAutoUpdate, O.matrix.clone()]), M = new THREE.Matrix4(), A = new THREE.Matrix4();
      const p0 = new THREE.Vector3(), q0 = new THREE.Quaternion(), s0 = new THREE.Vector3(), p1 = new THREE.Vector3(), q1 = new THREE.Quaternion(), s1 = new THREE.Vector3();
      for (const k of order) {
        const ck = pose(t - S / 2 + S * (k + 0.5) / N); look(ck);
        // a held object keeps its middle-of-the-shutter place relative to the camera: the same pixels in every sub-frame
        for (const h of held) {
          if (h.world) M.copy(h.mat); else M.multiplyMatrices(camera.matrixWorld, camCi).multiply(h.mat);
          if (h.O.parent) M.premultiply(new THREE.Matrix4().copy(h.O.parent.matrixWorld).invert());
          if (h.f > 0) {   // part of its own motion: between the held place and where pose(t) put it
            A.compose(h.O.position, h.O.quaternion, h.O.scale); M.decompose(p0, q0, s0); A.decompose(p1, q1, s1);
            M.compose(p0.lerp(p1, h.f), q0.slerp(q1, h.f), s0.lerp(s1, h.f)); }
          h.O.matrixAutoUpdate = false; h.O.matrix.copy(M); h.O.matrixWorldNeedsUpdate = true; h.O.visible = h.visible;
        }
        const target = k === mid ? T.ref : T.one;
        renderer.setRenderTarget(target); renderer.clear(); renderer.render(scene, camera);
        renderer.autoClear = false;
        addM.uniforms.t.value = target.texture; addM.uniforms.w.value = 1 / N; pass(addM, T.sum);
        if (k !== mid) { diffM.uniforms.t.value = T.one.texture; diffM.uniforms.r.value = T.ref.texture; pass(diffM, T.diff); }
        renderer.autoClear = true;
      }
      held.forEach(({O}, i) => { O.matrixAutoUpdate = saved[i][0]; O.matrix.copy(saved[i][1]); O.matrixWorldNeedsUpdate = true; });
      pose(t); look(c);
      if (camera.matrixWorld.equals(camC) === false) throw new Error('Stage3D.shoot: pose(t) is not a pure function of t (the camera moved on a second call)');
      renderer.setRenderTarget(null); draw(c);   // the stage's own frame (every pixel that does not move)
      finish(T.sum.texture, T.out);            // the exposure, tone mapped
      renderer.autoClear = false;
      outM.uniforms.t.value = T.out.texture; outM.uniforms.d.value = T.diff.texture; pass(outM, null);
      renderer.autoClear = ac; renderer.setRenderTarget(null);
    },
  };
  return api;
}
