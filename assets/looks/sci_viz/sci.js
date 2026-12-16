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
    plate, loadImage, fmt, readout};
});
