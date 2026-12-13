"""blur_qa: a real picture held out of focus reads as a blurry original (the Airbnb film, 2026-11-25)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "blur_qa.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import blur_qa as bq  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None

PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c63f8cfc0f01f0005000201a5f2e6a90000000049454e44ae426082")


def test_runs_measure_how_long_each_picture_stays_blurred():
    s = [(0.0, [{"el": "#a", "blur": 3, "ok": None}]), (0.1, [{"el": "#a", "blur": 5, "ok": None}]),
         (0.2, []), (0.3, [{"el": "#a", "blur": 2, "ok": None}])]
    r = bq.runs(s)
    assert [(x["el"], x["from"], x["seconds"], x["max_blur"]) for x in r] == [("#a", 0.0, 0.2, 5), ("#a", 0.3, 0.1, 2)]


def test_a_short_whip_passes_a_held_blur_is_red_and_a_reason_declares_it():
    whip = {"el": "#w", "seconds": 0.4, "ok": None}
    held = {"el": "#h", "seconds": 1.2, "ok": None}
    meant = {"el": "#m", "seconds": 3.0, "ok": "a dream sequence: the memory is soft on purpose"}
    empty = {"el": "#e", "seconds": 3.0, "ok": " "}
    red, declared = bq.judge([whip, held, meant, empty])
    assert [r["el"] for r in red] == ["#h", "#e"] and [r["el"] for r in declared] == ["#m"]


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_on_a_page(tmp_path):
    (tmp_path / "p.png").write_bytes(PNG)
    (tmp_path / "timeline.json").write_text('{"duration": 2.0}')
    (tmp_path / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#fff">
<img id="held" src="p.png" style="position:absolute;left:0;top:0;width:300px;height:200px">
<div id="wrap" style="position:absolute;left:400px;top:0"><img id="whip" src="p.png" style="width:300px;height:200px"></div>
<div id="glow" style="position:absolute;left:0;top:300px;width:300px;height:100px;background:#f88;filter:blur(20px)"></div>
<script>window.seek = (t) => {
  document.getElementById('held').style.filter = t < 1.5 ? 'blur(4px)' : 'none';          // 1.5 s out of focus
  document.getElementById('wrap').style.filter = t > 1.0 && t < 1.3 ? 'blur(8px)' : 'none'; // a 0.3 s whip
};</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1, r.stdout + r.stderr
    j = json.loads(r.stdout)
    assert [x["el"] for x in j["red"]] == ["#held"], j      # the whip and the blurred glow (no picture) pass


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_motion_blur_on_a_fast_move_is_measured_not_red_and_a_slow_blurred_picture_still_is(tmp_path):
    (tmp_path / "p.png").write_bytes(PNG)
    (tmp_path / "timeline.json").write_text('{"duration": 2.0}')
    (tmp_path / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#fff">
<img id="fly" src="p.png" style="position:absolute;top:0;width:300px;height:200px">
<img id="creep" src="p.png" style="position:absolute;top:400px;width:300px;height:200px">
<script>window.seek = (t) => {
  const f = document.getElementById('fly'), c = document.getElementById('creep');
  f.style.left = (t * 900) + 'px'; f.style.filter = 'blur(10px)';     // 30 px a frame for 2 s, blurred 10 px: motion
  c.style.left = (t * 60) + 'px'; c.style.filter = 'blur(4px)';        // 2 px a frame, blurred 4 px: a held blur
};</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    j = json.loads(r.stdout)
    assert [x["el"] for x in j["red"]] == ["#creep"] and [x["el"] for x in j["motion"]] == ["#fly"], j


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_3d_stage_reports_its_own_blurred_pictures(tmp_path):
    from test_stage3d_blur import _page
    _page(tmp_path)
    (tmp_path / "timeline.json").write_text('{"duration": 2.2}')
    html = tmp_path / "film.html"
    # the near panel opts out of being held and creeps while the card flies (1-2 s): it is blurred, slowly: red
    html.write_text(html.read_text().replace("const q = new URLSearchParams(location.search)",
                                             "const q = new URLSearchParams('mb=1&sharp=0&move=0.3')"))
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    j = json.loads(r.stdout)
    assert r.returncode == 1 and [x["el"] for x in j["red"]] == ["stage:near"], j
    assert "stage:card" in [x["el"] for x in j["motion"]], j
    # held (the default), the same creep stays sharp and nothing is red; the flying card is still motion
    html.write_text(html.read_text().replace("mb=1&sharp=0&move=0.3", "mb=1&move=0.3"))
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    j = json.loads(r.stdout)
    assert r.returncode == 0 and not j["red"] and "stage:card" in [x["el"] for x in j["motion"]], j


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_blender_render_may_carry_its_blur_a_real_picture_still_may_not(tmp_path):
    """The astra trial (2026-12-13): CG shots blur and defocus on purpose. A Blender clip's frames and preview (the
    runner's run.json beside them) are not real pictures; the same blur on a photo stays red."""
    clip = tmp_path / "clips" / "shell"
    (clip / "rgba").mkdir(parents=True)
    (clip / "rgba" / "0001.png").write_bytes(PNG)
    (clip / "run.json").write_text('{"blender": "5.2.4", "frames": []}')
    (tmp_path / "photo.png").write_bytes(PNG)
    (tmp_path / "timeline.json").write_text('{"duration": 1.5}')
    (tmp_path / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#fff">
<img id="cg" src="clips/shell/rgba/0001.png" style="position:absolute;top:0;width:300px;height:200px;filter:blur(6px)">
<div id="cgbg" style="position:absolute;top:0;left:400px;width:300px;height:200px;filter:blur(6px);
  background-image:url('clips/shell/rgba/0001.png')"></div>
<img id="photo" src="photo.png" style="position:absolute;top:400px;width:300px;height:200px;filter:blur(6px)">
<script>window.seek = () => {};</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--json"], capture_output=True, text=True, timeout=300)
    j = json.loads(r.stdout)
    assert r.returncode == 1 and [x["el"] for x in j["red"]] == ["#photo"], j
    assert bq.cg_render(str(tmp_path), "/clips/shell.mp4") and not bq.cg_render(str(tmp_path), "/clips/rec/rec.mp4")
