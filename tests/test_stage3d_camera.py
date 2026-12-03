"""stage3d screen <-> world helpers and the camera path (assets/html/stage3d/src.js): a layout pixel of a device's
display maps to its world point (also on a page's FIRST frame, before any render updated the world matrices: the
probe_creative B fault), a region of a screen is framed exactly, a world point lands on the frame pixel it is drawn at,
a camera path is a smooth pure function of t through its keys, and Stage3D.rng is a seeded generator."""
import os
import re
import shutil
import sys

import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")


def _run(tmp_path, body, shot=None):
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#000">
<canvas id="c" width="960" height="540"></canvas><script src="stage3d.js"></script><script>
const V = (v) => [v.x, v.y, v.z];
window.filmReady = (async () => { %s })().then((r) => { window.__res = r; return 'ok'; }, (e) => 'ERR ' + e.message);
window.seek = () => {};
</script></body></html>""" % body)
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 960, 540)
        try:
            res = p.ev("window.__res")
            if shot:
                p.shot(str(tmp_path / shot), "png")
            return res
        finally:
            p.close()
    finally:
        srv.shutdown()


# a laptop inside a moved, turned group (nothing rendered yet: every world matrix is still the identity), its screen
# laid out as HTML at 1512 x 982 with a red box at (300, 200) 100 x 60
LAPTOP = """
  const st = Stage3D.create({canvas: document.getElementById('c'), background: '#000000'}); st.studio();
  const T = st.THREE, cv = document.createElement('canvas'); cv.width = 3024; cv.height = 1964;
  await Stage3D.screen(cv, '<div style="position:absolute;left:0;top:0;width:1512px;height:982px;background:#1040ff"></div>'
    + '<div style="position:absolute;left:300px;top:200px;width:100px;height:60px;background:#ff0000"></div>', {size: [1512, 982]});
  const rig = new T.Group(); rig.position.set(1.5, 0.3, -0.8); rig.rotation.y = -0.6; st.scene.add(rig);
  const lp = st.laptop(cv, {width: 3.13, open: 1.9}); rig.add(lp); lp.position.set(0.2, 0, 0.1); lp.rotation.y = 0.25;
  await st.ready(); lp.userData.refresh();
"""


@chrome
def test_a_screen_point_is_right_on_the_first_frame_and_a_framed_region_fills_the_frame(tmp_path):
    res = _run(tmp_path, LAPTOP + """
      const fresh = st.screenPoint(lp, 350, 230);                             // before any render
      const pose = st.frameRegion(lp, {x: 300, y: 200, w: 100, h: 60}, {fill: 0.5, fov: 30});
      st.toScreen([0, 0, 0], pose); const q0 = st.quad(lp);                   // the camera aimed, still nothing rendered
      st.render(pose);
      const after = st.screenPoint(lp, 350, 230), q1 = st.quad(lp), c00 = st.screenPoint(lp, 0, 0), c10 = st.screenPoint(lp, 1512, 0);
      const dir = new T.Vector3(...pose.pos).sub(new T.Vector3(...pose.look)).normalize();
      return {fresh: V(fresh.pos), after: V(after.pos), n: V(after.normal), dir: V(dir), px: after.px, size: after.size,
              width: c10.pos.distanceTo(c00.pos), dispW: lp.userData.display.w, q0, q1,
              centre: st.toScreen(after.pos), up: V(after.up), right: V(after.right)};""", shot="s.png")
    assert isinstance(res, dict), res
    assert max(abs(a - b) for a, b in zip(res["fresh"], res["after"])) < 1e-6, \
        "a screen point read before the first render is not where it is after it: %s vs %s" % (res["fresh"], res["after"])
    assert max(abs(a - b) for p, q in zip(res["q0"], res["q1"]) for a, b in zip(p, q)) < 1e-3, "quad() on the first frame"
    assert res["size"] == [1512, 982]
    assert abs(res["width"] - res["dispW"]) < 1e-6 and abs(res["px"] - res["dispW"] / 1512) < 1e-9
    assert sum(a * b for a, b in zip(res["n"], res["dir"])) > 0.9999, "the camera looks square onto the screen"
    assert abs(sum(a * b for a, b in zip(res["up"], res["right"]))) < 1e-6
    assert abs(res["centre"][0] - 480) < 0.5 and abs(res["centre"][1] - 270) < 0.5 and res["centre"][2] > 0
    im = Image.open(tmp_path / "s.png").convert("RGB")
    assert im.getpixel((480, 270))[0] > 200 and im.getpixel((480, 270))[2] < 80, "the framed region (red) is in the middle"
    col = [y for y in range(540) if (lambda p: p[0] > 160 and p[2] < 110)(im.getpixel((480, y)))]
    assert abs(len(col) - 270) < 14, "a 100x60 region at fill 0.5 is half the frame tall (height-limited): %d px" % len(col)


@chrome
def test_screen_points_on_a_card_and_a_letterboxed_phone(tmp_path):
    res = _run(tmp_path, """
      const st = Stage3D.create({canvas: document.getElementById('c'), background: '#000000'}); st.studio();
      const cv = document.createElement('canvas'); cv.width = 800; cv.height = 400;
      await Stage3D.screen(cv, '<div style="width:400px;height:200px;background:#fff"></div>', {size: [400, 200]});
      const card = st.card(cv, {width: 2, x: 0.5, y: 1, rotY: 0.4});
      const wide = document.createElement('canvas'); wide.width = 1600; wide.height = 1000;
      const ph = st.phone(wide, {fit: 'contain', width: 1.6, x: -1.5, y: 1.2});
      await st.ready();
      st.render({pos: [0, 1.2, 6], look: [0, 1.1, 0], fov: 40});
      const tl = st.screenPoint(card, 0, 0), br = st.screenPoint(card, 400, 200), q = st.quad(card);
      const p0 = st.screenPoint(ph, 0, 0), p1 = st.screenPoint(ph, 1600, 1000), pc = st.screenPoint(ph, 800, 500);
      const inv = ph.matrixWorld.clone().invert(), l0 = p0.pos.clone().applyMatrix4(inv), l1 = p1.pos.clone().applyMatrix4(inv);
      let err = ''; try { st.screenPoint(st.scene, 0, 0); } catch (e) { err = e.message; }
      ph.userData.layout = [800, 500]; const half = st.screenPoint(ph, 800, 500);      // a hand-painted canvas at 2x
      if (half.pos.distanceTo(p1.pos) > 1e-9) return 'userData.layout is not the layout size';
      return {tl: st.toScreen(tl.pos), br: st.toScreen(br.pos), q, cardPx: tl.px, l0: V(l0), l1: V(l1), centre: V(pc.pos),
              phone: [ph.position.x, ph.position.y], disp: [ph.userData.display.w, ph.userData.display.h], err};""")
    assert isinstance(res, dict), res
    assert max(abs(a - b) for a, b in zip(res["tl"], res["q"][0])) < 1.5, (res["tl"], res["q"][0])
    assert max(abs(a - b) for a, b in zip(res["br"], res["q"][2])) < 1.5, (res["br"], res["q"][2])
    assert abs(res["cardPx"] - 2 / 400) < 1e-6
    # the wide picture spans the phone's display width, centred, its height a band in the middle (letterbox)
    w, h = res["disp"]
    assert abs((res["l1"][0] - res["l0"][0]) - w) < 1e-6
    band = res["l0"][1] - res["l1"][1]
    assert abs(band - w * 1000 / 1600) < 1e-3 * w and band < h      # the letterbox canvas is whole pixels
    assert abs(res["centre"][0] - res["phone"][0]) < 1e-6 and abs(res["centre"][1] - res["phone"][1]) < 1e-6
    assert "no display" in res["err"], res["err"]


@chrome
def test_a_camera_path_is_a_smooth_pure_function_through_its_keys(tmp_path):
    res = _run(tmp_path, """
      const st = Stage3D.create({canvas: document.getElementById('c')});
      const keys = [{t: 0, pos: [0, 1, 6], look: [0, 1, 0], fov: 40}, {t: 1.5, pos: [2, 1.5, 4], look: [0, 1, 0], fov: 32},
                    {t: 2, pos: [2.5, 1.2, 2], look: [0.5, 1, 0], fov: 26, stop: true},
                    {t: 4, pos: [0, 0.8, 1], look: [0, 0.8, 0], fov: 20, up: [0, 0, -1]}];
      const path = st.cameraPath(keys), at = (t) => path(t);
      const d = (a, b) => a.map((v, i) => v - b[i]), h = 1e-4;
      const vel = (t) => d(at(t + h).pos, at(t - h).pos).map((v) => v / (2 * h));
      const later = at(3.3), early = at(0.7), again = path(3.3);
      let err = ''; try { st.cameraPath([{t: 1, pos: [0, 0, 1], look: [0, 0, 0], fov: 30}, {t: 0.5, pos: [0, 0, 2], look: [0, 0, 0], fov: 30}]); } catch (e) { err = e.message; }
      return {keys: keys.map((k) => at(k.t)), before: at(-1), after: at(9), velKnotL: d(at(1.5).pos, at(1.5 - h).pos).map((v) => v / h),
              velKnotR: d(at(1.5 + h).pos, at(1.5).pos).map((v) => v / h), velStop: vel(2), velEnd: vel(4 - 2 * h), velStart: vel(2 * h),
              mid: at(1.0), later, again, upEnd: at(4).up, upMid: at(3).up, err,
              rng: [Array.from({length: 5}, Stage3D.rng(7)), Array.from({length: 5}, Stage3D.rng(7)), Array.from({length: 5}, Stage3D.rng(8))]};""")
    assert isinstance(res, dict), res
    keys = [([0, 1, 6], [0, 1, 0], 40), ([2, 1.5, 4], [0, 1, 0], 32), ([2.5, 1.2, 2], [0.5, 1, 0], 26), ([0, 0.8, 1], [0, 0.8, 0], 20)]
    for got, (pos, look, fov) in zip(res["keys"], keys):
        assert max(abs(a - b) for a, b in zip(got["pos"] + got["look"], pos + look)) < 1e-9 and abs(got["fov"] - fov) < 1e-9
    assert res["before"]["pos"] == [0, 1, 6] and res["after"]["pos"] == [0, 0.8, 1], "held outside the keys"
    assert max(abs(a - b) for a, b in zip(res["velKnotL"], res["velKnotR"])) < 0.01, "velocity continuous at a key"
    assert max(abs(v) for v in res["velStop"]) < 0.01, "a stop key is reached at rest"
    assert max(abs(v) for v in res["velStart"] + res["velEnd"]) < 0.01, "eased in and out at the ends"
    assert res["later"] == res["again"], "the same t gives the same pose, whatever was asked before"
    assert abs(sum(v * v for v in res["upMid"]) - 1) < 1e-9 and res["upEnd"] == [0, 0, -1]
    assert "in time order" in res["err"], res["err"]
    a, b, c = res["rng"]
    assert a == b and a != c and all(0 <= v < 1 for v in a + c) and len(set(a)) == 5


@chrome
def test_render_takes_the_up_of_a_pose_and_does_not_keep_it_for_the_next_frame(tmp_path):
    res = _run(tmp_path, """
      const st = Stage3D.create({canvas: document.getElementById('c')});
      st.render({pos: [0, 5, 0], look: [0, 0, 0], fov: 30, up: [0, 0, -1]}); const u1 = V(st.camera.up);
      st.render({pos: [0, 1, 5], look: [0, 1, 0], fov: 30}); const u2 = V(st.camera.up);
      return {u1, u2};""")
    assert res == {"u1": [0, 0, -1], "u2": [0, 1, 0]}, res


def test_the_stage_never_draws_on_math_random():
    for name in ("src.js", "devices.js", "screens.js", "finish.js"):
        s = open(os.path.join(ROOT, "assets", "html", "stage3d", name)).read()
        assert not re.search(r"Math\.random\s*\(", s), name
