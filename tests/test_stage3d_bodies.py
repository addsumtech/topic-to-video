"""Bodies meeting (stage3d bodies.js): a thing placed ON a turned surface by position alone cuts through it; mounted
(st.mount) it sits flush and follows the host as it turns; a screen sunk into the floor, and a body the page builds
itself, are judged too; a prop standing in front of a screen's words for half a second is a covering (the Claude film,
2026-12-04: the error card at its own angle on the turned terminal, the NEW badge that did not turn with Clawd)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "stage_contacts_qa.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None

PAGE = """<!doctype html><html><body style="margin:0;background:#000"><canvas id="c" width="960" height="540"></canvas>
<div id="lab" style="position:absolute;left:-200px;top:0;font:700 26px sans-serif;color:#fff">act</div>
<script src="stage3d.js"></script><script>
const lab = document.getElementById('lab');
const cv = (w, h, bg, ink) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d');
  g.fillStyle = bg; g.fillRect(0, 0, w, h); g.fillStyle = ink; g.font = 'bold 22px monospace';
  for (let y = 40; y < h; y += 34) g.fillText('$ npm test   ok 4 - rejects a form   ' + y, 16, y); return c; };
const st = Stage3D.create({canvas: document.getElementById('c'), toneMapping: 'neutral'}); st.studio({}); st.floor({});
const T = st.THREE;
const term = st.panel(cv(600, 300, '#111', '#eee'), {width: 2, depth: 0.06, bezel: 0, radius: 0.02, name: 'term', x: 0.3, y: 0.9, z: -0.5, rotY: -0.3});
const card = st.panel(cv(300, 140, '#fdeeee', '#a33'), {width: 0.6, depth: 0.03, bezel: 0, radius: 0.02, name: 'card', y: -50});
const badge = st.panel(cv(200, 90, '#d97757', '#fff'), {width: 0.3, depth: 0.02, bezel: 0, radius: 0.02, name: 'badge', y: -50});
// a body the page builds itself (not st.panel / st.inflate): a box mascot, and a prop
const bot = new T.Group(); bot.name = 'bot'; const body = new T.Mesh(new T.BoxGeometry(0.6, 0.5, 0.4), new T.MeshStandardMaterial({color: '#d77757'}));
body.position.y = 0.25; bot.add(body); bot.position.set(-50, 0, 0); st.scene.add(bot);
const prop = new T.Mesh(new T.BoxGeometry(0.5, 0.5, 0.5), new T.MeshStandardMaterial({color: '#888'})); prop.name = 'prop'; prop.position.set(-50, 0, 0); st.scene.add(prop);
// an instanced set (a type case's sorts), parked out of view; a picture with ink on its left and bare ground on its right
const sorts = new T.InstancedMesh(new T.BoxGeometry(0.4, 0.4, 0.4), new T.MeshStandardMaterial({color: '#5a5e66'}), 400); sorts.name = 'sorts';
for (let i = 0; i < 400; i++) sorts.setMatrixAt(i, new T.Matrix4().makeTranslation(-60 + (i %% 20) * 0.5, 0.2, -10 - Math.floor(i / 20) * 0.5)); st.scene.add(sorts);
const ink = document.createElement('canvas'); ink.width = 400; ink.height = 200; { const g = ink.getContext('2d'); g.fillStyle = '#f4f1ea'; g.fillRect(0, 0, 400, 200);
  g.fillStyle = '#222'; for (let y = 20; y < 180; y += 30) g.fillRect(20, y, 150, 18); }
const sign = st.panel(ink, {width: 1.6, depth: 0.03, bezel: 0, radius: 0.02, name: 'sign', y: -50});
const at = (x, y, z) => st.toScreen([x, y, z], {pos: [0, 1.2, 5], look: [0, 0.8, 0], fov: 40});
const put = (p) => { lab.style.left = (p[0] - 20) + 'px'; lab.style.top = (p[1] - 15) + 'px'; };
window.filmReady = st.ready().then(() => { %(setup)s; return 'ok'; });
window.seek = (t) => { %(pose)s; st.render({pos: [0, 1.2, 5], look: [0, 0.8, 0], fov: 40}); };
</script></body></html>"""

CASES = {
    # the film's bug: on the face by position, at its own angle
    "card_at_its_own_angle": ("", "card.position.copy(st.screenPoint(term, 300, 150).pos); card.rotation.set(-0.15, 0, 0)", {("crosses", "card", "term")}),
    "card_mounted": ("", "st.mount(card, term, {at: [300, 150]})", set()),
    "screen_sunk_into_the_floor": ("", "term.position.y = 0.35", {("crosses", "floor", "term")}),
    # the badge copies the bot's position, not its turn
    "badge_that_does_not_turn": ("", "bot.position.set(-1.3, 0, 0.5); bot.rotation.y = 0.6; badge.position.set(-1.3, 0.3, 0.71); badge.rotation.set(0, 0, 0)",
                                 {("crosses", "badge", "bot")}),
    # mounted once while the bot faces front; it turns afterwards and the badge goes with it
    "badge_mounted_follows_the_turn": ("bot.position.set(-1.3, 0, 0.5); st.mount(badge, bot, {face: '+z', at: [0.5, 0.5]})", "bot.rotation.y = 0.6", set()),
    "prop_in_front_of_the_words": ("", "prop.position.set(0.3, 1.0, 1.5)", {("covers", "prop", "term")}),
    # standing on the floor beside the screen: touching the floor is not crossing it, and the words are clear
    "prop_beside_on_the_floor": ("", "prop.position.set(-1.8, 0.25, 1.5)", set()),
    # a page label over the stage, drawn where the prop stands (the Claude film's "act" over Clawd's legs)
    "label_on_the_prop": ("", "prop.position.set(-1.8, 0.25, 1.5); lab.style.left = '118px'; lab.style.top = '352px'", {("label-on", "act", "prop")}),
    "label_beside_the_prop": ("", "prop.position.set(-1.8, 0.25, 1.5); lab.style.left = '400px'; lab.style.top = '470px'", set()),
    # one instance of an instanced set lifted out of the case, its label drawn over it (the LLM film's "霜" sort,
    # 2026-12-18): the instance is where its matrix puts it, and it is a body
    "label_on_a_moved_instance": ("", "sorts.setMatrixAt(7, new T.Matrix4().makeTranslation(-1.0, 0.6, 1.5)); sorts.instanceMatrix.needsUpdate = true;"
                                      "put(at(-1.0, 0.6, 1.5))", {("label-on", "act", "sorts #7")}),
    "label_beside_a_moved_instance": ("", "sorts.setMatrixAt(7, new T.Matrix4().makeTranslation(-1.0, 0.6, 1.5)); sorts.instanceMatrix.needsUpdate = true;"
                                          "put(at(0.8, 0.3, 1.5))", set()),
    # a picture may carry a label on its bare ground, not over what it shows
    "label_on_a_pictures_ink": ("", "sign.position.set(-0.6, 1.0, 1.0); put(at(-1.05, 1.0, 1.03))", {("label-on", "act", "sign")}),
    "label_on_a_pictures_ground": ("", "sign.position.set(-0.6, 1.0, 1.0); put(at(-0.05, 1.0, 1.03))", set()),
}


def _run(tmp_path, setup, pose):
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
    (tmp_path / "film.html").write_text(PAGE % {"setup": setup, "pose": pose})
    (tmp_path / "timeline.json").write_text('{"duration": 0.8}')
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    assert r.returncode in (0, 1), r.stdout + r.stderr
    return r.returncode, json.loads(r.stdout)["contacts"]


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
@pytest.mark.parametrize("case", sorted(CASES))
def test_bodies_meet_only_where_they_should(tmp_path, case):
    setup, pose, want = CASES[case]
    code, found = _run(tmp_path, setup, pose)
    got = {(c["kind"], *sorted((c["a"], c["b"]))) for c in found}
    want = {(k, *sorted((a, b))) for k, a, b in want}
    assert got == want, found
    assert code == (1 if want else 0)


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_moved_instance_is_drawn_not_culled(tmp_path):
    """three takes an InstancedMesh's bounds once, where its instances first stood: moved into view afterwards, they
    were culled with the mesh (the QR film's K2 limit line, 2026-12-18). The stage refits them before each frame."""
    import _filmpage as _fp
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
    (tmp_path / "film.html").write_text("""<!doctype html><html><body style="margin:0"><canvas id="c" width="320" height="180"></canvas>
<script src="stage3d.js"></script><script>
const st = Stage3D.create({canvas: document.getElementById('c'), toneMapping: 'neutral'}); const T = st.THREE;
const m = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshBasicMaterial({color: '#ff0000'}), 3); st.scene.add(m);
const park = () => { for (let i = 0; i < 3; i++) m.setMatrixAt(i, new T.Matrix4().makeTranslation(-80 - i, 0, 0)); m.instanceMatrix.needsUpdate = true; };
window.filmReady = st.ready().then(() => 'ok');
window.seek = (t) => { park(); if (t > 0) { m.setMatrixAt(1, new T.Matrix4().makeTranslation(0, 0, 0)); m.instanceMatrix.needsUpdate = true; }
  st.render({pos: [0, 0, 5], look: [0, 0, 0], fov: 40});
  const c = document.createElement('canvas'); c.width = 320; c.height = 180; const g = c.getContext('2d');
  g.drawImage(document.getElementById('c'), 0, 0); const p = g.getImageData(160, 90, 1, 1).data; return [p[0], p[1], p[2]]; };
</script></body></html>""")
    port, srv = _fp.serve(str(tmp_path))
    try:
        pg = _fp.FilmPage(port, "film.html", 320, 180)
        try:
            parked, moved = pg.ev("window.seek(0)"), pg.ev("window.seek(1)")
        finally:
            pg.close()
    finally:
        srv.shutdown()
    assert parked[0] < 128, parked          # nothing in view: the background
    assert moved[0] > 200 and moved[1] < 80, moved   # the moved instance, drawn
