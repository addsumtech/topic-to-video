"""The sci_viz Look on the stage (look.js + sci.js over stage3d.js), in headless Chrome.
WHY: the baseline's 3D frames floated objects in a flat black void, changed the ground colour inside a sequence and
drew physics as flat strokes over lit objects. applyLook must give every film the same finish by default — the ground
sweep under the subject at its lowest point, the rig placed once with its HDRI and the probe, AgX — and the science
components must stay pure functions of t on the real renderer (same t, same pixels, in any order)."""
import json
import os
import shutil

import pytest

from test_stage3d_render import CHROME, _fp, needs_chrome  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "assets", "looks", "sci_viz")
LOOK = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
HD = os.path.join(os.path.expanduser("~"), ".topic-to-video", "assets", "polyhaven", LOOK["light"]["hdri"])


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
    signal: m.color.getHexString(), kind: m.userData.measured.kind, rough: m.roughness, same: a === b};""")
    assert isinstance(res, dict), res
    assert "AgX" in res["refused"], "a stage without the Look's tone mapping is refused"
    assert res["rig"] == LOOK["light"]["rig"] and res["rects"] == 3 and res["env"]
    assert res["groundY"] == pytest.approx(res["rodY"], abs=1e-5), "the subject stands on the ground"
    assert res["isGround"], "words may sit on the ground (stage_contacts_qa LABEL-ON skips it)"
    assert res["shadowed"] and res["cast"] and res["agx"] and res["exposure"] == LOOK["grade"]["exposure"]
    assert "#" + res["bg"] == LOOK["palette"]["ground"]["hex"], "one ground colour behind everything"
    assert "#" + res["signal"] == LOOK["palette"]["signal"]["hex"] and res["kind"] == "plastic_pc" and res["rough"] == 0.38
    assert res["same"]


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
