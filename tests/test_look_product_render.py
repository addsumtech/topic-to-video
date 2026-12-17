"""The Cinematic Product Look on the stage (look.js + product.js over stage3d.js), in headless Chrome.
WHY: a product film's finish must be the default: the product on a neutral sweep that renders at the Look's ground
colour round it, under the rig placed once; its reveal raises the light as a function of t; its exploded view, turntable
and lifted UI card are pure functions of t on the real renderer (same t, same pixels, in any order); a real screenshot's
element is cut out at its rect as a lit card that shows the screenshot's own pixels."""
import json
import os
import shutil
import subprocess
import sys

import pytest
from PIL import Image

from test_stage3d_render import _fp, needs_chrome  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "assets", "looks", "cinematic_product")
LOOK = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
RIGS = json.load(open(os.path.join(ROOT, "blender", "kit", "rigs.json")))["rigs"]


def _page(tmp_path, body, W=320, H=180, preset=None):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "hdri.py"), "get", LOOK["light"]["hdri"], str(tmp_path)],
                       capture_output=True, text=True)
    if r.returncode:
        pytest.skip("the Look's HDRI cannot be fetched here: " + r.stderr[-200:])
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
    for f in ("look.js", "product.js"):
        shutil.copy(os.path.join(D, f), tmp_path)
    if preset:   # the preset's page preset, as look.py install writes it
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import look
        R = look.resolve(LOOK, [preset])
        (tmp_path / "look.js").write_text(look.outputs(R)["look.js"])
        h = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "hdri.py"), "get", R["light"]["hdri"], str(tmp_path)],
                           capture_output=True, text=True)
        if h.returncode:
            pytest.skip("the preset's HDRI cannot be fetched here")
    # a stand-in "screenshot" (the tests' own picture): white page, a dark 120 x 20 bar at (40, 30) with radius 6
    im = Image.new("RGB", (604, 392), "white")
    im.paste((40, 40, 60), (80, 60, 320, 100))
    im.save(tmp_path / "shot.png")
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<canvas id="c" width="%d" height="%d"></canvas><script src="stage3d.js"></script><script src="look.js"></script><script src="product.js"></script><script>
const T = Stage3D.THREE, P = ProductKit, cv = document.getElementById('c');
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


PRODUCT = """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});
  const product = new T.Group(); product.name = 'product';
  const body = new T.Mesh(new T.BoxGeometry(0.14, 0.08, 0.04), Look.material('matte_plastic')); body.position.y = 0.04;
  const ring = new T.Mesh(new T.CylinderGeometry(0.025, 0.025, 0.03, 48), Look.material('anodized_aluminium'));
  ring.rotation.x = Math.PI / 2; ring.position.set(0, 0.04, 0.035);
  const cap = new T.Mesh(new T.CylinderGeometry(0.02, 0.02, 0.006, 48), Look.material('polished_metal'));
  cap.rotation.x = Math.PI / 2; cap.position.set(0, 0.04, 0.053);
  product.add(body, ring, cap); st.scene.add(product);
  const CAM = [0.32, 0.16, 0.42], LOOKAT = [0, 0.04, 0.01];
  const r = await Look.applyLook(st, {subject: product, cam: CAM});
  const light = P.light(st);
  const ex = P.explode([body, ring, cap], {axis: [0, 0, 1], anchor: body});
  await st.ready();
  const L = Look.camera('hero', {metresPerUnit: 1});
"""


@needs_chrome
def test_product_stands_on_the_sweep_at_the_looks_ground(tmp_path):
    res = _page(tmp_path, PRODUCT + """
  const g = st.scene.getObjectByName('look_ground'); g.geometry.computeBoundingBox();
  const rects = []; st.scene.traverse((o) => { if (o.isRectAreaLight) rects.push(o); });
  st.render({pos: CAM, look: LOOKAT, fov: L.fov});
  const c2 = document.createElement('canvas'); c2.width = cv.width; c2.height = cv.height; const g2 = c2.getContext('2d'); g2.drawImage(cv, 0, 0);
  const px = (x, y) => Array.from(g2.getImageData(x, y, 1, 1).data.slice(0, 3));
  return {rig: r.rig.name, rects: rects.length, groundY: g.geometry.boundingBox.min.y, low: r.box.min.y,
    floor: [px(40, 165), px(280, 165), px(160, 175)], bg: st.scene.background.getHexString()};""")
    assert isinstance(res, dict), res
    assert res["rig"] == "product_soft" and res["rects"] == len(RIGS["product_soft"]["lights"])
    assert res["groundY"] == pytest.approx(res["low"], abs=1e-6), "the product stands on the ground"
    g = [int(LOOK["palette"]["ground"]["hex"][i:i + 2], 16) for i in (1, 3, 5)]
    for p in res["floor"]:   # the lit sweep round the product renders near the Look's ground (ground.albedo's calibration)
        assert all(abs(a - b) <= 30 for a, b in zip(p, g)), (p, g)
        assert max(p) - min(p) <= 10, "a neutral sweep: %s" % p
    assert "#" + res["bg"] == LOOK["palette"]["ground"]["hex"]


@needs_chrome
def test_reveal_light_explode_and_spin_are_pure_functions_of_t(tmp_path):
    res = _page(tmp_path, PRODUCT + """
  const draw = (t) => {
    const c = P.moves.reveal(t, {pos: CAM, look: LOOKAT, fov: L.fov, by: 0.1, duration: 2, light: [0.1, 1]});
    light.set(c.light); ex.set(t, {start: 0.5, duration: 1, distance: 0.03, stagger: 0.1});
    product.rotation.y = P.moves.spin(t, {duration: 3, ramp: 0.2});
    st.render({pos: c.pos, look: c.look, fov: L.fov, lens: L.lens, focus: c.focus}); return cv.toDataURL(); };
  const mean = () => { const c2 = document.createElement('canvas'); c2.width = cv.width; c2.height = cv.height; const g = c2.getContext('2d');
    g.drawImage(cv, 0, 0); const d = g.getImageData(0, 0, c2.width, c2.height).data; let s = 0; for (let i = 0; i < d.length; i += 4) s += d[i + 1]; return s / (d.length / 4); };
  const a = draw(1.2); draw(2.9); draw(0); const dark = mean(); const b = draw(1.2); draw(2); const lit = mean();
  return {same: a === b, moved: a !== draw(1.25), dark, lit, ring: ring.position.z};""")
    assert isinstance(res, dict), res
    assert res["same"], "same t, same pixels, whatever was drawn before"
    assert res["moved"]
    assert res["lit"] > res["dark"] + 40, "the reveal raises the rig's light (%s -> %s)" % (res["dark"], res["lit"])


@needs_chrome
def test_a_real_screenshots_element_lifts_as_a_lit_card(tmp_path):
    res = _page(tmp_path, """
  const st = Stage3D.create({canvas: cv, width: 320, height: 180, ...Look.create, passes: 32, pixelRatio: 1});
  const img = new Image(); img.src = 'shot.png'; await img.decode();
  const scr = document.createElement('canvas'); scr.width = 3024; scr.height = 1964; scr.getContext('2d').drawImage(img, 0, 0, 3024, 1964);
  const lp = st.laptop(scr, {width: 0.3126}); lp.userData.layout = [302, 196];
  const mid = st.screenPoint(lp, 151, 98), CAM = mid.pos.clone().addScaledVector(mid.normal, 0.6).toArray();
  await Look.applyLook(st, {subject: lp, cam: CAM});
  const spec = P.screen('shot.png', [302, 196], {bar: {x: 40, y: 30, w: 120, h: 20, r: 6}});
  const [el] = await Stage3D.emit.elements(spec, [spec.sel('bar')], {scale: 4});
  const from = Stage3D.emit.fromScreen(st, lp, [el.rect], {depth: 0.002});
  const card = Stage3D.emit.card(st, el, {px: from.px, depth: 0.002});
  const end = mid.pos.clone().addScaledVector(mid.normal, 0.2);
  const sw = Stage3D.emit.swarm({objects: [card], from, to: [{pos: end, quat: from[0].quat, scale: 1}], start: 1, dur: 1, ease: P.ease});
  await st.ready();
  const d = el.canvas.getContext('2d').getImageData(0, 0, el.canvas.width, el.canvas.height).data;
  let dark = 0; for (let i = 0; i < d.length; i += 4) if (d[i] < 90) dark++;
  const draw = (t) => { sw.apply(t); st.render({pos: CAM, look: mid.pos.toArray(), fov: 30}); return [cv.toDataURL(), card.position.toArray()]; };
  const a = draw(1.5); draw(3); draw(0); const b = draw(1.5);
  return {rect: el.rect, darkShare: dark / (d.length / 4), w: el.canvas.width, same: a[0] === b[0], start: draw(0)[1], landed: draw(3)[1], end: end.toArray(),
    radii: el.radii};""")
    assert isinstance(res, dict), res
    assert res["rect"] == {"x": 40, "y": 30, "w": 120, "h": 20} and res["radii"][0] == 6
    assert res["darkShare"] > 0.9, "the card shows the screenshot's own pixels at that rect (the dark bar)"
    assert res["w"] == 480
    assert res["same"]
    assert res["landed"] == pytest.approx(res["end"], abs=1e-6)
    assert res["start"] != pytest.approx(res["end"], abs=1e-3)


@needs_chrome
@pytest.mark.parametrize("preset", [None, "low_key"])
def test_the_pool_hands_over_to_the_wash_without_a_dark_ring(tmp_path, preset):
    """WHY (0.3.1): inside the pool the floor has only its shadowed light x pool_gain and the wash shows only outside
    it; where the rig's flagged light ran out before the pool did, the hand-over drew a dark ring (low_key's pool
    [0.3, 1.6] fell to 0.05 x the wash). On the floor alone (the product hidden after the light is placed) no block of
    the frame falls under 0.95 x the wash level of the far cove."""
    res = _page(tmp_path, PRODUCT + """
  product.visible = false;
  st.render({pos: CAM, look: LOOKAT, fov: L.fov});
  const c2 = document.createElement('canvas'); c2.width = cv.width; c2.height = cv.height; const g2 = c2.getContext('2d'); g2.drawImage(cv, 0, 0);
  const d = g2.getImageData(0, 0, c2.width, c2.height).data, B = [], s = 4;
  for (let y = 0; y + s <= c2.height; y += s) { const row = []; for (let x = 0; x + s <= c2.width; x += s) { let t = 0;
    for (let j = 0; j < s; j++) for (let i = 0; i < s; i++) t += d[4 * ((y + j) * c2.width + x + i) + 1]; row.push(t / s / s); } B.push(row); }
  const top = B.slice(0, 3).flat().sort((a, b) => a - b), wash = top[top.length >> 1];
  const fl = B.flat(), i = fl.indexOf(Math.min(...fl));
  return {wash, low: fl[i], at: [(i % B[0].length) * s, Math.floor(i / B[0].length) * s], rows: B.map((r) => Math.round(Math.min(...r)))};""", preset=preset)
    assert isinstance(res, dict), res
    # 0.95 x the wash, but never finer than 1.5 green levels: on a near-black low-key ground (wash ~22) the output
    # dither alone moves a block by a level, which is not a ring (a ring measured 0.05-0.74 x the wash)
    assert res["low"] >= min(0.95 * res["wash"], res["wash"] - 1.5), "a dark ring where the pool hands over to the wash: %s" % res
