// The stage's lens and finish (st.finish, src.js): bloom on what EMITS past white, light shafts from one strong light,
// and one colour grade, applied to the frame in linear light before tone mapping (the grade after it, on the picture).
// Every pass is a pure function of the frame: no clock, no history, fixed taps.
//
// Pictures and text stay sharp: the user forbids blur on a real screen or photo, and small text must stay crisp; bloom
// is a blur. A protect mask (one extra render, flat colours) marks every face that carries a texture — a panel's or a
// device's display, a card, a drawn instrument's window, a label — and neither glow nor shafts land there: a lit
// display's digits FEED the glow, which falls on what is around it (its bezel, the console, the air), not over its
// own text. Real pictures (displays, cards) do not feed it at all. userData.crisp = false on a drawn display lets its
// glow fall over its own face (big digits, no small text); userData.crisp = true keeps any untextured surface clear.
//
// DEPTH OF FIELD that never ghosts words (dof): a dense gather (a golden-angle spiral, ~40 taps at half the frame's
// size) by the scene's own depth, each pixel's blur the thin lens's circle at its distance from `focus`. The same
// readable things stay at their own sharp pixels at ANY depth — a textured face or userData.crisp, and the whole of a
// panel, card or device that carries one (its rim too: a sharp face on a blurred rim haloed), and what is in focus
// is the frame itself, untouched. A real picture is blurred only when it says so (userData.blurOk =
// '<why>' on it or a parent, the stage's data-blur-ok) AND it stands behind the focus: a far background screen.
import * as THREE from 'three';
import {FullScreenQuad} from 'three/examples/jsm/postprocessing/Pass.js';
import {readable} from './blur.js';
import {agxLut} from './agx.js';

const VS = 'precision highp float; uniform mat4 modelViewMatrix; uniform mat4 projectionMatrix; attribute vec3 position;'
  + ' attribute vec2 uv; varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';
const raw = (fs, uniforms, defines) => new THREE.RawShaderMaterial({vertexShader: VS, fragmentShader: 'precision highp float; varying vec2 vUv;\n' + fs,
  uniforms, defines: defines || {}, depthTest: false, depthWrite: false});
const tgt = (w, h, samples) => new THREE.WebGLRenderTarget(Math.max(1, w), Math.max(1, h),
  {type: THREE.HalfFloatType, samples: samples || 0, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: !!samples});
const rgb = (v, d) => (v == null ? [d, d, d] : typeof v === 'number' ? [v, v, v] : v);

const BLOOM = {strength: 0.6, threshold: 1.0, knee: 0.5, radius: 0.5};
const RAYS = {at: null, strength: 0.5, decay: 0.965, length: 0.75, radius: 0.3};   // fed by the bloom's bright pass (its threshold)
const GRADE = {lift: 0, gamma: 1, gain: 1, saturation: 1};
const DOF = {lens: 0.03, max: 12};   // lens: aperture radius (m), as render({lens}); max: the widest blur radius, px of the frame

function check(name, given, known) {
  for (const k of Object.keys(given || {})) if (!(k in known)) throw new Error('Stage3D.finish: ' + (name ? name + '.' : '') + k + ' is not an option (' + Object.keys(known).join(', ') + ')');
}

// DITHER at the output (Stage3D.create({dither})): the 8-bit canvas quantises a slow dark gradient (a lit floor falling
// off, a metal's soft reflection) into flat steps one level apart, and an H.264 encode turns each step's edge into a
// ring (CAMBI 9-11 on sci_viz 0.2.0's dark ground, plain x264). A triangular (TPDF) noise of `amp` levels peak, added
// to the display-encoded value before the quantisation, makes the error noise instead of steps (Roberts 1962;
// Wannamaker). The noise is a hash of the pixel and of the camera's pose (stageDitherSeed, set by render): a frame stays
// a pure function of its state (seek-pure) and a held shot is still, while under a moving camera the noise moves on
// like grain instead of staying printed on the screen as the picture slides under it (a fixed pattern made
// picture_glide_qa read the v3 preview's moving shots as stepping: tiles half-locked to the still noise, 2026-12-17).
export const DITHER_GLSL = `
uniform float stageDither;
uniform vec2 stageDitherSeed;
float stageHash( vec2 p ) { vec3 q = fract( vec3( p.xyx ) * 0.1031 ); q += dot( q, q.yzx + 33.33 ); return fract( ( q.x + q.y ) * q.z ); }
vec3 stageDithered( vec3 c ) {
  if ( stageDither <= 0.0 ) return c;
  vec2 q = floor( gl_FragCoord.xy ) + stageDitherSeed;
  vec3 n = vec3( stageHash( q ) + stageHash( q + vec2( 4096.0, 0.0 ) ),
                 stageHash( q + vec2( 0.0, 4096.0 ) ) + stageHash( q + vec2( 4096.0, 4096.0 ) ),
                 stageHash( q + vec2( 8192.0, 0.0 ) ) + stageHash( q + vec2( 0.0, 8192.0 ) ) ) - 1.0;
  return c + n * stageDither / 255.0;
}
`;

export function makeFinish(renderer, scene, camera, W, H, PR, dither = 0, ditherSeed = new THREE.Vector2()) {
  const RW = Math.round(W * PR), RH = Math.round(H * PR);
  const hdr = tgt(RW, RH, 4), mask = tgt(RW, RH, 4), bright = tgt(RW, RH);
  mask.depthTexture = new THREE.DepthTexture(RW, RH);   // the scene's depth, for depth of field
  // keep: depth of field's own mask (R 1 keep sharp, 0.5 a blur-ok picture, 0 the room); fogT: each pixel's share of fog
  const keep = tgt(RW, RH, 4), fogT = tgt(RW, RH, 4);
  // the bloom chain: halve from the render size, then FIVE levels at W/2, W/4 ... W/32 of the frame (CSS pixels), so the
  // glow has the same size in the frame at pixelRatio 1 or 2
  const extra = Math.max(0, Math.round(Math.log2(PR))), chain = [];
  for (let i = 1, w = RW, h = RH; i <= extra + 5; i++) { w = Math.max(1, w >> 1); h = Math.max(1, h >> 1); chain.push({a: tgt(w, h), b: tgt(w, h), w, h}); }
  const levels = chain.slice(extra);
  const raysT = tgt(levels[0].w, levels[0].h);
  const quad = new FullScreenQuad(null);
  const pass = (mat, target) => { quad.material = mat; renderer.setRenderTarget(target); quad.render(renderer); };

  // bright: what the emitters show past the threshold (soft knee); the source of glow and shafts
  const brightM = raw(`uniform sampler2D tSrc, tMask; uniform float threshold, knee; void main() {
    vec4 c = texture2D(tSrc, vUv); float b = max(c.r, max(c.g, c.b)); float k = max(knee, 1e-4);
    float s = clamp(b - threshold + k, 0.0, 2.0 * k); s = s * s / (4.0 * k);
    float w = max(s, b - threshold) / max(b, 1e-4);
    vec4 m = texture2D(tMask, vUv); gl_FragColor = vec4(c.rgb * w * (1.0 - m.b) * (1.0 - m.a), 1.0); }`,
  {tSrc: {value: null}, tMask: {value: mask.texture}, threshold: {value: 1}, knee: {value: 0.5}});
  // a 2x downsample: four bilinear taps, a 4x4 box
  const downM = raw(`uniform sampler2D tSrc; uniform vec2 texel; void main() {
    vec2 o = texel * 0.5; gl_FragColor = 0.25 * (texture2D(tSrc, vUv + vec2(-o.x, -o.y)) + texture2D(tSrc, vUv + vec2(o.x, -o.y))
      + texture2D(tSrc, vUv + vec2(-o.x, o.y)) + texture2D(tSrc, vUv + vec2(o.x, o.y))); }`, {tSrc: {value: null}, texel: {value: new THREE.Vector2()}});
  // a separable gaussian (sigma 2 texels, 9 taps)
  const blurM = raw(`uniform sampler2D tSrc; uniform vec2 dir; void main() {
    float w[5]; w[0] = 0.2042; w[1] = 0.1802; w[2] = 0.1238; w[3] = 0.0663; w[4] = 0.0276;
    vec4 s = texture2D(tSrc, vUv) * w[0];
    for (int i = 1; i < 5; i++) { s += (texture2D(tSrc, vUv + dir * float(i)) + texture2D(tSrc, vUv - dir * float(i))) * w[i]; }
    gl_FragColor = s; }`, {tSrc: {value: null}, dir: {value: new THREE.Vector2()}});
  // light shafts: march from each pixel toward the light's point on screen through the bright image (GPU Gems 3, ch. 13)
  const raysM = raw(`uniform sampler2D tSrc; uniform vec2 light; uniform float aspect, decay, len, radius; void main() {
    vec2 d = (vUv - light) * len / 64.0; vec2 p = vUv; float f = 1.0; vec3 s = vec3(0.0);
    for (int i = 0; i < 64; i++) { p -= d; vec2 q = (p - light) * vec2(aspect, 1.0);
      s += texture2D(tSrc, p).rgb * f * (1.0 - smoothstep(radius * 0.5, radius, length(q))); f *= decay; }
    gl_FragColor = vec4(s / 16.0, 1.0); }`,
  {tSrc: {value: null}, light: {value: new THREE.Vector2()}, aspect: {value: W / H}, decay: {value: 0.96}, len: {value: 0.75}, radius: {value: 0.3}});
  // depth of field: each pixel's signed blur radius (thin lens; - before the focus, + behind) and the frame at half
  // size; then a gather over a golden-angle spiral (Gustafsson's single-pass bokeh) that never lets what is behind a
  // pixel spread over it; then the frame keeps its own pixels where the blur is under a pixel or the face is readable
  const GW = Math.max(1, Math.round(W / 2)), GH = Math.max(1, Math.round(H / 2)), cocT = tgt(GW, GH), gatherT = tgt(GW, GH), dofT = tgt(RW, RH);
  const COC = `uniform sampler2D tDepth, tMask; uniform float focus, lensPx, maxPx, near, far;
    float coc(vec2 uv) { float d = texture2D(tDepth, uv).x; float z = (near * far) / (far - (far - near) * d);
      float s = clamp(lensPx * (1.0 / focus - 1.0 / z), -maxPx, maxPx), r = texture2D(tMask, uv).r;
      return (r > 0.75 || (r > 0.25 && s < 0.0)) ? 0.0 : s; }`;   // readable: never; a blur-ok picture: only behind the focus
  const dofU = () => ({tDepth: {value: mask.depthTexture}, tMask: {value: keep.texture}, focus: {value: 5}, lensPx: {value: 1},
    maxPx: {value: 6}, near: {value: 0.05}, far: {value: 200}});
  // (a readable face's pixels are left out of the half-size colour, so a sharp screen does not halo the blur around it)
  const cocM = raw(COC + ` uniform sampler2D tSrc; uniform vec2 texel; void main() { vec2 o = texel * 0.5; vec3 c = vec3(0.0), a = vec3(0.0); float n = 0.0;
    for (int i = 0; i < 4; i++) { vec2 uv = vUv + vec2(i == 0 || i == 2 ? -o.x : o.x, i < 2 ? -o.y : o.y);
      vec3 x = texture2D(tSrc, uv).rgb; float w = 1.0 - smoothstep(0.5, 0.9, texture2D(tMask, uv).r); c += x * w; n += w; a += x; }
    gl_FragColor = vec4(n > 0.01 ? c / n : a * 0.25, coc(vUv)); }`, {...dofU(), tSrc: {value: null}, texel: {value: new THREE.Vector2()}});
  const gatherM = raw(`uniform sampler2D tC; uniform vec2 texel; uniform float maxR; void main() {
    vec4 c0 = texture2D(tC, vUv); float cs = abs(c0.a), tot = 1.0, nr = 0.0, ang = 0.0, radius = 0.5; vec3 col = c0.rgb;
    for (int i = 0; i < 160; i++) { radius += 0.5 / radius; if (radius > maxR) break; ang += 2.39996323;
      vec4 s = texture2D(tC, vUv + vec2(cos(ang), sin(ang)) * texel * radius);
      float ss = abs(s.a); if (s.a > c0.a) ss = min(ss, cs * 2.0);
      float m = smoothstep(radius - 0.5, radius + 0.5, ss);
      col += mix(col / tot, s.rgb, m); tot += 1.0; if (s.a < c0.a) nr += m; }
    gl_FragColor = vec4(col / tot, clamp(2.0 * nr / tot, 0.0, 1.0)); }`, {tC: {value: cocT.texture}, texel: {value: new THREE.Vector2(1 / GW, 1 / GH)}, maxR: {value: 6}});
  const dofM = raw(COC + ` uniform sampler2D tSrc, tG; void main() { vec4 g = texture2D(tG, vUv), c = texture2D(tSrc, vUv);
    float a = texture2D(tMask, vUv).r > 0.75 ? 0.0 : max(smoothstep(0.5, 1.5, abs(coc(vUv))), g.a);
    gl_FragColor = vec4(mix(c.rgb, g.rgb, a), c.a); }`, {...dofU(), tSrc: {value: null}, tG: {value: gatherT.texture}});
  const runDof = (src, D) => {
    const fpx = (H / 2) / Math.tan(camera.fov * Math.PI / 360);   // the focal length in px of the frame
    for (const [m, k] of [[cocM, 0.5], [dofM, 1]]) { const u = m.uniforms;
      u.focus.value = Math.max(1e-3, api.focus); u.lensPx.value = D.lens * fpx * k; u.maxPx.value = D.max * k; u.near.value = camera.near; u.far.value = camera.far; }
    cocM.uniforms.tSrc.value = src; cocM.uniforms.texel.value.set(1 / RW, 1 / RH).multiplyScalar(RW / GW / 2); pass(cocM, cocT);
    gatherM.uniforms.maxR.value = D.max * 0.5 + 0.5; pass(gatherM, gatherT);
    dofM.uniforms.tSrc.value = src; pass(dofM, dofT);
    return dofT.texture;
  };

  // the frame: glow and shafts added off the mask, tone mapped (not where the mask says the surface is not tone-mapped:
  // a display on a plain stage, as the renderer draws it), sRGB, then lift / gamma / gain and saturation on the picture
  const outM = raw(DITHER_GLSL + `uniform sampler2D tSrc, tMask, b0, b1, b2, b3, b4, tRays; uniform float bloom, rays;
    uniform float f0, f1, f2, f3, f4; uniform vec3 lift, gamma, gain; uniform float saturation; uniform bool keepUntoned;
    uniform bool fogOn; uniform vec3 fogLin, fogOut; uniform sampler2D tFog;
    #include <tonemapping_pars_fragment>
    #include <colorspace_pars_fragment>
    void main() {
      vec4 c = texture2D(tSrc, vUv); vec4 m = texture2D(tMask, vUv);
      float fq = fogOn ? texture2D(tFog, vUv).r : 0.0;   // the fog taken out (the frame came fogged in linear light)
      if (fogOn) c.rgb = max((c.rgb - fq * fogLin) / max(1.0 - fq, 1e-3), 0.0);
      vec3 g = f0 * texture2D(b0, vUv).rgb + f1 * texture2D(b1, vUv).rgb + f2 * texture2D(b2, vUv).rgb + f3 * texture2D(b3, vUv).rgb + f4 * texture2D(b4, vUv).rgb;
      vec3 add = (bloom * g + rays * texture2D(tRays, vUv).rgb) * (1.0 - m.r);
      vec3 x = c.rgb + add, t = x;
      #if defined(LINEAR_TONE_MAPPING)
        t = LinearToneMapping(x);
      #elif defined(REINHARD_TONE_MAPPING)
        t = ReinhardToneMapping(x);
      #elif defined(CINEON_TONE_MAPPING)
        t = CineonToneMapping(x);
      #elif defined(ACES_FILMIC_TONE_MAPPING)
        t = ACESFilmicToneMapping(x);
      #elif defined(AGX_TONE_MAPPING)
        t = AgXToneMapping(x);
      #elif defined(NEUTRAL_TONE_MAPPING)
        t = NeutralToneMapping(x);
      #elif defined(CUSTOM_TONE_MAPPING)
        t = CustomToneMapping(x);   // Blender's AgX (agx.js)
      #endif
      if (keepUntoned) t = mix(t, x, m.g);
      vec4 o = vec4(t, max(c.a, clamp(max(add.r, max(add.g, add.b)), 0.0, 1.0)));
      #ifdef SRGB_TRANSFER
        o = sRGBTransferOETF(o);
      #endif
      if (fogOn) o.rgb = mix(o.rgb, fogOut, fq);   // and back in, after the encoding, as three does on the canvas
      vec3 y = gain * (o.rgb + lift * (1.0 - o.rgb));
      if (gamma != vec3(1.0)) y = pow(max(y, vec3(0.0)), 1.0 / gamma);
      float l = dot(y, vec3(0.2126, 0.7152, 0.0722));
      o.rgb = stageDithered(mix(vec3(l), y, saturation));
      gl_FragColor = o; }`, {tSrc: {value: null}, tMask: {value: mask.texture}, tRays: {value: raysT.texture},
    b0: {value: levels[0].a.texture}, b1: {value: levels[1].a.texture}, b2: {value: levels[2].a.texture}, b3: {value: levels[3].a.texture}, b4: {value: levels[4].a.texture},
    f0: {value: 0}, f1: {value: 0}, f2: {value: 0}, f3: {value: 0}, f4: {value: 0}, toneMappingExposure: {value: 1}, bloom: {value: 0}, rays: {value: 0},
    lift: {value: new THREE.Vector3()}, gamma: {value: new THREE.Vector3(1, 1, 1)}, gain: {value: new THREE.Vector3(1, 1, 1)}, saturation: {value: 1}, keepUntoned: {value: false},
    fogOn: {value: false}, fogLin: {value: new THREE.Color()}, fogOut: {value: new THREE.Color()}, tFog: {value: null},
    stageAgxLut: {value: agxLut()}, stageDither: {value: dither}, stageDitherSeed: {value: ditherSeed}});
  outM.premultipliedAlpha = false;
  let outKey = null;

  // the protect mask: R = keep crisp (no glow or shafts land here): every face that carries a picture or drawn text, a
  // texture; G = a surface the renderer does not tone-map; B = a real picture (a display, a card); A = NOT an emitter.
  // Only emitters feed the glow (an emissive material, an unlit one), never a real picture: a lit lamp or display
  // blooms, a metal highlight does not haze. userData.crisp on an object or a parent decides R for it (false lets glow
  // over a drawn display). Flat colours, the scene's own depth.
  const maskMats = new Map();
  const maskMat = (crisp, unt, pic, emit, side, skip, clear) => { const k = [crisp, unt, pic, emit, side, skip, clear].join();
    if (!maskMats.has(k)) maskMats.set(k, new THREE.MeshBasicMaterial({color: new THREE.Color(crisp, unt, pic), opacity: emit ? 0 : 1,
      blending: THREE.NoBlending, side, fog: false, toneMapped: false, colorWrite: !skip, depthWrite: !clear}));
    return maskMats.get(k); };
  const isEmitter = (m) => !!(m.isMeshBasicMaterial || (m.emissive && m.emissiveIntensity > 0 && (m.emissive.r + m.emissive.g + m.emissive.b) > 0));
  const isCrisp = (o, m) => { for (let e = o; e; e = e.parent) if (e.userData && e.userData.crisp != null) return !!e.userData.crisp; return !!m.map; };
  // a face whose blur IS the point (userData.blurOk, a reason): depth of field may blur it behind the focus
  const blurOk = (o) => { for (let e = o; e; e = e.parent) if (e.userData && typeof e.userData.blurOk === 'string' && e.userData.blurOk.trim()) return true; return false; };
  const isPicture = (o, m) => { if (!m.map) return false; if (m.toneMapped === false) return true;
    for (let e = o.parent; e; e = e.parent) if (e.userData && e.userData.kind === 'panel') return true; return false; };
  // depth of field keeps a whole panel, card or device that carries a readable face (rim and body with it)
  const unitKeep = new Map();
  const keepOf = (o, m) => { if (blurOk(o)) return 0.5; if (isCrisp(o, m)) return 1;
    for (let e = o.parent; e; e = e.parent) if (e.userData && (e.userData.kind === 'panel' || e.userData.kind === 'laptop')) {
      if (!unitKeep.has(e)) unitKeep.set(e, readable(e)); return unitKeep.get(e) ? 1 : 0; }
    return 0; };
  const keepMats = new Map();
  const keepMat = (v, side, skip, clear) => { const k = [v, side, skip, clear].join();
    if (!keepMats.has(k)) keepMats.set(k, new THREE.MeshBasicMaterial({color: new THREE.Color(v, 0, 0), blending: THREE.NoBlending, side,
      fog: false, toneMapped: false, colorWrite: !skip, depthWrite: !clear}));
    return keepMats.get(k); };
  // PICTURES AT THEIR ONE-PASS SHARPNESS UNDER ACCUMULATION (run's `pin`): each pass moves the camera a sub-pixel (the
  // anti-aliasing), and their average is a box filter over a picture's own pixels (a Gemini UI crop lost 6-9 % of its
  // Laplacian variance at 96 passes, aligned to 0 px). A pixel wholly on an unlit picture (pinned: no light moves it, so
  // one pass is exact) comes from one unjittered pass; its silhouette's partly covered pixels (the mask's 4 samples)
  // and all else keep the sum, so the picture's edge stays anti-aliased against what is around it.
  const pinned = (o, m) => !!(m.isMeshBasicMaterial && m.map && !m.transparent && !blurOk(o));
  const pinT = tgt(RW, RH, 4), pinnedT = tgt(RW, RH);
  const pinM = raw(`uniform sampler2D tSrc, tPin, tK; void main() {
    gl_FragColor = texture2D(tK, vUv).r > 0.999 ? texture2D(tPin, vUv) : texture2D(tSrc, vUv); }`,
  {tSrc: {value: null}, tPin: {value: null}, tK: {value: pinT.texture}});
  const pinFor = (o, m, skip, clear) => keepMat(pinned(o, m) && !skip ? 1 : 0, m.side, skip, clear);
  const maskFor = (o, m, skip, clear) => maskMat(isCrisp(o, m) ? 1 : 0, m.toneMapped === false ? 1 : 0, isPicture(o, m) ? 1 : 0, isEmitter(m) ? 1 : 0, m.side, skip, clear);
  const keepFor = (o, m, skip, clear) => keepMat(keepOf(o, m), m.side, skip, clear);
  const fogMats = new Map();   // black fogged toward white: the fog's share
  const fogFor = (o, m, skip, clear) => { const k = [m.side, skip, clear].join();
    if (!fogMats.has(k)) fogMats.set(k, new THREE.MeshBasicMaterial({color: 0x000000, blending: THREE.NoBlending, side: m.side, fog: true,
      toneMapped: false, colorWrite: !skip, depthWrite: !clear}));
    return fogMats.get(k); };
  const renderMask = (target, pick) => {
    const swapped = [], hidden = []; unitKeep.clear();
    scene.traverseVisible((o) => {
      if (!o.isMesh) { if (o.isPoints || o.isLine || o.isSprite) { o.visible = false; hidden.push(o); } return; }
      // a see-through overlay is left out (additive glass, a highlight), unless it carries a texture: a label or a key
      // legend printed on a clear sheet is text, crisp like any face
      const one = (m) => { const clear = m.colorWrite === false || (m.transparent && (m.depthWrite === false || m.blending !== THREE.NormalBlending));
        const skip = clear && !(m.map && m.colorWrite !== false);
        return pick(o, m, skip, clear); };
      swapped.push([o, o.material]); o.material = Array.isArray(o.material) ? o.material.map(one) : one(o.material); });
    const bg = scene.background, au = renderer.shadowMap.autoUpdate, cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha();
    scene.background = null; renderer.shadowMap.autoUpdate = false;
    renderer.setRenderTarget(target); // the background is not a picture; a flat colour (or the clear colour) is not tone-mapped by the renderer, a texture is
    renderer.setClearColor(target === mask && !(bg && !bg.isColor) ? 0x00ff00 : 0x000000, 1);   // alpha 1: the clear colour is premultiplied
    renderer.clear(); renderer.render(scene, camera);
    scene.background = bg; renderer.shadowMap.autoUpdate = au; renderer.setClearColor(cc, ca);
    for (const [o, m] of swapped) o.material = m; for (const o of hidden) o.visible = true;
  };

  let P = null;
  const ZERO = {bloom: null, rays: null, grade: GRADE, dof: null};   // the finish at no strength: tone mapping only
  const api = {
    hdr,
    focus: 5,   // the focus distance (m), from render({focus}) or the distance to `look`
    // set (or change, frame by frame) the options; null turns the finish off
    set(f) {
      if (f == null) { P = null; return; }
      check('', f, {bloom: 1, rays: 1, grade: 1, dof: 1}); check('bloom', f.bloom, BLOOM); check('rays', f.rays, RAYS); check('grade', f.grade, GRADE); check('dof', f.dof, DOF);
      if (f.rays && !f.rays.at) throw new Error('Stage3D.finish: rays need `at`, the light\'s point [x, y, z] in the scene');
      P = {bloom: f.bloom ? {...BLOOM, ...f.bloom} : null, rays: f.rays ? {...RAYS, ...f.rays} : null, grade: {...GRADE, ...(f.grade || {})},
        dof: f.dof ? {...DOF, ...f.dof} : null};
    },
    get on() { return !!P; },
    get dof() { return P && P.dof; },
    // whether the scene shows a picture `pin` would keep (the accumulation renders the unjittered pass only then)
    pins() { let n = false; scene.traverseVisible((o) => { if (o.isMesh && [].concat(o.material).some((m) => pinned(o, m))) n = true; }); return n; },
    // src: the frame in linear light (render-size texture); untoned: the plain stage, whose unlit displays skip tone mapping;
    // target: where the frame goes (the canvas when null). With the finish off it only tone maps (motion blur's exposure).
    // pin: an unjittered pass of the accumulated frame, whose pixels the pictures take (above)
    run(src, untoned, target, pin) {
      const P0 = P; P = P || ZERO;
      const cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), ac = renderer.autoClear;
      renderer.autoClear = true;
      renderMask(mask, maskFor);
      if (P.dof) renderMask(keep, keepFor);
      if (untoned && scene.fog) { const f = scene.fog; scene.fog = f.isFogExp2 ? new THREE.FogExp2(0xffffff, f.density) : new THREE.Fog(0xffffff, f.near, f.far);
        try { renderMask(fogT, fogFor); } finally { scene.fog = f; } }
      if (pin) { renderMask(pinT, pinFor); pinM.uniforms.tSrc.value = src; pinM.uniforms.tPin.value = pin; pass(pinM, pinnedT); src = pinnedT.texture; }
      renderer.setClearColor(0x000000, 0);
      if (P.dof) src = runDof(src, P.dof);
      const needBright = P.bloom || P.rays;
      if (needBright) {
        const th = (P.bloom || BLOOM).threshold;
        brightM.uniforms.tSrc.value = src; brightM.uniforms.threshold.value = th; brightM.uniforms.knee.value = (P.bloom || BLOOM).knee;
        pass(brightM, bright);
        let prev = bright, pw = RW, ph = RH;
        for (const L of chain) { downM.uniforms.tSrc.value = prev.texture; downM.uniforms.texel.value.set(1 / pw, 1 / ph); pass(downM, L.a); prev = L.a; pw = L.w; ph = L.h; }
        for (const L of levels) {
          blurM.uniforms.tSrc.value = L.a.texture; blurM.uniforms.dir.value.set(1 / L.w, 0); pass(blurM, L.b);
          blurM.uniforms.tSrc.value = L.b.texture; blurM.uniforms.dir.value.set(0, 1 / L.h); pass(blurM, L.a);
        }
      }
      // the bloom's levels: small to wide; radius 0 keeps the glow tight, 1 spreads it (weights sum to 1)
      const r = P.bloom ? P.bloom.radius : 0, base = [1.0, 0.8, 0.6, 0.4, 0.2].map((f) => f + (1.2 - 2 * f) * r), sum = base.reduce((a, b) => a + b, 0);
      base.forEach((v, i) => { outM.uniforms['f' + i].value = v / sum; });
      outM.uniforms.bloom.value = P.bloom ? P.bloom.strength : 0;
      let raysOn = 0;
      if (P.rays) {
        camera.updateMatrixWorld();
        const q = new THREE.Vector3(...P.rays.at).applyMatrix4(camera.matrixWorldInverse);
        if (q.z < 0) {   // the light is in front of the camera: its point on screen
          const s = new THREE.Vector3(...P.rays.at).project(camera);
          raysM.uniforms.tSrc.value = levels[0].a.texture; raysM.uniforms.light.value.set((s.x + 1) / 2, (s.y + 1) / 2);
          raysM.uniforms.decay.value = P.rays.decay; raysM.uniforms.len.value = P.rays.length; raysM.uniforms.radius.value = P.rays.radius;
          pass(raysM, raysT); raysOn = P.rays.strength;
        }
      }
      outM.uniforms.rays.value = raysOn;
      const G = P.grade; outM.uniforms.lift.value.set(...rgb(G.lift, 0)); outM.uniforms.gamma.value.set(...rgb(G.gamma, 1));
      outM.uniforms.gain.value.set(...rgb(G.gain, 1)); outM.uniforms.saturation.value = G.saturation;
      // FOG on the plain stage (untoned): three mixes it in linear light into a target but AFTER the sRGB encoding on
      // the canvas (a fogged screen came out ~50 levels brighter through the finish). Each pixel's fog share (a flat
      // render, antialiased as the frame is) takes it out of the linear frame and puts it back after the encoding.
      const fog = untoned ? scene.fog : null, U = outM.uniforms;
      U.fogOn.value = !!fog;
      if (fog) {
        const k = {}; fog.color.getRGB(k, renderer.outputColorSpace); U.fogOut.value.setRGB(k.r, k.g, k.b, THREE.LinearSRGBColorSpace);
        U.fogLin.value.copy(fog.color); U.tFog.value = fogT.texture; }
      outM.uniforms.tSrc.value = src; outM.uniforms.keepUntoned.value = !!untoned; outM.uniforms.toneMappingExposure.value = renderer.toneMappingExposure;
      const key = renderer.toneMapping + '|' + renderer.outputColorSpace;
      if (key !== outKey) { outKey = key; const d = {}, tm = renderer.toneMapping;
        if (THREE.ColorManagement.getTransfer(renderer.outputColorSpace) === THREE.SRGBTransfer) d.SRGB_TRANSFER = '';
        if (tm === THREE.LinearToneMapping) d.LINEAR_TONE_MAPPING = ''; else if (tm === THREE.ReinhardToneMapping) d.REINHARD_TONE_MAPPING = '';
        else if (tm === THREE.CineonToneMapping) d.CINEON_TONE_MAPPING = ''; else if (tm === THREE.ACESFilmicToneMapping) d.ACES_FILMIC_TONE_MAPPING = '';
        else if (tm === THREE.AgXToneMapping) d.AGX_TONE_MAPPING = ''; else if (tm === THREE.NeutralToneMapping) d.NEUTRAL_TONE_MAPPING = '';
        else if (tm === THREE.CustomToneMapping) d.CUSTOM_TONE_MAPPING = '';
        outM.defines = d; outM.needsUpdate = true; }
      pass(outM, target || null);
      renderer.setClearColor(cc, ca); renderer.autoClear = ac; P = P0;
    },
  };
  return api;
}
