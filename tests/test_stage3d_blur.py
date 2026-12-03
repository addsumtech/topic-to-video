"""The 3D stage's motion blur (st.motion + st.shoot, blur.js) and text-safe depth of field (st.finish({dof}), finish.js).
WHY: a fast launch drawn as a few sharp copies strobes (the probe_creative A prototype, 2026-12-03: 8 sub-frames
strobed, more during the burst gave clean streaks), and the user forbids blur on real pictures and small text (Airbnb
2026-11-25) — so the blur must adapt to the speed on screen, leave a held picture's pixels exactly as they were, cost
nothing when nothing moves fast, and the depth of field must never ghost a word (create({dof}) did: a few wide taps)."""
import os
import shutil
import sys

import numpy as np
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
pytestmark = pytest.mark.skipif(not CHROME, reason="Chrome not installed")
HTML = os.path.join(ROOT, "assets", "html")
W, H = 960, 540

# a screenshot with small text (drawn in the page), a card launched fast across the frame, a thin bright bar flying
# fast on its own, pillars far behind the focus; ?mb=1 motion blur, ?max= its cap, ?dof=1 depth of field,
# ?ok=<why> the far panel is a blur-ok background, ?sharp=0 the panel opts out of being held, ?move= the panel's speed
SCENE = """
const st = Stage3D.create({canvas: document.getElementById('c'), background: '#0b0d12', toneMapping: 'neutral'});
st.studio({env: 0.35}); st.floor({color: '#11141a'});
if (q.get('mb') === '1') st.motion(q.get('max') ? {max: +q.get('max')} : {});
st.finish(q.get('dof') === '1' ? {dof: {lens: 0.06, max: 12}} : {});
const shot = () => { const c = document.createElement('canvas'); c.width = 1024; c.height = 640; const g = c.getContext('2d');
  g.fillStyle = '#f6f7f9'; g.fillRect(0, 0, 1024, 640); g.fillStyle = '#2f6fed'; g.fillRect(0, 0, 1024, 60);
  g.fillStyle = '#1b1e26'; g.font = '20px sans-serif';
  for (let i = 0; i < 16; i++) g.fillText('Row ' + i + '  orders 1,2' + i + '  small text must stay crisp', 24, 100 + i * 32);
  return c; };
const near = st.panel(shot(), {width: 2.2, x: -1.4, y: 1.3, z: 0, rotY: 0.2, name: 'near'});
const far = st.panel(shot(), {width: 3.0, x: 2.6, y: 1.8, z: -8, rotY: -0.15, name: 'far'});
if (q.get('ok')) far.userData.blurOk = q.get('ok');
if (q.get('sharp') === '0') near.userData.sharp = false;
const pillars = []; for (let i = 0; i < 5; i++) { const m = new T.Mesh(new T.BoxGeometry(0.3, 3, 0.3), new T.MeshStandardMaterial({color: '#8090b0'}));
  m.position.set(-3 + i * 1.5, 1.5, -4 - i * 2); st.scene.add(m); pillars.push(m); }
const card = st.card(shot(), {width: 0.8, name: 'card'});
const bar = new T.Mesh(new T.BoxGeometry(0.02, 0.6, 0.02), new T.MeshBasicMaterial({color: new T.Color(3, 3, 3)}));
st.scene.add(bar);
window.filmReady = st.ready().then(() => 'ok', (e) => 'ERR ' + e.message);
const MOVE = +(q.get('move') || 0);
function pose(t) {
  const u = Math.min(1, Math.max(0, (t - 1) / 1));                       // the card: 1-2 s, fast, along the top
  card.position.set(4 - 7 * u, 2.9, 1); card.visible = t > 1 && t < 2;
  bar.position.set(-3 + 20 * (t - 3.4), 0.6, 2); bar.visible = t > 3.4 && t < 3.7;  // the bar: 20 m/s, near the lens
  near.position.x = -1.4 + MOVE * t;
  return {pos: [0.1 + 0.02 * t, 1.6, 6], look: [0, 1.4, 0], fov: 40, focus: 6.1};
}
window.seek = (t) => st.shoot(t, pose);
"""


def _page(d, script=SCENE):
    shutil.copy(os.path.join(HTML, "stage3d.js"), d / "stage3d.js")
    (d / "film.html").write_text("""<!doctype html><html><head><meta charset="utf-8"><meta name="film-size" content="%dx%d">
<style>html,body{margin:0;background:#000} canvas{position:absolute;left:0;top:0;width:%dpx;height:%dpx}</style></head>
<body><canvas id="c" width="%d" height="%d"></canvas><script src="stage3d.js"></script><script>
const q = new URLSearchParams(location.search), T = Stage3D.THREE;
%s
</script></body></html>""" % (W, H, W, H, W, H, script))


def _shoot(d, query, times, ev=None):
    """[(HxWx3 float array, ev result)] for film.html?<query> at the given times, in that order, one page."""
    port, srv = _fp.serve(str(d))
    out = []
    try:
        p = _fp.FilmPage(port, "film.html?" + query, W, H)
        try:
            for i, t in enumerate(times):
                p.seek(t)
                f = d / ("s_%s_%d.png" % (query.replace("=", "").replace("&", "_"), i))
                p.shot(str(f), "png")
                out.append((np.asarray(Image.open(f).convert("RGB")).astype(float), p.ev(ev) if ev else None))
        finally:
            p.close()
    finally:
        srv.shutdown()
    return out


def _edge(a):
    L = a @ [0.2126, 0.7152, 0.0722]
    g = np.hypot(np.abs(np.diff(L, axis=1))[:-1, :], np.abs(np.diff(L, axis=0))[:, :-1]).ravel()
    return np.sort(g)[-max(1, len(g) // 20):].mean()


NEAR = (slice(205, 330), slice(220, 420))     # inside the near panel's text (960x540 frame)
FAR = (slice(200, 262), slice(555, 700))      # inside the far panel's text


def test_a_held_picture_keeps_its_exact_pixels_while_a_card_flies_past_it(tmp_path):
    _page(tmp_path)
    (on, info), = _shoot(tmp_path, "mb=1", [1.5], "JSON.stringify(Stage3D.stages[0].motion())")
    (off, _), = _shoot(tmp_path, "mb=0", [1.5])
    import json
    info = json.loads(info)
    assert info["subframes"] > 5 and "near" in info["held"] and "far" in info["held"], info
    assert _edge(on[NEAR]) > 30, "the crop holds no text: the framing moved"
    for name, r in (("near", NEAR), ("far", FAR)):
        assert np.abs(on[r] - off[r]).max() == 0, "%s picture changed under motion blur" % name
    top = (slice(0, 120), slice(None))
    assert np.abs(on[top] - off[top]).max() > 60, "the card did not streak: the test proves nothing"


def test_nothing_fast_costs_one_subframe_and_the_frame_is_the_stage_without_blur(tmp_path):
    _page(tmp_path)
    (on, info), = _shoot(tmp_path, "mb=1", [0.5], "JSON.stringify(Stage3D.stages[0].motion())")
    (off, _), = _shoot(tmp_path, "mb=0", [0.5])
    import json
    assert json.loads(info)["subframes"] == 1
    assert np.abs(on - off).max() == 0


def test_a_fast_flight_streaks_smoothly_where_a_fixed_few_subframes_strobe(tmp_path):
    _page(tmp_path)
    (adapt, ia), = _shoot(tmp_path, "mb=1", [3.5], "JSON.stringify(Stage3D.stages[0].motion())")
    (few, _), = _shoot(tmp_path, "mb=1&max=5", [3.5])
    (sharp, _), = _shoot(tmp_path, "mb=0", [3.5])

    lum = lambda a: (a @ [0.2126, 0.7152, 0.0722])[:, :600]     # the lower left, clear of the floor's glare
    ys = 380 + np.where(lum(sharp)[380:520].max(1) > 200)[0]
    y = int(ys.mean())                                            # the middle of the sharp bar, under the near panel
    row = lambda a: lum(a)[y]

    def dips(p):  # inside the streak: how deep the profile falls between copies, as a share of its peak
        on = np.where(p > 0.5 * p.max())[0]
        core = p[on[0] + 3:on[-1] - 3]
        return 1 - core.min() / core.max()

    import json
    assert json.loads(ia)["subframes"] >= 15
    w_sharp = (row(sharp) > 0.5 * row(sharp).max()).sum()
    w_adapt = (row(adapt) > 0.5 * row(adapt).max()).sum()
    assert w_adapt > 4 * w_sharp, "no streak: %d px against the bar's %d" % (w_adapt, w_sharp)
    assert dips(row(few)) > 0.5, "five sub-frames did not strobe: the test proves nothing (%.2f)" % dips(row(few))
    assert dips(row(adapt)) < 0.25, "the adaptive streak still strobes: dips %.2f" % dips(row(adapt))


def test_motion_blur_is_a_pure_function_of_t(tmp_path):
    _page(tmp_path)
    a = [x for x, _ in _shoot(tmp_path, "mb=1&dof=1", [0.5, 1.5, 3.5])]
    b = [x for x, _ in _shoot(tmp_path, "mb=1&dof=1", [3.5, 1.5, 0.5])]
    for x, y in ((a[0], b[2]), (a[1], b[1]), (a[2], b[0])):
        assert np.abs(x - y).max() == 0


def test_depth_of_field_blurs_the_far_room_and_never_a_picture_or_its_text(tmp_path):
    _page(tmp_path)
    (on, _), = _shoot(tmp_path, "dof=1", [0.5])
    (off, _), = _shoot(tmp_path, "dof=0", [0.5])
    for name, r in (("near", NEAR), ("far", FAR)):
        assert _edge(off[r]) > 25, "%s: the crop holds no text" % name
        assert np.abs(on[r] - off[r]).max() <= 2, "%s panel's text changed under depth of field" % name
    # the pillars behind the focus go soft (their edges against the dark)
    room = (slice(120, 190), slice(230, 520))
    assert _edge(on[room]) < 0.6 * _edge(off[room]), "the far room is not blurred: %.1f -> %.1f" % (_edge(off[room]), _edge(on[room]))


def test_a_picture_that_says_why_may_blur_only_behind_the_focus(tmp_path):
    _page(tmp_path)
    (on, rep), = _shoot(tmp_path, "dof=1&ok=a%20far%20background%20screen", [0.5], "JSON.stringify(Stage3D.stages[0].blurs())")
    (off, _), = _shoot(tmp_path, "dof=0", [0.5])
    import json
    assert _edge(on[FAR]) < 0.6 * _edge(off[FAR]), "a blur-ok picture behind the focus stayed sharp"
    assert np.abs(on[NEAR] - off[NEAR]).max() <= 2
    far = [x for x in json.loads(rep) if x["el"] == "stage:far"][0]
    assert far["blur"] > 2 and far["ok"] == "a far background screen", far


def test_the_stage_reports_a_slow_picture_left_blurred_and_a_fast_one_as_motion(tmp_path):
    import json
    _page(tmp_path)
    # the near panel opts out of being held and creeps (~5 px a frame) while the card flies: a held blur
    (_, slow), = _shoot(tmp_path, "mb=1&sharp=0&move=0.3", [1.5], "JSON.stringify(Stage3D.stages[0].blurs())")
    near = [x for x in json.loads(slow) if x["el"] == "stage:near"][0]
    assert near["blur"] >= 1 and near["speed"] < 6, near
    card = [x for x in json.loads(slow) if x["el"] == "stage:card"][0]
    assert card["speed"] > 30 and card["blur"] > 10, card


def test_motion_and_dof_refuse_what_they_cannot_do(tmp_path):
    _page(tmp_path, """const errs = [];
const tries = [() => Stage3D.create({canvas: document.getElementById('c'), passes: 8}).motion({}),
  () => Stage3D.create({canvas: document.getElementById('c')}).motion({shuter: 90}),
  () => Stage3D.create({canvas: document.getElementById('c')}).finish({dof: {apperture: 1}}),
  () => Stage3D.create({canvas: document.getElementById('c'), dof: {aperture: 0.002}}).finish({dof: {}})];
for (const f of tries) { try { f(); errs.push('none'); } catch (e) { errs.push(e.message); } }
window.filmReady = Promise.resolve('ok'); window.__errs = errs; window.seek = () => {};""")
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "film.html", W, H)
        try:
            errs = p.ev("window.__errs")
        finally:
            p.close()
    finally:
        srv.shutdown()
    assert "not with passes" in errs[0] and "shuter is not an option" in errs[1], errs
    assert "apperture is not an option" in errs[2] and "drop create({dof})" in errs[3], errs
