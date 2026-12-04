"""A press lands ON its control (UIKit.pointer over a screenshot on the stage): a press on bare ground is CLICK-MISS, a
press on the button is fine, and a pointer drawn without UIKit.pointer is POINTER-UNCHECKED (the Claude film's clicks
were typed 63 px above the + and 180 px left of the send button and pressed on white, 2026-12-04)."""
import json
import os
import shutil
import subprocess
import sys

import pytest
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "stage_contacts_qa.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None

PAGE = """<!doctype html><html><body style="margin:0;background:#000">
<div id="stage" style="position:relative;width:960px;height:540px"><canvas id="c" width="960" height="540"></canvas>
<div id="ov" style="position:absolute;inset:0;overflow:hidden"></div></div>
<script src="stage3d.js"></script><script src="uikit.js"></script><script>
const st = Stage3D.create({canvas: document.getElementById('c'), toneMapping: 'neutral'}); st.studio({});
const comp = st.panel('composer.png', {width: 3.2, depth: 0.04, bezel: 0, radius: 0.02, name: 'composer', y: 0.8});
let cur = null; const ov = document.getElementById('ov');
window.filmReady = Promise.all([st.ready(), UIKit.cursors('cursors/').then((c) => { cur = c; })]).then(() => 'ok');
window.seek = (t) => { st.render({pos: [0, 0.8, 4], look: [0, 0.8, 0], fov: 40}); ov.innerHTML = '';
  const p = st.toScreen(st.screenPoint(comp, %(at)s).pos); %(draw)s };
</script></body></html>"""

CASES = {
    "press_on_the_send_button": ("[1283, 455]", "UIKit.pointer(ov, cur, 'pointinghand', p, {press: true})", set()),
    "press_above_it_on_white": ("[1103, 392]", "UIKit.pointer(ov, cur, 'pointinghand', p, {press: true})", {"click-miss"}),
    "hover_above_it_is_not_a_press": ("[1103, 392]", "UIKit.pointer(ov, cur, 'pointinghand', p)", set()),
    "a_pointer_the_page_draws_itself": ("[1283, 455]", "const im = document.createElement('img'); im.src = 'cursors/pointinghand.png'; im.style.cssText = 'position:absolute;left:' + p[0] + 'px;top:' + p[1] + 'px'; ov.appendChild(im)",
                                         {"pointer-unchecked"}),
}


def _film(d, at, draw):
    for f in ("stage3d.js", "uikit.js"):
        shutil.copy(os.path.join(ROOT, "assets", "html", f), d)
    im = Image.new("RGB", (1344, 518), (255, 255, 255))
    g = ImageDraw.Draw(im)
    g.text((40, 330), "Turn this into a dashboard I can filter by month.", fill=(40, 40, 40))
    g.line((47, 455, 72, 455), fill=(60, 60, 60), width=3); g.line((59, 443, 59, 468), fill=(60, 60, 60), width=3)   # the +
    g.rounded_rectangle((1256, 428, 1311, 483), 10, fill=(201, 100, 66))                                           # send
    im.save(d / "composer.png")
    (d / "cursors").mkdir()
    kinds = ("arrow", "pointinghand", "ibeam", "openhand", "closedhand")
    for k in kinds:
        Image.new("RGBA", (64, 64), (0, 0, 0, 255)).save(d / "cursors" / ("%s.png" % k))
    (d / "cursors" / "cursors.json").write_text(json.dumps({k: {"size": [32, 32], "hot": [12, 8]} for k in kinds}))
    (d / "film.html").write_text(PAGE % {"at": at[1:-1], "draw": draw})
    (d / "timeline.json").write_text('{"duration": 0.3}')


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
@pytest.mark.parametrize("case", sorted(CASES))
def test_a_press_lands_on_its_control(tmp_path, case):
    at, draw, want = CASES[case]
    _film(tmp_path, at, draw)
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    assert r.returncode in (0, 1), r.stdout + r.stderr
    got = {c["kind"] for c in json.loads(r.stdout)["contacts"]}
    assert got == want, r.stdout


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
@pytest.mark.parametrize("click,want,draw", [
    (0.45, set(), "UIKit.pointer(ov, cur, 'pointinghand', p, {press: t >= 0.4 && t < 0.5})"),
    (0.15, {"click-unseen"}, "UIKit.pointer(ov, cur, 'pointinghand', p, {press: t >= 0.4 && t < 0.5})"),
    # a drag's drop: the closed hand is the button held down, its click heard as the tile lands
    (0.45, set(), "UIKit.pointer(ov, cur, t < 0.5 ? 'closedhand' : 'openhand', p)")])
def test_every_click_heard_lands_on_a_press_seen(tmp_path, click, want, draw):
    """The Claude film's click at 36.2 s sounded while the pointer was a button's width from the send button: a click
    in the sound cues (audio/*.cues.json, beside sfx.py's track) needs a press on screen within two frames."""
    _film(tmp_path, "[1283, 455]", draw)
    (tmp_path / "timeline.json").write_text('{"duration": 0.8}')
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "sfx.cues.json").write_text(json.dumps([{"t": click, "cue": "click", "gain": 0.6}]))
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    assert r.returncode in (0, 1), r.stdout + r.stderr
    assert {c["kind"] for c in json.loads(r.stdout)["contacts"]} == want, r.stdout


def test_sfx_keeps_the_cues_beside_its_track(tmp_path):
    cues = tmp_path / "cues.json"
    cues.write_text(json.dumps([{"t": 0.2, "cue": "click", "gain": 0.6}]))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "sfx.py"), "--cues", str(cues), "--seconds", "1",
                        "--out", str(tmp_path / "sfx.wav")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((tmp_path / "sfx.cues.json").read_text()) == [{"t": 0.2, "cue": "click", "gain": 0.6}]
