"""blender/kit/roomplate.py: a generated room plate behind a modelled object (references/3d-engines.md). The camera fit
recovers a known camera from a synthetic plate's lines (lens, horizon, room in metres) and Blender's camera built from it
puts those points back on their pixels — the lens-shift sign put the pilot's CG horizon 283 px off; the inverse view
round-trips; the scene builder flags the floor and the proxy room as shadow catchers with a non-emissive proxy floor, and
a tiny CPU render composites over the plate with the plate's pixels kept and a contact shadow under the object."""
import json
import math
import os
import random
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from blender.kit import roomplate as rp  # noqa: E402
from test_blender_runner import BLENDER, needs_blender  # noqa: E402


def synth(W, H, F, hz, height, th_deg, corner, top, noise=0.0):
    """A level camera at (0, 0, height) looking +Y; two perpendicular walls meeting at `corner` (floor, metres), `top` m
    high. Returns the fit's inputs as an agent would read them off the plate, and the 3D points with their pixels."""
    rnd = random.Random(1)
    def px(p):
        x, y, z = p
        return (W / 2 + F * x / y, hz - F * (z - height) / y)
    def jit(q):
        return (q[0] + rnd.uniform(-noise, noise), q[1] + rnd.uniform(-noise, noise))
    th = math.radians(th_deg)
    dirs = [(math.sin(th), math.cos(th)), (math.sin(th - math.pi / 2), math.cos(th - math.pi / 2))]
    cx, cy = corner
    segs = []
    for d in dirs:     # the floor edge and the wall-top edge of each wall, 0.5-5 m from the corner toward the lens
        segs.append([(jit(px((cx - s * d[0], cy - s * d[1], z))), jit(px((cx - s2 * d[0], cy - s2 * d[1], z))))
                     for z in (0.0, top) for s, s2 in ((0.5, 5.0),)])
    cf, ct = px((cx, cy, 0.0)), px((cx, cy, top))
    pts = {"corner_floor": ((cx, cy, 0.0), cf), "corner_top": ((cx, cy, top), ct),
           "horizon": ((cx * 40, cy * 40, height), px((cx * 40, cy * 40, height)))}
    return segs, (cf[0], cf[1], ct[1]), pts


def level(W, H):
    """Two room verticals as a level camera draws them: parallel to the plate's sides."""
    return [((0.1 * W, 0.2 * H), (0.1 * W, 0.8 * H)), ((0.9 * W, 0.2 * H), (0.9 * W, 0.8 * H))]


CASES = [  # W, H, F px, horizon px, camera height, wall angle, corner, wall top
    (2048, 1152, 1110.0, 434.5, 1.5, 49.2, (1.98, 10.6), 2.4),     # the pilot's plate: horizon ABOVE the centre
    (1920, 1080, 1500.0, 720.0, 1.2, 30.0, (-1.5, 7.0), 2.8),      # horizon below the centre, corner on the left
    (1080, 1920, 900.0, 800.0, 1.7, 55.0, (0.8, 6.0), 3.0),        # portrait
]


@pytest.mark.parametrize("W,H,F,hz,height,th,corner,top", CASES)
def test_fit_recovers_a_known_camera_and_room(W, H, F, hz, height, th, corner, top):
    segs, cpx, _ = synth(W, H, F, hz, height, th, corner, top, noise=0.5)
    fit = rp.fit_camera((W, H), rp.vanishing_point(segs[0]), rp.vanishing_point(segs[1]), cpx, height,
                         verticals=level(W, H), walls_square=True)
    assert abs(fit["f"] / F - 1) < 0.01, (fit["f"], F)
    assert abs(fit["lens"] - 36.0 * F / W) < 0.01 * 36.0 * F / W
    assert abs(fit["horizon"] - hz) < 1.5, (fit["horizon"], hz)
    assert math.copysign(1, fit["shift_y"]) == math.copysign(1, hz - H / 2), "horizon above centre = negative shift"
    assert abs(fit["corner"][0] - corner[0]) < 0.05 * corner[1] and abs(fit["corner"][1] / corner[1] - 1) < 0.02
    assert abs(fit["walltop"] - top) < 0.03 * top
    assert fit["height"] == height
    json.dumps(fit)          # the agent keeps it beside the plate


def test_fit_refuses_a_tilted_or_impossible_camera():
    segs, cpx, _ = synth(*CASES[0], noise=0.0)
    va, vb = rp.vanishing_point(segs[0]), rp.vanishing_point(segs[1])
    LV = dict(verticals=level(2048, 1152), walls_square=True)
    with pytest.raises(ValueError):            # the two vanishing points disagree on the horizon: not a level camera
        rp.fit_camera((2048, 1152), va, (vb[0], vb[1] + 80), cpx, 1.5, **LV)
    with pytest.raises(ValueError):            # both on one side of the centre: not two perpendicular walls
        rp.fit_camera((2048, 1152), va, (va[0] + 300, va[1]), cpx, 1.5, **LV)
    with pytest.raises(ValueError):            # the corner's floor above the horizon
        rp.fit_camera((2048, 1152), va, vb, (cpx[0], 300, 200), 1.5, **LV)


def test_check_image_draws_the_fitted_edges_on_the_plate(tmp_path):
    from PIL import Image
    segs, cpx, _ = synth(*CASES[0])
    fit = rp.fit_camera((2048, 1152), rp.vanishing_point(segs[0]), rp.vanishing_point(segs[1]), cpx, 1.5,
                        verticals=level(2048, 1152), walls_square=True)
    plate = tmp_path / "p.png"
    Image.new("RGB", (2048, 1152), (40, 40, 40)).save(plate)
    rp.draw_check(str(plate), fit, str(tmp_path / "c.png"))
    im = Image.open(tmp_path / "c.png").convert("RGB")
    for (x0, y0), (x1, y1) in segs[0] + segs[1]:          # the drawn edges run through the plate's own edges
        mx, my = round((x0 + x1) / 2), round((y0 + y1) / 2)
        assert any(im.getpixel((mx + dx, my + dy))[0] > 200 for dx in (-2, 0, 2) for dy in (-2, 0, 2)), (mx, my)


BL = r'''
import sys, json, math, bpy, numpy as np
sys.path.insert(0, %(root)r)
from blender.kit import roomplate as rp
from bpy_extras.object_utils import world_to_camera_view
cases = json.loads(%(cases)r)
for c in cases:
    W, H = c["size"]
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    rp.place_camera(cam, c["fit"])
    bpy.context.view_layer.update()
    for name, (p, (x, y)) in c["pts"].items():
        v = world_to_camera_view(sc, cam, __import__("mathutils").Vector(p))
        got = (v.x * W, (1 - v.y) * H)
        assert abs(got[0] - x) < 1.0 and abs(got[1] - y) < 1.0, (W, H, name, got, (x, y))
    bpy.data.objects.remove(cam)
print("CAM-OK")
'''


@needs_blender
def test_blender_camera_puts_the_room_back_on_its_pixels(tmp_path):
    cases = []
    for W, H, F, hz, height, th, corner, top in CASES:
        segs, cpx, pts = synth(W, H, F, hz, height, th, corner, top)
        fit = rp.fit_camera((W, H), rp.vanishing_point(segs[0]), rp.vanishing_point(segs[1]), cpx, height,
                         verticals=level(W, H), walls_square=True)
        cases.append(dict(size=[W, H], fit=fit, pts=pts))
    f = tmp_path / "t.py"
    f.write_text(BL % dict(root=ROOT, cases=json.dumps(cases)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "CAM-OK" in r.stdout, r.stdout[-2000:] + r.stderr[-2000:]


SCENE = r'''
import sys, os, bpy, numpy as np
sys.path.insert(0, %(root)r)
from blender.kit import roomplate as rp
T = %(tmp)r
W, H = 64, 36
# a plate: room-like tinted walls (a saturated ramp is partly outside what AgX can display: 1.9/255 measured) and a
# mid-grey floor below the horizon
y, x = np.mgrid[0:H, 0:W]
rgb = np.stack([0.55 + 0.3 * x / W, 0.5 + 0.3 * x / W, 0.45 + 0.35 * y / H], -1)
rgb[y > 16] = 0.55
img = bpy.data.images.new("plate", W, H)
img.pixels[:] = np.concatenate([rgb[::-1], np.ones((H, W, 1))], -1).astype(np.float32).ravel()
img.filepath_raw, img.file_format = os.path.join(T, "plate.png"), "PNG"
img.save()
err = rp.to_linear(os.path.join(T, "plate.png"), os.path.join(T, "plate.exr"))["mean"]
assert err < 0.1, "inverse view round trip %%.3f /255" %% err
fit = rp.fit_camera((W, H), (-20.0, 14.0), (W / 2 + (W / 2 + 20) ** -1 * 34 ** 2, 14.0), (40, 30, 5), 1.5,
                   verticals=[((0.1 * W, 0), (0.1 * W, H))], walls_square=True)
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"              # never the GPU in a test (it hung a session on 2026-12-18)
sc.cycles.samples = 16
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
rp.place_camera(cam, fit)
cx, cy = fit["corner"]
d = fit["dirs"][0]
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.55 * cx, 0.55 * cy, 0.5))
dark = bpy.data.materials.new("dark")
dark.diffuse_color = (0.02, 0.02, 0.02, 1)
dark.use_nodes = True
dark.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
bpy.context.object.data.materials.append(dark)
made = rp.build(fit, os.path.join(T, "plate.exr"), ceiling=2.8,
                lamps=[dict(at=(32, 2), z=2.8, kind="area", size=0.6, energy=300)])
for nm in ("floor", "catcher", "walls"):
    assert nm in made, made.keys()
for o in made["walls"] + [made["floor"], made["catcher"]]:
    assert o.is_shadow_catcher, o.name
for o in made["walls"] + [made["floor"]]:
    assert not o.visible_camera, o.name
assert made["catcher"].visible_camera and not made["catcher"].visible_glossy
kinds = {n.bl_idname for n in made["floor"].active_material.node_tree.nodes}
assert "ShaderNodeEmission" not in kinds and "ShaderNodeBsdfDiffuse" in kinds, kinds
assert sc.render.film_transparent and bpy.context.view_layer.cycles.use_pass_shadow_catcher
assert len(made["lamps"]) == 1 and made["lamps"][0].data.type == "AREA"
sc.render.filepath = os.path.join(T, "r.exr")
bpy.ops.render.render(write_still=True)
rp.composite(os.path.join(T, "r.exr"), os.path.join(T, "plate.exr"), os.path.join(T, "out.png"))
print("SCENE-OK")
'''


@needs_blender
def test_inverse_view_scene_flags_and_a_tiny_composite(tmp_path):
    from PIL import Image
    import numpy as np
    f = tmp_path / "t.py"
    f.write_text(SCENE % dict(root=ROOT, tmp=str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "SCENE-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    plate = np.asarray(Image.open(tmp_path / "plate.png").convert("RGB"), np.float32)
    out = np.asarray(Image.open(tmp_path / "out.png").convert("RGB"), np.float32)
    assert out.shape == plate.shape
    assert np.abs(out - plate)[:6].mean() < 1.0, "the plate's pixels away from the object must come back unchanged"
    assert (out - plate).mean() < 0, "the dark cube and its shadow darken the plate"


def pinhole(W, H, F, height, yaw_deg, pitch_deg, wall_deg=90.0, top=2.6, depth=5.0, noise=0.0, seed=0):
    """A plate from a camera with its principal point at the centre, turned `yaw_deg` and PITCHED `pitch_deg` (down
    < 0), two walls meeting at `wall_deg` at a corner `depth` m ahead. Returns the fit's inputs read off it as an
    agent would (vanishing points, corner, vertical edges: the corner and a door frame 2.5 m along each wall)."""
    rnd = random.Random(seed)
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = (math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch))
    right = (math.cos(yaw), -math.sin(yaw), 0.0)
    up = (right[1] * fwd[2] - right[2] * fwd[1], right[2] * fwd[0] - right[0] * fwd[2],
          right[0] * fwd[1] - right[1] * fwd[0])
    def px(p):
        d = (p[0], p[1], p[2] - height)
        x, y, z = (sum(a * b for a, b in zip(d, v)) for v in (right, up, fwd))
        return (W / 2 + F * x / z + rnd.uniform(-noise, noise), H / 2 - F * y / z + rnd.uniform(-noise, noise))
    a = math.radians(225.0)                                  # wall A runs back-left from the corner toward the lens
    da = (math.cos(a), math.sin(a))
    b = a - math.radians(wall_deg)
    db = (math.cos(b), math.sin(b))
    c = (0.0, depth)
    def along(d, s, z):
        return (c[0] + d[0] * s, c[1] + d[1] * s, z)
    vps = [rp.vanishing_point([(px(along(d, 0.3, z)), px(along(d, 2.5, z))) for z in (0.0, top)]) for d in (da, db)]
    cf, ct = px((*c, 0.0)), px((*c, top))
    verticals = [(px(along(d, s, 0.0)), px(along(d, s, top))) for d in (da, db) for s in (0.0, 2.5)]
    return vps[0], vps[1], ((cf[0] + ct[0]) / 2, cf[1], ct[1]), verticals


def test_fit_refuses_a_pitched_camera_from_its_verticals():
    # audit 2026-12-18: pitched -4 / -8 / +5 deg was accepted and the wall top re-projected 46 / 88 / 65 px off
    W, H = 1920, 1080
    for pitch in (-4.0, -8.0, 5.0, -2.0):
        va, vb, corner, vert = pinhole(W, H, 1400, 1.5, 10, pitch)
        with pytest.raises(ValueError, match="pitched"):
            rp.fit_camera((W, H), va, vb, corner, 1.5, verticals=vert, walls_square=True)
    for noise in (0.0, 1.0):                                  # a level camera passes, with its pitch measured ~0
        va, vb, corner, vert = pinhole(W, H, 1400, 1.5, 10, 0.0, noise=noise)
        fit = rp.fit_camera((W, H), va, vb, corner, 1.5, verticals=vert, walls_square=True)
        assert abs(fit["pitch_deg"]) < 0.5, fit["pitch_deg"]
    # not built for: a 9:16 plate pitched 3 deg up at yaw 35, and the same level
    va, vb, corner, vert = pinhole(1080, 1920, 1000, 1.6, 35, 3.0)
    with pytest.raises(ValueError, match="pitched 3.0"):
        rp.fit_camera((1080, 1920), va, vb, corner, 1.6, verticals=vert, walls_square=True)
    va, vb, corner, vert = pinhole(1080, 1920, 1000, 1.6, 35, 0.0, noise=1.0)
    rp.fit_camera((1080, 1920), va, vb, corner, 1.6, verticals=vert, walls_square=True)
    # verticals all at the centre cannot measure pitch: refused, not passed
    va, vb, corner, vert = pinhole(W, H, 1400, 1.5, 10, 0.0)
    with pytest.raises(ValueError, match="vertical"):
        rp.fit_camera((W, H), va, vb, corner, 1.5, verticals=[((960.0, 100.0), (960.0, 900.0))], walls_square=True)


def test_square_walls_are_an_assumption_the_caller_states():
    # walls at 80 / 100 deg give f +22 % / -16 % and pass draw_check; two vanishing points cannot show it
    va, vb, corner, vert = pinhole(1920, 1080, 1400, 1.5, 10, 0.0, wall_deg=80.0)
    for bad in (None, False, "yes"):
        with pytest.raises(ValueError, match="perpendicular"):
            rp.fit_camera((1920, 1080), va, vb, corner, 1.5, verticals=vert, walls_square=bad)
    fit = rp.fit_camera((1920, 1080), va, vb, corner, 1.5, verticals=vert, walls_square=True)
    assert fit["walls_square"] == "assumed by the caller"


BL_SAT = r"""
import sys, os, bpy, json
import numpy as np
sys.path.insert(0, %r)
from blender.kit import roomplate as rp
T = %r
def plate(name, rgb):
    H, W = rgb.shape[:2]
    img = bpy.data.images.new(name, W, H)
    img.pixels[:] = np.concatenate([rgb[::-1], np.ones((H, W, 1))], -1).astype(np.float32).ravel()
    img.filepath_raw, img.file_format = os.path.join(T, name + ".png"), "PNG"
    img.save()
    return os.path.join(T, name + ".png")
x = np.linspace(0, 1, 64)
grey = np.repeat(np.repeat(x[None, :, None], 3, 2), 8, 0)
neon = np.zeros((8, 64, 3)); neon[..., 1] = x; neon[..., 0] = 0.1 * x          # a green sign, ramped
mixed = np.concatenate([grey, neon], 0)                                        # not built for: a mostly-grey plate
for name, rgb in (("grey", grey), ("neon", neon), ("mixed", mixed)):
    r = rp.to_linear(plate(name, rgb), os.path.join(T, name + ".exr"))
    print("SAT " + json.dumps(dict(r, name=name)), flush=True)
"""


@needs_blender
def test_to_linear_reports_the_colours_the_view_cannot_make(tmp_path):
    # audit 2026-12-18: a saturated green came back up to 120/255 off while one mean (11.7) was returned, no warning
    f = tmp_path / "s.py"
    f.write_text(BL_SAT % (ROOT, str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    got = {d["name"]: d for d in (json.loads(l[4:]) for l in r.stdout.splitlines() if l.startswith("SAT "))}
    assert set(got) == {"grey", "neon", "mixed"}, r.stdout[-2000:]
    assert got["grey"]["bands"]["grey"]["max"] < rp.ROUNDTRIP_WARN and "saturated" not in got["grey"]["bands"]
    assert got["neon"]["bands"]["saturated"]["p99"] > rp.ROUNDTRIP_WARN, got["neon"]
    assert got["neon"]["channel_max"][1] > rp.ROUNDTRIP_WARN, got["neon"]
    # the mixed plate's mean is diluted by its grey half; the band still shows it, and the warning names it
    assert got["mixed"]["bands"]["saturated"]["p99"] > rp.ROUNDTRIP_WARN, got["mixed"]
    warns = [l for l in r.stdout.splitlines() if "WARNING" in l]
    assert any("saturated" in l and "neon.png" in l for l in warns), warns
    assert any("saturated" in l and "mixed.png" in l for l in warns), warns
    assert not any("grey.png" in l for l in warns), warns
