// THE PAGE'S FINISH PASS: what blender/kit/detail.py + lookdev.py do for a Cycles model, for an object a page builds
// itself. WHY: three bench rounds (elevator, ripgrep, high-speed rail, 2026-12) built their heroes from bare boxes and
// MeshStandardMaterial({color}) under a directional sun; every blind review said "flat matte boxes under clay-like
// light, no material read on the steel", and the ground "reads as sand". The one page judged finished (the elevator's
// board-formed concrete, brushed steel, twisted rope) had hand-rolled what is here: rounded edges, maps with
// micro-variation, an HDRI. surface_qa.py --stills measures the difference (CLAY in its docstring).
//
//   Stage3D.craft.bevelWidth(extent_m, screen_px)    detail.bevel_width: 1.5 px at the shot, never under 0.5 mm
//   Stage3D.craft.roundedBox(w, h, d, r)             a box whose edges are rounded at r (smooth normals, flat faces)
//   Stage3D.craft.profile(points, r)                 a Shape through [[x, y], ...] with every corner filleted at r
//   Stage3D.craft.extrude(shape, depth, r)           ExtrudeGeometry (r169) spanning z 0..depth, its cap edges
//                                                    rounded at r, area-weighted creased normals (Blender's Weighted
//                                                    Normal): a profile reads machined, not cut
//   Stage3D.craft.weightedNormals(geometry, deg)     that normal pass alone, for any geometry
//   Stage3D.surface(kind, o)                         a material with seeded micro-variation (albedo, roughness and a
//                                                    bump, in metres, projected from the object's own space on three
//                                                    axes so any geometry and any UVs take it), edge wear on convex
//                                                    edges and cavity darkening in concave ones, measured from the
//                                                    surface's own curvature (so: where they are true)
//   Stage3D.surface('scan', {maps, tile})            the same, from a CC0 scan asset_fetch.py fetched
//
// Every map is made once from its seed: a frame stays a pure function of t.
import * as THREE from 'three';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {ExtrudeGeometry} from './extrude_r169.js';
import {spec as measuredSpec, measured} from './measured.js';

// = blender/kit/detail.py PX_EDGE, MIN_EDGE_M (tests/test_stage3d_craft.py pins them together)
export const PX_EDGE = 1.5, MIN_EDGE_M = 0.0005;

export function bevelWidth(extent, screenPx, px = PX_EDGE) {
  if (!(extent > 0 && screenPx > 0 && px > 0)) throw new Error('Stage3D.craft.bevelWidth: extent, screen size and px must be > 0');
  return Math.max(px * extent / screenPx, MIN_EDGE_M);
}

const need = (ok, msg) => { if (!ok) throw new Error('Stage3D.craft: ' + msg); };

export function roundedBox(w, h, d, r, segments = 3) {
  need(w > 0 && h > 0 && d > 0, 'roundedBox: w, h, d > 0');
  need(r > 0 && r < Math.min(w, h, d) / 2, 'roundedBox: r is > 0 and under half the smallest side (' + r + ')');
  return new RoundedBoxGeometry(w, h, d, segments, r);
}

// area-weighted, creased vertex normals: a vertex takes the normals of the faces meeting there that turn less than
// `deg` from its own face, each weighted by its area, so a big face stays flat beside a narrow bevel strip
export function weightedNormals(geo, deg = 40) {
  const g = geo.index ? geo.toNonIndexed() : geo, p = g.attributes.position, n = p.count;
  need(n % 3 === 0, 'weightedNormals: a triangle list');
  const fn = new Float32Array(n), key = new Array(n), groups = new Map(), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  let ext = 0;
  g.computeBoundingBox(); ext = g.boundingBox.getSize(a).length() || 1;
  const q = 1e-6 * ext;
  for (let t = 0; t < n; t += 3) {
    a.fromBufferAttribute(p, t); b.fromBufferAttribute(p, t + 1); c.fromBufferAttribute(p, t + 2);
    const cr = b.sub(a).cross(c.sub(a));                                    // |cr| = 2 x area, along the face normal
    for (let k = 0; k < 3; k++) {
      const v = t + k, s = Math.round(p.getX(v) / q) + ',' + Math.round(p.getY(v) / q) + ',' + Math.round(p.getZ(v) / q);
      key[v] = s; if (!groups.has(s)) groups.set(s, []); groups.get(s).push(t);
    }
    fn[t] = cr.x; fn[t + 1] = cr.y; fn[t + 2] = cr.z;
  }
  const cosA = Math.cos(deg * Math.PI / 180), out = new Float32Array(n * 3);
  for (let v = 0; v < n; v++) {
    const t = v - (v % 3), L = Math.hypot(fn[t], fn[t + 1], fn[t + 2]) || 1;
    let x = 0, y = 0, z = 0;
    for (const u of groups.get(key[v])) {
      const M = Math.hypot(fn[u], fn[u + 1], fn[u + 2]) || 1;
      if ((fn[t] * fn[u] + fn[t + 1] * fn[u + 1] + fn[t + 2] * fn[u + 2]) / (L * M) >= cosA) { x += fn[u]; y += fn[u + 1]; z += fn[u + 2]; }
    }
    const N = Math.hypot(x, y, z) || 1;
    out[3 * v] = x / N; out[3 * v + 1] = y / N; out[3 * v + 2] = z / N;
  }
  g.setAttribute('normal', new THREE.BufferAttribute(out, 3));
  return g;
}

// a Shape through the points with each corner replaced by a circular arc of radius r (clamped to half the shorter
// neighbouring side, so a short side never folds)
export function profile(points, r, arc = 4) {
  need(Array.isArray(points) && points.length >= 3, 'profile: three or more [x, y] points');
  const n = points.length, s = new THREE.Shape(), P = points.map(([x, y]) => new THREE.Vector2(x, y));
  const corner = (i) => {
    const p = P[i], a = P[(i + n - 1) % n], b = P[(i + 1) % n];
    const u = a.clone().sub(p), v = b.clone().sub(p), lu = u.length(), lv = v.length();
    u.normalize(); v.normalize();
    const th = Math.acos(Math.max(-1, Math.min(1, u.dot(v))));
    if (r <= 0 || th > Math.PI - 1e-3) return [p];
    const d = Math.min(r / Math.tan(th / 2), lu / 2, lv / 2), p0 = p.clone().addScaledVector(u, d), p1 = p.clone().addScaledVector(v, d);
    const pts = [];
    for (let k = 0; k <= arc; k++) {                                   // a quadratic Bezier through the corner: tangent at both ends
      const t = k / arc, w0 = (1 - t) * (1 - t), w1 = 2 * t * (1 - t), w2 = t * t;
      pts.push(new THREE.Vector2(w0 * p0.x + w1 * p.x + w2 * p1.x, w0 * p0.y + w1 * p.y + w2 * p1.y));
    }
    return pts;
  };
  const all = [];
  for (let i = 0; i < n; i++) all.push(...corner(i));
  s.moveTo(all[0].x, all[0].y);
  for (let i = 1; i < all.length; i++) s.lineTo(all[i].x, all[i].y);
  s.closePath();
  return s;
}

export function extrude(shape, depth, r, o = {}) {
  need(depth > 2 * r && r >= 0, 'extrude: depth must exceed 2 r');
  const g = new ExtrudeGeometry(shape, {depth: depth - 2 * r, bevelEnabled: r > 0, bevelThickness: r, bevelSize: r,
    bevelOffset: -r, bevelSegments: o.segments || 3, curveSegments: o.curveSegments || 12, steps: o.steps || 1});
  g.translate(0, 0, r);
  return weightedNormals(g, o.angle || 40);
}

// ---- procedural maps ----------------------------------------------------------------------------------------------
const N = 512;
function hash(i, j, s) { let h = (i * 374761393 + j * 668265263 + s * 2147483647) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177); return ((h ^ (h >>> 16)) >>> 0) / 4294967296; }
// tileable value noise at `f` cells per tile (integer), u, v in [0, 1)
function vnoise(u, v, f, s) {
  const x = u * f, y = v * f, i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j;
  const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy), w = (k) => ((k % f) + f) % f;
  const a = hash(w(i), w(j), s), b = hash(w(i + 1), w(j), s), c = hash(w(i), w(j + 1), s), d = hash(w(i + 1), w(j + 1), s);
  return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy;
}
function fbm(u, v, f, s, oct = 4, sx = 1, sy = 1) {
  let t = 0, amp = 0.5, norm = 0;
  for (let k = 0; k < oct; k++) { t += amp * vnoise(u * sx, v * sy, f << k, s + k * 101); norm += amp; amp *= 0.5; }
  return t / norm;                                                         // ~0..1, mean 0.5
}
// tileable Voronoi: f x f cells, one point each: {d1, edge: d2 - d1, id} in cell units
function voronoi(u, v, f, s) {
  const x = u * f, y = v * f, i = Math.floor(x), j = Math.floor(y);
  let d1 = 9, d2 = 9, id = 0;
  for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
    const ci = i + di, cj = j + dj, wi = ((ci % f) + f) % f, wj = ((cj % f) + f) % f;
    const px = ci + hash(wi, wj, s), py = cj + hash(wi, wj, s + 7), d = Math.hypot(px - x, py - y);
    if (d < d1) { d2 = d1; d1 = d; id = hash(wi, wj, s + 13); } else if (d < d2) d2 = d;
  }
  return {d1, edge: d2 - d1, id};
}
const sstep = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// per kind: base (colour as linear RGB or a measured kind), the tile it repeats over (m), and texel(u, v) -> [tint
// multiplier r, g, b, height mm, roughness delta]. Albedos are lookdev.py's (its sources: US EPA "Cool Pavements"
// 2008 for concrete and asphalt; Hoffman 2015 / physicallybased.info for iron's F0); rubber's base is measured.json's.
// The ballast tone and every variation amplitude below are set by eye on the rail bench, not measured.
const lin = (hex) => { const c = new THREE.Color(hex); return [c.r, c.g, c.b]; };   // three.Color(hex) is linear already
const scaleTo = (rgb, albedo) => { const l = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]; return rgb.map((x) => x * albedo / l); };
export const KINDS = {
  concrete: {tile: 1.2, rough: 0.88, base: () => scaleTo(lin('#b9b5ad'), 0.30), edge: [1.12, 0.9, 0], texel(u, v, s) {
    const big = fbm(u, v, 3, s, 3), mid = fbm(u, v, 24, s + 1, 3), fine = fbm(u, v, 160, s + 2, 2);
    const st = voronoi(u, v, 90, s + 3), stone = st.id < 0.18 ? sstep(0.45, 0.2, st.d1) : 0;
    const hole = voronoi(u, v, 40, s + 4), hr = 0.04 + 1.6 * hole.id, pit = hole.id < 0.07 ? sstep(hr, hr * 0.4, hole.d1) : 0;
    const k = (0.82 + 0.36 * big) * (0.93 + 0.14 * mid) * (0.96 + 0.08 * fine) * (1 + 0.25 * stone * (st.id * 5 - 0.5)) * (1 - 0.45 * pit);
    return [k, k, k * 0.985, 0.25 * fine + 0.3 * mid + 0.3 * stone - 1.8 * pit, 0.07 * (mid - 0.5) - 0.2 * stone * 0.3];
  }},
  asphalt: {tile: 1.0, rough: 0.85, base: () => scaleTo(lin('#3b3a38'), 0.12), edge: [1.1, 0.8, 0], texel(u, v, s) {
    const big = fbm(u, v, 2, s, 3), ch = voronoi(u, v, 120, s + 1), chip = sstep(0.42, 0.25, ch.d1) * (ch.id < 0.55 ? 1 : 0);
    const fine = fbm(u, v, 200, s + 2, 2), k = (0.85 + 0.3 * big) * (1 + chip * (0.9 + 1.6 * ch.id)) * (0.94 + 0.12 * fine);
    return [k, k, k * 1.01, 0.8 * chip + 0.3 * fine, -0.28 * chip + 0.05 * (big - 0.5)];
  }},
  ballast: {tile: 1.0, rough: 0.8, base: () => scaleTo(lin('#8a8782'), 0.28), edge: [1.15, 0.75, 0], texel(u, v, s) {
    const c = voronoi(u, v, 22, s), facet = fbm(u, v, 66, s + 1, 3), dust = fbm(u, v, 4, s + 2, 3);
    const gap = sstep(0.0, 0.08, c.edge), dome = Math.min(1, c.edge * 2.2), ao = 0.45 + 0.55 * Math.sqrt(dome);   // rounded stones: darker where they turn under
    const tone = 0.55 + 0.9 * c.id, k = (gap * tone * ao * (0.8 + 0.4 * facet) + (1 - gap) * 0.08) * (0.9 + 0.2 * dust);
    return [k * (0.98 + 0.06 * c.id), k, k * (1.02 - 0.05 * c.id), 22 * dome * gap + 4 * facet, 0.08 * (facet - 0.5) + 0.15 * (1 - gap)];
  }},
  steel: {tile: 0.6, rough: 0.38, metal: [0.531, 0.512, 0.496], edge: [1.08, 0.18, 1], texel(u, v, s) {
    const streak = fbm(u, v, 3, s, 4, 1, 40), patch = fbm(u, v, 5, s + 1, 3), fine = fbm(u, v, 128, s + 2, 2);
    const oxide = sstep(0.55, 0.75, patch);
    const k = (0.94 + 0.1 * streak) * (1 - 0.25 * oxide);
    return [k, k * 0.99, k * 0.97, 0.004 * streak + 0.003 * fine, 0.14 * (streak - 0.5) + 0.22 * oxide];
  }},
  painted: {tile: 0.5, rough: 0.32, needsColor: true, edge: [0.7, 0.45, 0], texel(u, v, s) {
    const peel = fbm(u, v, 90, s, 3), tint = fbm(u, v, 3, s + 1, 3), dirt = fbm(u, v, 9, s + 2, 3);
    const k = (0.97 + 0.06 * tint) * (1 - 0.08 * sstep(0.6, 0.85, dirt));
    return [k, k, k, 0.02 * peel, 0.06 * (tint - 0.5) + 0.12 * sstep(0.6, 0.85, dirt)];
  }},
  rubber: {tile: 0.3, rough: 0.72, base: () => [0.023, 0.023, 0.023], edge: [1.4, 0.6, 0], texel(u, v, s) {
    const m = fbm(u, v, 140, s, 2), bloom = fbm(u, v, 4, s + 1, 3), b = sstep(0.55, 0.8, bloom);
    return [1 + 0.9 * b, 1 + 0.85 * b, 1 + 0.75 * b, 0.3 * m, 0.06 * (m - 0.5) + 0.12 * b];
  }},
  // any measured.json kind (stainless_steel, aluminium, chrome, plastic_pc, ...): its measured base, the micro
  // variation a real surface has (handling, polish direction)
  _measured: {tile: 0.4, edge: [1.05, 0.7, -1], texel(u, v, s) {
    const smudge = fbm(u, v, 6, s, 3), fine = fbm(u, v, 110, s + 1, 2), lines = fbm(u, v, 2, s + 2, 3, 1, 60);
    return [1 - 0.03 * smudge, 1 - 0.03 * smudge, 1 - 0.03 * smudge, 0.002 * fine + 0.002 * lines, 0.12 * (smudge - 0.5) + 0.06 * (lines - 0.5)];
  }},
};

const cache = new Map();
// [tint+height texture, roughness-delta+wear-noise texture], half-float, tileable, mipmapped; made once per kind+seed
export function maps(kind, seed) {
  const key = kind + ':' + seed;
  if (cache.has(key)) return cache.get(key);
  const K = KINDS[kind], A = new Uint16Array(N * N * 4), B = new Uint16Array(N * N * 4), h = THREE.DataUtils.toHalfFloat;
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const u = i / N, v = j / N, t = K.texel(u, v, seed), o = 4 * (j * N + i), wear = fbm(u, v, 12, seed + 77, 3);
    A[o] = h(t[0]); A[o + 1] = h(t[1]); A[o + 2] = h(t[2]); A[o + 3] = h(t[3]);
    B[o] = h(t[4]); B[o + 1] = h(wear); B[o + 2] = 0; B[o + 3] = h(1);
  }
  const tex = (d) => { const x = new THREE.DataTexture(d, N, N, THREE.RGBAFormat, THREE.HalfFloatType);
    x.wrapS = x.wrapT = THREE.RepeatWrapping; x.magFilter = THREE.LinearFilter; x.minFilter = THREE.LinearMipmapLinearFilter;
    x.generateMipmaps = true; x.colorSpace = THREE.NoColorSpace; x.needsUpdate = true; return x; };
  const r = [tex(A), tex(B)];
  cache.set(key, r);
  return r;
}

// a scan (asset_fetch.py ambientcg|polyhaven <id>): its colour (sRGB), roughness and height (displacement) images,
// read into the same two textures. depth: the displacement's full range in mm (the set's own, from its page).
async function scanMaps(o) {
  need(o.maps && o.maps.color && o.maps.roughness, "surface('scan'): give maps {color, roughness, height} (the set's files)");
  const load = (url) => new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im);
    im.onerror = () => rej(new Error('Stage3D.surface: cannot load ' + url)); im.src = url; });
  const ims = await Promise.all([o.maps.color, o.maps.roughness, o.maps.height].map((u) => (u ? load(u) : null)));
  const S = Math.min(1024, ims[0].width), px = ims.map((im) => { if (!im) return null; const c = document.createElement('canvas');
    c.width = c.height = S; const g = c.getContext('2d'); g.drawImage(im, 0, 0, S, S); return g.getImageData(0, 0, S, S).data; });
  const A = new Uint16Array(S * S * 4), B = new Uint16Array(S * S * 4), h = THREE.DataUtils.toHalfFloat, depth = o.depth == null ? 4 : o.depth;
  const toLin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) {
    const src = 4 * ((S - 1 - j) * S + i), dst = 4 * (j * S + i);         // images are top-down, textures bottom-up
    for (let k = 0; k < 3; k++) A[dst + k] = h(toLin(px[0][src + k]));
    A[dst + 3] = h(px[2] ? depth * (px[2][src] / 255 - 0.5) : 0);
    B[dst] = h(px[1][src + 1] / 255); B[dst + 1] = h(fbm(i / S, j / S, 12, 77, 3)); B[dst + 3] = h(1);
  }
  const tex = (d) => { const x = new THREE.DataTexture(d, S, S, THREE.RGBAFormat, THREE.HalfFloatType);
    x.wrapS = x.wrapT = THREE.RepeatWrapping; x.minFilter = THREE.LinearMipmapLinearFilter; x.generateMipmaps = true; x.needsUpdate = true; return x; };
  return [tex(A), tex(B)];
}

const VERT_DECL = 'varying vec3 vCraftP;\nvarying vec3 vCraftN;\n';
const FRAG_DECL = `
uniform sampler2D craftA; uniform sampler2D craftB;
uniform float craftTile, craftMacro, craftBump, craftEdge, craftCavity, craftEdgeR, craftEdgeRough, craftEdgeMetal;
uniform vec3 craftEdgeTint;
varying vec3 vCraftP; varying vec3 vCraftN;
vec4 craftTri( sampler2D t, vec3 P, vec3 w ) { return texture2D( t, P.zy ) * w.x + texture2D( t, P.xz ) * w.y + texture2D( t, P.xy ) * w.z; }
vec3 craftBumped( vec3 p, vec3 n, float h, float fd ) {          // three's perturbNormalArb, on a height in metres
  vec3 sx = dFdx( p ), sy = dFdy( p ), r1 = cross( sy, n ), r2 = cross( n, sx );
  float det = dot( sx, r1 ) * fd;
  vec3 g = sign( det ) * ( dFdx( h ) * r1 + dFdy( h ) * r2 );
  return normalize( abs( det ) * n - g );
}
`;
const FRAG_BODY = `
{
  vec3 cw = pow( abs( normalize( vCraftN ) ), vec3( 4.0 ) ); cw /= ( cw.x + cw.y + cw.z );
  vec3 cP = vCraftP / craftTile;
  vec4 ca = craftTri( craftA, cP, cw ), cb = craftTri( craftB, cP, cw );
  float cm = dot( craftTri( craftA, cP * 0.1493 + 0.37, cw ).rgb, vec3( 0.3333 ) );   // a second, 6.7x larger sample:
  diffuseColor.rgb *= ca.rgb * mix( 1.0, cm, craftMacro );                            // no tile repeats at a distance
  roughnessFactor = clamp( roughnessFactor + cb.r, 0.04, 1.0 );
  vec3 cg = normalize( vNormal ), cp = - vViewPosition;
  float curv = length( fwidth( cg ) ) / max( length( fwidth( cp ) ), 1e-7 );            // 1 / radius, per metre
  float convex = dot( dFdx( cg ), dFdx( cp ) ) + dot( dFdy( cg ), dFdy( cp ) );
  float tight = smoothstep( 0.5, 1.0, curv * craftEdgeR );                             // a radius under craftEdgeR
  float edge = convex > 0.0 ? tight * craftEdge * smoothstep( 0.35, 0.6, cb.g ) : 0.0;
  float cav = convex < 0.0 ? tight * craftCavity : 0.0;
  diffuseColor.rgb = mix( diffuseColor.rgb, diffuseColor.rgb * craftEdgeTint, edge ) * ( 1.0 - 0.6 * cav );
  roughnessFactor = mix( mix( roughnessFactor, craftEdgeRough, edge ), 1.0, 0.5 * cav );
  if ( craftEdgeMetal >= 0.0 ) metalnessFactor = mix( metalnessFactor, craftEdgeMetal, edge );
  normal = craftBumped( - vViewPosition, normal, ca.a * 0.001 * craftBump, faceDirection );
}
`;

function patch(m, tex, o) {
  const U = {craftA: {value: tex[0]}, craftB: {value: tex[1]}, craftTile: {value: o.tile}, craftMacro: {value: o.macro},
    craftBump: {value: o.bump}, craftEdge: {value: o.edge}, craftCavity: {value: o.cavity}, craftEdgeR: {value: o.edgeRadius},
    craftEdgeTint: {value: new THREE.Vector3(o.edgeTint, o.edgeTint, o.edgeTint)}, craftEdgeRough: {value: o.edgeRough},
    craftEdgeMetal: {value: o.edgeMetal}};
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = VERT_DECL + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvCraftP = position; vCraftN = objectNormal;');
    const at = '#include <normal_fragment_maps>';
    need(sh.fragmentShader.includes(at), 'three\'s physical shader changed: re-check craft.js');
    sh.fragmentShader = FRAG_DECL + sh.fragmentShader.replace(at, at + FRAG_BODY);
  };
  m.customProgramCacheKey = () => 'stage3d-craft';
  m.userData.craft = {kind: o.kind, tile: o.tile, seed: o.seed, uniforms: U};
  return m;
}

const OPTS = ['color', 'roughness', 'seed', 'tile', 'macro', 'bump', 'edge', 'cavity', 'edgeRadius', 'maps', 'depth', 'measured'];
// Stage3D.surface(kind, o): kind one of KINDS (concrete, asphalt, ballast, steel, painted, rubber), any measured.json
// kind (stainless_steel, aluminium, chrome, plastic_pc, rubber is the procedural one), or 'scan' (o.maps). o: color
// (sRGB hex; painted needs it), roughness, seed (default 1), tile (m the maps repeat over), macro (0..1, default 0.35),
// bump (x the kind's relief, default 1), edge (edge wear 0..1, default 0.3), cavity (0..1, default 0.4), edgeRadius
// (m: a convex/concave turn tighter than this counts as an edge, default 4 mm). Returns a MeshPhysicalMaterial, or a
// Promise of one for 'scan'.
export function surface(kind, o = {}) {
  const bad = Object.keys(o).filter((k) => !OPTS.includes(k));
  need(!bad.length, 'surface: unknown option(s) ' + bad.join(', ') + ' (' + OPTS.join(', ') + ')');
  need(kind !== '_measured', "surface: '_measured' is internal: name the measured kind");
  const isMeasured = !KINDS[kind] && kind !== 'scan';
  if (isMeasured) measuredSpec(kind, {});                                 // throws on an unknown kind, naming the known ones
  const K = isMeasured ? KINDS._measured : KINDS[kind] || {tile: 1, edge: [1.1, 0.8, -1]};
  need(!K.needsColor || o.color, "surface('" + kind + "'): give its colour (the paint's, from the reference)");
  const opt = {kind, seed: o.seed == null ? 1 : o.seed, tile: o.tile || K.tile, macro: o.macro == null ? 0.35 : o.macro,
    bump: o.bump == null ? 1 : o.bump, edge: o.edge == null ? 0.3 : o.edge, cavity: o.cavity == null ? 0.4 : o.cavity,
    edgeRadius: o.edgeRadius || 0.004, edgeTint: K.edge[0], edgeRough: K.edge[1], edgeMetal: K.edge[2]};
  let m;
  if (isMeasured) m = measured(THREE, kind, o.color ? {color: o.color} : {});
  else {
    m = new THREE.MeshPhysicalMaterial();
    if (K.metal) { m.color.setRGB(...K.metal, THREE.LinearSRGBColorSpace); m.metalness = 1; }
    else if (o.color) m.color.set(o.color);
    else if (K.base) m.color.setRGB(...K.base(), THREE.LinearSRGBColorSpace);
    else m.color.set('#ffffff');
    m.roughness = K.rough == null ? 0 : K.rough;
    if (o.color && K.metal) m.color.set(o.color);
  }
  if (o.roughness != null) m.roughness = o.roughness;
  m.name = 'surface:' + kind;
  if (kind === 'scan') return scanMaps(o).then((tex) => { m.roughness = o.roughness == null ? 0 : o.roughness; return patch(m, tex, opt); });
  return patch(m, maps(isMeasured ? '_measured' : kind, opt.seed), opt);
}
