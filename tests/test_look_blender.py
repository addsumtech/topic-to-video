"""The sci_viz Look's Blender preset (assets/looks/sci_viz/look_blender.py, generated from look.json).
WHY: a Cycles hero clip must match the page's Look: the same ground cyclorama under the subject, the same light rig and
HDRI, the same view transform and look, the same lens. This builds a rod and a camera in Blender, applies the preset
and checks what it set against look.json and rigs.json."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_blender_runner import BLENDER, needs_blender  # noqa: E402

LOOK = json.load(open(os.path.join(ROOT, "assets", "looks", "sci_viz", "look.json"), encoding="utf-8"))
RIGS = json.load(open(os.path.join(ROOT, "blender", "kit", "rigs.json")))["rigs"]


@needs_blender
def test_apply_look_builds_the_ground_rig_and_view(tmp_path):
    out = tmp_path / "o.json"
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                        os.path.join(ROOT, "tests", "fixtures", "blender", "look_apply.py"), "--", str(out)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    o = json.load(open(out))
    assert (o["view"], o["look"]) == ("AgX", LOOK["grade"]["look"]) and o["exposure"] == pytest.approx(0)
    assert len(o["lights"]) == len(RIGS[LOOK["light"]["rig"]]["lights"])
    assert any(LOOK["light"]["hdri"] in e for e in o["env"]), o["env"]
    assert o["ground_z"] == pytest.approx(o["rod_z"], abs=1e-6), "the subject stands on the ground"
    S = LOOK["ground"]["cyc_sizes"]["segments"]
    assert o["verts"] == (2 + S[0] + S[1]) * (S[2] + 1) and o["normal_z"] > 0.99, "the cyclorama, its floor facing up"
    assert o["specular"] == pytest.approx(LOOK["ground"]["specular"] * 0.5), "a flocked ground: no specular"
    assert o["spreads"] and all(0 < s < 3.1416 for s in o["spreads"]), "every soft box flagged to the subject"
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
           for v in (int(LOOK["ground"]["albedo"][i:i + 2], 16) / 255 for i in (1, 3, 5))]
    assert o["ground_color"] == pytest.approx(lin, abs=1e-5)
    assert (o["lens"], o["sensor"]) == (LOOK["lens"]["framings"]["medium"]["mm"], LOOK["lens"]["sensor_mm"][0])
