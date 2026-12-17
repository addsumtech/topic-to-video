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

import numpy as np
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


@needs_chrome
def test_metal_sees_the_reflection_cards_the_camera_and_the_diffuse_light_do_not(tmp_path):
    """0.3.0: chrome on 0.2.0's dark non-glossy ground mirrored only the ground and read near-black. The cards are drawn
    into the probe's reflection alone: a chrome ball gains them, a matte part's light and the camera's view of the card
    itself do not change, and they are never in the scene the camera draws."""
    res = _page(tmp_path, """
  const run = async (cards) => {
    const cv = document.createElement('canvas'); cv.width = 320; cv.height = 180;
    const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1, dither: 0});""" + SUBJECT + """
    const ball = new T.Mesh(new T.SphereGeometry(0.9, 64, 32), Look.material('polished_metal')); ball.position.set(-1.6, 0.9, 2); subject.add(ball);
    // purely diffuse (no specular lobe at all): what the cards must not light. A Look role would not do: neutral_paint
    // is car paint, whose clear coat rightly mirrors the cards (+10 levels on the first run of this test)
    const matte = new T.Mesh(new T.BoxGeometry(1.4, 1.4, 1.4), new T.MeshPhysicalMaterial({color: 0xbbbbbb, roughness: 1, metalness: 0, specularIntensity: 0}));
    matte.position.set(1.8, 0.7, 2); subject.add(matte);
    if (!cards) Look.data.light.cards = [];
    const r = await Look.applyLook(st, {subject, cam: [3, 5, 14]});
    await st.ready();
    const px = (pos, look, fov) => { st.render({pos, look, fov});
      const c2 = document.createElement('canvas'); c2.width = 320; c2.height = 180; const x = c2.getContext('2d'); x.drawImage(cv, 0, 0);
      return x.getImageData(0, 0, 320, 180).data; };
    const mean = (d, x0, y0, x1, y1) => { let s = 0, n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) { const i = 4 * (y * 320 + x); s += d[i] + d[i + 1] + d[i + 2]; n += 3; } return s / n; };
    // the ball and the box, close: each fills its own crop
    const b = px([-1.6, 1.4, 6.5], [-1.6, 0.9, 2], 18), m = px([1.8, 1.2, 6.5], [1.8, 0.7, 2], 22);
    // straight at the first card's place, from inside: only ground behind it
    const k = r.cards[0], at = k ? k.position.toArray() : [0, 6, 0];
    const look = px([0, 4, 9], at, 30);
    const scene = []; st.scene.traverse((o) => { if (o.userData.lookCard) scene.push([o.visible, o.castShadow]); });
    return {ball: mean(b, 120, 50, 200, 130), matte: mean(m, 110, 40, 210, 140), look: mean(look, 140, 70, 180, 110), cards: scene, n: r.cards.length};
  };
  const saved = JSON.parse(JSON.stringify(Look.data.light.cards));
  const on = await run(true); Look.data.light.cards = saved; const off = await run(false); Look.data.light.cards = saved;
  return {on, off};""")
    assert isinstance(res, dict), res
    on, off = res["on"], res["off"]
    assert on["n"] == len(LOOK["light"]["cards"]) and off["n"] == 0
    assert all(c == [False, False] for c in on["cards"]), "the cards stand hidden from the camera and cast nothing"
    assert on["ball"] > off["ball"] * 1.4, "chrome mirrors the cards"
    assert on["matte"] == pytest.approx(off["matte"], abs=1.5), "a matte part gets no light from them"
    assert on["look"] == pytest.approx(off["look"], abs=1.5), "the camera never sees a card"


@needs_chrome
def test_the_frame_holds_one_ground_tone_to_its_edges_and_the_floor_pool_hugs_the_subject(tmp_path):
    """0.2.0's wide frames fell to (0, 0, 0) at the top and a rim strip's spill drew a smear on the far cove. The wash
    holds every part of the shell at the ground tone; the floor's direct light is a pool round the subject's bounds."""
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1, dither: 0});""" + SUBJECT + """
  await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  await st.ready();
  // the far shell, the subject out of frame: only the wash (and whatever spill would reach the cove)
  st.render({pos: [0, 14, 20], look: [0, 20, -40], fov: 40});
  const c2 = document.createElement('canvas'); c2.width = 320; c2.height = 180; const x = c2.getContext('2d'); x.drawImage(cv, 0, 0);
  const d = x.getImageData(0, 0, 320, 180).data, row = (y) => { let s = 0; for (let i = 0; i < 320; i++) s += d[4 * (y * 320 + i) + 1]; return s / 320; };
  const rows = []; for (let y = 0; y < 180; y += 4) rows.push(row(y));
  return {rows, top: row(2), left: (() => { let s = 0; for (let y = 0; y < 180; y++) s += d[4 * (y * 320 + 2) + 1]; return s / 180; })()};""")
    assert isinstance(res, dict), res
    g = int(LOOK["palette"]["ground"]["hex"][3:5], 16)
    assert res["top"] > 0.55 * g and res["left"] > 0.55 * g, "the frame's top and edge hold the ground tone, never black"
    assert max(res["rows"]) < 1.1 * g, "no hotspot or smear on the far shell"
    steps = [abs(a - b) for a, b in zip(res["rows"], res["rows"][1:])]
    assert max(steps) < 2, "one even tone, no edge in the ground"


@needs_chrome
def test_the_output_is_dithered_the_same_way_every_frame(tmp_path):
    """CAMBI 9-11 on 0.2.0's encodes: the 8-bit canvas stepped the dark ground. The output carries a TPDF dither of
    `dither` levels, a hash of the pixel: the mean holds, the steps break up, and the same frame is the same pixels."""
    res = _page(tmp_path, """
  const shot = async (dither) => {
    const cv = document.createElement('canvas'); cv.width = 320; cv.height = 180;
    const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1, dither});""" + SUBJECT + """
    await Look.applyLook(st, {subject, cam: [8, 12, 31]});
    await st.ready();
    const grab = () => { st.render({pos: [8, 12, 31], look: [0, 1, 0], fov: 23});
      const c2 = document.createElement('canvas'); c2.width = 320; c2.height = 180; const x = c2.getContext('2d'); x.drawImage(cv, 0, 0);
      return Array.from(x.getImageData(0, 0, 320, 40).data).filter((v, i) => i % 4 === 1); };
    const a = grab(), b = grab();
    const mean = a.reduce((s, v) => s + v, 0) / a.length, distinct = new Set(a).size;
    return {mean, distinct, same: a.every((v, i) => v === b[i])};
  };
  let bad = ''; try { Stage3D.create({canvas: document.createElement('canvas'), width: 8, height: 8, dither: 9}); } catch (e) { bad = e.message; }
  return {off: await shot(0), on: await shot(Look.create.dither), bad};""")
    assert isinstance(res, dict), res
    assert LOOK["engine"]["stage"]["dither"] > 0 and "dither" in res["bad"]
    assert res["on"]["same"] and res["off"]["same"], "seek-pure: no frame counter in the noise"
    assert res["on"]["mean"] == pytest.approx(res["off"]["mean"], abs=0.6), "the dither adds no light"
    assert res["on"]["distinct"] > res["off"]["distinct"] + 2, "the flat steps broken into noise"


@needs_chrome
def test_the_closed_ground_is_the_room_not_a_box_that_swallowed_the_subject(tmp_path):
    """stage_contacts_qa read the closed cyclorama as a body with every subject 'wholly inside' it (sci_viz 0.3.0
    preview): a ground is the room; a part swallowed by another part is still caught."""
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});""" + SUBJECT + """
  const big = new T.Mesh(new T.BoxGeometry(2, 2, 2), Look.material('neutral_paint')); big.name = 'big'; big.position.set(-2, 1, 2);
  const small = new T.Mesh(new T.BoxGeometry(0.4, 0.4, 0.4), Look.material('signal')); small.name = 'small'; small.position.set(-2, 1, 2);
  st.scene.add(big, small);   // their own bodies (parts of one group are one body to contacts())
  await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  await st.ready();
  st.render({pos: [8, 12, 31], look: [0, 1, 0], fov: 23});
  return st.contacts().map((c) => [c.a, c.b, c.kind]);""")
    assert isinstance(res, list), res
    assert not [c for c in res if "look_ground" in c[:2] and c[2] == "inside"], res
    assert ["small", "big", "inside"] in res, res


@needs_chrome
def test_inside_the_pool_the_floor_keeps_its_contact_shadow_deep_and_the_frame_stays_off_black(tmp_path):
    """0.3.0 added the wash, an even and unshadowed light, to the whole shell, the floor under the subject too: it
    filled the contact shadows (arm A's spinning top: under its rim / the floor beside it 0.12 on 0.2.0, 0.78 on 0.3.0). 0.3.1:
    inside the pool the floor has only its own, shadowed light x ground.pool_gain, past it only the wash. Against the
    0.3.0 floor (rebuilt here: gain 1, the wash unmasked) the shadow must be clearly deeper. Where the pool hands over
    to the wash the flagged lights have run out, so a pool wider than their reach dips there: at pool [0.08, 0.6] a dark
    ring across the far floor, 0.4-0.7 x the wash on the v3 demo and arm A (0.59 in this frame), at [0.08, 0.3] still
    0.84-0.88 there (0.91 here); the shipped [0.08, 0.2] holds >= 0.98 on all of them (1.00 here). So every floor pixel
    clear of the subject and its shadow stays >= 0.95 x the wash, and the frame's top and edges hold the ground tone."""
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1, dither: 0});""" + SUBJECT + """
  await Look.applyLook(st, {subject, cam: [8, 12, 31]});
  await st.ready();
  const grab = () => { st.render({pos: [8, 12, 31], look: [0, 1, 0], fov: 23});
    const c2 = document.createElement('canvas'); c2.width = 320; c2.height = 180; const x = c2.getContext('2d'); x.drawImage(cv, 0, 0);
    return Array.from(x.getImageData(0, 0, 320, 180).data).filter((v, i) => i % 4 === 1); };
  // three frames: the subject casting its shadow, the subject casting none, no subject (the bare floor)
  const three = () => { const A = grab(); rod.castShadow = false; const O = grab(); rod.visible = false; const F = grab();
    rod.castShadow = true; rod.visible = true; return {A, O, F}; };
  const now = three();
  const g = st.scene.getObjectByName('look_ground'), m = g.material, patch = m.onBeforeCompile;
  let rebuilt = false;
  m.onBeforeCompile = (sh, r) => { patch(sh, r); sh.uniforms.lookGain.value = 1; const f = sh.fragmentShader;
    sh.fragmentShader = f.replace(' totalEmissiveRadiance *= 1.0 - lookW;', ''); rebuilt = sh.fragmentShader !== f; };
  m.customProgramCacheKey = () => 'look_ground_0.3.0'; m.needsUpdate = true;
  const old = three();
  st.render({pos: [0, 14, 20], look: [0, 20, -40], fov: 40});   // the far shell alone: the wash's own level
  const c3 = document.createElement('canvas'); c3.width = 320; c3.height = 180; const x3 = c3.getContext('2d'); x3.drawImage(cv, 0, 0);
  const far = Array.from(x3.getImageData(0, 0, 320, 180).data).filter((v, i) => i % 4 === 1);
  return {now, old, rebuilt, wash: far.reduce((a, v) => a + v, 0) / far.length};""")
    assert isinstance(res, dict), res
    assert res["rebuilt"], "the 0.3.0 floor could not be rebuilt: the ground's pool patch changed"
    now = {k: np.array(v, float).reshape(180, 320) for k, v in res["now"].items()}
    old = {k: np.array(v, float).reshape(180, 320) for k, v in res["old"].items()}
    floor = np.abs(now["O"] - now["F"]) < 2                 # the subject covers none of it
    shadow = floor & (now["F"] - now["A"] > 4)              # and its cast shadow darkens it
    assert shadow.sum() > 200, "the rod casts a contact shadow on the floor in frame (%d px)" % shadow.sum()
    depth = lambda s: s["A"][shadow].mean() / s["F"][shadow].mean()   # the shadow / the same floor with no subject
    assert depth(now) < depth(old) - 0.15, "inside the pool the contact shadow is clearly deeper than 0.3.0's (%.2f vs %.2f)" % (depth(now), depth(old))
    gr = int(LOOK["palette"]["ground"]["hex"][3:5], 16)
    A = now["A"]
    near = ~floor | (now["F"] - now["A"] > 2)               # the subject and its shadow, grown by 4 px
    for _ in range(4):
        near = near | np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
    box = sum(np.roll(np.roll(A, i, 0), j, 1) for i in range(-2, 3) for j in range(-2, 3)) / 25   # 5 x 5 mean: the band, not one pixel
    clear = ~near
    clear[:2] = clear[-2:] = False; clear[:, :2] = clear[:, -2:] = False
    assert box[clear].min() >= 0.95 * res["wash"], "no dark ring where the pool hands over to the wash (%.1f vs the wash %.1f)" % (box[clear].min(), res["wash"])
    assert min(A[:4].mean(), A[:, :4].mean(), A[:, -4:].mean()) > 0.55 * gr, "the frame's top and edges hold the ground tone"
