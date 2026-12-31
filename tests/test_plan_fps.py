"""A film runs at its plan's frame rate: the page checks turned frames into seconds with a fixed 30, so on the 24 fps
heartbeat film (2026-12-23) they stopped looking at 77.8 s of 97.2 and said OK."""
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None

PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c63f8cfc0f01f0005000201a5f2e6a90000000049454e44ae426082")


def test_the_plan_wins_then_the_timeline_then_thirty(tmp_path):
    assert _c.plan_fps(str(tmp_path)) == 30
    (tmp_path / "timeline.json").write_text('{"fps": 25, "duration": 2}')
    assert _c.plan_fps(str(tmp_path)) == 25
    (tmp_path / "_plan.json").write_text('{"fps": 24}')
    assert _c.plan_fps(str(tmp_path)) == 24


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_check_sees_the_last_seconds_of_a_24_fps_film(tmp_path):
    (tmp_path / "p.png").write_bytes(PNG)
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 24, "frames": 120}))   # 5 s; at 30: 4
    (tmp_path / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#fff">
<img id="late" src="p.png" style="position:absolute;left:0;top:0;width:300px;height:200px">
<script>window.seek = (t) => { document.getElementById('late').style.filter = t >= 4.2 ? 'blur(4px)' : 'none'; };</script>
</body></html>""")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "blur_qa.py"), str(tmp_path), "--json"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and [x["el"] for x in json.loads(r.stdout)["red"]] == ["#late"], r.stdout + r.stderr


# a count of frames over a fixed 30; `fps / 30` is one rate over another, not a time
FIXED_THIRTY = re.compile(r"(?<!\bfps )/ 30(\.0)?\b(?! *\*)|film_frames_count\(\w+, 30\)")


@pytest.mark.parametrize("line, caught", [("sec = n / 30.0", True), ("t = frame / 30", True), ("film_frames_count(d, 30)", True),
                                          ("math.log2(fps / 30.0)", False), ("n / 30 * fps", False)])
def test_the_fixed_thirty_rule_knows_a_time_from_a_ratio_of_rates(line, caught):
    assert bool(FIXED_THIRTY.search(line)) is caught


def test_no_film_check_turns_frames_into_seconds_with_a_fixed_thirty():
    src = open(os.path.join(ROOT, "scripts", "film_qc.py"), encoding="utf-8").read()
    names = set(re.findall(r'"([a-z_]+\.py)"', src)) | {"film_deliver.py", "film_frames.py"}
    bad = [n for n in sorted(names) if FIXED_THIRTY.search(open(os.path.join(ROOT, "scripts", n), encoding="utf-8").read())]
    assert not bad, bad
