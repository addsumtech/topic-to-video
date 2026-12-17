// sci.js — the Scientific Visualization Look's science components (assets/looks/README.md). Every component is
// COMPUTED from the physics it shows, drawn as a LIT SOLID (a MeshPhysicalMaterial that takes the rig's light and
// casts shadows, never a flat stroke over the 3D) and SEEK-PURE: set(t) makes the geometry a function of t alone, the
// same in any call order (no state carried between frames). Quantities are SI (metres, tesla, amperes, seconds);
// `metresPerUnit` maps scene units to metres (a table-top scene in centimetres: 0.01).
//
//   SciKit.field.*        B(p) of a dipole, a current loop (exact), a uniformly magnetised rod, a uniform field, a sum
//   SciKit.fieldLines     field lines traced by RK4 through any B(p), as lit tubes; growth and a flow band as f(t)
//   SciKit.spin.*         a needle aligning (damped pendulum, RK4 from release), a moment precessing (Bloch, T1/T2)
//   SciKit.waveTube       y(x, t) = sum A e^(-gamma t) sin(k x - omega t + phi) as a lit tube; omega from a dispersion
//   SciKit.signal.*       a 1-D signal or series (y(x, t) or samples): sample (band-limited to a solid's size), sum
//   SciKit.signalTube     a signal as a lit tube or ribbon; SciKit.ridgeline: N signals as standing rows that hide
//                         one another (hidden-line correct); SciKit.ramp: a quantity over x as a standing solid (a wedge)
//   SciKit.plate          a real picture (scan, photo) as a lightbox or print, refused past its own pixels or off focus
//   SciKit.flow.*         velocity fields from potential flow: uniform, point source, past a cylinder, past a sphere, sum
//   SciKit.streamlines    a flow's streamlines (RK4) as lit tubes; SciKit.tracers: lit beads on pathlines integrated
//                         once by RK4, moving at the fluid's real speed (position looked up by age: pure in t)
//   SciKit.membrane       u_tt = c^2 lap u - 2 gamma u_t on a rectangle, fixed edges: the exact modal solution
//   SciKit.waveSurface    any u(x, y, t) as a lit slab (a heightfield solid with a lit edge), set(t) pure
//   SciKit.moves.*        explanation moves on the film's own parts, set(p) pure in progress p: explode (exploded
//                         view), cutaway (a section plane with capped cut faces), layers (a layered reveal)
//   SciKit.readout        a value in the Look's type with lining figures, set beside a 3D point (DOM, crisp)
//
// Loaded as a classic script after stage3d.js (window.SciKit) or required in node (tests). Builders take three
// (Stage3D.THREE) and return objects the page adds to its scene.
(function (root, factory) {
  const K = factory();
  if (typeof module === 'object' && module.exports) module.exports = K; else root.SciKit = K;
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';
  const MU0 = 1.25663706212e-6;   // vacuum permeability, N/A^2 (CODATA 2018)
  const add = (a, b, s = 1) => [a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => Math.sqrt(dot(a, a));
  const unit = (a) => { const n = norm(a); if (!(n > 0)) throw new Error('SciKit: a zero-length direction'); return mul(a, 1 / n); };

  // ---------------------------------------------------------------------------------------------------- fields
  // Complete elliptic integrals K(m), E(m) of parameter m = k^2, by the arithmetic-geometric mean (Abramowitz & Stegun
  // 17.6): converges quadratically; exact to double precision in a handful of steps.
  function ellipKE(m) {
    if (!(m >= 0 && m < 1)) throw new Error('SciKit.ellipKE: m in [0, 1), got ' + m);
    let a = 1, b = Math.sqrt(1 - m), c2 = m, sum = c2 / 2, p = 1;   // sum of 2^(n-1) c_n^2, c_0^2 = m
    for (let n = 0; n < 30 && Math.abs(a - b) > 1e-16 * a; n++) {
      const an = (a + b) / 2, bn = Math.sqrt(a * b), cn = (a - b) / 2;
      p *= 2; sum += p / 2 * cn * cn; a = an; b = bn;
    }
    const K = Math.PI / (2 * a);
    return [K, K * (1 - sum)];
  }

  // A circular loop of `radius` (m) carrying `current` (A) about `axis` through `at`: the exact field (Simpson, Lane,
  // Immer & Youngquist, "Simple analytic expressions for the magnetic field of a circular current loop", NASA/TM 2001).
  function loop({radius: a, current: I, at = [0, 0, 0], axis = [0, 0, 1]}) {
    const n = unit(axis), C = MU0 * I / Math.PI;
    return (p) => {
      const d = sub(p, at), z = dot(d, n), rv = sub(d, mul(n, z)), rho = norm(rv);
      const r2 = a * a + rho * rho + z * z, al2 = r2 - 2 * a * rho, be2 = r2 + 2 * a * rho, be = Math.sqrt(be2);
      if (!(al2 > 1e-24)) throw new Error('SciKit.field.loop: the field is singular on the wire');
      const [K, E] = ellipKE(1 - al2 / be2);
      const Bz = C / (2 * al2 * be) * ((a * a - rho * rho - z * z) * E + al2 * K);
      if (rho < 1e-12 * a) return mul(n, Bz);
      const Br = C * z / (2 * al2 * be * rho) * (r2 * E - al2 * K);
      return add(mul(n, Bz), mul(rv, Br / rho));
    };
  }

  // A point dipole of moment m (A m^2) at `at`: B = mu0 / 4 pi (3 r^(r^.m) - m) / r^3
  function dipole({m, at = [0, 0, 0]}) {
    return (p) => {
      const d = sub(p, at), r = norm(d), rh = mul(d, 1 / r);
      return mul(sub(mul(rh, 3 * dot(rh, m)), m), MU0 / (4 * Math.PI * r * r * r));
    };
  }

  // A uniformly magnetised rod (a bar magnet) of `radius` and `length` (m), magnetisation M (A/m) along `axis` (its
  // north end at +axis): exactly a solenoid of surface current K = M (the bound current), taken as `loops` coaxial loops
  // at the midpoints of equal slices (64: within 0.1 % of the continuous sheet a rod's length away).
  function magnet({radius, length, M, at = [0, 0, 0], axis = [0, 0, 1], loops = 64}) {
    const n = unit(axis), I = M * length / loops;
    const fs = [];
    for (let i = 0; i < loops; i++) fs.push(loop({radius, current: I, at: add(at, n, (i + 0.5) / loops * length - length / 2), axis: n}));
    return sum(...fs);
  }

  const uniform = (B) => () => [...B];
  function sum(...fs) { return (p) => fs.reduce((acc, f) => add(acc, f(p)), [0, 0, 0]); }

  // ---------------------------------------------------------------------------------------------- field lines
  // One field line from `seed` (m): RK4 on dx/ds = B/|B| with arc step `step` (m), in the field's sense (dir +1) or
  // against it (-1), until `maxLength`, a weak field, or stop(p) is true (the line entered the magnet, left the box).
  function trace(field, seed, {step, maxLength, stop = null, dir = 1, minB = 0}) {
    if (!(step > 0 && maxLength > step)) throw new Error('SciKit.trace: step > 0 and maxLength > step (metres)');
    const f = (p) => { const B = field(p), b = norm(B); return b > minB && b > 0 ? mul(B, dir / b) : null; };
    const pts = [seed.slice()];
    let p = seed.slice(), s = 0;
    while (s < maxLength) {
      const k1 = f(p); if (!k1) break;
      const k2 = f(add(p, k1, step / 2)); if (!k2) break;
      const k3 = f(add(p, k2, step / 2)); if (!k3) break;
      const k4 = f(add(p, k3, step)); if (!k4) break;
      p = add(p, add(add(k1, k4), mul(add(k2, k3), 2)), step / 6);
      s += step; pts.push(p);
      if (stop && stop(p)) break;
    }
    return pts;
  }

  // Seed radii on a disc (centre `at`, normal `normal`, `radius`, m) each carrying an equal share of the flux through
  // it, so the lines' density follows |B| as a field-line picture should (Faraday's convention). For a field symmetric
  // about the disc's axis (a magnet's pole face); flux by the midpoint rule over 400 rings.
  function fluxRadii(field, {at, normal, radius, n, side = null}) {
    const nn = unit(normal), u = side ? unit(side) : unit(cross(nn, Math.abs(nn[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0]));
    const R = 400, dr = radius / R, cum = [0];
    for (let i = 0; i < R; i++) { const r = (i + 0.5) * dr; cum.push(cum[i] + dot(field(add(at, u, r)), nn) * 2 * Math.PI * r * dr); }
    const tot = cum[R];
    if (!(Math.abs(tot) > 0)) throw new Error('SciKit.fluxRadii: no flux through the disc');
    const out = [];
    for (let j = 0; j < n; j++) {
      const target = (j + 0.5) / n * tot;
      let i = 0; while (i < R && Math.abs(cum[i + 1]) < Math.abs(target)) i++;
      const f = (target - cum[i]) / (cum[i + 1] - cum[i]);
      out.push((i + f) * dr);
    }
    return out;
  }

  // a 1D band profile (a raised cosine to the 4th) as the emissive map: where it sits along a tube is the flow
  function bandTexture(THREE) {
    const N = 256, d = new Uint8Array(N * 4);
    for (let i = 0; i < N; i++) {
      const v = Math.pow(0.5 + 0.5 * Math.cos(2 * Math.PI * (i / N - 0.5)), 4);
      d[4 * i] = d[4 * i + 1] = d[4 * i + 2] = Math.round(255 * v); d[4 * i + 3] = 255;
    }
    const t = new THREE.DataTexture(d, N, 1, THREE.RGBAFormat);
    t.wrapS = THREE.RepeatWrapping; t.magFilter = t.minFilter = THREE.LinearFilter; t.needsUpdate = true;
    return t;
  }

  // Lines as lit tubes. lines: arrays of points in METRES (trace's output); radius in scene units; material: the
  // Look's role material (Look.material('signal')). flow {spacing, speed} (scene units, units/s) puts a band that
  // travels along B; emission: its strength x the material's colour. set(t, {grow}) shows each line from its seed
  // to the share `grow` (0-1) of its own length, a round tip at the front, and the band at its place at t.
  function fieldLines(THREE, {lines, metresPerUnit, radius, material, flow = null, emission = 0, radial = 14}) {
    const s = 1 / metresPerUnit, group = new THREE.Group(), out = [];
    group.name = 'fieldLines';
    group.userData.contactOk = true;   // a field line is not a body: it runs on through the magnet that makes it
    const band = flow ? bandTexture(THREE) : null;
    const tipGeo = new THREE.SphereGeometry(radius, radial + 2, Math.ceil(radial / 2) + 1);
    for (const pts of lines) {
      if (pts.length < 4) continue;
      const curve = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(p[0] * s, p[1] * s, p[2] * s)), false, 'centripetal');
      const L = curve.getLength(), segs = Math.max(8, Math.ceil(L / (1.2 * radius)));
      const geo = new THREE.TubeGeometry(curve, segs, radius, radial, false);
      const m = material.clone();
      if (band) {
        m.emissiveMap = band.clone(); m.emissiveMap.needsUpdate = true;
        m.emissiveMap.repeat.set(L / flow.spacing, 1);
        m.emissive.copy(m.color).multiplyScalar(emission);
      }
      const tube = new THREE.Mesh(geo, m), tail = new THREE.Mesh(tipGeo, m), tip = new THREE.Mesh(tipGeo, m);
      for (const o of [tube, tail, tip]) { o.castShadow = o.receiveShadow = true; group.add(o); }
      tail.position.copy(curve.getPointAt(0));
      out.push({curve, length: L, segs, radial, tube, tip, map: m.emissiveMap});
    }
    return {
      group, lines: out,
      set(t, o) {
        const g = Math.min(1, Math.max(0, o && o.grow != null ? o.grow : 1));
        for (const l of out) {
          const k = Math.floor(g * l.segs);
          l.tube.geometry.setDrawRange(0, k * l.radial * 6);
          l.tube.visible = l.tip.visible = g > 0;
          l.tip.position.copy(l.curve.getPointAt(g));
          // the band at arc length speed*t (mod spacing) from the seed: offset in texture repeats, a pure function of t
          if (l.map) l.map.offset.x = -((flow.speed * t / flow.spacing) % 1);
        }
        return this;
      },
    };
  }

  // -------------------------------------------------------------------------------------------- spins and needles
  // A needle (a magnetic dipole m on a pivot, moment of inertia I) released at t0 from theta0 in a field whose
  // direction in its plane is thetaField: I theta'' = -m B sin(theta - thetaField) - c theta', i.e. with
  // omega0 = sqrt(m B / I) and damping ratio zeta: theta'' = -omega0^2 sin(theta - thetaField) - 2 zeta omega0 theta'.
  // Full (non-linear) equation by RK4 at a fixed 0.5 ms from t0 to t on every call: the same t gives the same angle
  // in any order (no state kept). Radians, seconds.
  function align({omega0, zeta, theta0, thetaField, t0 = 0, dt = 5e-4}) {
    if (!(omega0 > 0 && zeta >= 0)) throw new Error('SciKit.spin.align: omega0 > 0 (rad/s) and zeta >= 0');
    const acc = (th, w) => -omega0 * omega0 * Math.sin(th - thetaField) - 2 * zeta * omega0 * w;
    return (t) => {
      if (t <= t0) return theta0;
      let th = theta0, w = 0, left = t - t0;
      while (left > 1e-12) {
        const h = Math.min(dt, left);
        const a1 = acc(th, w), v1 = w;
        const a2 = acc(th + h / 2 * v1, w + h / 2 * a1), v2 = w + h / 2 * a1;
        const a3 = acc(th + h / 2 * v2, w + h / 2 * a2), v3 = w + h / 2 * a2;
        const a4 = acc(th + h * v3, w + h * a3), v4 = w + h * a3;
        th += h / 6 * (v1 + 2 * v2 + 2 * v3 + v4); w += h / 6 * (a1 + 2 * a2 + 2 * a3 + a4); left -= h;
      }
      return th;
    };
  }

  // A moment precessing about `axis` at omega (rad/s, right-handed about the axis; Larmor: omega = -gamma B, so a
  // proton turns clockwise seen from the field's tip; a top: Omega = m g r / (I spin)), tipped by `tilt` (rad) at t0
  // with azimuth phase0 measured from x = ref x axis (ref: world +Y, or +X when the axis is near Y), relaxing by the
  // Bloch equations: the transverse part decays with T2, the longitudinal recovers to 1 with T1 (s; Infinity = a rigid
  // top). Closed form; returns the moment as a vector in the world (length 1 at equilibrium; shorter while T2 < T1
  // dephases an ensemble).
  function precess({omega, tilt, axis = [0, 1, 0], phase0 = 0, T1 = Infinity, T2 = Infinity, t0 = 0}) {
    const z = unit(axis), x = unit(cross(Math.abs(z[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0], z)), y = cross(z, x);
    return (t) => {
      const u = Math.max(0, t - t0), mxy = Math.sin(tilt) * Math.exp(-u / T2);
      const mz = 1 + (Math.cos(tilt) - 1) * Math.exp(-u / T1), ph = phase0 + omega * u;
      return add(add(mul(x, mxy * Math.cos(ph)), mul(y, mxy * Math.sin(ph))), mul(z, mz));
    };
  }

  // turn an object so its local +Y points along dir (world): a spinner's axis
  function orient(THREE, obj, dir) {
    obj.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...unit(dir)));
    return obj;
  }

  // ------------------------------------------------------------------------------------------------------ waves
  // y(x, t) = sum_i A_i e^(-gamma_i t) sin(k_i x - omega_i t + phi_i); omega_i given, or from `dispersion(k)` (a string:
  // omega = v k; deep water: sqrt(g k)). A standing wave is two components with opposite k. SI units.
  function waveAt(comps, dispersion, x, t) {
    let y = 0, dy = 0;
    for (const c of comps) {
      const w = c.omega != null ? c.omega : dispersion(c.k), a = c.A * Math.exp(-(c.gamma || 0) * t), ph = c.k * x - w * t + (c.phi || 0);
      y += a * Math.sin(ph); dy += a * c.k * Math.cos(ph);
    }
    return [y, dy];
  }

  // The wave as a lit tube over x in [x0, x1] (m), drawn from `origin` (scene units) along `along` with displacement
  // along `across` (unit vectors, scene frame). n samples along, `radius` scene units. set(t) rewrites the vertices from
  // the formula (pure); the tube's frame is the wave's plane, so it never twists.
  function waveTube(THREE, {components, dispersion = null, x0, x1, metresPerUnit, origin = [0, 0, 0], along = [1, 0, 0], across = [0, 1, 0],
    radius, material, n = 400, radial = 14}) {
    const ax = unit(along), ay = unit(across), az = cross(ax, ay), s = 1 / metresPerUnit, R = radial + 1;
    if (Math.abs(dot(ax, ay)) > 1e-9) throw new Error('SciKit.waveTube: along and across must be square');
    if (components.some((c) => c.omega == null) && !dispersion) throw new Error('SciKit.waveTube: give each component omega, or a dispersion(k)');
    const pos = new Float32Array(n * R * 3), nor = new Float32Array(n * R * 3), uv = new Float32Array(n * R * 2), idx = [];
    for (let i = 0; i < n; i++) for (let j = 0; j < R; j++) {
      uv[2 * (i * R + j)] = i / (n - 1); uv[2 * (i * R + j) + 1] = j / radial;
      if (i < n - 1 && j < radial) { const a = i * R + j, b = a + R; idx.push(a, a + 1, b, b, a + 1, b + 1); }   // facing out
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); geo.setIndex(idx);
    const mesh = new THREE.Mesh(geo, material); mesh.castShadow = mesh.receiveShadow = true; mesh.name = 'wave';
    const caps = [0, 1].map(() => { const c = new THREE.Mesh(new THREE.SphereGeometry(radius, radial + 2, 9), material); c.castShadow = c.receiveShadow = true; mesh.add(c); return c; });
    const api = {
      mesh,
      centre(x, t) { const [y] = waveAt(components, dispersion, x, t); return add(add(origin, ax, x * s), ay, y * s); },
      set(t) {
        for (let i = 0; i < n; i++) {
          const x = x0 + (x1 - x0) * i / (n - 1), [y, dy] = waveAt(components, dispersion, x, t);
          const c = add(add(origin, ax, x * s), ay, y * s), T = unit(add(ax, ay, dy)), N = cross(az, T);   // N in-plane, square to T
          for (let j = 0; j < R; j++) {
            const a = 2 * Math.PI * j / radial, d = add(mul(N, Math.cos(a)), mul(az, Math.sin(a))), k = 3 * (i * R + j);
            pos[k] = c[0] + radius * d[0]; pos[k + 1] = c[1] + radius * d[1]; pos[k + 2] = c[2] + radius * d[2];
            nor[k] = d[0]; nor[k + 1] = d[1]; nor[k + 2] = d[2];
          }
          if (i === 0) caps[0].position.set(...c); if (i === n - 1) caps[1].position.set(...c);
        }
        geo.attributes.position.needsUpdate = geo.attributes.normal.needsUpdate = true;
        geo.computeBoundingSphere(); geo.computeBoundingBox();
        return this;
      },
    };
    return api.set(0);   // a real shape from the start: its bounds (a Look's ground, the rig) never see a collapsed tube
  }

  // ------------------------------------------------------------------------------------------- data and signals
  // A SIGNAL is a 1-D series over [x0, x1]: a function y(x, t) (seek-pure: t alone sets the shape) or an array of
  // samples spaced evenly over [x0, x1] (fixed data). It is drawn as a LIT SOLID standing in the scene — a tube or a
  // ribbon (signalTube), a row of a ridgeline, a ramp — never a stroke or a glow over it. Its geometry keeps one number
  // of samples, set by its own thickness (a solid of radius r cannot show detail finer than r), so its silhouette
  // holds still from frame to frame: an array denser than that is taken through a Lanczos-3 low-pass at that spacing,
  // a function is taken at 4x and filtered down the same way (no alias, no shimmer as t moves); a curve that still bends
  // tighter than the solid's own radius would fold it into itself, and is refused. Placement (scene units): the x range
  // spans `length` from `origin` along `along`; y is `scale` per unit of the signal along `up`; a solid's depth runs
  // along along x up.

  const sinc = (x) => (x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x));
  // src -> m samples over the same span, Lanczos-3, the kernel widened by the ratio when it shrinks (a low-pass at the
  // new spacing's Nyquist). Past the ends the samples are reflected through the end of a straight line fitted to the
  // kernel's reach there (2 a - s[k], a the line at the end): a straight trend stays exactly straight to its last sample
  // (a one-sided kernel bent a ramp's end by 1.6e-4 of its height) and the ends are filtered like the rest (reflected
  // through the raw end sample, a fast wiggle kept its end value: a hook)
  function resample(src, m) {
    const N = src.length, out = new Float64Array(m);
    if (!(N >= 2 && m >= 2)) throw new Error('SciKit.signal: a signal needs at least 2 samples');
    if (N === m) { for (let i = 0; i < m; i++) out[i] = src[i]; return out; }
    const s = Math.max(1, (N - 1) / (m - 1)), a = 3, L = N - 1, W = Math.min(N, Math.ceil(a * s) + 1);
    const end = (k0, dir) => {   // least squares y = c + b k over the W samples from the end, its value at the end
      let sk = 0, sy = 0, skk = 0, sky = 0;
      for (let k = 0; k < W; k++) { const y = src[k0 + dir * k]; sk += k; sy += y; skk += k * k; sky += k * y; }
      const b = W > 1 ? (W * sky - sk * sy) / (W * skk - sk * sk) : 0;
      return (sy - b * sk) / W;
    };
    const e0 = end(0, 1), e1 = end(L, -1);
    const at = (j) => (j < 0 ? 2 * e0 - src[Math.min(L, -j)] : j > L ? 2 * e1 - src[Math.max(0, 2 * L - j)] : src[j]);
    for (let i = 0; i < m; i++) {
      const u = i * L / (m - 1), j0 = Math.ceil(u - a * s), j1 = Math.floor(u + a * s);
      let sw = 0, sv = 0;
      for (let j = j0; j <= j1; j++) { const x = (j - u) / s, w = sinc(x) * sinc(x / a); sw += w; sv += w * at(j); }
      out[i] = sv / sw;
    }
    return out;
  }

  // m samples of a signal at time t, as drawn (above)
  function sample(sig, m, x0, x1, t = 0) {
    if (typeof sig === 'function') {
      const M = 4 * (m - 1) + 1, f = new Float64Array(M);
      for (let i = 0; i < M; i++) f[i] = sig(x0 + (x1 - x0) * i / (M - 1), t);
      if (!f.every(Number.isFinite)) throw new Error('SciKit.signal: the function gave a value that is not finite');
      return resample(f, m);
    }
    if (!sig || typeof sig.length !== 'number') throw new Error('SciKit.signal: a signal is a function y(x, t) or an array of samples');
    if (!Array.prototype.every.call(sig, Number.isFinite)) throw new Error('SciKit.signal: the samples hold a value that is not finite');
    return resample(sig, m);
  }

  // sum_i w_i s_i: functions give a function, arrays of one length an array
  function sumSignals(sigs, weights) {
    if (!Array.isArray(sigs) || !sigs.length) throw new Error('SciKit.signal.sum: give an array of signals');
    const w = weights || sigs.map(() => 1);
    if (w.length !== sigs.length) throw new Error('SciKit.signal.sum: one weight per signal');
    if (sigs.every((s) => typeof s === 'function')) return (x, t) => sigs.reduce((acc, s, i) => acc + w[i] * s(x, t), 0);
    if (sigs.every((s) => typeof s !== 'function' && s && s.length === sigs[0].length)) {
      const out = new Float64Array(sigs[0].length);
      sigs.forEach((s, i) => { for (let k = 0; k < out.length; k++) out[k] += w[i] * s[k]; });
      return out;
    }
    throw new Error('SciKit.signal.sum: all functions, or all arrays of one length (resample them first: SciKit.signal.sample)');
  }

  function placement({origin = [0, 0, 0], along = [1, 0, 0], up = [0, 1, 0], length, scale, x0, x1}) {
    const ax = unit(along), ay = unit(up);
    if (Math.abs(dot(ax, ay)) > 1e-9) throw new Error('SciKit: along and up must be square');
    if (!(length > 0 && scale > 0)) throw new Error('SciKit: give length (scene units the x range spans) and scale (scene units per unit of the signal), both > 0');
    if (!(x1 > x0)) throw new Error('SciKit: x1 > x0');
    return {origin, ax, ay, B: cross(ax, ay), length, scale, x0, x1};
  }

  // the samples' centres (scene units) and in-plane normals N (square to the curve, toward +up); refuses a bend tighter
  // than `radius` (Menger curvature): the solid would fold into itself there
  function centreline(ys, P, radius, what) {
    const m = ys.length, C = [], N = [];
    for (let i = 0; i < m; i++) C.push(add(add(P.origin, P.ax, P.length * i / (m - 1)), P.ay, P.scale * ys[i]));
    for (let i = 0; i < m; i++) {
      const T = unit(sub(C[Math.min(m - 1, i + 1)], C[Math.max(0, i - 1)]));
      N.push(unit(sub(P.ay, mul(T, dot(P.ay, T)))));
    }
    let worst = 0, at = 0;
    for (let i = 1; i < m - 1; i++) {
      const a = sub(C[i], C[i - 1]), b = sub(C[i + 1], C[i]), c = sub(C[i + 1], C[i - 1]);
      const k = 2 * norm(cross(a, b)) / (norm(a) * norm(b) * norm(c));
      if (k > worst) { worst = k; at = i; }
    }
    if (worst * radius > 1) throw new Error('SciKit.' + what + ': the curve bends tighter than the solid\'s own radius near x = '
      + (P.x0 + (P.x1 - P.x0) * at / (m - 1)).toPrecision(4) + ' (bend radius ' + (1 / worst).toPrecision(3) + ' < ' + radius.toPrecision(3)
      + ' scene units): a thinner solid, a smaller scale, a longer length, or the signal band-limited to fewer samples first (SciKit.signal.sample(signal, n, x0, x1))');
    return {C, N};
  }

  // A SWEPT SOLID. A section is a closed loop of vertex rules v(i) -> [position, normal] at sample i; its geometry has a
  // row of vertices per sample, so drawRange(0, 6 (S - 1) k) shows samples 0..k (growth). Caps close the loop at a
  // sample, a fan round its centroid facing out of the solid.
  function sweepMesh(THREE, m, S, material) {
    const geo = new THREE.BufferGeometry(), idx = [];
    for (let i = 0; i < m - 1; i++) for (let j = 0; j < S - 1; j++) { const a = i * S + j, b = a + S; idx.push(a, a + 1, b, b, a + 1, b + 1); }   // facing out
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(m * S * 3), 3));
    geo.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(m * S * 3), 3));
    geo.setIndex(idx);
    const mesh = new THREE.Mesh(geo, material); mesh.castShadow = mesh.receiveShadow = true;
    return mesh;
  }
  function writeSweep(mesh, m, rules) {
    const g = mesh.geometry, P = g.attributes.position.array, Q = g.attributes.normal.array, S = rules.length;
    for (let i = 0; i < m; i++) for (let j = 0; j < S; j++) { const [p, n] = rules[j](i), k = 3 * (i * S + j); P.set(p, k); Q.set(n, k); }
    g.attributes.position.needsUpdate = g.attributes.normal.needsUpdate = true;
    g.computeBoundingSphere(); g.computeBoundingBox();
  }
  function capMesh(THREE, S, material) {
    const g = new THREE.BufferGeometry(), idx = [];
    for (let j = 0; j < S; j++) idx.push(0, 1 + j, 1 + (j + 1) % S);
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(3 * (S + 1)), 3));
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(3 * (S + 1)), 3));
    g.setIndex(idx);
    const mesh = new THREE.Mesh(g, material); mesh.castShadow = mesh.receiveShadow = true;
    return mesh;
  }
  // the cap over a closed ring of points (the last joins the first), facing `out`; wound to face it whichever way the
  // ring runs
  function writeCap(cap, pts, out) {
    const g = cap.geometry, P = g.attributes.position.array, Q = g.attributes.normal.array, S = pts.length;
    let c = [0, 0, 0];
    for (const p of pts) c = add(c, p, 1 / S);
    P.set(c, 0); pts.forEach((p, j) => P.set(p, 3 * (j + 1)));
    for (let j = 0; j <= S; j++) Q.set(out, 3 * j);
    let w = [0, 0, 0];   // the ring's own normal (Newell), robust to a first corner with no area
    for (let j = 0; j < S; j++) w = add(w, cross(sub(pts[j], c), sub(pts[(j + 1) % S], c)));
    const turn = dot(w, out) >= 0, idx = g.index.array;
    for (let j = 0; j < S; j++) { const a = 1 + j, b = 1 + (j + 1) % S; idx[3 * j + 1] = turn ? a : b; idx[3 * j + 2] = turn ? b : a; }
    g.index.needsUpdate = g.attributes.position.needsUpdate = g.attributes.normal.needsUpdate = true;
    g.computeBoundingSphere(); g.computeBoundingBox();
  }

  // a rounded rectangle in the section's (N, B) plane, half-extents hn x hb, corner radius rr, q steps a corner, run
  // from +N toward +B (the winding sweepMesh faces outward): a circle (hn = hb = rr) or a stadium (a ribbon)
  function roundedLoop(hn, hb, rr, q) {
    const out = [], cs = [[hn - rr, hb - rr], [-(hn - rr), hb - rr], [-(hn - rr), -(hb - rr)], [hn - rr, -(hb - rr)]];
    cs.forEach(([cn, cb], k) => { for (let j = 0; j <= q; j++) { const a = Math.PI / 2 * (k + j / q); out.push([cn + rr * Math.cos(a), cb + rr * Math.sin(a), Math.cos(a), Math.sin(a)]); } });
    out.push(out[0]);
    return out;
  }

  // A signal as a lit TUBE (radius) or a RIBBON ({width, thickness}: flat faces along the depth, rounded edges), round
  // caps on a tube, flat on a ribbon. set(t, {grow}) draws it from x0 to the share `grow` (0-1) of its range.
  function signalTube(THREE, o) {
    const P = placement(o), rb = o.ribbon, r = rb ? rb.thickness / 2 : o.radius, radial = o.radial || 16;
    if (!(r > 0)) throw new Error('SciKit.signalTube: give radius, or ribbon {width, thickness}');
    if (rb && !(rb.width >= rb.thickness)) throw new Error('SciKit.signalTube: a ribbon\'s width must be at least its thickness');
    const m = o.n || Math.max(16, Math.ceil(P.length / (0.5 * r)) + 1);
    const loop = rb ? roundedLoop(r, rb.width / 2, r, Math.max(2, radial >> 2)) : roundedLoop(r, r, r, Math.max(2, radial >> 2));
    const mesh = sweepMesh(THREE, m, loop.length, o.material); mesh.name = 'signalTube';
    const fixed = typeof o.signal === 'function' ? null : sample(o.signal, m, P.x0, P.x1);
    let line = null;
    const ends = rb ? [capMesh(THREE, loop.length - 1, o.material), capMesh(THREE, loop.length - 1, o.material)]
      : [0, 1].map(() => { const s = new THREE.Mesh(new THREE.SphereGeometry(r, radial + 2, Math.ceil(radial / 2) + 1), o.material); s.castShadow = s.receiveShadow = true; return s; });
    for (const e of ends) mesh.add(e);
    const at = (i) => loop.slice(0, -1).map(([n, b]) => add(add(line.C[i], line.N[i], n), P.B, b));
    const api = {
      mesh, samples: m,
      set(t, s) {
        const g = Math.min(1, Math.max(0, s && s.grow != null ? s.grow : 1));
        line = centreline(fixed || sample(o.signal, m, P.x0, P.x1, t), P, r, 'signalTube');
        writeSweep(mesh, m, loop.map(([n, b, nn, nb]) => (i) => [add(add(line.C[i], line.N[i], n), P.B, b), add(mul(line.N[i], nn), mul(P.B, nb))]));
        const k = Math.round(g * (m - 1));
        mesh.geometry.setDrawRange(0, 6 * (loop.length - 1) * k);
        mesh.visible = g > 0;
        if (rb) {
          writeCap(ends[0], at(0), mul(unit(sub(line.C[1], line.C[0])), -1));
          writeCap(ends[1], at(k), unit(sub(line.C[Math.min(m - 1, k + 1)], line.C[Math.max(0, k - 1)])));
        } else { ends[0].position.set(...line.C[0]); ends[1].position.set(...line.C[k]); }
        return this;
      },
    };
    return api.set(o.t || 0);
  }

  // A SOLID STANDING ON ITS BASE under the curve: `depth` deep along the depth axis, its top edges rounded by `bevel`
  // (depth / 2: a full round bead), its sides down to the base line (`base`, in the signal's units, at the ground), an
  // `edge` band (scene units) of the sides below the top in `material`, the rest in `body`. Two sweeps (the coloured
  // top and the body) and two caps at each end, so growth (drawRange) and the materials stay separate.
  function standingSolid(THREE, {m, P, depth, bevel, edge = 0, base, material, body, name}) {
    const hb = depth / 2, rr = bevel;
    if (!(depth > 0 && rr > 0 && rr <= hb + 1e-12)) throw new Error('SciKit.' + name + ': 0 < bevel <= depth / 2');
    if (!Number.isFinite(base)) throw new Error('SciKit.' + name + ': give base (the signal value at the ground)');
    const q = 6, grp = new THREE.Group(); grp.name = name;
    let line = null, Q = null;
    const top = (i, s, a) => { const c = add(add(line.C[i], line.N[i], -rr), P.B, s * (hb - rr)); const d = add(mul(line.N[i], Math.cos(a)), mul(P.B, Math.sin(a))); return [add(c, d, rr), d]; };
    const wallTop = (i, s) => top(i, s, s * Math.PI / 2)[0];
    const band = (i, s) => { const a = wallTop(i, s), b = add(Q[i], P.B, s * hb), L = norm(sub(b, a)); return add(a, sub(b, a), L > 0 ? Math.min(1, edge / L) : 0); };
    const nB = (s) => mul(P.B, s), down = mul(P.ay, -1);
    // the coloured top: -B band, the -B corner (-90 -> 0 deg), the +B corner (0 -> 90), the +B band
    const tr = [(i) => [band(i, -1), nB(-1)]];
    for (let j = 0; j <= q; j++) tr.push((i) => top(i, -1, -Math.PI / 2 + Math.PI / 2 * j / q));
    for (let j = 0; j <= q; j++) tr.push((i) => top(i, 1, Math.PI / 2 * j / q));
    tr.push((i) => [band(i, 1), nB(1)]);
    // the body: +B band, +B foot, the bottom (+B, -B), -B foot, -B band
    const br = [(i) => [band(i, 1), nB(1)], (i) => [add(Q[i], P.B, hb), nB(1)], (i) => [add(Q[i], P.B, hb), down],
      (i) => [add(Q[i], P.B, -hb), down], (i) => [add(Q[i], P.B, -hb), nB(-1)], (i) => [band(i, -1), nB(-1)]];
    const edgeM = sweepMesh(THREE, m, tr.length, material), bodyM = sweepMesh(THREE, m, br.length, body || material);
    const caps = [0, 1, 2, 3].map((k) => capMesh(THREE, k % 2 ? br.length : tr.length, k % 2 ? body || material : material));
    grp.add(edgeM, bodyM, ...caps);
    return {
      group: grp,
      write(ys, k) {
        line = centreline(ys, P, rr, name);
        Q = line.C.map((c, i) => add(add(P.origin, P.ax, P.length * i / (m - 1)), P.ay, P.scale * base));
        line.C.forEach((c, i) => { if (dot(sub(c, Q[i]), P.ay) < rr * 1.001) throw new Error('SciKit.' + name + ': the signal comes down to its base near x = ' + (P.x0 + (P.x1 - P.x0) * i / (m - 1)).toPrecision(4) + ': a lower base (signal units) or a smaller bevel'); });
        writeSweep(edgeM, m, tr); writeSweep(bodyM, m, br);
        edgeM.geometry.setDrawRange(0, 6 * (tr.length - 1) * k); bodyM.geometry.setDrawRange(0, 6 * (br.length - 1) * k);
        const T0 = mul(unit(sub(line.C[1], line.C[0])), -1), T1 = unit(sub(line.C[Math.min(m - 1, k + 1)], line.C[Math.max(0, k - 1)]));
        writeCap(caps[0], tr.map((f) => f(0)[0]), T0); writeCap(caps[1], br.map((f) => f(0)[0]), T0);
        writeCap(caps[2], tr.map((f) => f(k)[0]), T1); writeCap(caps[3], br.map((f) => f(k)[0]), T1);
        grp.visible = k > 0;
      },
    };
  }

  // A RIDGELINE: N signals as N standing rows (thin slabs with a round signal-coloured top), row i at origin + i x
  // rowStep (a scene vector: back, up, both). Each row is an opaque solid, so a nearer row hides what is behind it at
  // every pixel (hidden-line correct, like a cut sculpture, not sorted strokes); each stands on its base and casts its
  // shadow on the ground. base: the signal value at the ground (default: an array's lowest value less a tenth of the
  // range; give it for functions). set(t, {grow, rows}): every row drawn to `grow` of its range, the first `rows` shown.
  function ridgeline(THREE, o) {
    const {signals, rowStep, thickness} = o;
    if (!Array.isArray(signals) || !signals.length) throw new Error('SciKit.ridgeline: give signals, an array');
    if (!(rowStep && rowStep.length === 3 && thickness > 0)) throw new Error('SciKit.ridgeline: give rowStep [x, y, z] (scene units between rows) and thickness');
    let base = o.base;
    if (base == null) {
      if (signals.some((s) => typeof s === 'function')) throw new Error('SciKit.ridgeline: give base (the signal value at the ground) for function signals');
      let lo = Infinity, hi = -Infinity; for (const s of signals) for (const v of s) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
      base = lo - 0.1 * (hi - lo || 1);
    }
    const P0 = placement(o), m = o.n || Math.max(16, Math.ceil(P0.length / (0.5 * thickness / 2)) + 1), group = new THREE.Group();
    group.name = 'ridgeline';
    const rows = signals.map((sig, i) => {
      const P = Object.assign({}, P0, {origin: add(P0.origin, mul(rowStep, i))});
      const s = standingSolid(THREE, {m, P, depth: thickness, bevel: thickness / 2, edge: o.edge, base, material: o.material, body: o.body, name: 'ridgeline'});
      group.add(s.group);
      return {s, sig, fixed: typeof sig === 'function' ? null : sample(sig, m, P.x0, P.x1)};
    });
    const api = {
      group, samples: m, base,
      set(t, st) {
        const g = Math.min(1, Math.max(0, st && st.grow != null ? st.grow : 1)), n = st && st.rows != null ? st.rows : rows.length;
        const k = Math.round(g * (m - 1));
        rows.forEach((r, i) => { r.s.write(r.fixed || sample(r.sig, m, P0.x0, P0.x1, t), k); if (i >= n) r.s.group.visible = false; });
        return this;
      },
    };
    return api.set(o.t || 0);
  }

  // A RAMP: a quantity over x as a solid block whose top follows it (a gradient: a wedge), `depth` deep, standing on
  // base (default 0), its top and its rounded top edges (bevel, default 3 % of the smaller of depth and length) in
  // `material`, an `edge` band down its sides too, the rest in `body`. set(t, {grow}).
  function ramp(THREE, o) {
    const P = placement(o), base = o.base == null ? 0 : o.base, bevel = o.bevel || 0.03 * Math.min(o.depth, P.length);
    const m = o.n || Math.max(16, Math.ceil(P.length / (0.5 * bevel)) + 1);
    const s = standingSolid(THREE, {m, P, depth: o.depth, bevel, edge: o.edge, base, material: o.material, body: o.body, name: 'ramp'});
    const fixed = typeof o.quantity === 'function' ? null : sample(o.quantity, m, P.x0, P.x1);
    const api = {
      group: s.group, samples: m,
      set(t, st) {
        const g = Math.min(1, Math.max(0, st && st.grow != null ? st.grow : 1));
        s.write(fixed || sample(o.quantity, m, P.x0, P.x1, t), Math.round(g * (m - 1)));
        return this;
      },
    };
    return api.set(o.t || 0);
  }

  // ------------------------------------------------------------------------------------------------- real images
  // A REAL PICTURE (a scan, a photograph) as a physical plate in the scene: the image on the front of a body `depth`
  // deep with a `border` round it (frame: its material), lit from behind as a lightbox (light: true, `gain` x its
  // pixels, through the Look's AgX like everything else) or as a print the rig lights (light: false). Sampled at its
  // own resolution: uploaded whole (refused past the GPU's texture limit, which would shrink it), mipmapped with the
  // GPU's full anisotropy for a plate at an angle, and NEAREST when magnified, so the stage's jittered passes integrate
  // its pixels as a box (bilinear would add a tent of blur on top). It REFUSES a frame that would show it past its own
  // pixels — more than one frame pixel per image pixel anywhere on it in view, judged on the real camera and canvas
  // (1920 x 1080: the delivered frame) — and a lens that would blur it (render({lens}) with the plate's depth off focus
  // by more than one pixel's circle): a real picture is never upscaled or softened (the skill: no blur on real pictures).
  function plate(THREE, st, {image, width, depth = 0.03 * width, border = 0.03 * width, frame, light = true, gain = 1, name = 'plate'}) {
    const iw = image && (image.naturalWidth || image.width), ih = image && (image.naturalHeight || image.height);
    if (!(iw > 0 && ih > 0)) throw new Error('SciKit.plate: give a loaded image (SciKit.loadImage(url))');
    if (!(width > 0)) throw new Error('SciKit.plate: give width (scene units)');
    const max = st.renderer.capabilities.maxTextureSize;
    if (iw > max || ih > max) throw new Error('SciKit.plate: ' + iw + ' x ' + ih + ' px is past this GPU\'s ' + max + ' px textures (it would be shrunk): cut it to the part shown');
    const tex = new THREE.Texture(image);
    tex.colorSpace = THREE.SRGBColorSpace; tex.generateMipmaps = true;
    tex.minFilter = THREE.LinearMipmapLinearFilter; tex.magFilter = THREE.NearestFilter;
    tex.anisotropy = st.renderer.capabilities.getMaxAnisotropy(); tex.needsUpdate = true;
    if (!frame) throw new Error('SciKit.plate: give frame (the body\'s material, Look.material(role))');
    const h = width * ih / iw, group = new THREE.Group(); group.name = name;
    const faceMat = light ? new THREE.MeshBasicMaterial({map: tex, color: new THREE.Color(gain, gain, gain)})
      : new THREE.MeshPhysicalMaterial({map: tex, roughness: 0.6, metalness: 0});
    // the face lies a hair in front of the body's front: pulled forward in depth too, or the two z-fight at a distance
    // and the body shows through in blocks (hidden while the body mirrored only the dark ground; with the Look's
    // reflection cards its bright front read as a grey veil of 8 px blocks over a photo's dark sky, v3 demo 2026-12-17)
    faceMat.polygonOffset = true; faceMat.polygonOffsetFactor = -2; faceMat.polygonOffsetUnits = -2;
    const face = new THREE.Mesh(new THREE.PlaneGeometry(width, h), faceMat);
    face.position.z = depth / 2 + 1e-4 * width; face.receiveShadow = !light; face.name = name + '_face';
    const body = new THREE.Mesh(new THREE.BoxGeometry(width + 2 * border, h + 2 * border, depth), frame);
    body.castShadow = body.receiveShadow = true;
    group.add(body, face);
    const cam = new THREE.PerspectiveCamera(), v4 = new THREE.Vector4(), size = new THREE.Vector2(), G = 17;
    const shown = () => { for (let o = face; o; o = o.parent) { if (!o.visible) return false; if (o === st.scene) return true; } return false; };
    // the frame px per image px (largest singular value of the map's Jacobian) and the lens's blur circle (px) over a
    // 17 x 17 grid of the face, where it is in front of the camera and inside the frame
    function check(c) {
      c = c || {};
      cam.copy(st.camera);   // st.render's own pose rules: up only for this pose, look at [0, 2, 0] unless given
      cam.up.set(...(c.up || [0, 1, 0]));
      if (c.pos) cam.position.set(...c.pos);
      const look = c.look || [0, 2, 0];
      cam.lookAt(...look);
      if (c.fov) cam.fov = c.fov;
      cam.updateProjectionMatrix(); cam.updateMatrixWorld();
      face.updateWorldMatrix(true, false);
      st.renderer.getSize(size);
      const W = size.x, H = size.y, f = H / (2 * Math.tan(cam.fov * Math.PI / 360));
      const F = c.focus != null ? c.focus : norm(sub(look, cam.position.toArray()));
      const view = cam.getWorldDirection(new THREE.Vector3());
      const px = (p) => { v4.set(p.x, p.y, p.z, 1).applyMatrix4(cam.matrixWorldInverse).applyMatrix4(cam.projectionMatrix);
        return v4.w > 0 ? [(v4.x / v4.w + 1) * W / 2, (1 - v4.y / v4.w) * H / 2, v4.x / v4.w, v4.y / v4.w] : null; };
      let mag = 0, blur = 0;
      const p = new THREE.Vector3(), pu = new THREE.Vector3(), pv = new THREE.Vector3();
      for (let a = 0; a < G; a++) for (let b = 0; b < G; b++) {
        const x = (a / (G - 1) - 0.5) * width, y = (b / (G - 1) - 0.5) * h;
        p.set(x, y, 0).applyMatrix4(face.matrixWorld); pu.set(x + width / iw, y, 0).applyMatrix4(face.matrixWorld); pv.set(x, y + h / ih, 0).applyMatrix4(face.matrixWorld);
        const s = px(p), su = px(pu), sv = px(pv);
        if (!s || !su || !sv || Math.abs(s[2]) > 1 || Math.abs(s[3]) > 1) continue;
        const j11 = su[0] - s[0], j21 = su[1] - s[1], j12 = sv[0] - s[0], j22 = sv[1] - s[1];
        const A = j11 * j11 + j21 * j21, Bq = j11 * j12 + j21 * j22, C2 = j12 * j12 + j22 * j22;
        mag = Math.max(mag, Math.sqrt((A + C2) / 2 + Math.sqrt(((A - C2) / 2) ** 2 + Bq * Bq)));
        if (c.lens && F) { const z = p.clone().sub(cam.position).dot(view); blur = Math.max(blur, 2 * c.lens * Math.abs(1 / z - 1 / F) * f); }
      }
      return {mag, blur, px: [iw, ih], frame: [W, H]};
    }
    const render = st.render;
    st.render = function (c) {
      if (shown()) {
        const k = check(c);
        if (k.mag > 1 + 1e-9) throw new Error('SciKit.plate: ' + name + ' would be drawn at ' + k.mag.toFixed(2) + ' frame px per image px (its picture is '
          + iw + ' x ' + ih + ' px; the frame ' + k.frame[0] + ' x ' + k.frame[1] + '): past its own pixels. Move the camera back or make the plate smaller');
        if (k.blur > 1) throw new Error('SciKit.plate: ' + name + ' would be blurred by the lens (a ' + k.blur.toFixed(1) + ' px circle): focus on it, or a smaller aperture (a real picture is never softened)');
      }
      return render.call(this, c);
    };
    return {group, face, body, texture: tex, px: [iw, ih], check};
  }

  // an image, loaded and decoded at its own size (never resized by the page)
  function loadImage(url) {
    const img = new Image(); img.decoding = 'sync'; img.src = url;
    return img.decode().then(() => img, () => { throw new Error('SciKit.loadImage: cannot load ' + url); });
  }

  // ------------------------------------------------------------------------------------------------------- flow
  // VELOCITY FIELDS v(p) in m/s at p in metres (3D arrays), from potential-flow closed forms, so a streamline or a
  // tracer bead goes exactly where the fluid would. Inside a solid body the velocity is zero (a line stops there).
  //   uniform({U})                  a free stream
  //   source({Q, at})               a 3D point source of Q m^3/s (a sink: Q < 0): v = Q r_hat / (4 pi r^2)
  //   cylinder({U, a, at, axis})    2D flow past a circular cylinder of radius a (Milne-Thomson: W = U (z + a^2 / z));
  //                                 U square to the cylinder's axis; stream function psi = U (r - a^2 / r) sin(theta)
  //   sphere({U, a, at})            3D flow past a sphere: phi = (U . p)(1 + a^3 / (2 r^3)); Stokes stream function
  //                                 psi = U r^2 sin^2(theta) (1 - a^3 / r^3) / 2; 1.5 U at the equator
  //   sum(...fs)                    superposition (potential flow is linear)
  const flowUniform = ({U}) => () => [U[0], U[1], U[2]];
  function flowSource({Q, at = [0, 0, 0]}) {
    if (!Number.isFinite(Q)) throw new Error('SciKit.flow.source: give Q, the volume rate in m^3/s');
    return (p) => { const d = sub(p, at), r = norm(d); return r > 0 ? mul(d, Q / (4 * Math.PI * r * r * r)) : [0, 0, 0]; };
  }
  function flowCylinder({U, a, at = [0, 0, 0], axis = [0, 1, 0]}) {
    const z = unit(axis), Uz = dot(U, z), Um = norm(U);
    if (!(a > 0 && Um > 0)) throw new Error('SciKit.flow.cylinder: a > 0 (m) and a free stream U (m/s)');
    if (Math.abs(Uz) > 1e-9 * Um) throw new Error('SciKit.flow.cylinder: U must be square to the axis (2D flow round the cylinder); add a uniform flow along the axis with flow.sum');
    const e1 = mul(U, 1 / Um), e2 = cross(z, e1), a2 = a * a;
    return (p) => {
      const d = sub(p, at), x = dot(d, e1), y = dot(d, e2), r2 = x * x + y * y;
      if (r2 < a2) return [0, 0, 0];
      const r4 = r2 * r2, u = Um * (1 - a2 * (x * x - y * y) / r4), v = -Um * 2 * a2 * x * y / r4;
      return add(mul(e1, u), e2, v);
    };
  }
  function flowSphere({U, a, at = [0, 0, 0]}) {
    if (!(a > 0 && norm(U) > 0)) throw new Error('SciKit.flow.sphere: a > 0 (m) and a free stream U (m/s)');
    const a3 = a * a * a;
    return (p) => {
      const d = sub(p, at), r = norm(d);
      if (r < a) return [0, 0, 0];
      const r3 = r * r * r;
      return add(mul(U, 1 + a3 / (2 * r3)), d, -1.5 * a3 * dot(U, d) / (r3 * r * r));
    };
  }

  // Streamlines: each seed (m) traced through the velocity field by RK4 (trace: arc-length steps along v / |v|; `both`
  // also traces upstream from the seed) and drawn as lit tubes (fieldLines: set(t, {grow}), an optional band
  // {spacing, speed} in scene units). A steady flow's streamlines are its pathlines; the band's speed is a hint of the
  // direction, not the fluid's speed — for the real speed use tracers.
  function streamlines(THREE, {field, seeds, metresPerUnit, radius, material, step, maxLength, both = false, stop = null,
    flow = null, emission = 0, radial = 14}) {
    if (!Array.isArray(seeds) || !seeds.length) throw new Error('SciKit.streamlines: give seeds, an array of points in metres');
    const lines = seeds.map((s) => {
      const fwd = trace(field, s, {step, maxLength, stop});
      if (!both) return fwd;
      return trace(field, s, {step, maxLength, stop, dir: -1}).reverse().concat(fwd.slice(1));
    });
    if (lines.every((l) => l.length < 4)) throw new Error('SciKit.streamlines: no seed gave a line (each is inside a body or in still fluid); move the seeds into the flow');
    const fl = fieldLines(THREE, {lines, metresPerUnit, radius, material, flow, emission, radial});
    fl.group.name = 'streamlines';
    return fl;
  }

  // Tracer beads carried by the fluid at its REAL velocity. Each seed's pathline x(s) (s: seconds since release) is
  // integrated ONCE by RK4 at a fixed dt over `span` s (or until stop(p) / still fluid) and kept as a table; `count`
  // beads per seed are released every period / count s and each lives `period` s, so bead k's age at t is
  // (t + k period / count) mod period and it sits at x(age) (linear between table points). A pure function of t: the
  // same t gives the same instance matrices in any call order. A bead grows from 0 over its first `fade` share of
  // life and shrinks to 0 over its last (or before its pathline ends), so none pops in or out. One InstancedMesh of lit
  // spheres (radius in scene units) that casts and takes shadows.
  function tracers(THREE, {field, seeds, metresPerUnit, radius, material, period, count, dt = 1e-3, span = null, stop = null,
    fade = 0.1, segments = 16}) {
    if (!(period > 0 && count >= 1 && dt > 0 && radius > 0 && metresPerUnit > 0)) throw new Error('SciKit.tracers: period > 0 (s), count >= 1, dt > 0 (s), radius > 0 (scene units), metresPerUnit > 0');
    const S = span == null ? period : span;
    if (!(S >= period)) throw new Error('SciKit.tracers: span (the seconds of travel kept) must cover a bead\'s life, period');
    const steps = Math.ceil(S / dt), s = 1 / metresPerUnit, still = (v) => !(norm(v) > 0);
    const tables = seeds.map((seed) => {
      const P = [seed.slice()];
      let p = seed.slice();
      for (let i = 0; i < steps; i++) {
        const k1 = field(p); if (still(k1)) break;
        const k2 = field(add(p, k1, dt / 2)), k3 = field(add(p, k2, dt / 2)), k4 = field(add(p, k3, dt));
        p = add(p, add(add(k1, k4), mul(add(k2, k3), 2)), dt / 6);
        P.push(p);
        if (stop && stop(p)) break;
      }
      return P;
    });
    const N = seeds.length * count, mesh = new THREE.InstancedMesh(new THREE.SphereGeometry(radius, segments, Math.ceil(segments / 2)), material, N);
    mesh.name = 'tracers'; mesh.castShadow = mesh.receiveShadow = true; mesh.userData.contactOk = true;
    mesh.frustumCulled = false;   // the beads move; the mesh's own bounds would be stale
    const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), V = new THREE.Vector3(), Sc = new THREE.Vector3();
    const at = (P, age) => {   // x(age) by linear interpolation in the table
      const f = age / dt, i = Math.min(P.length - 2, Math.floor(f)), w = f - i;
      if (P.length < 2) return P[0];
      return add(mul(P[i], 1 - w), P[i + 1], w);
    };
    const ease = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
    const api = {
      mesh,
      trajectory(i) { return tables[i]; },
      position(i, k, t) { return at(tables[i], ((t + k * period / count) % period + period) % period); },
      set(t) {
        let n = 0;
        tables.forEach((P, i) => {
          const life = Math.min(period, (P.length - 1) * dt);
          for (let k = 0; k < count; k++, n++) {
            const age = ((t + k * period / count) % period + period) % period;
            const g = life > 0 && age <= life ? Math.min(ease(age / (fade * period)), ease((life - age) / (fade * period))) : 0;
            const x = at(P, Math.min(age, life));
            M.compose(V.set(x[0] * s, x[1] * s, x[2] * s), Q, Sc.setScalar(g));
            mesh.setMatrixAt(n, M);
          }
        });
        mesh.instanceMatrix.needsUpdate = true;
        return this;
      },
    };
    return api.set(0);
  }

  // ------------------------------------------------------------------------------------------ a wave on a surface
  // A drum head: u_tt = c^2 (u_xx + u_yy) - 2 gamma u_t on [0, a] x [0, b] (m), fixed edges, released at rest from
  // init(x, y) (m). The exact solution is the sum of its modes, u = sum A_mn sin(m pi x / a) sin(n pi y / b) T_mn(t),
  // omega_mn = c pi sqrt((m / a)^2 + (n / b)^2), T_mn the damped oscillator with T(0) = 1, T'(0) = 0; the A_mn are init
  // projected on the modes by the midpoint rule at 4x the modes (exact for any init that is a sum of the modes kept).
  // The first modes x modes terms: a pulse narrower than about a / M is smoothed (give more modes). Before t = 0 the
  // surface holds its initial shape. grid(xs, ys, t) evaluates a whole grid separably (the surface's set(t) uses it).
  function membrane({a, b, c, init, modes, gamma = 0}) {
    const [M, N] = modes || [];
    if (!(a > 0 && b > 0 && c > 0 && Number.isInteger(M) && Number.isInteger(N) && M >= 1 && N >= 1 && gamma >= 0 && typeof init === 'function'))
      throw new Error('SciKit.membrane: a, b > 0 (m), c > 0 (m/s), init(x, y) (m), modes [M, N] (integers >= 1), gamma >= 0 (1/s)');
    const omega = (m, n) => c * Math.PI * Math.hypot(m / a, n / b);
    const Qx = 4 * M, Qy = 4 * N, A = new Float64Array(M * N), W = new Float64Array(M * N);
    const f = new Float64Array(Qx * Qy);
    for (let j = 0; j < Qy; j++) for (let i = 0; i < Qx; i++) f[j * Qx + i] = init((i + 0.5) * a / Qx, (j + 0.5) * b / Qy);
    if (!f.every(Number.isFinite)) throw new Error('SciKit.membrane: init gave a value that is not finite');
    const G = new Float64Array(Qy * M);   // sum over x first: G[j][m] = sum_i f(x_i, y_j) sin(m pi x_i / a)
    for (let j = 0; j < Qy; j++) for (let m = 1; m <= M; m++) {
      let s = 0; for (let i = 0; i < Qx; i++) s += f[j * Qx + i] * Math.sin(m * Math.PI * (i + 0.5) / Qx);
      G[j * M + m - 1] = s;
    }
    for (let m = 1; m <= M; m++) for (let n = 1; n <= N; n++) {
      let s = 0; for (let j = 0; j < Qy; j++) s += G[j * M + m - 1] * Math.sin(n * Math.PI * (j + 0.5) / Qy);
      A[(m - 1) * N + n - 1] = 4 * s / (Qx * Qy); W[(m - 1) * N + n - 1] = omega(m, n);
    }
    const T = (w, t) => {   // u'' + 2 gamma u' + w^2 u = 0, u(0) = 1, u'(0) = 0
      if (gamma === 0) return Math.cos(w * t);
      if (gamma < w) { const wd = Math.sqrt(w * w - gamma * gamma); return Math.exp(-gamma * t) * (Math.cos(wd * t) + gamma / wd * Math.sin(wd * t)); }
      if (gamma === w) return Math.exp(-gamma * t) * (1 + gamma * t);
      const q = Math.sqrt(gamma * gamma - w * w), r1 = -gamma + q, r2 = -gamma - q;
      return (r2 * Math.exp(r1 * t) - r1 * Math.exp(r2 * t)) / (r2 - r1);
    };
    const coeffs = (t) => { const C = new Float64Array(M * N), u = Math.max(0, t); for (let k = 0; k < M * N; k++) C[k] = A[k] * T(W[k], u); return C; };
    function grid(xs, ys, t) {
      const nx = xs.length, ny = ys.length, C = coeffs(t), u = new Float64Array(nx * ny), ux = new Float64Array(nx * ny), uy = new Float64Array(nx * ny);
      const X = new Float64Array(nx * M), Xd = new Float64Array(nx * M), P = new Float64Array(M), Pd = new Float64Array(M);
      for (let i = 0; i < nx; i++) for (let m = 1; m <= M; m++) { const k = m * Math.PI / a; X[i * M + m - 1] = Math.sin(k * xs[i]); Xd[i * M + m - 1] = k * Math.cos(k * xs[i]); }
      const Y = new Float64Array(N), Yd = new Float64Array(N);
      for (let j = 0; j < ny; j++) {
        for (let n = 1; n <= N; n++) { const k = n * Math.PI / b; Y[n - 1] = Math.sin(k * ys[j]); Yd[n - 1] = k * Math.cos(k * ys[j]); }
        for (let m = 0; m < M; m++) { let s = 0, sd = 0; for (let n = 0; n < N; n++) { s += C[m * N + n] * Y[n]; sd += C[m * N + n] * Yd[n]; } P[m] = s; Pd[m] = sd; }
        for (let i = 0; i < nx; i++) {
          let v = 0, vx = 0, vy = 0;
          for (let m = 0; m < M; m++) { const xm = X[i * M + m]; v += xm * P[m]; vx += Xd[i * M + m] * P[m]; vy += xm * Pd[m]; }
          u[j * nx + i] = v; ux[j * nx + i] = vx; uy[j * nx + i] = vy;
        }
      }
      return {u, ux, uy};
    }
    return {
      a, b, c, modes: [M, N], omega, coefficients: A, grid,
      u(x, y, t) { return grid([x], [y], t).u[0]; },
      grad(x, y, t) { const g = grid([x], [y], t); return [g.ux[0], g.uy[0]]; },
    };
  }

  // A wave's displacement u(x, y, t) (m) over [x0, x1] x [y0, y1] (m) as a LIT SOLID: a thin slab (`thickness` scene
  // units) whose top is the surface, the displacement exaggerated `scale` times, laid from `origin` (scene units) along
  // `along` (x) and `across` (y) with u along `up` (along x across must be up: a right-handed frame). nx x ny samples;
  // normals from the gradient (grad(x, y, t) -> [u_x, u_y], or grid(xs, ys, t) -> {u, ux, uy} for a whole grid at once,
  // e.g. membrane().grid; else central differences). The slab's sides take `edgeMaterial` (else material): its lit
  // edge is what reads as a solid on the dark ground. set(t) rewrites the vertices from u alone (pure).
  function waveSurface(THREE, {u = null, grad = null, grid = null, x0, x1, y0, y1, nx = 161, ny = 161, metresPerUnit,
    origin = [0, 0, 0], along = [1, 0, 0], across = [0, 0, -1], up = [0, 1, 0], scale = 1, thickness, material, edgeMaterial = null}) {
    if (!grid && typeof u !== 'function') throw new Error('SciKit.waveSurface: give u(x, y, t) (m) or grid(xs, ys, t)');
    if (!(x1 > x0 && y1 > y0 && nx >= 2 && ny >= 2 && metresPerUnit > 0 && thickness > 0)) throw new Error('SciKit.waveSurface: x1 > x0, y1 > y0 (m), nx, ny >= 2, metresPerUnit > 0, thickness > 0 (scene units)');
    const ex = unit(along), ey = unit(across), ez = unit(up), s = 1 / metresPerUnit;
    if (Math.abs(dot(ex, ey)) > 1e-9 || norm(sub(cross(ex, ey), ez)) > 1e-6) throw new Error('SciKit.waveSurface: along, across and up must be square and right-handed (along x across = up)');
    const xs = Float64Array.from({length: nx}, (_, i) => x0 + (x1 - x0) * i / (nx - 1));
    const ys = Float64Array.from({length: ny}, (_, j) => y0 + (y1 - y0) * j / (ny - 1));
    const sample = grid || ((X, Y, t) => {
      const n = X.length * Y.length, U = new Float64Array(n), Ux = new Float64Array(n), Uy = new Float64Array(n), h = 1e-6 * Math.max(x1 - x0, y1 - y0);
      for (let j = 0; j < Y.length; j++) for (let i = 0; i < X.length; i++) {
        const k = j * X.length + i; U[k] = u(X[i], Y[j], t);
        const g = grad ? grad(X[i], Y[j], t) : [(u(X[i] + h, Y[j], t) - u(X[i] - h, Y[j], t)) / (2 * h), (u(X[i], Y[j] + h, t) - u(X[i], Y[j] - h, t)) / (2 * h)];
        Ux[k] = g[0]; Uy[k] = g[1];
      }
      return {u: U, ux: Ux, uy: Uy};
    });
    // vertices: top grid, bottom grid, then the four walls (top and bottom of each edge sample, own normals)
    const G = nx * ny, edges = [
      {ks: Array.from({length: nx}, (_, i) => i), run: ex, out: mul(ey, -1)},                       // y0
      {ks: Array.from({length: nx}, (_, i) => (ny - 1) * nx + i), run: ex, out: ey},                // y1
      {ks: Array.from({length: ny}, (_, j) => j * nx), run: ey, out: mul(ex, -1)},                  // x0
      {ks: Array.from({length: ny}, (_, j) => j * nx + nx - 1), run: ey, out: ex},                  // x1
    ];
    const NW = edges.reduce((t, e) => t + 2 * e.ks.length, 0), NV = 2 * G + NW;
    const pos = new Float32Array(3 * NV), nor = new Float32Array(3 * NV), idx = [], side = [];
    for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
      const A = j * nx + i, B = A + 1, C = A + nx, D = C + 1;
      idx.push(A, B, C, B, D, C, G + A, G + C, G + B, G + B, G + C, G + D);   // top faces up (ex x ey = ez), bottom down
    }
    let w = 2 * G;
    for (const e of edges) {
      e.base = w;
      const flip = dot(cross(e.run, mul(ez, -1)), e.out) < 0;   // (top_k, top_k+1, bottom_k) faces d x (-up): outward or not
      for (let k = 0; k < e.ks.length - 1; k++) {
        const t0 = w + 2 * k, b0 = t0 + 1, t1 = t0 + 2, b1 = t0 + 3;
        if (flip) side.push(t0, b0, t1, t1, b0, b1); else side.push(t0, t1, b0, t1, b1, b0);
      }
      w += 2 * e.ks.length;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    geo.setIndex(idx.concat(side)); geo.addGroup(0, idx.length, 0); geo.addGroup(idx.length, side.length, 1);
    const mesh = new THREE.Mesh(geo, [material, edgeMaterial || material]);
    mesh.name = 'waveSurface'; mesh.castShadow = mesh.receiveShadow = true;
    const put = (k, p, n) => { pos[3 * k] = p[0]; pos[3 * k + 1] = p[1]; pos[3 * k + 2] = p[2]; nor[3 * k] = n[0]; nor[3 * k + 1] = n[1]; nor[3 * k + 2] = n[2]; };
    const api = {
      mesh,
      set(t) {
        const g = sample(xs, ys, t), top = new Array(G);
        for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
          const k = j * nx + i, h = scale * g.u[k] * s;
          if (!Number.isFinite(h)) throw new Error('SciKit.waveSurface: u is not finite at (' + xs[i] + ', ' + ys[j] + ') m');
          const p = add(add(add(origin, ex, xs[i] * s), ey, ys[j] * s), ez, h);
          const n = unit(sub(sub(ez, mul(ex, scale * g.ux[k])), mul(ey, scale * g.uy[k])));   // dh/dX = scale u_x (both in scene units)
          top[k] = p; put(k, p, n); put(G + k, add(p, ez, -thickness), mul(n, -1));
        }
        for (const e of edges) e.ks.forEach((k, q) => { put(e.base + 2 * q, top[k], e.out); put(e.base + 2 * q + 1, add(top[k], ez, -thickness), e.out); });
        geo.attributes.position.needsUpdate = geo.attributes.normal.needsUpdate = true;
        geo.computeBoundingSphere(); geo.computeBoundingBox();
        return this;
      },
    };
    return api.set(0);
  }

  // ------------------------------------------------------------------------------- explanation moves (3D, parametric)
  // Moves that explain a real object: an exploded view, a cutaway, a layered reveal. Each takes the film's own parts
  // (Object3Ds) and parameters, never a composition: what the parts are, where they stand and where the camera looks is
  // the designer's. set(p) takes the move's progress p in [0, 1] (the page maps film time to p, e.g. with
  // Stage3D.easeOut or its own clock) and is a pure function of p (and the parts' poses it was built on). Directions
  // and distances are in each part's parent frame (scene units): keep the parts of one move under one unscaled parent.
  const EASES = {linear: (x) => x, quintic: (x) => x * x * x * (x * (6 * x - 15) + 10), cubic: (x) => 1 - Math.pow(1 - x, 3)};
  const easeOf = (e) => { const f = typeof e === 'function' ? e : EASES[e]; if (!f) throw new Error('SciKit.moves: ease is ' + Object.keys(EASES).join(', ') + ' or a function'); return f; };
  const clamp01 = (x) => Math.min(1, Math.max(0, x));
  // part i (rank r of n in the order) moves over its own window of p: starts stagger r / n in, all windows equal
  const windowOf = (p, r, n, stagger) => { const d = 1 - stagger * (n - 1) / n; return clamp01((p - stagger * r / n) / d); };

  // world-space bounds of an Object3D from its meshes' geometry boxes (8 corners each through matrixWorld)
  function worldBox(obj) {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    obj.updateMatrixWorld(true);
    obj.traverse((o) => {
      if (!o.isMesh || !o.geometry) return;
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      const B = o.geometry.boundingBox, e = o.matrixWorld.elements;
      for (let c = 0; c < 8; c++) {
        const x = c & 1 ? B.max.x : B.min.x, y = c & 2 ? B.max.y : B.min.y, z = c & 4 ? B.max.z : B.min.z, w = [
          e[0] * x + e[4] * y + e[8] * z + e[12], e[1] * x + e[5] * y + e[9] * z + e[13], e[2] * x + e[6] * y + e[10] * z + e[14]];
        for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], w[k]); hi[k] = Math.max(hi[k], w[k]); }
      }
    });
    if (!(lo[0] <= hi[0])) throw new Error('SciKit.moves: ' + (obj.name || obj.type) + ' has no mesh to place');
    return {lo, hi, centre: lo.map((v, k) => (v + hi[k]) / 2)};
  }

  // EXPLODED VIEW. parts move from home along their own directions: `dirs` (one per part), or from the assembly's
  // centre to each part's centre (projected on `axis` when given: a stack pulled apart along its axis; a part at the
  // centre stays, the core). `distance` (one number) or `distances` (per part), scene units. `stagger` 0-1: the parts
  // leave one after another in `order` (default the given order) instead of together.
  function explode(parts, {dirs = null, axis = null, distance = null, distances = null, stagger = 0, ease = 'quintic', order = null} = {}) {
    if (!Array.isArray(parts) || !parts.length || !parts.every((x) => x && x.isObject3D)) throw new Error('SciKit.moves.explode: parts is an array of Object3Ds');
    const n = parts.length, E = easeOf(ease), d = distances || parts.map(() => distance);
    if (!(d.length === n && d.every(Number.isFinite))) throw new Error('SciKit.moves.explode: give distance (scene units) or distances, one per part');
    if (!(stagger >= 0 && stagger <= 1)) throw new Error('SciKit.moves.explode: stagger is 0-1');
    let D;
    if (dirs) {
      if (dirs.length !== n) throw new Error('SciKit.moves.explode: one direction per part');
      D = dirs.map((v) => unit(v));
    } else {
      const cs = parts.map((x) => worldBox(x).centre), C = mul(cs.reduce((t, c) => add(t, c), [0, 0, 0]), 1 / n), ax = axis ? unit(axis) : null;
      D = cs.map((c) => {
        let v = sub(c, C);
        if (ax) v = mul(ax, dot(v, ax));
        return norm(v) > 1e-9 * (1 + norm(C)) ? unit(v) : [0, 0, 0];
      });
    }
    const rank = new Array(n); (order || parts.map((_, i) => i)).forEach((i, r) => { rank[i] = r; });
    if (rank.some((r) => r == null)) throw new Error('SciKit.moves.explode: order must list every part index once');
    const home = parts.map((x) => x.position.toArray());
    return {
      home, dirs: D,
      set(p) {
        parts.forEach((x, i) => { const k = E(windowOf(p, rank[i], n, stagger)) * d[i]; x.position.set(...add(home[i], D[i], k)); });
        return this;
      },
    };
  }

  // CUTAWAY. A section plane comes in and cuts the parts open, and every cut face is CAPPED with a lit solid face (in
  // capMaterial), so the inside reads as solid material, not a hollow shell. `normal` points INTO the half that stays;
  // at p = 1 the plane passes through `point`; at p = 0 it stands `travel` back (default: past the parts, nothing cut).
  // Each part's materials are cloned with the plane as a clipping plane (shadows clipped too); the page needs
  // st.renderer.localClippingEnabled = true (set here when st is given). A cap is the exact section of the part's
  // world-space mesh with the plane: crossing triangles give segments, chained into loops (a vertex on the plane counts
  // on the kept side, so shared edges always meet), triangulated with holes by containment. A loop that does not
  // close means the mesh is open (no inside to cap): refused. set(p) recomputes from p and the parts' current poses.
  function cutaway(THREE, {parts, normal, point, capMaterial, travel = null, ease = 'quintic', st = null}) {
    if (!Array.isArray(parts) || !parts.length || !parts.every((x) => x && x.isObject3D)) throw new Error('SciKit.moves.cutaway: parts is an array of Object3Ds');
    if (!capMaterial) throw new Error('SciKit.moves.cutaway: give capMaterial (the lit material of the cut faces)');
    const n = unit(normal), E = easeOf(ease), plane = new THREE.Plane(new THREE.Vector3(...n), -dot(n, point));
    if (st) st.renderer.localClippingEnabled = true;
    const meshes = [];
    for (const part of parts) part.traverse((o) => {
      if (!o.isMesh) return;
      const one = (m) => { const c = m.clone(); c.clippingPlanes = [plane]; c.clipShadows = true; return c; };
      o.material = Array.isArray(o.material) ? o.material.map(one) : one(o.material);
      meshes.push(o);
    });
    let far = travel;
    if (far == null) {   // the deepest vertex behind the final plane, a hair more
      far = 0;
      for (const m of meshes) { const W = worldPoints(m); for (let i = 0; i < W.length; i += 3) far = Math.max(far, -(n[0] * W[i] + n[1] * W[i + 1] + n[2] * W[i + 2] - dot(n, point))); }
      far *= 1.001; far += 1e-6;
    }
    const caps = meshes.map((m) => {
      const g = new THREE.BufferGeometry(), c = new THREE.Mesh(g, capMaterial);
      c.name = (m.name || 'part') + '_cap'; c.castShadow = c.receiveShadow = true; c.visible = false; c.userData.contactOk = true;
      return c;
    });
    const group = new THREE.Group(); group.name = 'cutaway_caps'; caps.forEach((c) => group.add(c));
    const api = {
      plane, caps, group,
      set(p) {
        const q = sub(point, mul(n, far * (1 - E(clamp01(p)))));
        plane.normal.set(...n); plane.constant = -dot(n, q);
        meshes.forEach((m, i) => {
          const W = worldPoints(m), size = boxSize(W), loops = sectionLoops(W, m.geometry.index, n, q, size, m.name);
          writeSection(THREE, caps[i], loops, n, mul(n, 1e-4 * size));
        });
        return this;
      },
    };
    return api.set(0);
  }
  function worldPoints(m) {
    m.updateWorldMatrix(true, false);
    const P = m.geometry.getAttribute('position'), e = m.matrixWorld.elements, W = new Float64Array(3 * P.count);
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), y = P.getY(i), z = P.getZ(i);
      W[3 * i] = e[0] * x + e[4] * y + e[8] * z + e[12]; W[3 * i + 1] = e[1] * x + e[5] * y + e[9] * z + e[13]; W[3 * i + 2] = e[2] * x + e[6] * y + e[10] * z + e[14];
    }
    return W;
  }
  function boxSize(W) {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < W.length; i++) { lo[i % 3] = Math.min(lo[i % 3], W[i]); hi[i % 3] = Math.max(hi[i % 3], W[i]); }
    return Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) || 1;
  }
  // the closed loops where the plane (normal n through q) cuts the triangles of W (indexed or not); vertices are
  // matched by position (to 1e-7 of the part's size), so a mesh with split normals or seams (three's cylinder, sphere)
  // still closes
  function sectionLoops(W, index, n, q, size, name) {
    const nv = W.length / 3, tri = index ? index.array : Uint32Array.from({length: nv}, (_, i) => i), eps = 1e-7 * size;
    const key = (i) => Math.round(W[3 * i] / eps) + ',' + Math.round(W[3 * i + 1] / eps) + ',' + Math.round(W[3 * i + 2] / eps);
    // one representative per position: seam duplicates a hair apart (sin(2 pi) vs sin(0)) must fall on one side together
    const keys = Array.from({length: nv}, (_, i) => key(i)), c = dot(n, q), first = new Map(), rep = new Uint32Array(nv);
    for (let i = 0; i < nv; i++) { if (!first.has(keys[i])) first.set(keys[i], i); rep[i] = first.get(keys[i]); }
    const dist = Float64Array.from({length: nv}, (_, i) => { const r = rep[i]; return n[0] * W[3 * r] + n[1] * W[3 * r + 1] + n[2] * W[3 * r + 2] - c; });
    const pts = new Map(), adj = new Map(), segs = [];
    const cut = (i, j) => {   // the crossing of edge i-j, computed from its canonical end so both triangles agree
      let [a, b] = keys[i] < keys[j] ? [i, j] : [j, i];
      const k = keys[a] + '|' + keys[b];
      if (!pts.has(k)) { const t = dist[a] / (dist[a] - dist[b]), A = rep[a], B = rep[b]; pts.set(k, [0, 1, 2].map((d) => W[3 * A + d] + t * (W[3 * B + d] - W[3 * A + d]))); }
      return k;
    };
    for (let f = 0; f + 2 < tri.length; f += 3) {
      const v = [tri[f], tri[f + 1], tri[f + 2]], kept = v.map((i) => dist[i] >= 0);
      if (kept[0] === kept[1] && kept[1] === kept[2]) continue;
      if (keys[v[0]] === keys[v[1]] || keys[v[1]] === keys[v[2]] || keys[v[0]] === keys[v[2]]) continue;   // degenerate (a pole)
      const ends = [];
      for (let e = 0; e < 3; e++) { const i = v[e], j = v[(e + 1) % 3]; if (kept[e] !== kept[(e + 1) % 3]) ends.push(cut(i, j)); }
      if (ends.length !== 2 || ends[0] === ends[1]) continue;
      segs.push(ends);
      for (const k of ends) { if (!adj.has(k)) adj.set(k, []); adj.get(k).push(segs.length - 1); }
    }
    for (const [k, s] of adj) if (s.length !== 2)
      throw new Error('SciKit.moves.cutaway: ' + (name || 'a part') + '\'s mesh is open where the plane cuts it (a section loop does not close: ' + s.length + ' segment(s) at one point); give each part a closed (watertight) mesh, or leave it out of the cutaway');
    const used = new Uint8Array(segs.length), loops = [];
    for (let s0 = 0; s0 < segs.length; s0++) {
      if (used[s0]) continue;
      const loop = [], start = segs[s0][0];
      let cur = start, s = s0;
      for (;;) {
        used[s] = 1;
        const pt = pts.get(cur), last = loop[loop.length - 1];   // a vertex on the plane is the crossing of several edges: one point
        if (!last || norm(sub(pt, last)) > eps) loop.push(pt);
        const nxt = segs[s][0] === cur ? segs[s][1] : segs[s][0];
        if (nxt === start) break;
        const cand = adj.get(nxt).find((x) => !used[x]);
        if (cand == null) throw new Error('SciKit.moves.cutaway: ' + (name || 'a part') + '\'s section does not close; give a closed mesh');
        cur = nxt; s = cand;
      }
      if (loop.length > 1 && norm(sub(loop[0], loop[loop.length - 1])) <= eps) loop.pop();
      if (loop.length >= 3) loops.push(loop);
    }
    return loops;
  }
  // the loops (3D, on the plane) as one cap geometry facing -n (toward the removed half), lifted by `off`
  function writeSection(THREE, cap, loops, n, off) {
    if (!loops.length) { cap.visible = false; return; }
    const u = unit(cross(Math.abs(n[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0], n)), v = cross(n, u);
    const L2 = loops.map((L) => L.map((p) => new THREE.Vector2(dot(p, u), dot(p, v))));
    const area = (P) => { let s = 0; for (let i = 0; i < P.length; i++) { const a = P[i], b = P[(i + 1) % P.length]; s += a.x * b.y - b.x * a.y; } return s / 2; };
    const inside = (pt, P) => { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      const a = P[i], b = P[j]; if ((a.y > pt.y) !== (b.y > pt.y) && pt.x < (b.x - a.x) * (pt.y - a.y) / (b.y - a.y) + a.x) c = !c; } return c; };
    const depth = L2.map((P, i) => L2.reduce((t, Q, j) => t + (j !== i && Math.abs(area(Q)) > Math.abs(area(P)) && inside(P[0], Q) ? 1 : 0), 0));
    const pos = [], nor = [], nn = mul(n, -1);
    L2.forEach((P, i) => {
      if (depth[i] % 2) return;   // a hole: drawn with its outer loop
      const holes = L2.filter((Q, j) => depth[j] === depth[i] + 1 && inside(Q[0], P));
      const faces = THREE.ShapeUtils.triangulateShape(P, holes), all = P.concat(...holes);
      for (const f of faces) {
        let [a, b, c] = f.map((k) => add(add(mul(u, all[k].x), v, all[k].y), off));
        const w = dot(cross(sub(b, a), sub(c, a)), nn);
        if (Math.abs(w) <= 1e-9 * norm(sub(b, a)) * norm(sub(c, a))) continue;   // collinear points of a straight run: no face
        if (w < 0) [b, c] = [c, b];               // wind to face -n
        for (const p of [a, b, c]) { pos.push(...p); nor.push(...nn); }
      }
    });
    const g = cap.geometry;
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
    g.computeBoundingSphere(); g.computeBoundingBox();
    cap.visible = pos.length > 0;
  }

  // LAYERED REVEAL. parts from the outermost layer in: each layer in turn moves `lift` scene units along `dir` (its
  // parent frame; one number for all, or one per moving layer), so the next layer shows. leave (default true): a layer
  // fully lifted is hidden (the designer sets lift so it has left the frame); leave false: it stays where it stopped
  // (a cable stripped back layer by layer, each cut shorter than the one inside it). The last part is the core and
  // stays (core: false moves it too). stagger 1: one layer after another (default); 0: all together. hold: the share of
  // each layer's window spent resting on the layer just revealed before the next goes.
  function layers(parts, {lift, dir = [0, 1, 0], stagger = 1, hold = 0, ease = 'quintic', core = true, leave = true} = {}) {
    if (!Array.isArray(parts) || !parts.length || !parts.every((x) => x && x.isObject3D)) throw new Error('SciKit.moves.layers: parts is an array of Object3Ds, outermost first');
    const E = easeOf(ease), D = unit(dir), moving = core ? parts.slice(0, -1) : parts.slice(), n = Math.max(1, moving.length);
    const lifts = Array.isArray(lift) ? lift : moving.map(() => lift);
    if (!(lifts.length === moving.length && lifts.every(Number.isFinite) && stagger >= 0 && stagger <= 1 && hold >= 0 && hold < 1))
      throw new Error('SciKit.moves.layers: lift (scene units, one number or one per moving layer), stagger 0-1, hold 0-<1');
    const home = parts.map((x) => x.position.toArray());
    return {
      home,
      set(p) {
        moving.forEach((x, i) => {
          const w = windowOf(p, i, n, stagger), k = clamp01(w / (1 - hold));
          x.position.set(...add(home[i], D, E(k) * lifts[i])); x.visible = !leave || k < 1;
        });
        return this;
      },
    };
  }

  // ---------------------------------------------------------------------------------------------------- readout
  // A number as the Look sets it: lining figures (the type's own), a real minus sign, a no-break space before the
  // unit (SI Brochure 5.4.3), `digits` after the point.
  function fmt(v, digits, unit) {
    const s = Math.abs(v).toFixed(digits), neg = v < 0 && +s !== 0;
    return (neg ? '−' : '') + s + (unit ? ' ' + unit : '');
  }

  // A value beside a 3D point: `el` is a DOM element of the Look's .look-readout class over the canvas. set(st, at,
  // {label, value, opacity}) after st.render(...) (the camera the frame was drawn with): the element is placed by the
  // projected point plus `offset` px (anchor: its left-middle). No state between frames.
  function readout(el, {offset = [28, 0]} = {}) {
    const lab = el.querySelector('.look-readout-label'), val = el.querySelector('.look-readout-value');
    if (!val) throw new Error('SciKit.readout: the element needs a .look-readout-value child (and an optional .look-readout-label)');
    return {
      set(st, at, {label = null, value = '', opacity = 1} = {}) {
        const [x, y] = st.project(at);
        el.style.transform = 'translate(' + (x + offset[0]).toFixed(1) + 'px,' + (y + offset[1]).toFixed(1) + 'px) translateY(-50%)';
        el.style.opacity = String(opacity);
        if (lab && label != null) lab.textContent = label;
        val.textContent = value;
        return [x, y];
      },
    };
  }

  return {MU0, ellipKE, field: {loop, dipole, magnet, uniform, sum}, trace, fluxRadii, fieldLines,
    spin: {align, precess, orient}, waveAt, waveTube, signal: {sample, resample, sum: sumSignals}, signalTube, ridgeline, ramp,
    plate, loadImage, fmt, readout,
    flow: {uniform: flowUniform, source: flowSource, cylinder: flowCylinder, sphere: flowSphere, sum}, streamlines, tracers,
    membrane, waveSurface, moves: {explode, cutaway, layers, ease: EASES}};
});
