// bodies.js — where solid things meet (src.js: st.mount / st.mountPose, and two of contacts()'s kinds).
//
// MOUNT. A thing that sits ON another (an error card landing on a terminal, a badge on a character's chest, a note on a
// screen) takes the surface's orientation and stays with it: posed by position alone, it keeps its own angle while
// the host is turned, and half of it sinks into the host (Claude film, 2026-12-04: the error card met the turned
// terminal at the wrong angle; the NEW badge kept facing the camera while Clawd turned).
//
// CROSSES / INSIDE / COVERS (contacts()). Every opaque mesh in view belongs to a body: the nearest registered solid
// above it (a panel, card, character), else the scene's child that holds it (a body the page builds itself: a mascot
// of boxes, a ring, the floor). Two bodies whose surfaces cut through each other by more than a hair are 'crosses' —
// exact triangles, so a card resting flush on a face, or feet on the floor, are fine; a body wholly inside another is
// 'inside'; a body that shows no picture standing in front of a screen's words is 'covers'. A body under another (a
// mounted card, a character's own parts) is one thing with it and is not judged against it.
import * as THREE from 'three';

const V3 = THREE.Vector3;

// the box of `obj` (all its meshes) in `frame`'s local coordinates (obj's own when frame is obj)
export function localBox(obj, frame, skip) {
  frame.updateWorldMatrix(true, true); obj.updateWorldMatrix(true, true);
  const inv = frame.matrixWorld.clone().invert(), box = new THREE.Box3(), m = new THREE.Matrix4(), b = new THREE.Box3();
  obj.traverse((o) => {
    if (!o.isMesh || !o.geometry || (skip && isUnder(o, skip))) return;
    if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    box.union(b.copy(o.geometry.boundingBox).applyMatrix4(m.multiplyMatrices(inv, o.matrixWorld)));
  });
  return box;
}

export const isUnder = (o, anc) => { for (let e = o; e; e = e.parent) if (e === anc) return true; return false; };

// the face of a host's own box: its outward normal and the two in-face directions, in the host's local frame. at [u, v]
// runs 0..1 across the face as a viewer facing it reads it: u to the right, v down.
const FACES = {
  '+z': {n: [0, 0, 1], r: [1, 0, 0], u: [0, 1, 0]}, '-z': {n: [0, 0, -1], r: [-1, 0, 0], u: [0, 1, 0]},
  '+x': {n: [1, 0, 0], r: [0, 0, -1], u: [0, 1, 0]}, '-x': {n: [-1, 0, 0], r: [0, 0, 1], u: [0, 1, 0]},
  '+y': {n: [0, 1, 0], r: [1, 0, 0], u: [0, 0, -1]}, '-y': {n: [0, -1, 0], r: [1, 0, 0], u: [0, 0, 1]},
};

// the world pose {pos, quat} that sets obj flush on host: its back face (its own -z side) against the surface, its
// +z along the surface's outward normal, its up along the surface's up, `lift` metres off, turned `spin` about the
// normal. o.at: [x, y] layout px of the host's display (a panel, card or device: `face` (screenPoint) gives it), or with
// o.face ('+z' ... '-y') [u, v] in 0..1 across that face of the host's own box (a character, a model, any group).
export function mountPose(obj, host, o, face) {
  o = o || {};
  if (!Array.isArray(o.at) || o.at.length !== 2) throw new Error('st.mount: give at: [x, y] (layout px of a display, or 0..1 across o.face)');
  let pos, n, r, u;
  if (o.face) {
    const F = FACES[o.face]; if (!F) throw new Error('st.mount: face is one of ' + Object.keys(FACES).join(' '));
    const b = localBox(host, host, obj), N = new V3(...F.n), R = new V3(...F.r), U = new V3(...F.u);
    if (b.isEmpty()) throw new Error('st.mount: ' + (host.name || 'the host') + ' has no meshes to mount on');
    const c = b.getCenter(new V3()), half = b.getSize(new V3()).multiplyScalar(0.5);
    const p = c.clone().addScaledVector(N, Math.abs(N.dot(half)))
      .addScaledVector(R, (o.at[0] - 0.5) * 2 * Math.abs(R.dot(half))).addScaledVector(U, (0.5 - o.at[1]) * 2 * Math.abs(U.dot(half)));
    host.updateWorldMatrix(true, false); const M = host.matrixWorld;
    pos = p.applyMatrix4(M); n = N.transformDirection(M); r = R.transformDirection(M); u = U.transformDirection(M);
  } else {
    const s = face(host, o.at[0], o.at[1]); pos = s.pos; n = s.normal; r = s.right; u = s.up;
  }
  // an orthonormal frame (a sheared host gives slightly skewed axes), then the spin about the normal
  u = u.clone().sub(n.clone().multiplyScalar(u.dot(n))).normalize(); r = new V3().crossVectors(u, n).normalize();
  const quat = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(r, u, n));
  if (o.spin) quat.multiply(new THREE.Quaternion().setFromAxisAngle(new V3(0, 0, 1), o.spin));
  // the back of obj (its own box's min z, at its world scale) on the surface
  const ob = localBox(obj, obj), sz = new V3(); obj.updateWorldMatrix(true, false); obj.matrixWorld.decompose(new V3(), new THREE.Quaternion(), sz);
  const back = ob.isEmpty() ? 0 : -ob.min.z * sz.z;
  pos = pos.clone().addScaledVector(n, back + (o.lift == null ? 0.002 : o.lift));
  return {pos, quat};
}

// set obj's WORLD pose, whatever its parent
export function setWorldPose(obj, pos, quat) {
  const p = obj.parent; if (p) p.updateWorldMatrix(true, false);
  const inv = p ? p.matrixWorld.clone().invert() : new THREE.Matrix4();
  const sc = new V3(); obj.updateWorldMatrix(true, false); obj.matrixWorld.decompose(new V3(), new THREE.Quaternion(), sc);
  const m = new THREE.Matrix4().compose(pos, quat, sc).premultiply(inv);
  m.decompose(obj.position, obj.quaternion, obj.scale);
}

const opaque = (m) => { const ms = Array.isArray(m.material) ? m.material : [m.material];
  return ms.every((x) => x && x.visible !== false && x.colorWrite !== false && (!x.transparent || (x.opacity >= 0.95 && x.depthWrite !== false))); };

// the bodies in view: Map(body -> [meshes]). Particles (instanced swarms) are not bodies.
export function bodies(scene, solids, frustum) {
  const solid = new Set(solids), out = new Map();
  scene.updateMatrixWorld(true);
  scene.traverseVisible((M) => {
    if (!M.isMesh || M.isInstancedMesh || !M.geometry || !M.geometry.attributes.position || !opaque(M)) return;
    let body = null, top = M;
    for (let e = M; e && e !== scene; e = e.parent) { if (e.userData && e.userData.contactOk) return; if (!body && solid.has(e)) body = e; top = e; }
    body = body || top; if (!out.has(body)) out.set(body, []); out.get(body).push(M);
  });
  for (const [b, ms] of out) {
    const box = new THREE.Box3(); for (const m of ms) box.expandByObject(m, false);
    if (box.isEmpty() || !frustum.intersectsBox(box)) out.delete(b); else b.userData.__box = box;
  }
  return out;
}

// a body's name; an unnamed one by what it is and a stable id (a bare 'mesh' names nothing a page author can find)
const nameOf = (o) => { for (let e = o; e; e = e.parent) if (e.name) return e.name;
  let g = null; o.traverse((x) => { if (!g && x.isMesh) g = x.geometry; }); return (g ? g.type.replace(/Geometry$/, '') : o.type) + ' ' + o.uuid.slice(0, 4); };

// a body's triangles in world space, flat: T[9k..9k+8] the corners, N[3k..] the unit normal, X[6k..] the box (min, max)
function soup(meshes) {
  let n = 0; for (const M of meshes) { const g = M.geometry; n += Math.floor((g.index ? g.index.count : g.attributes.position.count) / 3); }
  const T = new Float64Array(9 * n), N = new Float64Array(3 * n), X = new Float64Array(6 * n), e = new Float64Array(16); let k = 0;
  for (const M of meshes) {
    const pa = M.geometry.attributes.position, ix = M.geometry.index, cnt = ix ? ix.count : pa.count; e.set(M.matrixWorld.elements);
    const P = new Float64Array(3 * pa.count);
    for (let i = 0; i < pa.count; i++) { const x = pa.getX(i), y = pa.getY(i), z = pa.getZ(i);
      P[3 * i] = e[0] * x + e[4] * y + e[8] * z + e[12]; P[3 * i + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; P[3 * i + 2] = e[2] * x + e[6] * y + e[10] * z + e[14]; }
    for (let i = 0; i + 2 < cnt; i += 3) {
      const v = [ix ? ix.getX(i) : i, ix ? ix.getX(i + 1) : i + 1, ix ? ix.getX(i + 2) : i + 2];
      for (let c = 0; c < 3; c++) for (let d = 0; d < 3; d++) T[9 * k + 3 * c + d] = P[3 * v[c] + d];
      const o = 9 * k, ux = T[o + 3] - T[o], uy = T[o + 4] - T[o + 1], uz = T[o + 5] - T[o + 2], wx = T[o + 6] - T[o], wy = T[o + 7] - T[o + 1], wz = T[o + 8] - T[o + 2];
      const nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx, L = Math.hypot(nx, ny, nz);
      if (L < 1e-12) continue;
      N[3 * k] = nx / L; N[3 * k + 1] = ny / L; N[3 * k + 2] = nz / L;
      for (let d = 0; d < 3; d++) { X[6 * k + d] = Math.min(T[o + d], T[o + 3 + d], T[o + 6 + d]); X[6 * k + 3 + d] = Math.max(T[o + d], T[o + 3 + d], T[o + 6 + d]); }
      k++;
    }
  }
  return {T, N, X, n: k};
}

// the triangles of a soup whose boxes touch box b (Box3), as indices
const near = (S, b) => { const out = []; for (let k = 0; k < S.n; k++) { const x = S.X, o = 6 * k;
  if (x[o + 3] < b.min.x || x[o] > b.max.x || x[o + 4] < b.min.y || x[o + 1] > b.max.y || x[o + 5] < b.min.z || x[o + 2] > b.max.z) continue; out.push(k); } return out; };

// a uniform grid over some triangles of a soup, queried by a box: fn(k) for each triangle once
function grid(S, ids) {
  let lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (const k of ids) for (let d = 0; d < 3; d++) { lo[d] = Math.min(lo[d], S.X[6 * k + d]); hi[d] = Math.max(hi[d], S.X[6 * k + 3 + d]); }
  const cs = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], 1e-6) / Math.max(4, Math.min(64, Math.cbrt(ids.length) * 2));
  // cells clamped to the grid: a query from a huge triangle (the floor's) walks only the cells that exist
  const dim = [0, 1, 2].map((d) => Math.floor((hi[d] - lo[d]) / cs)), map = new Map(), key = (i, j, k) => (i * 73856093) ^ (j * 19349663) ^ (k * 83492791);
  const cell = (v, d) => Math.min(dim[d], Math.max(0, Math.floor((v - lo[d]) / cs)));
  for (const t of ids) { const x = S.X, o = 6 * t;
    for (let i = cell(x[o], 0); i <= cell(x[o + 3], 0); i++) for (let j = cell(x[o + 1], 1); j <= cell(x[o + 4], 1); j++) for (let k = cell(x[o + 2], 2); k <= cell(x[o + 5], 2); k++) {
      const h = key(i, j, k); let l = map.get(h); if (!l) map.set(h, l = []); l.push(t); } }
  let stamp = 0; const seen = new Int32Array(S.n);
  return (mn, mx, fn) => { stamp++;
    for (let d = 0; d < 3; d++) if (mx[d] < lo[d] || mn[d] > hi[d]) return;
    for (let i = cell(mn[0], 0); i <= cell(mx[0], 0); i++) for (let j = cell(mn[1], 1); j <= cell(mx[1], 1); j++) for (let k = cell(mn[2], 2); k <= cell(mx[2], 2); k++) {
      const l = map.get(key(i, j, k)); if (!l) continue;
      for (const t of l) if (seen[t] !== stamp) { seen[t] = stamp; fn(t); } } };
}

// how far triangle t of soup A reaches through the plane of triangle k of soup B, on its lesser side (<= 0: it stays
// on one side, or only touches it)
function reach(A, t, B, k) {
  const T = A.T, o = 9 * t, U = B.T, q = 9 * k, n = 3 * k, N = B.N; let lo = Infinity, hi = -Infinity;
  for (let c = 0; c < 3; c++) { const d = N[n] * (T[o + 3 * c] - U[q]) + N[n + 1] * (T[o + 3 * c + 1] - U[q + 1]) + N[n + 2] * (T[o + 3 * c + 2] - U[q + 2]);
    if (d < lo) lo = d; if (d > hi) hi = d; }
  return Math.min(hi, -lo);
}

// does segment p-q (arrays) pass through triangle k of soup S
function pierces(p, q, S, k) {
  const T = S.T, o = 9 * k, n = 3 * k, N = S.N;
  const d0 = N[n] * (p[0] - T[o]) + N[n + 1] * (p[1] - T[o + 1]) + N[n + 2] * (p[2] - T[o + 2]);
  const d1 = N[n] * (q[0] - T[o]) + N[n + 1] * (q[1] - T[o + 1]) + N[n + 2] * (q[2] - T[o + 2]);
  if (!(d0 * d1 < 0)) return false;
  const f = d0 / (d0 - d1), x = [p[0] + (q[0] - p[0]) * f - T[o], p[1] + (q[1] - p[1]) * f - T[o + 1], p[2] + (q[2] - p[2]) * f - T[o + 2]];
  const e0 = [T[o + 3] - T[o], T[o + 4] - T[o + 1], T[o + 5] - T[o + 2]], e1 = [T[o + 6] - T[o], T[o + 7] - T[o + 1], T[o + 8] - T[o + 2]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const d00 = dot(e0, e0), d01 = dot(e0, e1), d11 = dot(e1, e1), d20 = dot(x, e0), d21 = dot(x, e1), den = d00 * d11 - d01 * d01;
  const v = (d11 * d20 - d01 * d21) / den, w = (d00 * d21 - d01 * d20) / den;
  return v >= 0 && w >= 0 && v + w <= 1;
}

// how deep triangles t (of A) and k (of B) cut into each other: both must pass through the other's plane by more than
// `tol` (a face resting on a face, a tube standing on the floor, only touch), and actually meet. 0: they do not.
function cut(A, t, B, k, tol) {
  const da = reach(A, t, B, k); if (da <= tol) return 0;
  const db = reach(B, k, A, t); if (db <= tol) return 0;
  const edges = (S, i) => { const T = S.T, o = 9 * i; return [[0, 3], [3, 6], [6, 0]].map(([u, v]) => [[T[o + u], T[o + u + 1], T[o + u + 2]], [T[o + v], T[o + v + 1], T[o + v + 2]]]); };
  return edges(A, t).some(([p, q]) => pierces(p, q, B, k)) || edges(B, k).some(([p, q]) => pierces(p, q, A, t)) ? Math.min(da, db) : 0;
}

// is point p inside the closed surface S (ray parity along a direction no face is built along)
function insideOf(p, S) {
  const ray = new THREE.Ray(new V3(...p), new V3(0.5773, 0.5774, 0.5772).normalize()), a = new V3(), b = new V3(), c = new V3(), hit = new V3(); let k = 0;
  for (let t = 0; t < S.n; t++) { const T = S.T, o = 9 * t; a.set(T[o], T[o + 1], T[o + 2]); b.set(T[o + 3], T[o + 4], T[o + 5]); c.set(T[o + 6], T[o + 7], T[o + 8]);
    if (ray.intersectTriangle(a, b, c, false, hit)) k++; }
  return k % 2 === 1;
}

// 'crosses' (the surfaces cut through each other deeper than a hair; share = that depth, metres: at least, since it
// is read per triangle) and 'inside'
export function crossings(B) {
  const list = [...B.keys()], res = [], soups = new Map();
  const S = (b) => { if (!soups.has(b)) soups.set(b, soup(B.get(b))); return soups.get(b); };
  for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
    const P = list[i], Q = list[j];
    if (isUnder(P, Q) || isUnder(Q, P)) continue;
    const bp = P.userData.__box, bq = Q.userData.__box;
    const rad = (b) => b.getSize(new V3()).length() / 2, tol = Math.max(0.002, 0.01 * Math.min(rad(bp), rad(bq)));
    const ov = bp.clone().expandByScalar(tol).intersect(bq.clone().expandByScalar(tol)); if (ov.isEmpty()) continue;
    const sp = S(P), sq = S(Q), ip = near(sp, ov), iq = near(sq, ov);
    let depth = 0;
    if (ip.length && iq.length) {
      const find = grid(sq, iq);
      for (const t of ip) { const X = sp.X, o = 6 * t;
        find([X[o], X[o + 1], X[o + 2]], [X[o + 3], X[o + 4], X[o + 5]], (k) => { const d = cut(sp, t, sq, k, tol); if (d > depth) depth = d; }); }
    }
    if (depth > 0) { res.push({a: nameOf(P), b: nameOf(Q), kind: 'crosses', share: +depth.toFixed(3)}); continue; }
    // no surface crossing: one wholly inside the other (a card swallowed by a box)
    for (const [X, Y, bx, by] of [[P, Q, bp, bq], [Q, P, bq, bp]]) {
      // a ground (userData.ground: a Look's closed cyclorama) is the room everything stands in, never a box that
      // swallowed it: inside it is where every subject is (sci_viz 0.3.0 preview: 'subject wholly inside look_ground')
      if (!by.containsBox(bx) || Y.userData.ground) continue;
      const sx = S(X); if (!sx.n) continue; const T = sx.T;
      if (insideOf([(T[0] + T[3] + T[6]) / 3, (T[1] + T[4] + T[7]) / 3, (T[2] + T[5] + T[8]) / 3], S(Y))) {
        res.push({a: nameOf(X), b: nameOf(Y), kind: 'inside', share: 1}); break; }
    }
  }
  return res;
}

// world -> [x, y (frame px), depth along the view]: one matrix for the frame, not a camera update per vertex
function viewOf(camera, W, H) {
  camera.updateMatrixWorld(); const VP = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).elements;
  const V = camera.matrixWorldInverse.elements;
  return (v) => { const x = v.x, y = v.y, z = v.z, w = VP[3] * x + VP[7] * y + VP[11] * z + VP[15];
    return [((VP[0] * x + VP[4] * y + VP[8] * z + VP[12]) / w + 1) / 2 * W, (1 - (VP[1] * x + VP[5] * y + VP[9] * z + VP[13]) / w) / 2 * H,
      -(V[2] * x + V[6] * y + V[10] * z + V[14])]; };
}

// the bodies `list` drawn into a small depth buffer GW x GH over the W x H frame: Z the nearest depth per cell, who the
// index in `list` of the body nearest there (-1: none)
function depthBuffer(list, B, project, GW, GH, W, H) {
  const sx = GW / W, sy = GH / H, Z = new Float32Array(GW * GH).fill(Infinity), who = new Int32Array(GW * GH).fill(-1), v = new V3();
  list.forEach((Q, qi) => { const s = soup(B.get(Q)), T = s.T;
    for (let t = 0; t < s.n; t++) { const o = 9 * t, P = [];
      for (let c = 0; c < 3; c++) { const r = project(v.set(T[o + 3 * c], T[o + 3 * c + 1], T[o + 3 * c + 2])); if (!(r[2] > 0)) break; P.push([r[0] * sx, r[1] * sy, r[2]]); }
      if (P.length < 3) continue;
      const [a, b, c] = P, den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1]); if (Math.abs(den) < 1e-9) continue;
      const x0 = Math.max(0, Math.floor(Math.min(a[0], b[0], c[0]))), x1 = Math.min(GW - 1, Math.ceil(Math.max(a[0], b[0], c[0])));
      const y0 = Math.max(0, Math.floor(Math.min(a[1], b[1], c[1]))), y1 = Math.min(GH - 1, Math.ceil(Math.max(a[1], b[1], c[1])));
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const px = x + 0.5, py = y + 0.5;
        const l0 = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / den, l1 = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / den, l2 = 1 - l0 - l1;
        if (l0 < 0 || l1 < 0 || l2 < 0) continue; const z = l0 * a[2] + l1 * b[2] + l2 * c[2], i = y * GW + x;
        if (z < Z[i]) { Z[i] = z; who[i] = qi; } } } });
  return {Z, who, sx, sy};
}

// the instances of the scene's opaque InstancedMeshes that come near a label, each its own body: Map(body -> [one
// mesh-like {geometry, matrixWorld}]). An instance is where its matrix puts it, not the mesh's geometry at the mesh's
// origin, and one sort of a type case is one solid thing (the LLM film's lifted sort, 2026-12-18: bodies() skips
// instanced meshes, so its label was drawn over it unseen). Instances that touch are one body (that sort's face is an
// instance of another mesh, laid on its body's top), named by the largest. Cheap: one projected bounding circle per
// instance, and only the instances whose circle meets a label are rasterised. A mesh under userData.contactOk or
// userData.ground is not one.
function instancesNear(scene, camera, project, W, H, rects) {
  const near = [], P = camera.projectionMatrix.elements, fpx = P[5] * H / 2, Mi = new THREE.Matrix4(), c = new V3();
  scene.traverseVisible((M) => {
    if (!M.isInstancedMesh || !M.geometry || !M.geometry.attributes.position || !opaque(M) || !(M.count > 0)) return;
    for (let e = M; e; e = e.parent) if (e.userData && (e.userData.contactOk || e.userData.ground)) return;
    const g = M.geometry; if (!g.boundingSphere) g.computeBoundingSphere(); if (!g.boundingBox) g.computeBoundingBox();
    const c0 = g.boundingSphere.center, r0 = g.boundingSphere.radius, arr = M.instanceMatrix.array, name = nameOf(M);
    for (let i = 0; i < M.count; i++) {
      Mi.fromArray(arr, 16 * i).premultiply(M.matrixWorld);
      const s = r0 * Mi.getMaxScaleOnAxis(); if (!(s > 0)) continue;
      const p = project(c.copy(c0).applyMatrix4(Mi)); if (p[2] + s <= 0) continue;          // behind the camera
      const rad = camera.isOrthographicCamera ? s * fpx : p[2] > s ? s * fpx / p[2] : Infinity;
      if (!rects.some((r) => p[0] + rad >= r.x0 && p[0] - rad <= r.x1 && p[1] + rad >= r.y0 && p[1] - rad <= r.y1)) continue;
      near.push({name: name + ' #' + i, mesh: {geometry: g, matrixWorld: Mi.clone()}, box: g.boundingBox.clone().applyMatrix4(Mi), r: s});
    }
  });
  // touching instances joined (union-find over their world boxes, a hair apart at most: 1 % of the smaller)
  const up = near.map((_, i) => i), root = (i) => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; };
  for (let i = 0; i < near.length; i++) for (let j = i + 1; j < near.length; j++) {
    const tol = Math.max(1e-4, 0.01 * Math.min(near[i].r, near[j].r));
    if (near[i].box.clone().expandByScalar(tol).intersectsBox(near[j].box)) up[root(j)] = root(i); }
  const groups = new Map(); near.forEach((x, i) => { const k = root(i); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(x); });
  const out = new Map();
  for (const xs of groups.values()) out.set({name: xs.reduce((a, b) => (b.r > a.r ? b : a)).name, userData: {}, parent: null}, xs.map((x) => x.mesh));
  return out;
}

// 'label-on': a word the page lays over the stage (a label, a station name; not the captions) sits on a body: a
// mascot, a prop, one instance of an instanced set — for its share of the label's box (share). A body that SHOWS a
// picture (a panel, card or screen: face(b) works) may carry a label on its ground (its paper, a blank margin) but not
// over what it shows: a label must not cover the subject it names, and the picture's ink is that subject. Ink is read as
// covers() reads it (pixels far from the picture's own median). rects: [{text, x0, y0, x1, y1}] in frame px.
// The Claude film's "act" was drawn over Clawd's legs as he crossed it (2026-12-04): page_overlap_qa sees only the DOM.
export function labelsOn(B, face, camera, W, H, rects, scene) {
  const res = []; if (!rects.length) return res;
  const project = viewOf(camera, W, H), inst = scene ? instancesNear(scene, camera, project, W, H, rects) : new Map();
  const BB = new Map([...B, ...inst]), all = [...BB.keys()]; if (!all.length) return res;
  const GW = 384, GH = Math.round(GW * H / W), zb = depthBuffer(all, BB, project, GW, GH, W, H);
  // a ground (userData.ground: the floor a Look lays under everything) is where words may sit, not a prop they cover
  const pic = all.map((b) => { if (b.userData.ground) return null; try { return face(b); } catch (e) { return false; } });
  // the picture's ink as label-grid cells where that picture is the nearest thing: Set of cell indices, per picture
  const inkCells = new Map(), v = new V3();
  const inkOf = (q) => { if (inkCells.has(q)) return inkCells.get(q); const f = pic[q], cells = new Set(); inkCells.set(q, cells);
    const im = f.mesh.material.map && f.mesh.material.map.image; if (!im || !(im.width > 0)) return cells;
    const w = 128, h = Math.max(8, Math.round(w * f.size[1] / f.size[0])), cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const g = cv.getContext('2d', {willReadFrequently: true}); try { g.drawImage(im, 0, 0, w, h); } catch (e) { return cells; }
    const px = g.getImageData(0, 0, w, h).data, L = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) L[i] = (0.2126 * px[4 * i] + 0.7152 * px[4 * i + 1] + 0.0722 * px[4 * i + 2]) / 255;
    const med = Float32Array.from(L).sort()[L.length >> 1];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (Math.abs(L[y * w + x] - med) < 0.25 || px[4 * (y * w + x) + 3] < 128) continue;
      const r = project(v.copy(f.local((x + 0.5) / w * f.size[0], (y + 0.5) / h * f.size[1])).applyMatrix4(f.mesh.matrixWorld));
      const gx = Math.floor(r[0] * zb.sx), gy = Math.floor(r[1] * zb.sy); if (!(r[2] > 0) || gx < 0 || gy < 0 || gx >= GW || gy >= GH) continue;
      if (zb.who[gy * GW + gx] === q) cells.add(gy * GW + gx); }
    return cells; };
  for (const r of rects) {
    const gx0 = Math.max(0, Math.floor(r.x0 * zb.sx)), gx1 = Math.min(GW - 1, Math.floor(r.x1 * zb.sx)), gy0 = Math.max(0, Math.floor(r.y0 * zb.sy)), gy1 = Math.min(GH - 1, Math.floor(r.y1 * zb.sy));
    let n = 0; const on = new Map();
    for (let y = gy0; y <= gy1; y++) for (let x = gx0; x <= gx1; x++) { n++; const i = y * GW + x, q = zb.who[i];
      if (q < 0 || pic[q] === null || (pic[q] && !inkOf(q).has(i))) continue; on.set(q, (on.get(q) || 0) + 1); }
    if (!n) continue;
    // a thin body through the letters (a ring's tube across a label) is plain to see while it covers a small share of
    // the box: anything past a sliver counts (the Claude film's end card, 2026-12-04: the tube ran through "Give it context.")
    for (const [q, k] of on) if (k / n >= 0.04) res.push({a: r.text, b: nameOf(all[q]), kind: 'label-on', share: +(k / n).toFixed(3)});
  }
  return res;
}

// is layout point `at` of a display face ON something: within ~1 % of the picture's width, a pixel that differs from the
// picture's own ground (its median colour) — a glyph, an icon, a control's fill — rather than bare ground
export function onSomething(f, at) {
  const im = f.mesh.material.map.image, iw = im.width, ih = im.height, kx = iw / f.size[0], ky = ih / f.size[1];
  const r = Math.max(4, Math.round(0.01 * iw)), cx = Math.round(at[0] * kx), cy = Math.round(at[1] * ky);
  const c = document.createElement('canvas'), g = c.getContext('2d', {willReadFrequently: true});
  // the ground: the median colour of the picture, small
  c.width = 64; c.height = Math.max(8, Math.round(64 * ih / iw)); g.drawImage(im, 0, 0, c.width, c.height);
  const all = g.getImageData(0, 0, c.width, c.height).data, med = [0, 1, 2].map((k) => { const v = []; for (let i = k; i < all.length; i += 4) v.push(all[i]); v.sort((a, b) => a - b); return v[v.length >> 1]; });
  c.width = 2 * r + 1; c.height = 2 * r + 1; g.clearRect(0, 0, c.width, c.height); g.drawImage(im, cx - r, cy - r, c.width, c.height, 0, 0, c.width, c.height);
  const d = g.getImageData(0, 0, c.width, c.height).data;
  for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 128 && Math.max(Math.abs(d[i] - med[0]), Math.abs(d[i + 1] - med[1]), Math.abs(d[i + 2] - med[2])) > 32) return true;
  return false;
}

// 'covers': a body that shows no picture (a character, a prop, a ring) stands between the camera and a screen's words.
// share = the share of the screen's ink samples hidden. face(obj) -> {mesh, size, local} or throws (no display).
export function covers(B, face, camera, W, H) {
  const res = [], pics = [], props = [];
  const project = viewOf(camera, W, H);
  for (const b of B.keys()) { let f = null; try { f = face(b); } catch (e) { f = null; } (f ? pics : props).push([b, f]); }
  if (!pics.length || !props.length) return res;
  const GW = 384, GH = Math.round(GW * H / W), sx = GW / W, sy = GH / H;
  const zbuf = (others) => depthBuffer(others.map(([Q]) => Q), B, project, GW, GH, W, H);
  const v = new V3();
  const rects = new Map(), rect = (b) => { if (rects.has(b)) return rects.get(b); const bx = b.userData.__box; let r = [Infinity, Infinity, -Infinity, -Infinity], behind = false;
    for (let k = 0; k < 8; k++) { const p = project(new V3(k & 1 ? bx.max.x : bx.min.x, k & 2 ? bx.max.y : bx.min.y, k & 4 ? bx.max.z : bx.min.z));
      if (!(p[2] > 0)) behind = true; r = [Math.min(r[0], p[0]), Math.min(r[1], p[1]), Math.max(r[2], p[0]), Math.max(r[3], p[1])]; }
    if (behind) r = [-Infinity, -Infinity, Infinity, Infinity];   // a box reaching behind the camera may cover anything
    rects.set(b, r); return r; };
  const meets = (a, b) => a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];
  for (const [P, f] of pics) {
    const others = props.filter(([Q]) => !isUnder(Q, P) && !isUnder(P, Q) && meets(rect(Q), rect(P))); if (!others.length) continue;
    const im = f.mesh.material.map.image; if (!im || !(im.width > 0)) continue;
    // the picture small, and its ink: pixels far from the picture's own ground (the median), dark on light or light on dark
    const w = 128, h = Math.max(8, Math.round(w * f.size[1] / f.size[0])), c = document.createElement('canvas'); c.width = w; c.height = h;
    const g = c.getContext('2d', {willReadFrequently: true}); try { g.drawImage(im, 0, 0, w, h); } catch (e) { continue; }
    const px = g.getImageData(0, 0, w, h).data, L = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) L[i] = (0.2126 * px[4 * i] + 0.7152 * px[4 * i + 1] + 0.0722 * px[4 * i + 2]) / 255;
    const med = Float32Array.from(L).sort()[L.length >> 1];
    let ink = 0, hid = 0, zb = null; const count = new Map();
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (Math.abs(L[y * w + x] - med) < 0.25 || px[4 * (y * w + x) + 3] < 128) continue;
      const r = project(v.copy(f.local((x + 0.5) / w * f.size[0], (y + 0.5) / h * f.size[1])).applyMatrix4(f.mesh.matrixWorld));
      const gx = Math.floor(r[0] * sx), gy = Math.floor(r[1] * sy); if (!(r[2] > 0) || gx < 0 || gy < 0 || gx >= GW || gy >= GH) continue;
      ink++; zb = zb || zbuf(others); const i = gy * GW + gx;
      if (zb.Z[i] < r[2] * 0.999) { hid++; count.set(zb.who[i], (count.get(zb.who[i]) || 0) + 1); }
    }
    if (hid >= 3) { const top = [...count.entries()].sort((a, b) => b[1] - a[1])[0][0];
      res.push({a: nameOf(others[top][0]), b: nameOf(P), kind: 'covers', share: +(hid / ink).toFixed(3)}); }
  }
  return res;
}
