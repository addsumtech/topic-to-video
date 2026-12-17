"""The sci_viz Look's 0.3.0 components (assets/looks/sci_viz/sci.js), run in node: flow, a wave on a surface, and the
parametric explanation moves.
WHY: a streamline, a tracer bead or a drum head is only worth drawing if it is where the physics puts it, and a move
is only usable in a film if a frame is a function of its time alone. These pin the flows against their closed forms
(2U on a cylinder's shoulder, 1.5U on a sphere's equator, no flow through a wall, the stream function constant along a
traced line), tracers moving at the real speed, the membrane against a single mode's exact cosine, the wave equation
itself, fixed edges and conserved energy, the cutaway's caps against exact section areas, and seek-purity of each."""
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
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


# ------------------------------------------------------------------------------------------------------------ flow
def test_flow_past_a_cylinder_is_the_closed_form():
    o = _run("""
      const U = 0.4, a = 0.02, v = K.flow.cylinder({U: [U, 0, 0], a, axis: [0, 1, 0]});   // e2 = axis x e1 = -z
      const shoulder = [[0, 0, a], [0, 0, -a], [0, 0.3, -a]].map((p) => Math.hypot(...v(p)) / U);
      let flux = 0; for (let i = 0; i < 360; i++) { const th = 2 * Math.PI * i / 360, n = [Math.cos(th), 0, Math.sin(th)];
        flux = Math.max(flux, Math.abs(K.flow.cylinder({U: [U, 0, 0], a})([a * n[0], 0, a * n[2]]).reduce((s, x, k) => s + x * n[k], 0))); }
      const pts = K.trace(v, [-0.12, 0.01, -0.006], {step: 1e-4, maxLength: 0.24});
      const psi = pts.map((p) => { const y = -p[2], r2 = p[0] * p[0] + p[2] * p[2]; return U * y * (1 - a * a / r2); });
      const far = Math.hypot(...v([5, 0, 3])) / U;
      return {shoulder, flux, psi0: psi[0], dpsi: Math.max(...psi.map((x) => Math.abs(x - psi[0]))), n: pts.length, inside: v([0.001, 0, 0.001]), far};""")
    assert o["shoulder"] == pytest.approx([2, 2, 2], rel=1e-12)
    assert o["flux"] < 1e-12, "no flow through the cylinder's wall"
    assert o["n"] > 2000 and o["dpsi"] < 1e-4 * abs(o["psi0"]), "a streamline keeps psi = U (r - a^2/r) sin(theta)"
    assert o["inside"] == [0, 0, 0] and o["far"] == pytest.approx(1, abs=1e-4)


def test_cylinder_flow_refuses_a_stream_along_its_axis():
    o = _run("try { K.flow.cylinder({U: [1, 1, 0], a: 0.1, axis: [0, 1, 0]}); return 'built'; } catch (e) { return e.message; }")
    assert "square to the axis" in o


def test_flow_past_a_sphere_and_a_source():
    o = _run("""
      const U = 0.5, a = 0.03, v = K.flow.sphere({U: [U, 0, 0], a});
      const eq = [[0, a, 0], [0, 0, -a], [0, a * Math.SQRT1_2, a * Math.SQRT1_2]].map((p) => Math.hypot(...v(p)) / U);
      const stag = Math.hypot(...v([-a, 0, 0]));
      const pts = K.trace(v, [-0.2, 0.01, 0.005], {step: 1e-4, maxLength: 0.4});
      const psi = pts.map((p) => { const r = Math.hypot(...p), s2 = (p[1] * p[1] + p[2] * p[2]) / (r * r); return 0.5 * U * r * r * s2 * (1 - a * a * a / (r * r * r)); });
      const Q = 2e-3, src = K.flow.source({Q, at: [0.1, 0, 0]});
      let out = 0; const R = 0.05, n = 200;
      for (let i = 0; i < n; i++) for (let j = 0; j < 2 * n; j++) { const th = Math.PI * (i + 0.5) / n, ph = Math.PI * (j + 0.5) / n;
        const d = [Math.sin(th) * Math.cos(ph), Math.sin(th) * Math.sin(ph), Math.cos(th)], w = src([0.1 + R * d[0], R * d[1], R * d[2]]);
        out += (w[0] * d[0] + w[1] * d[1] + w[2] * d[2]) * R * R * Math.sin(th) * (Math.PI / n) * (Math.PI / n); }
      return {eq, stag, dpsi: Math.max(...psi.map((x) => Math.abs(x - psi[0]))), psi0: psi[0], out, Q};""")
    assert o["eq"] == pytest.approx([1.5, 1.5, 1.5], rel=1e-12)
    assert o["stag"] < 1e-15
    assert o["dpsi"] < 1e-4 * abs(o["psi0"]), "Stokes' stream function is constant along a traced line"
    assert o["out"] == pytest.approx(o["Q"], rel=1e-4), "a source's flux through a sphere round it is Q"


def test_tracers_move_at_the_real_velocity_and_are_seek_pure():
    o = _run("""
      const mat = new THREE.MeshPhysicalMaterial(), U = [0.3, 0, 0.1], seed = [0.01, 0, 0];
      const T = K.tracers(THREE, {field: K.flow.uniform({U}), seeds: [seed], metresPerUnit: 0.01, radius: 0.2, material: mat, period: 2, count: 4});
      const ts = [0.7337, 1.999, 3.25, -0.4];
      const err = ts.map((t) => { const age = ((t % 2) + 2) % 2, p = T.position(0, 0, t); return Math.hypot(...p.map((x, k) => x - (seed[k] + U[k] * age))); });
      const v = K.flow.cylinder({U: [0.4, 0, 0], a: 0.02}), C = K.tracers(THREE, {field: v, seeds: [[-0.1, 0, 0.004], [-0.1, 0, 0.012]],
        metresPerUnit: 0.01, radius: 0.15, material: mat, period: 0.5, count: 6, dt: 1e-3});
      const chord = (P, dt) => { let w = 0; for (let i = 0; i < P.length - 1; i += 7) { const m = P[i].map((x, k) => (x + P[i + 1][k]) / 2),
        sp = Math.hypot(...P[i + 1].map((x, k) => x - P[i][k])) / dt; w = Math.max(w, Math.abs(sp / Math.hypot(...v(m)) - 1)); } return w; };
      const P = C.trajectory(0), worst = chord(P, 1e-3);
      const fine = chord(K.tracers(THREE, {field: v, seeds: [[-0.1, 0, 0.004]], metresPerUnit: 0.01, radius: 0.15, material: mat, period: 0.5, count: 1, dt: 1e-4}).trajectory(0), 1e-4);
      const snap = () => Array.from(C.mesh.instanceMatrix.array);
      C.set(0.31); const a = snap(); C.set(0.02); C.set(5.7); C.set(0.31); const b = snap();
      const D = K.tracers(THREE, {field: v, seeds: [[-0.1, 0, 0.004], [-0.1, 0, 0.012]], metresPerUnit: 0.01, radius: 0.15, material: mat, period: 0.5, count: 6});
      D.set(0.31);
      const e = new THREE.Matrix4(), s = new THREE.Vector3(), q = new THREE.Quaternion(), pp = new THREE.Vector3();
      C.set(0); C.mesh.getMatrixAt(0, e); e.decompose(pp, q, s); const born = s.x;
      return {err, worst, fine, n: P.length, same: a.every((x, i) => x === b[i]), fresh: a.every((x, i) => x === D.mesh.instanceMatrix.array[i]),
        born, shadow: C.mesh.castShadow};""", three=True)
    assert max(o["err"]) < 1e-12, "a bead in a uniform stream is at seed + U * age"
    # the chord over one step is |v| dt to O(dt^2) (the path curves round the cylinder): 1e-3 s steps, then 10x finer
    assert o["n"] > 400 and o["worst"] < 1e-3 and o["fine"] < o["worst"] / 50, "beads advance at |v| between table points"
    assert o["same"] and o["fresh"], "the same t gives the same bead matrices in any order"
    assert o["born"] == 0 and o["shadow"], "a bead is born at radius 0 (no pop), and casts a shadow"


# --------------------------------------------------------------------------------------------- a wave on a surface
def test_membrane_single_mode_is_its_exact_cosine():
    o = _run("""
      const a = 0.3, b = 0.2, c = 5, A = 0.002, M = K.membrane({a, b, c, modes: [8, 8], init: (x, y) => A * Math.sin(2 * Math.PI * x / a) * Math.sin(3 * Math.PI * y / b)});
      const w = c * Math.PI * Math.hypot(2 / a, 3 / b);
      const err = [0, 0.0013, 0.017, 0.31].map((t) => Math.abs(M.u(0.07, 0.05, t) - A * Math.sin(2 * Math.PI * 0.07 / a) * Math.sin(3 * Math.PI * 0.05 / b) * Math.cos(w * t)));
      return {err, w, w2: M.omega(2, 3)};""")
    assert max(o["err"]) < 1e-9
    assert o["w2"] == pytest.approx(o["w"], rel=1e-14)


def test_membrane_solves_the_wave_equation_keeps_its_edges_and_its_energy():
    o = _run("""
      const a = 0.3, b = 0.2, c = 5, s = 0.015, M = K.membrane({a, b, c, modes: [48, 48],
        init: (x, y) => 0.002 * Math.exp(-((x - 0.1) ** 2 + (y - 0.08) ** 2) / (2 * s * s))});
      const res = [[0.15, 0.1, 0.01], [0.07, 0.12, 0.023]].map(([x, y, t]) => {
        const h = 1e-5, k = 1e-4, u = M.u(x, y, t), utt = (M.u(x, y, t + h) - 2 * u + M.u(x, y, t - h)) / (h * h);
        const lap = (M.u(x + k, y, t) - 2 * u + M.u(x - k, y, t) + M.u(x, y + k, t) - 2 * u + M.u(x, y - k, t)) / (k * k);
        return Math.abs(utt - c * c * lap) / (c * c * Math.abs(lap)); });
      let edge = 0; for (const t of [0, 0.004, 0.02]) for (let i = 0; i <= 20; i++) {
        const x = a * i / 20, y = b * i / 20; edge = Math.max(edge, ...[M.u(0, y, t), M.u(a, y, t), M.u(x, 0, t), M.u(x, b, t)].map(Math.abs)); }
      const nx = 240, ny = 160, xs = Array.from({length: nx}, (_, i) => (i + 0.5) * a / nx), ys = Array.from({length: ny}, (_, j) => (j + 0.5) * b / ny);
      const E = (t) => { const h = 1e-7, g = M.grid(xs, ys, t), p = M.grid(xs, ys, t + h), m = M.grid(xs, ys, t - h); let e = 0;
        for (let i = 0; i < nx * ny; i++) { const ut = (p.u[i] - m.u[i]) / (2 * h); e += 0.5 * (ut * ut + c * c * (g.ux[i] ** 2 + g.uy[i] ** 2)); }
        return e * (a / nx) * (b / ny); };
      const Es = [0.002, 0.009, 0.031].map(E);
      const peak = (t) => { const g = M.grid(xs, ys, t); let m = 0; for (const v of g.u) m = Math.max(m, Math.abs(v)); return m; };
      return {res, edge, Es, p0: peak(0), p1: peak(0.01)};""")
    assert max(o["res"]) < 5e-3, "u_tt = c^2 lap u at interior points (finite differences)"
    assert o["edge"] < 1e-12, "the edges are fixed"
    assert max(o["Es"]) - min(o["Es"]) < 1e-3 * max(o["Es"]), "no damping: energy is conserved"
    assert o["p1"] < 0.5 * o["p0"], "the pulse spreads out as a ring"


def test_wave_surface_is_a_lit_slab_and_seek_pure():
    o = _run("""
      const M = K.membrane({a: 0.3, b: 0.2, c: 5, modes: [24, 24], init: (x, y) => 0.002 * Math.exp(-((x - 0.1) ** 2 + (y - 0.08) ** 2) / 4.5e-4)});
      const mat = new THREE.MeshPhysicalMaterial(), edge = new THREE.MeshPhysicalMaterial();
      const mk = () => K.waveSurface(THREE, {grid: M.grid, x0: 0, x1: 0.3, y0: 0, y1: 0.2, nx: 41, ny: 31, metresPerUnit: 0.01,
        scale: 4, thickness: 0.2, material: mat, edgeMaterial: edge});
      const S = mk(), snap = () => [Array.from(S.mesh.geometry.attributes.position.array), Array.from(S.mesh.geometry.attributes.normal.array)];
      S.set(0.004); const a = snap(); S.set(0.02); S.set(0); S.set(0.004); const b = snap();
      const F = mk(); F.set(0.004); const f = [Array.from(F.mesh.geometry.attributes.position.array), Array.from(F.mesh.geometry.attributes.normal.array)];
      const eq = (x, y) => x.every((v, i) => v === y[i]);
      // top normals point up (+y), the wall at y0 (scene +z side, across = -z) points +z
      const nor = S.mesh.geometry.attributes.normal.array, G = 41 * 31;
      let up = 1; for (let k = 0; k < G; k++) up = Math.min(up, nor[3 * k + 1]);
      let bad = 0; const P = S.mesh.geometry.attributes.position.array, I = S.mesh.geometry.index.array;
      for (let t = 0; t < I.length; t += 3) { const [i, j, k] = [I[t], I[t + 1], I[t + 2]];
        const e1 = [0, 1, 2].map((d) => P[3 * j + d] - P[3 * i + d]), e2 = [0, 1, 2].map((d) => P[3 * k + d] - P[3 * i + d]);
        const c = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
        const n = [0, 1, 2].map((d) => (nor[3 * i + d] + nor[3 * j + d] + nor[3 * k + d]) / 3);
        if (c[0] * n[0] + c[1] * n[1] + c[2] * n[2] < 0) bad++; }
      const bad2 = (() => { try { K.waveSurface(THREE, {grid: M.grid, x0: 0, x1: 0.3, y0: 0, y1: 0.2, metresPerUnit: 0.01, thickness: 0.2, material: mat, across: [0, 0, 1]}); return 'built'; } catch (e) { return e.message; } })();
      return {same: eq(a[0], b[0]) && eq(a[1], b[1]), fresh: eq(a[0], f[0]) && eq(a[1], f[1]), up, bad, groups: S.mesh.geometry.groups.length,
        shadow: S.mesh.castShadow, bad2};""", three=True)
    assert o["same"] and o["fresh"], "the same t gives the same vertices in any order"
    assert o["up"] > 0.3 and o["bad"] == 0, "the top faces up, every face winds the way its normal points"
    assert o["groups"] == 2 and o["shadow"]
    assert "right-handed" in o["bad2"]


# ---------------------------------------------------------------------------------------------------------- moves
def test_explode_moves_parts_along_their_directions_purely():
    o = _run("""
      const g = new THREE.BoxGeometry(1, 1, 1), m = new THREE.MeshPhysicalMaterial();
      const parts = [-1, 0, 2].map((x) => { const p = new THREE.Mesh(g, m); p.position.set(x, 0.5, 0); return p; });
      const X = K.moves.explode(parts, {axis: [1, 0, 0], distance: 1.5});
      const pos = () => parts.map((p) => p.position.toArray());
      X.set(0); const p0 = pos(); X.set(1); const p1 = pos();
      const xs = []; for (let i = 0; i <= 20; i++) { X.set(i / 20); xs.push(pos().map((p) => p[0])); }
      X.set(0.9); X.set(0.37); const q = pos(); X.set(0.1); X.set(0.37); const r = pos();
      const parts2 = [0, 1, 2].map((i) => { const p = new THREE.Mesh(g, m); p.position.set(i, 0, 0); return p; });
      const Y = K.moves.explode(parts2, {dirs: [[0, 1, 0], [0, 1, 0], [0, 1, 0]], distance: 1, stagger: 0.6, order: [2, 0, 1]});
      Y.set(0.15); const st = parts2.map((p) => p.position.y);
      return {p0, p1, xs, q, r, st, dirs: X.dirs};""", three=True)
    assert o["p0"] == [[-1, 0.5, 0], [0, 0.5, 0], [2, 0.5, 0]]
    assert [c for p in o["p1"] for c in p] == pytest.approx([-2.5, 0.5, 0, -1.5, 0.5, 0, 3.5, 0.5, 0])
    for k, sgn in ((0, -1), (1, -1), (2, 1)):
        col = [row[k] * sgn for row in o["xs"]]
        assert all(b >= a - 1e-12 for a, b in zip(col, col[1:])), "each part moves one way only"
    assert o["q"] == o["r"], "set(p) is a pure function of p"
    assert o["st"][2] > 0 and o["st"][0] == 0 and o["st"][1] == 0, "stagger: the first in order leaves first"


def _cap_js(geo, normal, point="[0, 0, 0]"):
    return """
      const mesh = new THREE.Mesh(%s, new THREE.MeshPhysicalMaterial()), cap = new THREE.MeshPhysicalMaterial();
      const C = K.moves.cutaway(THREE, {parts: [mesh], normal: %s, point: %s, capMaterial: cap});
      const info = () => { const c = C.caps[0], P = c.geometry.attributes.position ? c.geometry.attributes.position.array : [], N = c.geometry.attributes.normal ? c.geometry.attributes.normal.array : [];
        let area = 0, wind = 1; const n = %s;
        for (let t = 0; t < P.length; t += 9) { const e1 = [0, 1, 2].map((d) => P[t + 3 + d] - P[t + d]), e2 = [0, 1, 2].map((d) => P[t + 6 + d] - P[t + d]);
          const x = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
          area += Math.hypot(...x) / 2; wind = Math.min(wind, -(x[0] * n[0] + x[1] * n[1] + x[2] * n[2])); }
        let nn = 1; for (let i = 0; i < N.length; i += 3) nn = Math.min(nn, -(N[i] * n[0] + N[i + 1] * n[1] + N[i + 2] * n[2]));
        return {area, wind, nn, visible: c.visible, P: Array.from(P)}; };
      const at0 = info(); C.set(1); const at1 = info(), pc = C.plane.constant; C.set(0.6); const a6 = info(); C.set(0.1); C.set(0.6); const b6 = info();
      return {at0: at0.visible, area: at1.area, wind: at1.wind, nn: at1.nn, pure: a6.P.length > 0 && a6.P.every((v, i) => v === b6.P[i]),
        clip: mesh.material.clippingPlanes.length, plane: pc};""" % (geo, normal, point, normal)


def test_cutaway_caps_a_cylinder_and_a_sphere_with_their_exact_sections():
    cyl = _run(_cap_js("new THREE.CylinderGeometry(0.5, 0.5, 2, 64)", "[1, 0, 0]"), three=True)
    assert cyl["at0"] is False, "at p = 0 nothing is cut"
    assert cyl["area"] == pytest.approx(2 * 0.5 * 2, rel=1e-3), "a cylinder cut through its axis: 2 r h"
    assert cyl["wind"] > 0 and cyl["nn"] == pytest.approx(1), "the cap faces the removed half (-normal)"
    assert cyl["pure"] and cyl["clip"] == 1 and abs(cyl["plane"]) < 1e-12
    sph = _run(_cap_js("new THREE.SphereGeometry(1, 64, 32)", "[0, 1, 0]"), three=True)
    assert sph["area"] == pytest.approx(3.141592653589793, rel=1e-2)
    assert sph["wind"] > 0
    off = _run(_cap_js("new THREE.CylinderGeometry(0.5, 0.5, 2, 64)", "[0.6, 0.8, 0]", "[0.1, 0.2, 0]"), three=True)
    assert off["area"] > 0 and off["wind"] > 0, "an oblique cut through a cylinder is capped and faces -normal"


def test_cutaway_caps_a_ring_with_its_hole_and_refuses_an_open_mesh():
    ring = _run(_cap_js("new THREE.TorusGeometry(1, 0.25, 32, 128)", "[0, 0, 1]"), three=True)
    # a torus cut through its middle plane: an annulus between 0.75 and 1.25 (polygonal: a hair under)
    assert ring["area"] == pytest.approx(3.141592653589793 * (1.25 ** 2 - 0.75 ** 2), rel=2e-3)
    o = _run("""
      const mesh = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 2, 32, 1, true), new THREE.MeshPhysicalMaterial());
      const C = K.moves.cutaway(THREE, {parts: [mesh], normal: [1, 0, 0], point: [0, 0, 0], capMaterial: new THREE.MeshPhysicalMaterial()});
      try { C.set(1); return 'capped'; } catch (e) { return e.message; }""", three=True)
    assert "open" in o and "watertight" in o


def test_layers_lift_outer_first_and_leave_the_core():
    o = _run("""
      const g = new THREE.SphereGeometry(1, 8, 6), m = new THREE.MeshPhysicalMaterial();
      const parts = [3, 2, 1].map((r) => { const p = new THREE.Mesh(g, m); p.scale.setScalar(r); return p; });
      const L = K.moves.layers(parts, {lift: 10, hold: 0.2});
      const at = (p) => { L.set(p); return parts.map((x) => [+x.position.y.toFixed(9), x.visible]); };
      const r = {p0: at(0), p2: at(0.2), p45: at(0.45), p6: at(0.6), p1: at(1)};
      r.again = at(0.2);
      return r;""", three=True)
    assert o["p0"] == [[0, True], [0, True], [0, True]]
    assert 0 < o["p2"][0][0] < 10 and o["p2"][1] == [0, True], "the outer layer goes first"
    assert o["p45"][0][1] is False and o["p45"][1] == [0, True], "lifted, it leaves; the next waits through the hold"
    assert 0 < o["p6"][1][0] < 10
    assert o["p1"][0][1] is False and o["p1"][1][1] is False and o["p1"][2] == [0, True], "the core stays"
    assert o["again"] == o["p2"], "set(p) is pure"


def test_layers_can_stay_cut_back_by_their_own_lifts():
    o = _run("""
      const g = new THREE.CylinderGeometry(1, 1, 4, 16), m = new THREE.MeshPhysicalMaterial();
      const parts = [3, 2, 1].map((r) => { const p = new THREE.Mesh(g, m); p.scale.set(r, 1, r); return p; });
      const L = K.moves.layers(parts, {lift: [-5, -3], dir: [1, 0, 0], leave: false});
      const at = (p) => { L.set(p); return parts.map((x) => [+x.position.x.toFixed(9), x.visible]); };
      let bad = null; try { K.moves.layers(parts, {lift: [1]}); } catch (e) { bad = e.message; }
      return {p1: at(1), p0: at(0), bad};""", three=True)
    assert o["p1"] == [[-5, True], [-3, True], [0, True]], "each layer stops at its own lift and stays in view"
    assert o["p0"] == [[0, True], [0, True], [0, True]]
    assert o["bad"] and "one per moving layer" in o["bad"]
