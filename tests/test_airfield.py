"""blender/kit/airfield.py: the runway layout holds the standard's numbers (EASA CS-ADR-DSN / ICAO Annex 14), the beam
and unit conversions are right, and inside Blender the lens shader's beam matches `beam_weight` on a tiny CPU render."""
import math
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from blender.kit import airfield as af  # noqa: E402
from test_blender_runner import BLENDER, needs_blender  # noqa: E402


@pytest.fixture(scope="module")
def rw():
    return af.runway_layout(45.0, 3000.0, "II")


def _paint(rw, kind):
    return [p for p in rw["paint"] if p[0] == kind]


def _lights(rw, kind):
    return [li for li in rw["lights"] if li["kind"] == kind]


def test_threshold_stripes_fit_the_width():
    for width in (18, 23, 30, 45, 60):
        xs, a = af.threshold_stripes(width)
        assert len(xs) == af.PAINT["threshold_stripes"][width]
        outer = max(xs) + a / 2
        assert outer <= min(width / 2 - 3.0, 27.0) + 1e-9          # 3 m clear of the edge [L.535(b)(2)]
        assert a <= 1.8 + 1e-9
        gaps = np.diff(sorted(xs)) - a
        mid = len(xs) // 2 - 1
        assert np.allclose(np.delete(gaps, mid), a) and math.isclose(gaps[mid], 2 * a)   # double gap at the CL
    with pytest.raises(ValueError):
        af.threshold_stripes(40)


def test_centreline_stripes(rw):
    cl = sorted(_paint(rw, "centreline"), key=lambda p: p[2])
    assert len(cl) > 50
    assert all(p[3] == 0.9 and p[4] == 30.0 and p[1] == 0.0 for p in cl)    # CAT II: 0.9 m wide [L.530(c)]
    gaps = np.diff([p[2] for p in cl]) - 30.0
    assert np.allclose(gaps, 20.0)                                          # 30 m + 20 m = 50 m
    assert af.runway_layout(45.0, 3000.0, "I")["paint"][-1][3] == 0.45


def test_side_stripes_on_the_edge(rw):
    sides = _paint(rw, "side")
    assert len(sides) == 2 and all(math.isclose(abs(p[1]) + p[3] / 2, 22.5) for p in sides)


def test_aiming_point_and_tdz(rw):
    aim = [p for p in _paint(rw, "aiming") if p[2] < 1500]
    assert len(aim) == 2 and all(math.isclose(p[2] - p[4] / 2, 400.0) for p in aim)
    assert math.isclose(min(abs(p[1]) - p[3] / 2 for p in aim), 9.0)      # inner sides 18 m apart
    tdz = sorted({p[2] - p[4] / 2 for p in _paint(rw, "tdz") if p[2] < 1500})
    assert tdz == [150.0, 300.0, 600.0, 750.0, 900.0]                      # the 450 m pair is the aiming point's


def test_edge_lights(rw):
    e = _lights(rw, "edge")
    ys = sorted({li["y"] for li in e})
    assert max(np.diff(ys)) <= 60.0 + 1e-9 and ys[0] == 0.0 and ys[-1] == 3000.0
    assert all(22.5 < abs(li["x"]) <= 25.5 and li["elevated"] for li in e)
    for li in e:
        for d, tint, cd, toe in li["beams"]:
            left = 3000.0 - li["y"] if d > 0 else li["y"]
            assert tint == ("yellow" if left < 600.0 else "white"), (li["y"], d, tint)
            assert cd == (4000.0 if tint == "yellow" else 10000.0)
            assert (toe > 0) == (li["x"] > 0)                               # toed in toward the centreline


def test_centreline_light_colour_code(rw):
    c = _lights(rw, "centreline")
    assert max(np.diff(sorted(li["y"] for li in c))) <= 15.0 + 1e-9
    seen = {}
    for li in c:
        d, tint, _, _ = li["beams"][0]
        left = 3000.0 - li["y"]
        zone = "red" if left < 300 else "alt" if left < 900 else "white"
        seen.setdefault(zone, set()).add(tint)
    assert seen == {"white": {"white"}, "alt": {"red", "white"}, "red": {"red"}}


def test_tdz_and_threshold_lights(rw):
    t = [li for li in _lights(rw, "tdz") if li["y"] < 1500]
    assert max(li["y"] for li in t) <= 900.0 and len({li["y"] for li in t}) == 30
    assert all(li["beams"][0][0] == 1 for li in t)                         # unidirectional, toward the approach
    th = [li for li in _lights(rw, "threshold") if li["y"] == 0.0]
    assert max(np.diff(sorted(li["x"] for li in th))) <= 3.0 + 1e-9
    assert all({b[1] for b in li["beams"]} == {"green", "red"} for li in th)


def test_beam_weight_and_axis():
    ax = af.beam_axis(1, 0.0)
    assert ax[1] < 0 and math.isclose(np.linalg.norm(ax), 1.0)
    assert math.isclose(af.beam_weight(ax, ax)[0], 1.0)
    h = math.radians(af.LIGHTS["beam_h"])
    side = af.beam_axis(1, -af.LIGHTS["beam_h"])                           # beam_h off-axis horizontally
    assert math.isclose(af.beam_weight(side, ax)[0], math.exp(-1), rel_tol=1e-6)
    assert af.beam_weight(-ax, ax)[0] == af.LIGHTS["spill"]                # behind: the spill floor
    assert af.beam_axis(1, 3.5)[0] < 0 < af.beam_axis(1, -3.5)[0]
    assert h > 0


def test_units():
    s = af.emission_strength(10000.0, math.pi * 0.09 ** 2)
    assert math.isclose(s / math.pi * math.pi * 0.09 ** 2 * af.LM_PER_W, 10000.0)
    assert math.isclose(af.spot_power(683.0) / (4 * math.pi), 1.0)
    warm, cool = af._blackbody_rgb(2850), af._blackbody_rgb(6500)
    assert warm[0] == 1.0 and warm[2] < 0.35 and min(cool) > 0.85
    with pytest.raises(ValueError):
        af.emission_strength(1.0, 0.0)
    with pytest.raises(ValueError):
        af.runway_layout(45.0, 500.0)


def test_taxiway_lights():
    t = af.taxiway_lights(-180.0, 0.0, 1000.0)
    e = [li for li in t if li["kind"] == "taxi_edge"]
    c = [li for li in t if li["kind"] == "taxi_cl"]
    assert max(np.diff(sorted({li["y"] for li in e}))) <= 60 and max(np.diff(sorted(li["y"] for li in c))) <= 30
    assert {li["beams"][0][1] for li in e} == {"blue"} and {li["beams"][0][1] for li in c} == {"green"}


RENDER = r'''
import sys, math, bpy
import numpy as np
sys.path.insert(0, %r)
from blender.kit import airfield as af
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 16; sc.cycles.use_denoising = False
sc.render.resolution_x = sc.render.resolution_y = 64
sc.world = bpy.data.worlds.new("w"); sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)
sc.view_settings.view_transform = "Standard"; sc.render.image_settings.file_format = "OPEN_EXR"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.3
li = dict(kind="tdz", x=0.0, y=0.0, z=0.0, elevated=False, beams=[(1, "white", 5000.0, 0.0)])
af.build_lights(sc.collection, [li], jitter=0.0)
ax = af.beam_axis(1, 0.0)
def shot(view):
    v = np.asarray(view, float); v /= np.linalg.norm(v)
    cam.location = tuple(v * 5.0 + [0, 0, 0.01])
    from mathutils import Vector
    cam.rotation_euler = Vector(tuple(-v)).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = %r + "/b.exr"; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath, check_existing=False)
    return float(np.array(im.pixels[:]).reshape(-1, 4)[:, :3].max())
on = shot(ax)
off = shot(af.beam_axis(1, -af.LIGHTS["beam_h"]))
ratio = off / on
print("BEAM", on, off, ratio)
assert abs(ratio - math.exp(-1)) < 0.06, ratio
print("AIRFIELD-OK")
'''


@needs_blender
def test_lens_shader_follows_the_beam(tmp_path):
    """The lens seen on its beam axis and beam_h off it: the rendered peak falls by exp(-1), as beam_weight says."""
    f = tmp_path / "r.py"
    f.write_text(RENDER % (ROOT, str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "AIRFIELD-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]


def _on_pavement_and_apart(lay):
    """Every mark on the pavement, no two marks overlapping."""
    half, n = lay["width"] / 2, lay["length"]
    boxes = [(k, cx - w / 2, cx + w / 2, cy - l / 2, cy + l / 2) for k, cx, cy, w, l in lay["paint"]]
    off = [b for b in boxes if b[1] < -half - 1e-6 or b[2] > half + 1e-6 or b[3] < -1e-6 or b[4] > n + 1e-6]
    over = [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
            if a[0] != "side" and b[0] != "side"
            and a[1] < b[2] - 1e-6 and b[1] < a[2] - 1e-6 and a[3] < b[4] - 1e-6 and b[3] < a[4] - 1e-6]
    return off, over


def test_runway_layout_holds_only_where_its_clauses_do():
    # audit 2026-12-18: 18-29 m wide put aiming / TDZ paint off the pavement; 800-1100 m put TDZ paint past both
    # ends; cat I got 360 TDZ lights. Table L-1's numbers here are its LDA >= 2400 m column.
    for w, n in ((18, 800), (23, 1200), (30, 800), (45, 1500), (30, 3000), (60, 2399)):
        with pytest.raises(ValueError, match=r"L\.540"):
            af.runway_layout(w, n, "I")
    for w, n, cat in ((45, 3000, "II"), (60, 4000, "III"), (45, 2400, "I")):
        lay = af.runway_layout(w, n, cat)
        off, over = _on_pavement_and_apart(lay)
        assert not off and not over, (w, n, cat, off[:3], over[:3])
    # touchdown zone lights are for a CAT II or III runway only [M.695(a)]
    assert not [li for li in af.runway_layout(45, 3000, "I")["lights"] if li["kind"] == "tdz"]
    assert not [li for li in af.runway_layout(45, 3000, "NPA")["lights"] if li["kind"] == "tdz"]
    assert [li for li in af.runway_layout(45, 3000, "III")["lights"] if li["kind"] == "tdz"]
