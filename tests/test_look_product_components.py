"""The Cinematic Product Look's moves (assets/looks/cinematic_product/product.js), run in node.
WHY: the Look's moves are parameters for a real product's shots, and every frame must be a pure function of t. These
pin: a constant-speed move (orbit, macro pass, turntable) starts and stops at rest with no speed corner; cuts land on
the frame at or one frame before a beat (beatgrid.py's rule) and an edit the grid cannot keep is refused; an orbit is
a true circle and ends where it began after 360 degrees; an exploded view moves only the given real parts, in stacking
order, never through each other, and the same t gives the same pose in any call order; split() returns a merged mesh's
real pieces with their own bounds; the brand colour is refused under 3:1 on the ground; a real screenshot's rects
become emit-ready markup."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PK = os.path.join(ROOT, "assets", "looks", "cinematic_product", "product.js")
LOOKJS = os.path.join(ROOT, "assets", "looks", "cinematic_product", "look.js")
THREE = os.path.join(ROOT, "assets", "html", "stage3d", "node_modules", "three", "build", "three.cjs")
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="no node")


def _run(body, three=False):
    if three and not os.path.isfile(THREE):
        pytest.skip("the stage's toolchain is not installed (cd assets/html/stage3d && npm ci)")
    js = "const P = require(%s), Look = require(%s);%s\nconst out = (() => { %s })(); console.log(JSON.stringify(out));" % (
        json.dumps(PK), json.dumps(LOOKJS), (" const THREE = require(%s);" % json.dumps(THREE)) if three else "", body)
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


def test_glide_is_constant_speed_between_rest_ends():
    o = _run("""const N = 2000, r = 0.25, x = [], v = [];
      for (let i = 0; i <= N; i++) x.push(P.glide(i / N, r));
      for (let i = 1; i <= N; i++) v.push((x[i] - x[i - 1]) * N);
      const acc = v.slice(1).map((s, i) => Math.abs(s - v[i]) * N);
      return {x0: x[0], x1: x[N], mid: v.slice(N * 0.3, N * 0.7), v0: v[0], v1: v[N - 1], acc: Math.max(...acc),
        mono: x.every((y, i) => i === 0 || y >= x[i - 1]), bad: (() => { try { P.glide(0.5, 0.7); return 'ok'; } catch (e) { return e.message; } })()};""")
    assert o["x0"] == 0 and o["x1"] == pytest.approx(1, abs=1e-12) and o["mono"]
    assert max(o["mid"]) - min(o["mid"]) < 1e-6, "constant speed in the middle"
    assert o["v0"] < 0.01 and o["v1"] < 0.01, "at rest at both ends"
    assert o["acc"] < 10, "no speed corner (bounded acceleration: the ramp is sinusoidal)"
    assert "ramp" in o["bad"]


def test_beats_grid_cuts_and_shot():
    o = _run("""const B = P.beats.grid({bpm: 112, offset_s: 0.1}, 20), cuts = P.beats.cuts([0, 3.5, 6.6, 12.6, 16.1], B, {fps: 30});
      let refused = ''; try { P.beats.cuts([0, 3.5, 3.7], B); } catch (e) { refused = e.message; }
      return {B: B.slice(0, 3), n: B.length, cuts, refused, s: [P.beats.shot(0.2, cuts), P.beats.shot(cuts[2], cuts), P.beats.shot(19, cuts)]};""")
    p = 60 / 112
    assert o["B"] == pytest.approx([0.1, 0.1 + p, 0.1 + 2 * p])
    assert o["cuts"][0] == 0
    beats = [0.1 + k * p for k in range(o["n"])]
    for c in o["cuts"][1:]:
        f = round(c * 30)
        assert abs(c * 30 - f) < 1e-9, "a cut is a frame"
        assert any(0 <= b * 30 - f < 1 for b in beats), "on the frame at or one frame before a beat"
    assert "would last" in o["refused"]
    assert [s["i"] for s in o["s"]] == [0, 2, 4] and o["s"][1]["local"] == 0


def test_orbit_is_a_circle_and_closes_reveal_and_macro_pass():
    o = _run("""const a = {pos: [0.5, 0.2, 0.6], look: [0, 0.04, 0.03], fov: 14, duration: 6, start: 1, ramp: 0.2};
      const ts = [0, 1, 2.5, 4, 5.5, 7, 9], orb = ts.map((t) => P.moves.orbit(t, a));
      const rev = [0, 1.6, 3.2].map((t) => P.moves.reveal(t, {pos: [0.4, 0.2, 0.6], look: [0, 0.04, 0], fov: 14, by: 0.15, duration: 3.2, light: [0.05, 1]}));
      const mp = P.moves.macroPass(1.5, {from: [0.1, 0.1, 0.2], to: [0, 0.1, 0.2], look: [[0, 0, 0], [-0.02, 0, 0]], fov: 5, duration: 3});
      let refused = ''; try { P.moves.reveal(0, {pos: [0, 0, 1], look: [0, 0, 0], by: 1.2, duration: 1}); } catch (e) { refused = e.message; }
      return {orb, rev, mp, refused, spin: [P.moves.spin(0, {duration: 6}), P.moves.spin(6, {duration: 6, turns: 1})]};""")
    import math
    r = [math.hypot(c["pos"][0], c["pos"][2] - 0.03) for c in o["orb"]]
    assert max(r) - min(r) < 1e-9 and all(c["pos"][1] == pytest.approx(0.2) for c in o["orb"]), "a circle about the vertical"
    assert o["orb"][0]["pos"] == o["orb"][1]["pos"] == pytest.approx([0.5, 0.2, 0.6]), "at rest before it starts"
    assert o["orb"][-1]["pos"] == pytest.approx([0.5, 0.2, 0.6], abs=1e-9), "360 degrees closes the turn"
    assert o["rev"][0]["light"] == pytest.approx(0.05) and o["rev"][-1]["light"] == pytest.approx(1)
    assert o["rev"][-1]["focus"] == pytest.approx(o["rev"][0]["focus"] - 0.15)
    assert o["mp"]["focus"] == pytest.approx(math.dist(o["mp"]["pos"], o["mp"]["look"])), "focus on the surface it reads"
    assert "would reach" in o["refused"]
    assert o["spin"] == pytest.approx([0, 2 * math.pi])


EXPLODE = """
  const g = new THREE.Group(), mk = (z0, z1, r) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, z1 - z0, 16));
    m.rotation.x = Math.PI / 2; m.position.z = (z0 + z1) / 2; g.add(m); return m; };
  g.scale.setScalar(2); g.rotation.y = 0.3; g.updateMatrixWorld(true);
  const body = mk(-0.02, 0.02, 0.05), barrel = mk(0.01, 0.07, 0.026), e1 = mk(0.015, 0.02, 0.015), e2 = mk(0.05, 0.06, 0.018), strap = mk(-0.06, 0.2, 0.004);
  const parts = [body, barrel, e1, e2, strap], axis = new THREE.Vector3(0, 0, 1).applyQuaternion(g.quaternion).toArray();
  const ex = P.explode(parts, {axis, anchor: body, fixed: [strap]});
  const S = {start: 0.3, duration: 1.5, distance: 0.01, stagger: 0.07};
  const span = (m) => { const b = new THREE.Box3().setFromObject(m), ax = new THREE.Vector3(...axis);
    const c = [b.min, b.max]; let lo = Infinity, hi = -Infinity;
    for (const x of [0, 1]) for (const y of [0, 1]) for (const z of [0, 1]) { const s = new THREE.Vector3(c[x].x, c[y].y, c[z].z).dot(ax); lo = Math.min(lo, s); hi = Math.max(hi, s); }
    return [lo, hi]; };
  const pose = (t) => { ex.set(t, S); return parts.map((p) => p.position.toArray()); };
"""


def test_explode_moves_real_parts_in_order_and_is_seek_pure():
    o = _run(EXPLODE + """
      const a = pose(1.0); pose(2.5); pose(0); const b = pose(1.0);
      const rest = pose(0), end = pose(5);
      const back = (ex.set(9, {...S, back: [6, 1.5]}), parts.map((p) => p.position.toArray()));
      return {steps: ex.steps, same: JSON.stringify(a) === JSON.stringify(b), rest, end, back, strapMoved: end[4].join() !== rest[4].join()};""", three=True)
    assert o["steps"][0] == 0 and o["steps"][4] == 0, "the anchor and the fixed part stay"
    assert sorted(o["steps"][1:4]) == [1, 2, 3], "ranks by centre along the axis"
    assert o["same"], "same t, same pose, whatever was set before"
    assert not o["strapMoved"]
    assert [v for p in o["back"] for v in p] == pytest.approx([v for p in o["rest"] for v in p], abs=1e-12), "closes back to the assembly"


def test_explode_parts_moving_along_the_axis_never_overtake():
    o = _run(EXPLODE + """
      const out = []; for (let t = 0; t <= 3; t += 0.02) { ex.set(t, S);
        out.push(parts.slice(0, 4).map((p) => p.getWorldPosition(new THREE.Vector3()).dot(new THREE.Vector3(...axis)))); }
      return {out, steps: ex.steps};""", three=True)
    rank = sorted(range(4), key=lambda i: o["steps"][i])
    for row in o["out"]:
        c = [row[i] for i in rank]
        assert c == sorted(c), "parts keep their stacking order at every t: none passes through another along the axis"


def test_split_returns_real_pieces_with_their_own_bounds():
    o = _run("""const a = new THREE.BoxGeometry(1, 1, 1), b = new THREE.BoxGeometry(1, 1, 1).translate(5, 0, 0);
      const ia = a.index.array, ib = b.index.array, n = a.attributes.position.count;
      const g = new THREE.BufferGeometry();
      for (const k of ['position', 'normal', 'uv']) { const A = a.attributes[k], B = b.attributes[k];
        const arr = new Float32Array(A.array.length + B.array.length); arr.set(A.array); arr.set(B.array, A.array.length);
        g.setAttribute(k, new THREE.BufferAttribute(arr, A.itemSize)); }
      g.setIndex([...ia, ...Array.from(ib, (v) => v + n)]);
      const parent = new THREE.Group(), m = new THREE.Mesh(g, new THREE.MeshStandardMaterial()); m.name = 'glass'; parent.add(m);
      const pieces = P.split(m);
      return {n: pieces.length, kids: parent.children.length, centres: pieces.map((p) => p.geometry.boundingSphere.center.toArray()),
        verts: pieces.map((p) => p.geometry.attributes.position.count), same: pieces.every((p) => p.material === m.material),
        one: P.split(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1))).length};""", three=True)
    assert o["n"] == 2 and o["kids"] == 2 and o["same"]
    assert sorted(c[0] for c in o["centres"]) == pytest.approx([0, 5]), "each piece's bounds are its own"
    assert o["verts"] == [24, 24], "a box's 24 vertices (UV seams) stay one piece: welded by position"
    assert o["one"] == 1


def test_brand_lens_and_screen():
    o = _run("""const r = (f) => { try { return f(); } catch (e) { return 'ERR ' + e.message; } };
      const sc = P.screen('assets/s.png', [1512, 982], {toolbar: {x: 485, y: 54, w: 542, h: 44, r: 8}});
      return {ok: r(() => P.brand('#6965db', Look)), low: r(() => P.brand('#f0e68c', Look)),
        lens: r(() => P.lens(Look, {framing: 'hero', f: 2.8, metresPerUnit: 1})), badmm: r(() => P.lens(Look, {mm: 300, metresPerUnit: 1})),
        sc, sel: sc.sel('toolbar'), badurl: r(() => P.screen('a b.png', [10, 10], {})), out: r(() => P.screen('a.png', [100, 100], {x: {x: 90, y: 0, w: 20, h: 5}}))};""")
    assert o["ok"] == "#6965db"
    assert o["low"].startswith("ERR") and ":1 on the ground" in o["low"]
    assert o["lens"]["mm"] == 85 and o["lens"]["f"] == 2.8 and o["lens"]["lens"] == pytest.approx(0.085 / 5.6)
    assert o["badmm"].startswith("ERR")
    assert 'data-pk="toolbar"' in o["sc"]["html"] and "url(assets/s.png)" in o["sc"]["css"] and "style=" not in o["sc"]["html"], \
        "pictures in the CSS, where Stage3D inlines them (a data url inside a style attribute broke the SVG)"
    assert "background-position:-485px -54px" in o["sc"]["css"] and "border-radius:8px" in o["sc"]["css"]
    assert o["badurl"].startswith("ERR") and o["out"].startswith("ERR")
