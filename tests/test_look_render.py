"""The sci_viz Look on the stage (look.js + sci.js over stage3d.js), in headless Chrome.
WHY: the baseline's 3D frames floated objects in a flat black void, changed the ground colour inside a sequence and
drew physics as flat strokes over lit objects. applyLook must give every film the same finish by default — the ground
cyclorama under the subject at its lowest vertex, the rig placed once with its HDRI and the probe, AgX — and the
science components must stay pure functions of t on the real renderer (same t, same pixels, in any order). v0's open
sweep showed its far edge as a grey rectangle on black and its floor drew over the lower half of an instanced,
translucent subject; a real scan was shown upscaled and soft: the ground is now closed, placed at the subject's true
lowest vertex and drawn under every subject, and a real picture refuses a frame past its own pixels."""
import json
import os
import shutil

import pytest

from test_stage3d_render import CHROME, _fp, needs_chrome  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "assets", "looks", "sci_viz")
LOOK = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
HD = os.path.join(os.path.expanduser("~"), ".topic-to-video", "assets", "polyhaven", LOOK["light"]["hdri"])
RIGS = json.load(open(os.path.join(ROOT, "blender", "kit", "rigs.json")))["rigs"]


def _page(tmp_path, body, W=320, H=180):
    if not os.path.isdir(HD):
        pytest.skip("the Look's HDRI is not cached here")
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
    for f in ("look.js", "sci.js"):
        shutil.copy(os.path.join(D, f), tmp_path)
    shutil.copytree(HD, tmp_path / "assets" / "polyhaven" / LOOK["light"]["hdri"])
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<canvas id="c" width="%d" height="%d"></canvas><script src="stage3d.js"></script><script src="look.js"></script><script src="sci.js"></script><script>
const T = Stage3D.THREE, K = SciKit, cv = document.getElementById('c');
window.filmReady = (async () => { %s })().then((r) => { window.__res = r; return 'ok'; }, (e) => { window.__res = 'ERR ' + e.message; return 'ok'; });
window.seek = () => {};
</script></body></html>""" % (W, H, body))
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", W, H)
        try:
            return p.ev("window.__res")
        finally:
            p.close()
    finally:
        srv.shutdown()


SUBJECT = """
  const subject = new T.Group(), rod = new T.Mesh(new T.CylinderGeometry(0.6, 0.6, 6, 32), Look.material('neutral_paint'));
  rod.rotation.z = Math.PI / 2; rod.position.y = 0.9; subject.add(rod); st.scene.add(subject);
"""


@needs_chrome
def test_apply_look_sets_ground_rig_probe_and_tone(tmp_path):
    res = _page(tmp_path, """
  let refused = '';
  try { await Look.applyLook(Stage3D.create({canvas: document.createElement('canvas'), width: 64, height: 36}), {subject: new T.Group(), cam: [0, 0, 5]}); }
  catch (e) { refused = e.message; }
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});""" + SUBJECT + """
  const r = await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  await st.ready();
  const g = st.scene.getObjectByName('look_ground'); g.geometry.computeBoundingBox();
  const rects = []; st.scene.traverse((o) => { if (o.isRectAreaLight) rects.push(o); });
  const m = Look.material('signal');
  const draw = (t) => { st.render({pos: [8, 12, 31], look: [0, 1, 0], fov: 23}); return cv.toDataURL(); };
  const a = draw(), b = draw();
  return {refused, rig: r.rig.name, groundY: g.geometry.boundingBox.min.y, rodY: r.box.min.y, shadowed: g.receiveShadow, isGround: g.userData.ground === true,
    cast: rod.castShadow, rects: rects.length, env: !!st.scene.environment, bg: st.scene.background.getHexString(),
    exposure: st.renderer.toneMappingExposure, agx: st.renderer.toneMapping === T.CustomToneMapping,
    signal: m.color.getHexString(), kind: m.userData.measured.kind, rough: m.roughness, same: a === b,
    gm: [g.material.transparent, g.material.depthWrite, g.renderOrder, g.material.polygonOffset, g.material.specularIntensity, g.material.color.getHexString()],
    flags: (() => { const o = []; st.scene.traverse((x) => { if (x.isSpotLight && x.userData.stageArea) o.push([x.angle, x.penumbra]); }); return o; })()};""")
    assert isinstance(res, dict), res
    assert "AgX" in res["refused"], "a stage without the Look's tone mapping is refused"
    assert res["rig"] == LOOK["light"]["rig"] and res["rects"] == len(RIGS[LOOK["light"]["rig"]]["lights"]) and res["env"]
    assert res["groundY"] == pytest.approx(res["rodY"], abs=1e-5), "the subject stands on the ground"
    assert res["isGround"], "words may sit on the ground (stage_contacts_qa LABEL-ON skips it)"
    assert res["shadowed"] and res["cast"] and res["agx"] and res["exposure"] == LOOK["grade"]["exposure"]
    assert "#" + res["bg"] == LOOK["palette"]["ground"]["hex"], "one ground colour behind everything"
    assert "#" + res["signal"] == LOOK["palette"]["signal"]["hex"] and res["kind"] == "plastic_pc" and res["rough"] == 0.38
    assert res["same"]
    assert res["gm"] == [False, True, -1, True, 0, LOOK["ground"]["albedo"][1:]], "an opaque ground drawn first, pushed back in depth, no specular"
    assert len(res["flags"]) == res["rects"] and all(0 < a < 1.2 and 0 < p < 1 for a, p in res["flags"]), "every soft box flagged to the subject"


@needs_chrome
def test_components_draw_the_same_frame_for_the_same_t_in_any_order(tmp_path):
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});""" + SUBJECT + """
  await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  const B = K.field.magnet({radius: 0.006, length: 0.06, M: 1e6, at: [0, 0.009, 0], axis: [1, 0, 0]});
  const lines = [0.002, 0.004].map((r) => K.trace(B, [0.0301, 0.009 + r, 0], {step: 5e-4, maxLength: 0.4,
    stop: (p) => Math.abs(p[0]) < 0.0302 && Math.hypot(p[1] - 0.009, p[2]) < 0.0062}));
  const F = K.fieldLines(T, {lines, metresPerUnit: 0.01, radius: 0.08, material: Look.material('signal'), flow: {spacing: 3, speed: 1}, emission: 0.35});
  const W = K.waveTube(T, {components: [{A: 0.01, k: 60, omega: 9, gamma: 0.2}], x0: 0, x1: 0.12, metresPerUnit: 0.01,
    origin: [-6, 1.5, 4], radius: 0.1, material: Look.material('secondary')});
  const swing = K.spin.align({omega0: 6, zeta: 0.1, theta0: 1.2, thetaField: 0});
  const needle = new T.Mesh(new T.BoxGeometry(3, 0.1, 0.3), Look.material('signal_paint')); needle.position.set(4, 0.3, 5);
  st.scene.add(F.group, W.mesh, needle);
  await st.ready();
  const draw = (t) => { F.set(t, {grow: Math.min(1, t / 2)}); W.set(t); needle.rotation.y = swing(t);
    st.render({pos: [8, 12, 31], look: [0, 1, 0], fov: 23}); return cv.toDataURL(); };
  const a = draw(1.3); draw(4.0); draw(0); const b = draw(1.3);
  return {same: a === b, moved: a !== draw(1.4)};""")
    assert isinstance(res, dict), res
    assert res["same"], "same t, same pixels, whatever was drawn before"
    assert res["moved"], "and the components do move with t"


@needs_chrome
def test_the_ground_is_closed_from_every_direction_and_refuses_a_camera_outside(tmp_path):
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 160, height: 90, ...Look.create, passes: 32, pixelRatio: 1});""" + SUBJECT + """
  const r = await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  await st.ready();
  st.scene.background = new T.Color('#ff00ff');   // the clear colour: it must never show
  const g = cv.getContext('webgl2') || cv.getContext('webgl'), px = new Uint8Array(160 * 90 * 4);
  const R = r.size, poses = [[8, 12, 31, 0, 1, 0], [8, 3, 31, 0, 60, -40], [0, 40, 1, 0, 0, 0], [-3 * R, 0.5, 0, 0, 0.5, 0],
    [0, 2, 9.5 * R, 0, 20, -9 * R], [9.9 * R, 1, 0, -9 * R, 1, 0], [0, 7.5 * R, 0, 1, 0, 0]];
  let magenta = 0;
  for (const p of poses) { st.render({pos: p.slice(0, 3), look: p.slice(3), fov: 60}); const c = document.createElement('canvas'); c.width = 160; c.height = 90;
    const x = c.getContext('2d'); x.drawImage(cv, 0, 0); const d = x.getImageData(0, 0, 160, 90).data;
    for (let i = 0; i < d.length; i += 4) if (d[i] > 150 && d[i + 1] < 90 && d[i + 2] > 150) magenta++; }
  const refuse = []; for (const p of [[10.2 * R, 2, 0], [0, -1, 0], [0, 8.5 * R, 0]]) { try { st.render({pos: p, look: [0, 1, 0], fov: 30}); refuse.push('drawn'); } catch (e) { refuse.push(e.message); } }
  const S = Look.data.ground.cyc_sizes, prof = Look.cycProfile(1);
  return {magenta, refuse, reach: S.cove + S.dome, apex: prof[prof.length - 1]};""")
    assert isinstance(res, dict), res
    assert res["magenta"] == 0, "the clear colour shows nowhere: no floor edge, no wall top, from any camera inside"
    assert all("outside the cyclorama" in m for m in res["refuse"]), res["refuse"]
    assert res["apex"][:2] == pytest.approx([0, res["reach"]], abs=1e-9)


@needs_chrome
def test_the_floor_stands_at_the_true_lowest_vertex_and_never_draws_over_the_subject(tmp_path):
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});
  const subject = new T.Group();
  // a cube turned 45 degrees about two axes: its rotated box reaches below its lowest corner
  const cube = new T.Mesh(new T.BoxGeometry(2, 2, 2), Look.material('neutral_paint')); cube.rotation.set(0.6, 0.785, 0); cube.position.set(-3, 0, 0);
  // 400 translucent needles (instanced, depthWrite off, as a designer's particle head), their box cached BEFORE they moved
  const N = 400, nd = new T.InstancedMesh(new T.CylinderGeometry(0.04, 0.04, 0.8, 6),
    new T.MeshPhysicalMaterial({color: '#ff2020', emissive: '#ff2020', emissiveIntensity: 2, transparent: true, opacity: 0.7, depthWrite: false}), N);
  nd.computeBoundingBox();   // three caches it here: every instance at the origin
  const M = new T.Matrix4();
  for (let i = 0; i < N; i++) { const a = i * 2.399, r = 1.2 * Math.sqrt((i + 0.5) / N); M.makeTranslation(2 + r * Math.cos(a), -3 + 3 * ((i * 7) % N) / N, r * Math.sin(a)); nd.setMatrixAt(i, M); }
  subject.add(cube, nd); st.scene.add(subject);
  const r = await Look.applyLook(st, {subject, cam: [0, 1.5, 14]});
  await st.ready();
  subject.updateMatrixWorld(true);
  let lowCube = Infinity; const v = new T.Vector3(), P = cube.geometry.attributes.position;
  for (let i = 0; i < P.count; i++) lowCube = Math.min(lowCube, v.fromBufferAttribute(P, i).applyMatrix4(cube.matrixWorld).y);
  const groundY = st.scene.getObjectByName('look_ground').userData.cyc.centre[1];
  // the needles' lower half, seen from a low camera, lies over the floor: drawn with them and without
  const shot = () => { st.render({pos: [2, -1.6, 9], look: [2, -2.2, 0], fov: 30}); const c = document.createElement('canvas'); c.width = 320; c.height = 180;
    const x = c.getContext('2d'); x.drawImage(cv, 0, 0); return x.getImageData(0, 0, 320, 180).data; };
  const on = shot(), at = st.project([2, -2.6, 0]); nd.visible = false; const off = shot(); nd.visible = true;
  const red = (d) => { let s = 0, n = 0; for (let y = Math.round(at[1]) - 4; y <= Math.round(at[1]) + 4; y++) for (let x = Math.round(at[0]) - 8; x <= Math.round(at[0]) + 8; x++) { const i = 4 * (y * 320 + x); s += d[i] - (d[i + 1] + d[i + 2]) / 2; n++; } return s / n; };
  const horizonBelow = at[1] > st.project([2, -3, -200])[1];
  return {groundY, lowCube, lowNeedle: -3 - 0.4, redOn: red(on), redOff: red(off), horizonBelow};""")
    assert isinstance(res, dict), res
    assert res["groundY"] == pytest.approx(min(res["lowCube"], res["lowNeedle"]), abs=1e-5), "the floor at the true lowest vertex (instances by their own matrices now)"
    assert res["horizonBelow"], "the sampled patch lies below the horizon: the floor is behind it"
    assert res["redOn"] > res["redOff"] + 40, "the translucent instanced needles draw over the floor (%.1f vs %.1f)" % (res["redOn"], res["redOff"])


@needs_chrome
def test_a_real_picture_is_drawn_at_its_pixels_and_refused_past_them(tmp_path):
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});""" + SUBJECT + """
  const c = document.createElement('canvas'); c.width = 200; c.height = 100; const x = c.getContext('2d');
  for (let i = 0; i < 200; i += 4) for (let j = 0; j < 100; j += 4) { x.fillStyle = ((i + j) / 4) % 2 ? '#ffffff' : '#000000'; x.fillRect(i, j, 4, 4); }
  const P = K.plate(T, st, {image: c, width: 4, frame: Look.material('instrument_metal')}); P.group.position.set(0, 1.5, 3); st.scene.add(P.group);
  await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  await st.ready();
  const fpx = 180 / (2 * Math.tan(15 * Math.PI / 180)), D = 4 * fpx / 200 / 0.9;   // magnification 0.9
  const at = (d, o) => Object.assign({pos: [0, 1.5, 3 + 0.12 + d], look: [0, 1.5, 3.12], fov: 30}, o || {});
  const r = (pose) => { try { st.render(pose); return 'drawn'; } catch (e) { return e.message; } };
  const ok = r(at(D)), d = document.createElement('canvas'); d.width = 320; d.height = 180; const y = d.getContext('2d'); y.drawImage(cv, 0, 0);
  const g = y.getImageData(140, 70, 40, 40).data; let lo = 255, hi = 0; for (let i = 0; i < g.length; i += 4) { lo = Math.min(lo, g[i]); hi = Math.max(hi, g[i]); }
  return {ok, near: r(at(D * 0.6)), blur: r(at(D, {lens: 0.3, focus: D * 2})), mag: P.check(at(D)).mag, spread: hi - lo};""")
    assert isinstance(res, dict), res
    assert res["ok"] == "drawn" and res["mag"] == pytest.approx(0.9, rel=0.03)
    assert res["spread"] > 150, "its checks stay black and white at 0.9 frame px per image px (no added blur)"
    assert "past its own pixels" in res["near"] and "blurred by the lens" in res["blur"]
