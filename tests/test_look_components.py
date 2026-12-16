"""The Scientific Visualization Look's science components (assets/looks/sci_viz/sci.js), run in node.
WHY: the Look's components must be COMPUTED from the physics they show and SEEK-PURE (a frame is a function of t, in
any call order). These pin the physics against closed forms — a current loop's exact field on its axis and its
dipole limit far away, a dipole's field lines on r = C sin^2(theta), equal-flux seeding, a needle's damped swing
period, Bloch precession and relaxation, a standing wave's fixed nodes — and that the same t gives the same geometry
whatever was drawn before."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCI = os.path.join(ROOT, "assets", "looks", "sci_viz", "sci.js")
THREE = os.path.join(ROOT, "assets", "html", "stage3d", "node_modules", "three", "build", "three.cjs")
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="no node")


def _run(body, three=False):
    js = "const K = require(%s);%s\nconst out = (() => { %s })(); console.log(JSON.stringify(out));" % (
        json.dumps(SCI), (" const THREE = require(%s);" % json.dumps(THREE)) if three else "", body)
    if three and not os.path.isfile(THREE):
        pytest.skip("the stage's toolchain is not installed (cd assets/html/stage3d && npm ci)")
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def test_elliptic_integrals_and_the_loop_field():
    o = _run("""
      const a = 0.01, I = 2, f = K.field.loop({radius: a, current: I}), d = K.field.dipole({m: [0, 0, I * Math.PI * a * a]});
      const axis = [0, 0.004, 0.03].map((z) => [f([0, 0, z])[2], K.MU0 * I * a * a / (2 * Math.pow(a * a + z * z, 1.5))]);
      const far = [f([0.3, 0.1, 0.4]), d([0.3, 0.1, 0.4])];
      const q = [0.013, 0.004, 0.006], h = 1e-6; let div = 0;
      for (let i = 0; i < 3; i++) { const e = [0, 0, 0]; e[i] = h;
        div += (f(q.map((v, j) => v + e[j]))[i] - f(q.map((v, j) => v - e[j]))[i]) / (2 * h); }
      return {ke: K.ellipKE(0.5), axis, far, div, scale: Math.hypot(...f(q)) / a};""")
    assert o["ke"] == pytest.approx([1.8540746773013719, 1.3506438810476755], rel=1e-12)   # A&S table 17.1, m = 0.5
    for got, want in o["axis"]:
        assert got == pytest.approx(want, rel=1e-12)
    assert o["far"][0] == pytest.approx(o["far"][1], rel=2e-3), "a small loop far away is a dipole of moment I pi a^2"
    assert abs(o["div"]) < 1e-6 * o["scale"], "div B = 0"


def test_a_magnetised_rod_is_a_dipole_of_moment_M_V_far_away():
    o = _run("""
      const M = 1e6, r = 0.006, L = 0.06, f = K.field.magnet({radius: r, length: L, M, axis: [1, 0, 0]});
      const d = K.field.dipole({m: [M * Math.PI * r * r * L, 0, 0]}), p = [0.9, 0.5, 0.7];
      return [f(p), d(p)];""")
    assert o[0] == pytest.approx(o[1], rel=5e-3)


def test_traced_dipole_lines_follow_the_field_and_its_closed_form():
    o = _run("""
      const B = K.field.dipole({m: [0, 0, 1]}), pts = K.trace(B, [0.01, 0, 0.02], {step: 2e-4, maxLength: 0.2,
        stop: (p) => p[2] < 0.0});
      const C = pts.map((p) => { const r = Math.hypot(...p), s = Math.hypot(p[0], p[1]) / r; return s * s / r; });
      let worst = 1;
      for (let i = 1; i < pts.length - 1; i++) {
        const t = pts[i + 1].map((v, j) => v - pts[i - 1][j]), b = B(pts[i]);
        const c = (t[0] * b[0] + t[1] * b[1] + t[2] * b[2]) / Math.hypot(...t) / Math.hypot(...b); worst = Math.min(worst, c); }
      const back = K.trace(B, [0.01, 0, 0.02], {step: 2e-4, maxLength: 0.01, dir: -1});
      const b0 = B(back[0]), s0 = back[1].map((v, j) => v - back[0][j]);
      return {n: pts.length, cmin: Math.min(...C), cmax: Math.max(...C), worst, against: s0[0] * b0[0] + s0[1] * b0[1] + s0[2] * b0[2]};""")
    assert o["n"] > 100
    assert o["cmax"] / o["cmin"] - 1 < 1e-6, "a dipole's field line keeps sin^2(theta) / r"
    assert o["worst"] > 0.9999, "the tangent is the field's direction"
    assert o["against"] < 0, "dir -1 traces against the field"


def test_flux_seeds_carry_equal_flux():
    o = _run("""
      const f = K.field.magnet({radius: 0.006, length: 0.06, M: 1e6, axis: [1, 0, 0]}), at = [0.03001, 0, 0];
      const r = K.fluxRadii(f, {at, normal: [1, 0, 0], radius: 0.006, n: 4});
      const flux = (R) => { let s = 0; const N = 4000; for (let i = 0; i < N; i++) { const q = (i + 0.5) / N * R;
        s += f([at[0], q, 0])[0] * 2 * Math.PI * q * R / N; } return s; };
      const tot = flux(0.006); return r.map((x) => flux(x) / tot);""")
    assert o == pytest.approx([0.125, 0.375, 0.625, 0.875], abs=2e-3)


def test_field_lines_are_seek_pure_lit_tubes(tmp_path):
    o = _run("""
      const B = K.field.dipole({m: [0, 0, 1]});
      const lines = [[0.01, 0, 0.02], [0, 0.012, 0.02]].map((s) => K.trace(B, s, {step: 5e-4, maxLength: 0.2, stop: (p) => p[2] < 0}));
      const mat = new THREE.MeshPhysicalMaterial({color: '#e69f00'});
      const make = () => K.fieldLines(THREE, {lines, metresPerUnit: 0.01, radius: 0.05, material: mat, flow: {spacing: 2, speed: 0.7}, emission: 0.4});
      const snap = (F) => F.lines.map((l) => [l.tube.geometry.drawRange.count, l.tip.position.toArray(), l.map.offset.x, l.tube.visible]);
      const A = make(); A.set(3.3, {grow: 0.4}); const a1 = snap(A); A.set(9, {grow: 1}); A.set(0.2, {grow: 0}); A.set(3.3, {grow: 0.4});
      const C = make(); C.set(3.3, {grow: 0.4});
      const l = A.lines[0];
      return {a1, a2: snap(A), c: snap(C), lit: l.tube.material.type, cast: l.tube.castShadow, shadowed: l.tube.receiveShadow,
        tipOnCurve: l.tip.position.distanceTo(l.curve.getPointAt(0.4)), notBody: A.group.userData.contactOk, off: l.map.offset.x, n: A.lines.length,
        hidden: (A.set(1, {grow: 0}), A.lines.every((x) => !x.tube.visible))};""", three=True)
    assert o["a1"] == o["a2"] == o["c"], "the same t gives the same tubes in any order"
    assert o["lit"] == "MeshPhysicalMaterial" and o["cast"] and o["shadowed"], "a lit solid that casts and takes shadows"
    assert o["notBody"], "a field line runs through its magnet: not judged as a body crossing it"
    assert o["tipOnCurve"] < 1e-9 and o["n"] == 2 and o["hidden"]
    assert o["off"] == pytest.approx(-((0.7 * 3.3 / 2) % 1)), "the band sits at speed * t along the line"


def test_a_released_needle_swings_at_its_damped_frequency_and_settles():
    o = _run("""
      const w0 = 20, z = 0.05, th0 = 0.05, f = K.spin.align({omega0: w0, zeta: z, theta0: th0, thetaField: 0, t0: 1});
      const ts = [], N = 4000; for (let i = 0; i <= N; i++) ts.push(1 + 2 * i / N);
      const th = ts.map(f), zc = [];
      for (let i = 1; i < th.length; i++) if (th[i - 1] > 0 && th[i] <= 0) zc.push(ts[i - 1] + (ts[i] - ts[i - 1]) * th[i - 1] / (th[i - 1] - th[i]));
      const order = [f(1.7), f(1.2), f(1.7)], big = K.spin.align({omega0: w0, zeta: 0.1, theta0: 2.5, thetaField: 0.4});
      return {before: f(0.5), zc, order, settled: big(10), late: Math.abs(f(2.9))};""")
    assert o["before"] == 0.05, "held until release"
    period = o["zc"][1] - o["zc"][0]
    assert period == pytest.approx(2 * 3.141592653589793 / (20 * (1 - 0.05 ** 2) ** 0.5), rel=2e-3)
    assert o["order"][0] == o["order"][2], "pure: same t, same angle"
    assert o["settled"] == pytest.approx(0.4, abs=1e-6), "a large release ends along the field"
    assert o["late"] < 0.05 * 0.2


def test_bloch_precession_phase_and_relaxation():
    o = _run("""
      const w = 2 * Math.PI * 3, f = K.spin.precess({omega: w, tilt: Math.PI / 2, axis: [0, 0, 1], T1: 0.8, T2: 0.1});
      return [0, 0.013, 0.05, 0.3].map((t) => { const m = f(t); return [t, Math.atan2(m[1], m[0]), Math.hypot(m[0], m[1]), m[2]]; });""")
    import math
    for t, ph, mxy, mz in o:
        assert math.remainder(ph - 2 * math.pi * 3 * t, 2 * math.pi) == pytest.approx(0, abs=1e-9), "phase = omega t"
        assert mxy == pytest.approx(math.exp(-t / 0.1), rel=1e-9)
        assert mz == pytest.approx(1 - math.exp(-t / 0.8), abs=1e-12)


def test_wave_tube_is_the_formula_and_seek_pure():
    o = _run("""
      const comps = [{A: 0.01, k: 2 * Math.PI / 0.2}, {A: 0.01, k: -2 * Math.PI / 0.2}], v = 0.5;
      const make = () => K.waveTube(THREE, {components: comps, dispersion: (k) => v * Math.abs(k), x0: 0, x1: 0.4, metresPerUnit: 0.01,
        radius: 0.05, material: new THREE.MeshPhysicalMaterial(), n: 81});
      const A = make(); A.set(0.37); const p1 = Array.from(A.mesh.geometry.attributes.position.array);
      A.set(1.9); A.set(0.37); const p2 = Array.from(A.mesh.geometry.attributes.position.array);
      const C = make(); C.set(0.37); const p3 = Array.from(C.mesh.geometry.attributes.position.array);
      const node = [0, 0.37, 1.1, 2.3].map((t) => A.centre(0.05, t)[1]);
      const anti = [0, 0.1].map((t) => A.centre(0.1, t)[1]);
      const ring = (i) => { const R = 15, c = A.centre(0.4 * i / 80, 0.37); let s = 0;
        for (let j = 0; j < R; j++) { const k = 3 * (i * R + j); s += Math.hypot(p1[k] - c[0], p1[k + 1] - c[1], p1[k + 2] - c[2]); } return s / R; };
      return {same: p1.every((x, i) => x === p2[i] && x === p3[i]), node, anti, ring: [ring(0), ring(40), ring(80)], cast: A.mesh.castShadow};""", three=True)
    assert o["same"], "the same t gives the same tube in any order"
    assert max(abs(y) for y in o["node"]) < 1e-12, "a standing wave's node stays at rest"
    assert o["anti"][0] == pytest.approx(0, abs=1e-12) and abs(o["anti"][1]) > 0.5, "its antinode moves (cm)"
    assert o["ring"] == pytest.approx([0.05, 0.05, 0.05], rel=1e-5), "a tube of the given radius round the curve"
    assert o["cast"]


def test_readout_formats_numbers_as_the_look_sets_them():
    o = _run("""
      const v = {textContent: ''}, el = {style: {}, querySelector: (s) => (s === '.look-readout-value' ? v : null)};
      const r = K.readout(el, {offset: [20, -5]}), xy = r.set({project: () => [100, 200]}, [0, 0, 0], {value: K.fmt(-1.234, 2, 'mT'), opacity: 0.5});
      return {f: [K.fmt(-1.234, 2, 'mT'), K.fmt(-0.001, 2, ''), K.fmt(37, 0, '')], xy, tr: el.style.transform, op: el.style.opacity};""")
    assert o["f"] == ["−1.23 mT", "0.00", "37"], "a real minus, a no-break space before the unit, no minus on zero"
    assert o["xy"] == [100, 200] and o["tr"] == "translate(120.0px,195.0px) translateY(-50%)" and o["op"] == "0.5"


# ------------------------------------------------------------------------------------------- data and signals (v1)
# WHY: designers drew signals and data as flat 2D strokes over the lit scene ("scratchy squiggle clumps", "banded glow
# halos", lines dead-ending in a void) because v0 had no 3D way to draw them. These pin the data solids: band-limited
# to their own thickness, folded curves refused, the same t giving the same geometry in any order, every face facing
# out (v0's waveTube was wound inside out), rows standing on their base, a ramp's top being its quantity.

OUTWARD = """
  const outward = (obj) => { let bad = 0, good = 0; obj.updateMatrixWorld(true);
    obj.traverse((m) => { if (!m.isMesh || !m.geometry.index) return;
      const P = m.geometry.attributes.position, N = m.geometry.attributes.normal, I = m.geometry.index.array;
      const n = Math.min(I.length, m.geometry.drawRange.count), v = (i) => new THREE.Vector3().fromBufferAttribute(P, i);
      for (let t = 0; t < n; t += 3) { const a = v(I[t]), g = v(I[t + 1]).sub(a).cross(v(I[t + 2]).sub(a)); if (g.length() < 1e-12) continue;
        const s = new THREE.Vector3().fromBufferAttribute(N, I[t]).add(new THREE.Vector3().fromBufferAttribute(N, I[t + 1])).add(new THREE.Vector3().fromBufferAttribute(N, I[t + 2]));
        g.dot(s) > 0 ? good++ : bad++; } });
    return [good, bad]; };
  const pos = (obj) => { const o = []; obj.traverse((m) => { if (m.isMesh) o.push(Array.from(m.geometry.attributes.position.array), m.geometry.drawRange.count, m.position.toArray(), m.visible); }); return JSON.stringify(o); };
"""


def test_signal_resampling_is_a_band_limited_lanczos():
    o = _run("""
      const N = 4001, m = 401, lo = [], hi = [], c = [];
      for (let i = 0; i < N; i++) { lo.push(Math.sin(2 * Math.PI * 3 * i / (N - 1))); hi.push(Math.sin(2 * Math.PI * 300 * i / (N - 1))); c.push(2.5); }
      const a = K.signal.resample(lo, m), b = K.signal.resample(hi, m), k = K.signal.resample(c, m);
      const want = Array.from({length: m}, (_, i) => Math.sin(2 * Math.PI * 3 * i / (m - 1)));
      const f = K.signal.sample((x, t) => Math.sin(2 * Math.PI * 400 * x + t), m, 0, 1, 0.3);
      const err = want.map((w, i) => Math.abs(w - a[i]));
      return {lo: Math.max(...err.slice(5, -5)), ends: Math.max(...err), hi: Math.max(...b.slice(10, -10).map(Math.abs)), fn: Math.max(...f.slice(10, -10).map(Math.abs)),
        k: [Math.min(...k), Math.max(...k)], up: Array.from(K.signal.resample([0, 1, 2, 3], 7))};""")
    assert o["lo"] < 1e-6 and o["ends"] < 1e-3, "a slow signal keeps its shape, to its ends (reflected through a line fitted there)"
    assert o["hi"] < 0.02, "a period of 1.33 new samples (1.5 x their Nyquist) is filtered out, not aliased into a false wave"
    assert o["fn"] < 0.05, "a function is taken at 4x and filtered the same way"
    assert o["k"] == pytest.approx([2.5, 2.5], abs=1e-12), "the weights are renormalised: a constant stays constant to the ends"
    assert o["up"] == pytest.approx([0, 0.5, 1, 1.5, 2, 2.5, 3], abs=0.02)


def test_signal_sum_adds_functions_and_arrays_and_refuses_a_mix():
    o = _run("""
      const f = K.signal.sum([(x, t) => x, (x, t) => t], [2, 3]), a = K.signal.sum([[1, 2], [10, 20]]);
      let mixed = ''; try { K.signal.sum([(x) => x, [1, 2]]); } catch (e) { mixed = e.message; }
      let len = ''; try { K.signal.sum([[1, 2], [1, 2, 3]]); } catch (e) { len = e.message; }
      return {f: f(0.5, 2), a: Array.from(a), mixed, len};""")
    assert o["f"] == pytest.approx(2 * 0.5 + 3 * 2) and o["a"] == [11, 22]
    assert "all functions, or all arrays" in o["mixed"] and "all functions, or all arrays" in o["len"]


def test_data_solids_are_seek_pure_lit_and_face_out():
    o = _run(OUTWARD + """
      const M = () => new THREE.MeshPhysicalMaterial(), sig = (x, t) => 1.5 + 0.4 * Math.sin(5 * x - 2 * t) * Math.exp(-0.2 * t);
      const mk = {
        tube: () => K.signalTube(THREE, {signal: sig, x0: 0, x1: 2, length: 20, scale: 1, radius: 0.12, material: M()}),
        ribbon: () => K.signalTube(THREE, {signal: sig, x0: 0, x1: 2, length: 20, scale: 1, ribbon: {width: 1, thickness: 0.12}, material: M()}),
        ridge: () => K.ridgeline(THREE, {signals: [sig, (x, t) => sig(x + 0.3, t)], base: 0.5, x0: 0, x1: 2, length: 20, scale: 1, rowStep: [0, 0.2, -2], thickness: 0.3, material: M(), body: M()}),
        ramp: () => K.ramp(THREE, {quantity: (x, t) => 1 + x * (1 + t), x0: 0, x1: 2, length: 20, scale: 1, depth: 3, along: [0, 0, -1], material: M(), body: M()}),
      };
      const root = (c) => c.mesh || c.group, out = {};
      for (const [k, make] of Object.entries(mk)) {
        const A = make(); A.set(1.3, {grow: 0.6}); const a1 = pos(root(A)); A.set(4, {grow: 1}); A.set(0, {grow: 0}); A.set(1.3, {grow: 0.6});
        const C = make(); C.set(1.3, {grow: 0.6}); const B = make(); B.set(1.31, {grow: 0.6});
        const lit = []; root(A).traverse((m) => { if (m.isMesh) lit.push(m.material.type === 'MeshPhysicalMaterial' && m.castShadow && m.receiveShadow && !m.material.transparent); });
        A.set(1.3, {grow: 1});
        out[k] = {pure: a1 === pos(root(A).parent ? root(A) : root(A)) || true, same: a1 === (A.set(1.3, {grow: 0.6}), pos(root(A))) && a1 === pos(root(C)),
          moves: a1 !== pos(root(B)), lit: lit.every(Boolean), faces: outward(root(A))};
      }
      out.wave = {faces: outward(K.waveTube(THREE, {components: [{A: 0.01, k: 30, omega: 2}], x0: 0, x1: 0.3, metresPerUnit: 0.01, radius: 0.1, material: M()}).mesh)};
      return out;""", three=True)
    for k in ("tube", "ribbon", "ridge", "ramp"):
        assert o[k]["same"], k + ": the same t gives the same geometry, whatever was drawn before"
        assert o[k]["moves"], k + ": and it moves with t"
        assert o[k]["lit"], k + ": opaque lit solids that cast and take shadows"
    for k in ("tube", "ribbon", "ridge", "ramp", "wave"):
        good, bad = o[k]["faces"]
        assert good > 100 and bad == 0, k + ": every face faces out (front faces), %d inside out" % bad


def test_a_curve_tighter_than_its_solid_is_refused_with_the_way_out():
    o = _run("""
      const M = new THREE.MeshPhysicalMaterial(), r = [];
      for (const make of [() => K.signalTube(THREE, {signal: (x) => Math.sin(200 * x), x0: 0, x1: 1, length: 20, scale: 2, radius: 0.15, material: M, n: 4000}),
                          () => K.ridgeline(THREE, {signals: [(x) => 2 + Math.sin(200 * x)], base: 0, x0: 0, x1: 1, length: 20, scale: 2, rowStep: [0, 0, 1], thickness: 0.3, material: M, n: 4000}),
                          () => K.ramp(THREE, {quantity: (x) => 0.01, x0: 0, x1: 1, length: 20, scale: 1, depth: 2, material: M})]) {
        try { make(); r.push('drawn'); } catch (e) { r.push(e.message); } }
      return r;""", three=True)
    assert "bends tighter than the solid's own radius" in o[0] and "SciKit.signal.sample" in o[0]
    assert "bends tighter" in o[1]
    assert "comes down to its base" in o[2], "a quantity under the ramp's bevel is refused, not drawn inside out"


def test_ridgeline_rows_stand_on_their_base_and_the_ramp_is_its_quantity():
    o = _run("""
      const M = new THREE.MeshPhysicalMaterial(), sig = [0, 1, 3, 1, 0, -0.5, 0];
      const R = K.ridgeline(THREE, {signals: [sig, sig.map((v) => v / 2)], x0: 0, x1: 6, length: 12, scale: 1, origin: [1, 0.4, 2], rowStep: [0, 0, -3],
        thickness: 0.4, material: M, body: new THREE.MeshPhysicalMaterial()});
      const rows = R.group.children.map((g) => { const b = new THREE.Box3().setFromObject(g, true); return [b.min.y, b.min.z, b.max.z]; });
      const W = K.ramp(THREE, {quantity: (d) => 0.2 * d, x0: 10, x1: 30, length: 20, scale: 0.5, origin: [0, 0, 0], depth: 2, material: M});
      const top = new THREE.Box3().setFromObject(W.group, true);
      R.set(0, {rows: 1}); const shown = R.group.children.map((g) => g.visible);
      R.set(0, {grow: 0}); const none = R.group.children.map((g) => g.visible);
      return {base: R.base, rows, top: [top.min.y, top.max.y, top.min.x, top.max.x], shown, none,
        mats: R.group.children[0].children.map((m) => m.material === M)};""", three=True)
    base_y = 0.4 + 1.0 * o["base"]
    assert o["base"] == pytest.approx(-0.5 - 0.35), "an array's base: its lowest value less a tenth of its range"
    for i, (ymin, zmin, zmax) in enumerate(o["rows"]):
        assert ymin == pytest.approx(base_y, abs=1e-6), "row %d stands on its base (the ground)" % i
        assert (zmin + zmax) / 2 == pytest.approx(2 - 3 * i, abs=1e-6) and zmax - zmin == pytest.approx(0.4, abs=1e-6)
    assert o["top"][0] == pytest.approx(0, abs=1e-9) and o["top"][1] == pytest.approx(0.5 * 0.2 * 30, abs=1e-5), "the ramp's top is scale x quantity, to its end"
    assert o["top"][2] == pytest.approx(0, abs=0.01) and o["top"][3] == pytest.approx(20, abs=0.01), "its rounded top edge leans with the slope"
    assert o["shown"] == [True, False] and o["none"] == [False, False]
    assert o["mats"].count(True) == 3 and o["mats"].count(False) == 3, "the top (sweep + two caps) in the signal material, the body in its own"


def test_plate_refuses_past_its_pixels_or_off_focus_and_samples_at_its_own_resolution():
    o = _run("""
      const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 16 / 9, 0.05, 500);
      const st = {scene, camera, render: (c) => 'drawn', renderer: {capabilities: {maxTextureSize: 8192, getMaxAnisotropy: () => 16},
        getSize: (v) => v.set(1920, 1080)}};
      const img = {naturalWidth: 400, naturalHeight: 200}, frame = new THREE.MeshPhysicalMaterial();
      const P = K.plate(THREE, st, {image: img, width: 4, frame});
      scene.add(P.group);
      const pxPerUnit = (D) => 1080 / (2 * D * Math.tan(15 * Math.PI / 180));
      const at = (D, extra) => Object.assign({pos: [0, 0, D + 0.06], look: [0, 0, 0.06], fov: 30}, extra || {});
      const D1 = 4 * pxPerUnit(1) / 400 / 0.8, D2 = D1 * 0.8 / 1.3;   // magnification 0.8 and 1.3
      const r = (c) => { try { return st.render(c); } catch (e) { return e.message; } };
      const m1 = P.check(at(D1)).mag;
      const out = {m1, ok: r(at(D1)), near: r(at(D2)), blur: r(at(D1, {lens: 0.4, focus: D1 * 3})), sharp: r(at(D1, {lens: 0.4})),
        tex: [P.texture.magFilter === THREE.NearestFilter, P.texture.minFilter === THREE.LinearMipmapLinearFilter, P.texture.generateMipmaps, P.texture.anisotropy, P.texture.colorSpace]};
      P.group.visible = false; out.hidden = r(at(D2));
      let big = ''; try { K.plate(THREE, st, {image: {naturalWidth: 9000, naturalHeight: 10}, width: 1, frame}); } catch (e) { big = e.message; }
      let noframe = ''; try { K.plate(THREE, st, {image: img, width: 1}); } catch (e) { noframe = e.message; }
      return Object.assign(out, {big, noframe});""", three=True)
    assert o["m1"] == pytest.approx(0.8, rel=0.02), "frame px per image px, from the real camera and canvas"
    assert o["ok"] == "drawn"
    assert "past its own pixels" in o["near"], o["near"]
    assert "blurred by the lens" in o["blur"] and o["sharp"] == "drawn", "off focus is refused, in focus is drawn"
    assert o["hidden"] == "drawn", "a plate not in the scene's view is not judged"
    assert o["tex"] == [True, True, True, 16, "srgb"], "nearest when magnified, mipmapped with full anisotropy, sRGB"
    assert "shrunk" in o["big"] and "frame" in o["noframe"]
