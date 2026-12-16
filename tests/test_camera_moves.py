"""Camera moves (blender/kit/moves.py = assets/html/stage3d/moves.js, Stage3D.moves). WHY: every film hand-wrote its
camera pose(t); one move must give the same pose in Cycles and on the page, move like a dolly (at rest at both ends, no
speed corner: a corner makes text and pictures step on screen) and be a pure function of t. These pin: Python and the
page's JS (run in node) agree at sample times; the ease has zero velocity and acceleration at both ends and no
velocity jump; each move does what it says geometrically; and Blender's aim() gives the camera the pose's vertical fov."""
import json
import math
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from blender.kit import moves  # noqa: E402
from test_blender_runner import BLENDER, needs_blender  # noqa: E402

NODE = shutil.which("node")
BASE = dict(pos=[0.4, 1.2, 3.0], look=[0.1, 0.5, 0.0], fov=30.0, duration=2.0, start=0.5)
SPECS = {"orbit": dict(BASE, degrees=70), "push_in": dict(BASE, by=1.1), "truck": dict(BASE, by=-0.8),
         "crane": dict(BASE, rise=0.9), "reveal": dict(BASE, by=0.6)}
TIMES = [-1.0, 0.5, 0.6, 0.9, 1.25, 1.5, 1.9, 2.3, 2.5, 4.0]


def _py(name, t, up=(0.0, 1.0, 0.0)):
    return getattr(moves, name)(t, **dict(SPECS[name], up=list(up)))


@pytest.mark.skipif(not NODE, reason="no node")
def test_python_and_the_page_give_the_same_pose():
    js = """import * as M from %s;
      const specs = %s, times = %s, out = {};
      for (const [n, s] of Object.entries(specs)) out[n] = times.map((t) => M[n](t, s));
      out.rack = times.map((t) => M.rack_focus(t, {focus: 1.2, to: 3.4, duration: 1, start: 1}));
      console.log(JSON.stringify(out));""" % (json.dumps(os.path.join(ROOT, "assets", "html", "stage3d", "moves.js")),
                                             json.dumps(SPECS), json.dumps(TIMES))
    r = subprocess.run([NODE, "--no-warnings", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    worst = 0.0
    for name in SPECS:                          # the page's default up is [0, 1, 0]: Python is given the same
        for t, J in zip(TIMES, got[name]):
            P = _py(name, t)
            for k in ("pos", "look"):
                worst = max(worst, max(abs(a - b) for a, b in zip(J[k], P[k])))
            assert J["fov"] == P["fov"] and J["focus"] == pytest.approx(P["focus"], abs=1e-12)
    assert worst < 1e-12, worst
    assert got["rack"] == pytest.approx([moves.rack_focus(t, focus=1.2, to=3.4, duration=1, start=1) for t in TIMES],
                                        abs=1e-12)


def test_the_ease_starts_and_stops_at_rest_with_no_speed_corner():
    e, h = moves.ease, 1e-4
    v = lambda u: (e(u + h) - e(u - h)) / (2 * h)  # noqa: E731
    acc = lambda u: (e(u + h) - 2 * e(u) + e(u - h)) / h ** 2  # noqa: E731
    assert e(0) == 0 and e(1) == 1 and e(-3) == 0 and e(7) == 1 and e(0.5) == pytest.approx(0.5)
    assert abs(v(0)) < 1e-6 and abs(v(1)) < 1e-6, "at rest at both ends"
    assert abs(acc(h)) < 1e-2 and abs(acc(1 - h)) < 1e-2, "no jolt: the acceleration is zero there too"
    us = [i / 2000 for i in range(-20, 2021)]
    vs = [v(u) for u in us]
    assert max(abs(a - b) for a, b in zip(vs, vs[1:])) < 0.01, "no velocity jump anywhere"
    assert max(vs) == pytest.approx(1.875, abs=1e-6), "one smooth hump (the quintic's peak 15/8)"
    assert all(b >= a - 1e-15 for a, b in zip([e(u) for u in us], [e(u) for u in us[1:]])), "never backs up"


@pytest.mark.parametrize("name", sorted(SPECS))
def test_each_move_is_at_rest_at_its_ends_held_outside_and_pure(name):
    s, h = SPECS[name], 1e-5
    t0, t1 = s["start"], s["start"] + s["duration"]
    speed = lambda t: math.dist(_py(name, t + h)["pos"], _py(name, t - h)["pos"]) / (2 * h)  # noqa: E731
    assert speed(t0) < 1e-4 and speed(t1) < 1e-4
    assert _py(name, t0 - 5) == _py(name, t0) and _py(name, t1 + 5) == _py(name, t1)
    assert _py(name, t0)["pos"] == pytest.approx(s["pos"])
    a = _py(name, 1.3)
    _py(name, 2.1)
    assert _py(name, 1.3) == a, "the same t gives the same pose, whatever was asked before"
    # the speed at 25 fps steps smoothly: no frame-to-frame jump bigger than the ramp itself allows
    sp = [math.dist(_py(name, t0 + (i + 1) / 25)["pos"], _py(name, t0 + i / 25)["pos"]) for i in range(int(s["duration"] * 25))]
    assert max(abs(a - b) for a, b in zip(sp, sp[1:])) < 0.2 * max(sp)


def test_each_move_does_what_it_says():
    s, end = SPECS, lambda n: _py(n, 10.0)  # noqa: E731
    o = end("orbit")
    assert math.dist(o["pos"], s["orbit"]["look"]) == pytest.approx(math.dist(s["orbit"]["pos"], s["orbit"]["look"]))
    assert o["pos"][1] == pytest.approx(s["orbit"]["pos"][1]) and o["look"] == s["orbit"]["look"]
    v0 = [a - b for a, b in zip(s["orbit"]["pos"], s["orbit"]["look"])]
    v1 = [a - b for a, b in zip(o["pos"], o["look"])]
    ang = math.degrees(math.atan2(v0[2] * v1[0] - v0[0] * v1[2], v0[0] * v1[0] + v0[2] * v1[2]))
    assert ang == pytest.approx(70), "counter-clockwise seen from above"
    p = end("push_in")
    assert p["focus"] == pytest.approx(math.dist(s["push_in"]["pos"], s["push_in"]["look"]) - 1.1)
    t = end("truck")
    d = [a - b for a, b in zip(t["pos"], s["truck"]["pos"])]
    assert d == pytest.approx([a - b for a, b in zip(t["look"], s["truck"]["look"])]) and math.hypot(*d) == pytest.approx(0.8)
    c = end("crane")
    assert c["pos"] == pytest.approx([0.4, 2.1, 3.0]) and c["look"] == s["crane"]["look"]
    r = end("reveal")
    assert r["look"] == s["reveal"]["look"] and math.dist(r["pos"], s["reveal"]["pos"]) == pytest.approx(0.6)
    assert moves.rack_focus(0, focus=1.0, to=2.0, duration=1) == 1.0 and moves.rack_focus(9, focus=1.0, to=2.0, duration=1) == 2.0
    with pytest.raises(ValueError, match="reach or pass"):
        moves.push_in(0, pos=[0, 0, 1], look=[0, 0, 0], fov=30, by=1.0, duration=1)
    with pytest.raises(ValueError, match="duration"):
        moves.crane(0, pos=[0, 0, 1], look=[0, 0, 0], fov=30, rise=1, duration=0)


AIM = r"""
import bpy, json, math, sys
sys.path.insert(0, %(root)r)
from blender.kit import moves
sc = bpy.context.scene
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
out = []
for w, h, fit in ((1920, 1080, "AUTO"), (1080, 1920, "AUTO"), (1920, 1080, "VERTICAL")):
    sc.render.resolution_x, sc.render.resolution_y = w, h
    cam.data.sensor_fit = fit
    pose = moves.orbit(1.0, pos=(0, -3, 1), look=(0, 0, 0.5), fov=24.0, degrees=40, duration=2)
    moves.aim(cam, pose)
    bpy.context.view_layer.update()
    fr = cam.data.view_frame(scene=sc)           # the frame's corners in camera space
    vfov = 2 * math.degrees(math.atan2(max(v.y for v in fr), -fr[0].z))
    fwd = cam.matrix_world.to_3x3() @ __import__("mathutils").Vector((0, 0, -1))
    out.append(dict(vfov=vfov, loc=list(cam.location), fwd=list(fwd), focus=cam.data.dof.focus_distance, pose=pose))
json.dump(out, open(%(out)r, "w"))
"""


@needs_blender
def test_blender_aim_gives_the_pose(tmp_path):
    script, out = tmp_path / "aim.py", tmp_path / "aim.json"
    script.write_text(AIM % dict(root=ROOT, out=str(out)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    for o in json.load(open(out)):
        p = o["pose"]
        assert o["vfov"] == pytest.approx(24.0, abs=1e-3), "landscape, portrait and vertical fit all give the fov"
        assert o["loc"] == pytest.approx(p["pos"], abs=1e-5) and o["focus"] == pytest.approx(p["focus"], abs=1e-5)
        d = [a - b for a, b in zip(p["look"], p["pos"])]
        n = math.sqrt(sum(x * x for x in d))
        assert o["fwd"] == pytest.approx([x / n for x in d], abs=1e-5)
