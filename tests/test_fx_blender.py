"""blender/kit/fx.py inside Blender: every builder builds, is seeded, and moves on the scene clock at sub-frames (what
motion blur samples): rain falls at its own terminal speeds, unborn splash droplets have no size, the ocean's foam
covers the whitecap fraction, the volumes carry their coefficients."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_blender_runner import BLENDER, needs_blender  # noqa: E402

SCRIPT = r'''
import sys, math, bpy
import numpy as np
sys.path.insert(0, %r)
from blender.kit import fx
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 12
sc.render.resolution_x, sc.render.resolution_y = 320, 180
col = sc.collection
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); col.objects.link(cam)
cam.location = (0, 0, 1.6); cam.rotation_euler = (math.radians(88), 0, 0)
bpy.context.view_layer.update()

def pts(ob, frame, sub=0.0):
    """Streak heads (every other curve point): positions and true radii (0 where not drawn: unborn or landed)."""
    sc.frame_set(frame, subframe=sub)
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    gs = ev.evaluated_geometry()        # keep the set alive while its curves are read
    cu = gs.curves
    n = len(cu.attributes["position"].data)
    p = np.zeros(n * 3, np.float32); cu.attributes["position"].data.foreach_get("vector", p)
    r = np.zeros(n, np.float32); cu.attributes["r"].data.foreach_get("value", r)
    rd = np.zeros(n, np.float32); cu.attributes["radius"].data.foreach_get("value", rd)
    assert (rd >= r - 1e-9)[rd > 0].all(), "a drawn streak thinner than its drop"
    r = np.where(rd > 0, r, 0.0)
    p = p.reshape(-1, 3)
    return p[0::2], r[0::2], p[1::2]

rain = fx.rain(col, cam, 10.0, far=8.0, seed=1)
n = rain["fx"]["drops"]
assert n > 1000, n
a, ra, tail = pts(rain, 3); b, rb, _ = pts(rain, 3, 0.5)
assert len(a) == len(b) == n
dz = (b[:, 2] - a[:, 2]) / (0.5 / 30)
v = -fx.terminal_velocity(2 * ra / 1e-3)
assert np.allclose(dz, v, rtol=2e-3, atol=2e-3), (dz[:5], v[:5])
assert ra.min() >= 0.5e-3 - 1e-7
streak = np.linalg.norm(a - tail, axis=1)          # the shutter's streak: v x 0.5 frame at 30 fps
assert np.allclose(streak, fx.streak_length(-v, 30, 0.5), rtol=2e-3, atol=1e-4), (streak[:3], v[:3])
again = fx.rain(col, cam, 10.0, far=8.0, seed=1)
assert again["fx"]["drops"] == n, "seeded rain must rebuild the same drops"
try:
    fx.rain(col, cam, 10.0, far=60.0, max_drops=1000); raise SystemExit("too many drops must be refused")
except ValueError:
    pass

sp = fx.splashes(col, cam, 10.0, far=12.0)
p, r, _ = pts(sp, 6)
assert sp["fx"]["impacts"] > 10 and (r == 0).any() and (r > 0).any(), sp["fx"]
assert p[r > 0][:, 2].min() >= -1e-3, "a live droplet below the ground"

bu = fx.burst(col, (0, 5, 0), 500, t0=0.1, seed=3)
p0, r0, _ = pts(bu, 2)                     # t = 2/30 < t0: not thrown yet
assert (r0 == 0).all()
p1, r1, _ = pts(bu, 9)
assert (r1 > 0).sum() > 400 and p1[:, 2].max() > 0.2

pu = fx.puff(col, (0, 5, 0.2), t0=0.1)
g, d = fx.dust_kickup(col, (1, 6, 0), t0=0.0)
h = fx.haze(col, (-50, -5, -1), (50, 300, 60), visibility=1000)
assert abs(h["fx_beta"] - 3.912e-3) < 1e-9
fg = fx.ground_fog(col, (-20, 0, 0), (20, 40, 4))
pl = fx.plume(col, (2, 8, 0), wind=(1.0, 0), kind="smoke")
dr, mi, fo = fx.water_splash(col, (-2, 8, 0), t0=0.05)
ld = fx.lens_drops(cam)

oc = fx.ocean(col, size=50, resolution=7, wind=14.0)
sc.frame_set(1)
em = oc.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
at = em.attributes.get("foam") or em.color_attributes.get("foam")
f = np.zeros(len(at.data) * 4, np.float32); at.data.foreach_get("color", f)
cover = float((f[0::4] > oc["fx"]["foam_threshold"]).mean())
W = fx.whitecap_fraction(14.0)
assert abs(cover - W) < 0.5 * W + 0.002, (cover, W, oc["fx"].to_dict(), np.unique(f[0::4], return_counts=True))

m = bpy.data.materials.new("asphalt"); m.use_nodes = True
fx.puddle_surface(m, rain_rate=10.0)
pb = m.node_tree.nodes["Principled BSDF"]
assert pb.inputs["Roughness"].is_linked and pb.inputs["Normal"].is_linked and pb.inputs["Base Color"].is_linked
from blender.kit import reuse
assert reuse.blocked(sc), "the runner must see the fx clocks and stop reusing frames"
print("FX-OK", n, sp["fx"], round(cover, 4), round(W, 4))
''' % ROOT


@needs_blender
def test_fx_builders_move_on_the_scene_clock(tmp_path):
    f = tmp_path / "t.py"
    f.write_text(SCRIPT)
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "FX-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]


RENDER = r'''
import sys, math, bpy
import numpy as np
sys.path.insert(0, %r)
from blender.kit import fx, render
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 4
render.configure(sc, "cycles", "rgb", 240, 135, samples=8)
sc.cycles.use_denoising = False
sc.world = bpy.data.worlds.new("w")
sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.6, 0.6, 0.6, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, 0, 1.6); cam.rotation_euler = (math.radians(90), 0, 0)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 20, 0))      # clear water against a uniform world is invisible:
g = bpy.data.materials.new("g"); g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.03, 0.03, 1)
bpy.context.active_object.data.materials.append(g)                    # the drops must refract a dark ground and a bright sky
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.rotation_euler = (math.radians(60), 0, math.radians(160)); sun.data.energy = 4.0
bpy.context.view_layer.update()
rain = fx.rain(sc.collection, cam, 10.0, far=6.0, seed=1)
sc.frame_set(2)
def shot(name):
    sc.render.filepath = %r + "/" + name + ".png"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath)
    a = np.array(im.pixels[:]).reshape(-1, 4)[:, :3]
    return a
rain.hide_render = True
a = shot("none")
rain.hide_render = False
b = shot("rain")
changed = int((np.abs(a - b).max(1) > 0.02).sum())
assert changed > 200, "rain streaks left the picture unchanged (%%d px)" %% changed
print("FX-RENDER-OK", changed)
'''


@needs_blender
def test_rain_streaks_reach_the_rendered_pixels(tmp_path):
    """Regression: the streaks were curves on a Mesh object, which Cycles does not draw (no streak in any render)."""
    f = tmp_path / "r.py"
    f.write_text(RENDER % (ROOT, str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0 and "FX-RENDER-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]


RAIN_PASS = r'''
import sys, math, bpy
import numpy as np
sys.path.insert(0, %r)
from blender.kit import fx, render
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 4
render.configure(sc, "cycles", "rgb", 192, 108, samples=16)
sc.render.use_motion_blur = False                   # shutter 0.5 frame
sc.world = bpy.data.worlds.new("w")
sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.5, 0.5, 0.5, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, 0, 1.6); cam.rotation_euler = (math.radians(90), 0, 0)
bpy.context.view_layer.update()
# one wide streak 3 m ahead (10 cm drop, wider than a pixel: drawn = true width), falling 8 m/s; head at eye level
r, v, t = 0.05, 8.0, 2 / 30
ob = fx._points(sc.collection, "fx_rain", np.array([[0.0, 3.0, 1.6 + v * t]]), fx.water_material(), cam,
                v0=np.array([[0, 0, -v]]), vt=np.array([[0, 0, -v]]), tau=np.ones(1), t0=np.zeros(1),
                life=-np.ones(1), r=np.array([r]))
fx.rain_pass(sc, [ob])
ng = sc.compositing_node_group
out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
ng.links.new(ng.nodes["fx_rain_alpha"].outputs[0], out.inputs[0])     # look at the composite's rain alpha
sc.frame_set(2)
sc.render.image_settings.file_format = "OPEN_EXR"
sc.render.filepath = %r + "/a.exr"
bpy.ops.render.render(write_still=True)
A = np.array(bpy.data.images.load(sc.render.filepath).pixels[:]).reshape(-1, 4)[:, 0]
lag = max(0.5 / 30, 2 * r / v)
opac = 2 * r / (2 * r + v * lag)                    # D / (D + L): the shutter spreads the drop over the streak
full = A[A > 0.98 * A.max()]
assert abs(A.max() - opac) < 0.01 and len(full) >= 6, (A.max(), opac, len(full))
assert A.min() >= 0 and (A > 0.01).sum() < 400, "rain alpha outside the streak"
print("FX-PASS-OK", A.max(), opac, len(full))
'''


@needs_blender
def test_rain_pass_alpha_is_the_physical_opacity(tmp_path):
    """The rain layer is opaque and composited: where a streak covers a whole pixel the composite's rain alpha is the
    streak's physical opacity D / (D + L), deterministic (no stochastic transparency, no denoiser)."""
    f = tmp_path / "p.py"
    f.write_text(RAIN_PASS % (ROOT, str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0 and "FX-PASS-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]


DROP_LIGHT = r'''
import sys, math, bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
sys.path.insert(0, %r)
from blender.kit import fx, render
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 4
W, H = 192, 108
render.configure(sc, "cycles", "rgb", W, H, samples=16)
sc.render.use_motion_blur = False
sc.world = bpy.data.worlds.new("w")
sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.01, 0.012, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, 0, 1.6); cam.rotation_euler = (math.radians(90), 0, 0)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 20, 0))
g = bpy.data.materials.new("ground"); g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03,) * 3 + (1,)
bpy.context.object.data.materials.append(g)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 10, 6))        # a bright patch of "sky" up ahead
e = bpy.data.materials.new("sky"); e.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 1, 1, 1)
e.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 30.0
bpy.context.object.data.materials.append(e)
bpy.context.view_layer.update()
# the probe's equirect layout is equirect_dirs': its brightest texel points at the patch
env = fx._light_probe(sc, (0, 0, 1.6), [], 64, 4)
k = np.unravel_index(np.argmax(env.sum(-1)), env.shape[:2])
want = np.array([0, 10, 4.4]) / np.linalg.norm([0, 10, 4.4])
assert fx.equirect_dirs(64, 32)[k] @ want > math.cos(math.radians(8)), (k, fx.equirect_dirs(64, 32)[k])
# a spot down the street aimed at the lens, unseen itself: streak A sits in front of it, streak B low over the dark
# ground outside its cone
lamp = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "SPOT")); sc.collection.objects.link(lamp)
lamp.location, lamp.rotation_euler = (0.6, 12, 1.6), (math.radians(-90), 0, 0)      # shines along -Y
lamp.data.energy, lamp.data.spot_size, lamp.data.spot_blend = 3000, math.radians(10), 0.1
lamp.visible_camera = False
bpy.context.view_layer.update()
r, v, t = 0.05, 8.0, 2 / 30
heads = np.array([[0.15, 3.0, 1.6], [-0.5, 3.0, 0.5]])
ob = fx._points(sc.collection, "fx_rain", heads + [0, 0, v * t], fx.water_material(), cam,
                v0=np.array([[0, 0, -v]] * 2), vt=np.array([[0, 0, -v]] * 2), tau=np.ones(2), t0=np.zeros(2),
                life=-np.ones(2), r=np.array([r, r]))
fx.rain_pass(sc, [ob])
sc.frame_set(2)
sc.render.image_settings.file_format = "OPEN_EXR"
def shot(name):
    sc.render.filepath = %r + "/" + name + ".exr"
    bpy.ops.render.render(write_still=True)
    return np.array(bpy.data.images.load(sc.render.filepath).pixels[:]).reshape(H, W, 4)[..., :3].mean(-1)
comp = shot("comp")
sc.view_layers["fx_rain"].use = False
bg = shot("bg")
def px(p):
    u = world_to_camera_view(sc, cam, __import__("mathutils").Vector(p))
    return int(u[1] * H), int(u[0] * W)
ya, xa = px(heads[0] + [0, 0, 0.06]); yb, xb = px(heads[1] + [0, 0, 0.06])
a, a_bg = comp[ya - 1:ya + 2, xa - 1:xa + 2].max(), bg[ya, xa]
assert a > 2 * a_bg + 0.02, ("streak in front of the lamp not brighter than its background", a, a_bg)
dm = np.array(bpy.data.images["fx_rain_drop_env"].pixels[:]).reshape(32 * 2, 128, 4)[..., :3].mean(-1)
d = heads[1] - [0, 0, 1.6] + [0, 0, 0.06]
u = (np.pi - math.atan2(d[1], d[0])) / (2 * np.pi) * 128 - 0.5; w = (1 - math.acos(d[2] / np.linalg.norm(d)) / np.pi) * 64 - 0.5
L_b = dm[int(w):int(w) + 2, int(u):int(u) + 2].max()          # the probe-weighted drop radiance (bilinear <= this)
b, b_bg = comp[yb - 1:yb + 2, xb - 1:xb + 2], bg[yb - 1:yb + 2, xb - 1:xb + 2]
assert (b <= np.maximum(b_bg, L_b) * 1.05 + 0.003).all(), ("streak over dark ground above the probe value", b, b_bg, L_b)
assert a > 5 * b.max(), (a, b.max())
# the composite is premultiplied over: out = A x L_drop + (1 - A) x background (once, not A^2: the streak's pixels
# are fully covered, so the rain layer's colour is L_drop)
ng = sc.compositing_node_group
out = next(n for n in ng.nodes if n.bl_idname == "NodeGroupOutput")
src = out.inputs[0].links[0].from_socket
sc.view_layers["fx_rain"].use = True
ng.links.new(ng.nodes["fx_rain_alpha"].outputs[0], out.inputs[0])
A = shot("alpha")
ng.links.new(next(n for n in ng.nodes if n.bl_idname == "CompositorNodeRLayers" and n.layer == "fx_rain").outputs["Image"],
             out.inputs[0])
L = shot("rainlayer")
want = A[ya, xa] * L[ya, xa] + (1 - A[ya, xa]) * a_bg
assert A[ya, xa] > 0.05 and abs(comp[ya, xa] - want) < 0.03 * want + 0.002, (comp[ya, xa], want, A[ya, xa], L[ya, xa])
print("FX-DROP-OK", a, a_bg, b.max(), b_bg.max(), L_b)
'''


@needs_blender
def test_rain_pass_drops_carry_their_environment(tmp_path):
    """Garg & Nayar drop optics in the rain pass: a streak in front of a lamp composites brighter than its background;
    one over dark ground, outside the lamp's cone, stays within the probe-weighted drop radiance; the light probe's
    layout is equirect_dirs'."""
    f = tmp_path / "d.py"
    f.write_text(DROP_LIGHT % (ROOT, str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0 and "FX-DROP-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]


MOVING = r'''
import sys, math, bpy
import numpy as np
sys.path.insert(0, %r)
from blender.kit import fx
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 30
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, 0, 1.6); cam.rotation_euler = (math.radians(90), 0, 0)
bpy.context.view_layer.update()
# region: every drop inside the box
box = ((-2.0, 20.0, 0.0), (2.0, 40.0, 6.0))
r = fx.rain(sc.collection, cam, 10.0, far=60.0, d_min=2.0, region=box, seed=4)
a = r.data.attributes["position"].data                       # the drops as sampled (clip start)
pts = np.zeros(len(a) * 3); a.foreach_get("vector", pts); pts = pts.reshape(-1, 3)
assert len(pts) > 100 and (pts[:, 0] >= -2.0 - 1e-6).all() and (pts[:, 0] <= 2.0 + 1e-6).all(), pts[:3]
assert (pts[:, 1] >= 20.0 - 1e-6).all() and (pts[:, 1] <= 40.0 + 1e-6).all()
try:
    fx.rain(sc.collection, cam, 10.0, far=10.0, region=box); raise SystemExit("a region out of view must be refused")
except ValueError:
    pass
# a lamp on a moving rig: the drop shader's lamp position follows it (drivers on its evaluated world transform)
rig = bpy.data.objects.new("rig", None); sc.collection.objects.link(rig)
rig.location = (0, 10, 5); rig.keyframe_insert("location", frame=1)
rig.location = (0, 30, 5); rig.keyframe_insert("location", frame=30)
L = bpy.data.objects.new("spot", bpy.data.lights.new("spot", "SPOT")); sc.collection.objects.link(L)
L.parent = rig; L.rotation_euler = (math.radians(90), 0, 0)
m = bpy.data.materials.new("m"); m.use_nodes = True
b = fx._Nodes(m.node_tree)
sock = fx._driven_xyz(b, L, ("LOC_X", "LOC_Y", "LOC_Z"))
node = sock.node
bpy.ops.mesh.primitive_plane_add(); bpy.context.active_object.data.materials.append(m)   # in the depsgraph
for f, want in ((1, 10.0), (30, 30.0)):
    sc.frame_set(f)
    ev = m.evaluated_get(bpy.context.evaluated_depsgraph_get())
    y = ev.node_tree.nodes[node.name].inputs[1].default_value
    assert abs(y - want) < 1e-3, (f, y)
print("FX-MOVING-OK")
'''


@needs_blender
def test_rain_region_and_moving_lamps(tmp_path):
    """rain(region=) keeps only the drops in the box; a parented/animated lamp is tracked by world-space drivers in
    the rain pass's drop shader (it was baked at build time: a landing light lit the rain where it started)."""
    f = tmp_path / "m.py"
    f.write_text(MOVING % (ROOT,))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "FX-MOVING-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]


STREAKS = r'''
import sys, math, bpy
sys.path.insert(0, %r)
from blender.kit import fx
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 30
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 85.0; cam.location = (0, 0, 1.5); cam.rotation_euler = (math.radians(90), 0, 0)
bpy.context.view_layer.update()
def lamp(name, loc, w):
    o = bpy.data.objects.new(name, bpy.data.lights.new(name, "POINT")); o.data.energy = w
    sc.collection.objects.link(o); o.location = loc
    return o
# far: the only light is 300 m out, the rain lit there
far_l = lamp("far", (0, 300, 10), 5000.0)
far_r = fx.rain(sc.collection, cam, 8.0, far=320.0, d_min=2.5, seed=3, region=((-4, 290, 6), (4, 310, 14)))
sc.view_settings.exposure = 0.9
r = fx.streak_report(sc, [far_r], [far_l], background=0.0143)
assert not r["reads"], r
# near: a lamp 6 m from the lens lighting the drops around it
near_l = lamp("near", (1.0, 6.0, 1.0), 200.0)
near_r = fx.rain(sc.collection, cam, 8.0, far=12.0, d_min=1.0, seed=4)
r2 = fx.streak_report(sc, [near_r, far_r], [near_l, far_l], background=0.0143)
assert r2["reads"] and r2["visible_per_frame"] >= fx.READS_MIN, r2
print("FX-STREAKS-OK", r["visible_per_frame"], r2["visible_per_frame"])
'''


@needs_blender
def test_streak_report_warns_when_lit_rain_is_noise(tmp_path):
    """Rain lit only 300 m out draws ~1 px streaks (the v2 runway: viewers saw noise) and must be flagged; a lamp
    beside the lens lights drops whose streaks are tens of px long."""
    f = tmp_path / "s.py"
    f.write_text(STREAKS % (ROOT,))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "FX-STREAKS-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    assert "WARNING: the rain will read as noise" in r.stdout


EMPTY = r'''
import sys, math, bpy
sys.path.insert(0, %r)
from blender.kit import fx
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 30
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 85.0; cam.location = (0, 0, 1.5); cam.rotation_euler = (math.radians(90), 0, 0)
bpy.context.view_layer.update()
def refused(tag, fn):
    try:
        fn()
    except ValueError as e:
        print("REFUSED %%s: %%s" %% (tag, e), flush=True)
        return
    print("ACCEPTED %%s" %% tag, flush=True)
# the audit's box: inside the frustum's bounding box, outside the view (Blender died in add_curves([]))
refused("region", lambda: fx.rain(sc.collection, cam, 10.0, far=60.0, d_min=2.0,
                                  region=((5.0, 2.0, 0.0), (9.0, 6.0, 4.0)), seed=4))
# not built for: a box on the other side, 20-24 m out where the view is 8.5 m wide (its drops fall straight down)
refused("region left", lambda: fx.rain(sc.collection, cam, 10.0, far=30.0, d_min=2.0,
                                       region=((-12.0, 20.0, 0.0), (-8.0, 24.0, 4.0)), seed=4))
refused("burst n=0", lambda: fx.burst(sc.collection, (0, 5, 0), 0))
refused("splashes ejecta=0", lambda: fx.splashes(sc.collection, cam, 5.0, ejecta=0, far=6.0))
refused("_points empty", lambda: fx._points(sc.collection, "x", [], fx.water_material(), v0=[], vt=[], tau=[], t0=[],
                                             life=[], r=[]))
print("FX-EMPTY-DONE")
'''


@needs_blender
def test_an_empty_point_set_is_refused_by_name_not_a_segfault(tmp_path):
    # audit 2026-12-18: rain(region=) whose box met the frustum's bounding box but no drop entered the view handed
    # add_curves([]) to Blender, which died (SIGSEGV, rc 245) with no Python message
    f = tmp_path / "e.py"
    f.write_text(EMPTY % (ROOT,))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "FX-EMPTY-DONE" in r.stdout, (r.returncode, r.stdout[-3000:] + r.stderr[-2000:])
    assert "ACCEPTED" not in r.stdout, r.stdout[-3000:]
    lines = [l for l in r.stdout.splitlines() if l.startswith("REFUSED")]
    assert len(lines) == 5, r.stdout[-3000:]
    assert "region" in lines[0] and "view" in lines[0], lines[0]


FOLLOW = r'''
import sys, math, bpy, mathutils
import numpy as np
sys.path.insert(0, %r)
from blender.kit import fx
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 30
def empty(name, keys):
    e = bpy.data.objects.new(name, None); sc.collection.objects.link(e)
    for f, loc, rot in keys:
        e.location, e.rotation_euler = loc, rot
        e.keyframe_insert("location", frame=f); e.keyframe_insert("rotation_euler", frame=f)
    return e
def lamp(name, kind="SPOT"):
    o = bpy.data.objects.new(name, bpy.data.lights.new(name, kind)); sc.collection.objects.link(o)
    return o
mover = empty("mover", [(1, (0, 10, 5), (0, 0, 0)), (30, (4, 30, 2), (0.7, -0.4, 1.2))])
lamps = []
L = lamp("constraint"); c = L.constraints.new("COPY_TRANSFORMS"); c.target = mover; lamps.append(L)
L = lamp("parent"); L.parent = mover; L.location = (1, 0, 0); L.rotation_euler = (1.5708, 0, 0.3); lamps.append(L)
L = lamp("driver", "POINT")
for i, ch in enumerate(("LOC_X", "LOC_Y", "LOC_Z")):
    fc = L.driver_add("location", i); dr = fc.driver; dr.type = "AVERAGE"
    v = dr.variables.new(); v.type = "TRANSFORMS"
    v.targets[0].id, v.targets[0].transform_type, v.targets[0].transform_space = mover, ch, "WORLD_SPACE"
lamps.append(L)
L = lamp("child of"); c = L.constraints.new("CHILD_OF"); c.target = mover; c.inverse_matrix = mathutils.Matrix()
L.location = (0, 2, 0); lamps.append(L)                      # not built for: a Child Of constraint
L = lamp("track to", "AREA"); L.location = (3, 0, 4)
c = L.constraints.new("TRACK_TO"); c.target = mover; c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
lamps.append(L)                                              # not built for: it only turns
L = lamp("still", "POINT"); L.location = (2, 3, 4); lamps.append(L)
m = fx.water_material("drops")
env = fx._float_image("env", np.ones((4, 8, 3), np.float32))
phase = fx._float_image("phase", np.ones((1, 16, 3), np.float32))
fx._drop_shader(m, env, phase, lamps)
bpy.ops.mesh.primitive_plane_add(); bpy.context.active_object.data.materials.append(m)   # in the depsgraph
drv = {}
for fc in m.node_tree.animation_data.drivers if m.node_tree.animation_data else ():
    t = fc.driver.variables[0].targets[0]
    node = fc.data_path.split('"')[1]
    drv.setdefault(t.id.name, {})[t.transform_type] = (node, fc.data_path)
worst = {}
for f in (1, 12, 30):
    sc.frame_set(f)
    ev = m.evaluated_get(bpy.context.evaluated_depsgraph_get()).node_tree
    for L in lamps:
        d = drv.get(L.name)
        if not d or "LOC_X" not in d or "ROT_X" not in d:
            worst[L.name] = float("inf"); continue
        def val(ch):
            node, path = d[ch]
            i = int(path.split("inputs[")[1].split("]")[0])
            return ev.nodes[node].inputs[i].default_value
        pos = mathutils.Vector([val(c) for c in ("LOC_X", "LOC_Y", "LOC_Z")])
        ax = mathutils.Vector((0, 0, -1)); ax.rotate(mathutils.Euler([val(c) for c in ("ROT_X", "ROT_Y", "ROT_Z")]))
        real_pos, real_ax = L.matrix_world.translation, -L.matrix_world.col[2].xyz.normalized()
        err = max((pos - real_pos).length * 100, math.degrees(ax.angle(real_ax)))   # cm, deg
        worst[L.name] = max(worst.get(L.name, 0.0), err)
for k, v in worst.items():
    print("FOLLOW %%s %%.4f" %% (k, v))
'''


@needs_blender
def test_the_drop_shader_follows_every_lamp_s_evaluated_world_transform(tmp_path):
    # audit 2026-12-18: a lamp moved by a constraint (no keys, no parent) was baked at its build position; any way
    # a lamp's world transform changes (constraint, parent, driver, Child Of, Track To) must reach the drop shader
    f = tmp_path / "f.py"
    f.write_text(FOLLOW % (ROOT,))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    got = {l.split(" ", 1)[1].rsplit(" ", 1)[0]: float(l.rsplit(" ", 1)[1])
           for l in r.stdout.splitlines() if l.startswith("FOLLOW ")}
    assert len(got) == 6, r.stdout[-2000:]
    bad = {k: v for k, v in got.items() if not v < 0.01}      # < 0.1 mm and < 0.01 deg at every frame
    assert not bad, got


KINDS = r'''
import sys, math, bpy
sys.path.insert(0, %r)
from blender.kit import fx
sc = bpy.context.scene
def setup(rx, ry):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    sc.render.fps, sc.frame_start, sc.frame_end = 30, 1, 30
    sc.render.resolution_x, sc.render.resolution_y = rx, ry
    sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
    sc.view_settings.exposure = 0.9
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 85.0; cam.location = (0, 0, 1.5); cam.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.view_layer.update()
    return cam
def lamp(kind, w, exposure=0.0):
    o = bpy.data.objects.new("k", bpy.data.lights.new("k", kind)); o.data.energy = w; o.data.exposure = exposure
    sc.collection.objects.link(o); o.location = (1.0, 6.0, 1.0)
    o.rotation_euler = (math.radians(90), 0, math.radians(180))      # shining back at the camera
    return o
def report(tag, rx, ry, kind, w, exposure=0.0):
    cam = setup(rx, ry)
    lamp(kind, w, exposure)
    rr = fx.rain(sc.collection, cam, 8.0, far=12.0, d_min=1.0, seed=4)
    r = fx.streak_report(sc, [rr], None, background=0.0143)
    print("KIND %%s|%%d|%%s" %% (tag, r["visible_per_frame"], r["reads"]), flush=True)
report("point 200", 1920, 1080, "POINT", 200.0)
report("point 12.5 exposure +4", 1920, 1080, "POINT", 12.5, 4.0)
report("area 200", 1920, 1080, "AREA", 200.0)
report("sun 3", 1920, 1080, "SUN", 3.0)
report("point 200 4K", 3840, 2160, "POINT", 200.0)
report("point 200 9:16", 1080, 1920, "POINT", 200.0)
print("FX-KINDS-DONE")
'''


@needs_blender
def test_streak_report_counts_every_lamp_the_rain_pass_renders(tmp_path):
    # audit 2026-12-18: an area or sun lamp gave 0 visible streaks and a false "noise" WARNING; a lamp at +4
    # exposure was under-counted 6x (the shader emits energy x 2^exposure)
    f = tmp_path / "k.py"
    f.write_text(KINDS % (ROOT,))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "FX-KINDS-DONE" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    got = {l[5:].split("|")[0]: (int(l.split("|")[1]), l.split("|")[2] == "True")
           for l in r.stdout.splitlines() if l.startswith("KIND ")}
    base = got["point 200"][0]
    assert got["point 200"][1] and got["point 12.5 exposure +4"][0] == base, got   # the same light
    assert got["area 200"][1] and got["area 200"][0] > 0.5 * base, got   # 4x a point's ahead of it, 0 behind
    assert got["sun 3"][1], got                                                   # 3 W/m^2 everywhere: far more
    # READS_MIN is per frame, not per pixel area: the same rain reads alike at 4K and as a 9:16 frame
    for k in ("point 200 4K", "point 200 9:16"):
        assert got[k][1] and abs(got[k][0] - base) < 0.15 * base, (k, got)
