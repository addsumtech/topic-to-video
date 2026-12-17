"""The Cinematic Product Look's Blender preset (look_blender.py, generated from look.json; a preset's written by
look.py install). WHY: a Cycles hero clip of the product must match the page: the same sweep under the product's lowest
vertex, the same rig and HDRI (product_soft, or product_low_key under the low_key preset), the same view and lens, the
same measured roles. This builds a small product and a camera in Blender and checks what each preset set."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tests"), os.path.join(ROOT, "scripts")]
from test_blender_runner import BLENDER, needs_blender  # noqa: E402
import look  # noqa: E402

D = os.path.join(ROOT, "assets", "looks", "cinematic_product")
LOOK = json.load(open(os.path.join(D, "look.json"), encoding="utf-8"))
RIGS = json.load(open(os.path.join(ROOT, "blender", "kit", "rigs.json")))["rigs"]


def _lin(h):
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))]


@needs_blender
@pytest.mark.parametrize("preset", ["", "low_key"])
def test_apply_look_builds_the_sweep_rig_and_view(tmp_path, preset):
    L = look.resolve(LOOK, [preset] if preset else [])
    d = D
    if preset:   # the preset's Blender preset, as install writes it
        d = str(tmp_path / "look")
        os.makedirs(d)
        open(os.path.join(d, "look_blender.py"), "w").write(look.outputs(L)["look_blender.py"])
    out = tmp_path / "o.json"
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                        os.path.join(ROOT, "tests", "fixtures", "blender", "look_apply_product.py"), "--", d, str(out)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    o = json.load(open(out))
    assert o["preset"] == preset
    assert (o["view"], o["look"]) == ("AgX", L["grade"]["look"])
    assert len(o["lights"]) == len(RIGS[L["light"]["rig"]]["lights"])
    assert any(L["light"]["hdri"] in e for e in o["env"]), o["env"]
    assert o["ground_z"] == pytest.approx(o["low_z"], abs=1e-6), "the product stands on the sweep"
    # 0.3.1: inside the pool the floor's light is x pool_gain (Cycles: the floor's albedo x G)
    assert o["ground_color"] == pytest.approx([v * L["ground"]["pool_gain"] for v in _lin(L["ground"]["albedo"])], abs=1e-5)
    assert (o["lens"], o["sensor"]) == (L["lens"]["framings"]["hero"]["mm"], L["formats"]["16:9"]["sensor_mm"][0])
    assert o["roles"] == ["matte_plastic", "anodized_aluminium"]
