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
