"""blender/kit/detail.py: the finish pass that fixes what model_check measures. Plain Python: the bevel width at the shot's
size, the plan read off model_check's findings, seam validation. Blender (skipped without it): a razor-edged, untextured
cube measures razor + clay, the pass (edges at plan width, measured material, wear, a seam, bake) clears both findings,
and a tiny CPU render shows the seam as a dark line on the face."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from blender.kit import detail  # noqa: E402
import model_check as mc  # noqa: E402
from test_blender_runner import BLENDER, needs_blender  # noqa: E402
from test_model_check import hull_flat, write_glb  # noqa: E402


def test_bevel_width_is_pixels_at_the_shot_size_with_a_physical_floor():
    assert detail.bevel_width(4.0, 1000) == pytest.approx(0.006)          # 1.5 px of 4 mm pixels
    assert detail.bevel_width(4.0, 1000, px=1.0) == pytest.approx(0.004)
    assert detail.bevel_width(0.1, 4000) == detail.MIN_EDGE_M             # a close-up: no sub-0.5 mm edge break
    with pytest.raises(ValueError):
        detail.bevel_width(0.0, 1000)


def test_plan_reads_model_checks_findings(tmp_path):
    cube = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float) * 0.3
    P, F, N, UV = hull_flat(cube)
    r = mc.measure(mc.read_model(write_glb(str(tmp_path / "c.glb"), P, F, N, UV)), screen_px=600)
    p = detail.plan(r)
    assert p["edges"] and p["wear"] and p["subdivide"] == 0
    assert p["bevel_m"] == pytest.approx(1.5 * 0.3 / 600)
    assert any(a.startswith("razor") for a in p["acted_on"]) and any("texture" in a for a in p["acted_on"])
    p2 = detail.plan({"bbox": [1, 1, 1], "screen_px": 1000, "findings": ["faceting: 30 % ..."]})
    assert p2["subdivide"] == 1 and not p2["edges"] and not p2["wear"]


def test_bake_size_gives_a_texel_per_screen_pixel():
    assert detail.bake_res(1.0, 1000) == 2048                  # 1 m2 at 1000 px/m over 60 % of the map: 1291 -> 2048
    assert detail.bake_res(0.0001, 1000) == 128                # a key: the floor
    assert detail.bake_res(100.0, 1000) == 4096                # capped


def test_seam_planes_are_validated():
    s = detail.check_seam({"point": (0, 0, 0), "normal": (0, 2, 0)})
    assert s["normal"] == (0.0, 1.0, 0.0) and s["width"] == 0.004 and s["within"] is None
    for bad in ({"point": (0, 0, 0), "normal": (0, 0, 0)},
                {"point": (0, 0, 0), "normal": (0, 1, 0), "width": 0.2},
                {"point": (0, 0, 0), "normal": (0, 1, 0), "within": ((0, 0, 0), (1, -1, 1))},
                {"point": (0, 0, 0), "normal": (0, 1, 0), "label": "CAUTION"}):
        with pytest.raises(ValueError):
            detail.check_seam(bad)


BL = r'''
import sys, os, bpy
sys.path.insert(0, %(root)r)
from blender.kit import detail
T = %(tmp)r
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0, 0, 0.15))
ob = bpy.context.object
plain = bpy.data.materials.new("plain")
ob.data.materials.append(plain)
bpy.ops.export_scene.gltf(filepath=os.path.join(T, "before.glb"), export_format="GLB", export_apply=True)
detail.edges([ob], %(width)r)
m = detail.material("shell", "car_paint", "#f2f1ee", roughness=0.2)
detail.wear(m, edge=0.3, cavity=0.4)
detail.seams(m, [dict(point=(0.02, 0, 0), normal=(1, 0, 0), width=0.004)])
detail.assign({m: [ob]})
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.location, cam.rotation_euler = (0, -1.0, 0.15), (1.5708, 0, 0)
cam.data.lens = 50
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sc.collection.objects.link(sun)
sun.rotation_euler = (0.6, 0.2, 0.3)
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"              # never the GPU in a test (it hung a session on 2026-12-18)
sc.cycles.samples = 8
sc.render.resolution_x, sc.render.resolution_y = 160, 120
sc.render.filepath = os.path.join(T, "r.png")
bpy.ops.render.render(write_still=True)
detail.bake([ob], res=128, samples=2)
bpy.ops.export_scene.gltf(filepath=os.path.join(T, "after.glb"), export_format="GLB", export_apply=True)
print("DETAIL-OK")
'''


@needs_blender
def test_the_pass_clears_razor_and_clay_and_draws_the_seam(tmp_path):
    from PIL import Image
    width = detail.bevel_width(0.3, 600)
    f = tmp_path / "t.py"
    f.write_text(BL % dict(root=ROOT, tmp=str(tmp_path), width=width))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0 and "DETAIL-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    before = mc.measure(mc.read_model(str(tmp_path / "before.glb")), screen_px=600)["findings"]
    after = mc.measure(mc.read_model(str(tmp_path / "after.glb")), screen_px=600)["findings"]
    assert any(x.startswith("razor") for x in before) and any("no texture" in x for x in before), before
    assert not any(x.startswith("razor") or x.startswith("materials") for x in after), after
    im = np.asarray(Image.open(tmp_path / "r.png").convert("L"), np.float32)
    # the seam plane x = 0.02 m crosses the front face at column 80 + 0.02 / (0.3 / face px): darker than its sides
    row = im[45:75].mean(0)
    face = row[60:100]
    k = int(np.argmin(face))
    assert face[k] < 0.9 * np.median(face), (k, face.round(0).tolist())


BL_RIG = r'''
import sys, os, bpy
sys.path.insert(0, %(root)r)
from blender.kit import detail
T = %(tmp)r
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
rig = bpy.data.objects.new("rig", None)           # a model in inches: its rig scales it to metres (NASA's X-57)
sc.collection.objects.link(rig)
rig.scale = (0.0254,) * 3
in_ = 1 / 0.0254
bpy.ops.mesh.primitive_cube_add(size=0.3 * in_, location=(0, 0, 0.15 * in_))
ob = bpy.context.object
ob.parent = rig
m = detail.material("shell", "car_paint", "#f2f1ee", roughness=0.2)
detail.seams(m, [dict(point=(0.02 * in_, 0, 0), normal=(1, 0, 0), width=0.004)], space_ob=rig)   # width in metres
detail.assign({m: [ob]})
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.location, cam.rotation_euler = (0, -1.0, 0.15), (1.5708, 0, 0)
cam.data.lens = 50
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sc.collection.objects.link(sun)
sun.rotation_euler = (0.6, 0.2, 0.3)
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 8
sc.render.resolution_x, sc.render.resolution_y = 160, 120
sc.render.filepath = os.path.join(T, "r.png")
bpy.ops.render.render(write_still=True)
print("DETAIL-OK")
'''


@needs_blender
def test_a_seam_s_width_is_metres_on_a_scaled_rig(tmp_path):
    # W2 (2026-12-18): on the X-57's inches rig a 4 mm gap compared against inch coordinates came out 0.1 mm wide
    from PIL import Image
    f = tmp_path / "t.py"
    f.write_text(BL_RIG % dict(root=ROOT, tmp=str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0 and "DETAIL-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    im = np.asarray(Image.open(tmp_path / "r.png").convert("L"), np.float32)
    face = im[45:75].mean(0)[60:100]
    assert face.min() < 0.9 * np.median(face), face.round(0).tolist()


BL_SCALE = r'''
import sys, bpy
sys.path.insert(0, %(root)r)
from blender.kit import detail
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc = bpy.context.scene
def world_bevel(ob):
    """World width of the bevel strip on the cube's front face: top of the part minus the front face's highest vertex."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    pts = [ob.matrix_world @ v.co for v in me.vertices]
    top, front = max(p.z for p in pts), min(p.y for p in pts)
    w = top - max(p.z for p in pts if abs(p.y - front) < 1e-7)
    ob.evaluated_get(dg).to_mesh_clear()
    return w
def part(obj_scale, rig_scale=None, rig_rot=(0, 0, 0)):
    """A 0.1 m cube in the world, whatever its object and rig scale."""
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    net = obj_scale * (rig_scale or 1.0)
    ob.scale = (0.1 / net,) * 3
    bpy.ops.object.transform_apply(scale=True)
    ob.scale = (obj_scale,) * 3
    if rig_scale:
        rig = bpy.data.objects.new("rig", None)
        sc.collection.objects.link(rig)
        rig.scale, rig.rotation_euler = (rig_scale,) * 3, rig_rot
        ob.parent = rig
    bpy.context.view_layer.update()
    return ob
want = 0.0005
for tag, ob in (("scale 1", part(1.0)), ("cm model", part(0.01)), ("inches rig", part(1.0, 0.0254)),
                ("turned rig x3 / part x0.2", part(0.2, 3.0, (0, 0, 0.7)))):
    detail.edges([ob], want)
    bpy.context.view_layer.update()
    print("EDGES %%s %%.6f" %% (tag, world_bevel(ob)))
# an existing bevel already wide enough in METRES keeps it (the have-check reads world widths too)
ob = part(1.0, 0.0254)
b = ob.modifiers.new("own", "BEVEL")
b.width = 0.0008 / 0.0254                    # 0.8 mm in inches
added = detail.edges([ob], want)
print("HAVE %%s" %% ",".join(m.type for m in added))
# a stretched part: one local width is a different metre width per axis
ob = part(1.0)
ob.scale = (1.0, 2.0, 1.0)
bpy.context.view_layer.update()
try:
    detail.edges([ob], want)
    print("STRETCH accepted")
except ValueError as e:
    print("STRETCH refused: %%s" %% e)
'''


@needs_blender
def test_a_bevel_s_width_is_metres_whatever_the_object_and_rig_scale(tmp_path):
    # audit 2026-12-18: 0.5 mm asked came out 0.005 mm on a cm model and 0.0127 mm on the X-57 inches rig
    f = tmp_path / "t.py"
    f.write_text(BL_SCALE % dict(root=ROOT))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    got = {l.split()[1] + " " + " ".join(l.split()[2:-1]): float(l.split()[-1])
           for l in r.stdout.splitlines() if l.startswith("EDGES ")}
    assert len(got) == 4, r.stdout[-2000:]
    for tag, w in got.items():
        assert w == pytest.approx(0.0005, rel=0.02), (tag, w)
    assert "HAVE WEIGHTED_NORMAL" in r.stdout, r.stdout[-2000:]
    assert "STRETCH refused" in r.stdout and "uniform" in r.stdout, r.stdout[-2000:]


BL_CO = r'''
import sys, os, bpy
sys.path.insert(0, %(root)r)
from blender.kit import lookdev as L
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 1
sc.cycles.use_denoising = False
sc.view_settings.view_transform = "Standard"
sc.render.resolution_x = sc.render.resolution_y = 9
sc.render.image_settings.file_format = "OPEN_EXR"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type, cam.data.ortho_scale = "ORTHO", 0.1
cam.location = (0, 0, 1)
for tag, obj_scale, rig_scale in %(cases)r:
    for o in [o for o in bpy.data.objects if o is not cam]:
        bpy.data.objects.remove(o)
    bpy.ops.mesh.primitive_plane_add(size=1.0)
    ob = bpy.context.active_object
    net = obj_scale * rig_scale
    ob.scale = (0.1 / net,) * 3                         # a 0.1 m plate in the world, whatever its scales
    bpy.ops.object.transform_apply(scale=True)
    ob.scale = (obj_scale,) * 3
    if rig_scale != 1.0:
        rig = bpy.data.objects.new("rig", None)
        sc.collection.objects.link(rig)
        rig.scale, rig.rotation_euler = (rig_scale,) * 3, (0, 0, 1.5708)
        ob.parent = rig
    m = bpy.data.materials.new("co")
    m.use_nodes = True
    g = L._G.on(m)
    em = g.node("ShaderNodeEmission")
    g.nt.links.new(g.node("ShaderNodeSeparateXYZ", {"Vector": g.co}).outputs[0], em.inputs["Strength"])
    g.nt.links.new(em.outputs[0], g.out.inputs["Surface"])
    ob.data.materials.append(m)
    sc.render.filepath = os.path.join(%(tmp)r, "co.exr")
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath)
    px = list(im.pixels)
    vals = px[0::4]                                      # red = the object x, wherever the rig turned it
    print("CO %%s %%.5f" %% (tag, max(vals) - min(vals)))
    bpy.data.images.remove(im)
'''


@needs_blender
def test_layers_added_to_a_material_measure_metres_on_a_scaled_object(tmp_path):
    # the same audit: wear / scan layers on an existing material (lookdev._G.on) read object units as metres, so a
    # fingerprint scan tiled at its real size came out 100x small on a cm model. Here: the object coordinate the
    # layers read, across a 0.1 m plate, spans the same metres at every object and rig scale.
    cases = [("scale 1", 1.0, 1.0), ("cm model", 0.01, 1.0), ("turned inches rig", 1.0, 0.0254)]
    f = tmp_path / "t.py"
    f.write_text(BL_CO % dict(root=ROOT, tmp=str(tmp_path), cases=cases))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    got = {" ".join(l.split()[1:-1]): float(l.split()[-1]) for l in r.stdout.splitlines() if l.startswith("CO ")}
    assert len(got) == 3, r.stdout[-2000:]
    for tag, span in got.items():                     # 9 px over 0.1 m: centres span 8/9 of it
        assert span == pytest.approx(0.1 * 8 / 9, rel=0.03), (tag, span)


def test_a_pixel_on_the_surface():
    assert detail.pixel_m(1.0, 36.0, 1920) == pytest.approx(1 / 1920)
    assert detail.pixel_m(0.1, 72.0, 960) == pytest.approx(0.05 / 960)
    with pytest.raises(ValueError):
        detail.pixel_m(0.0, 50.0)


GRAIN = r'''
import sys, os, bpy
sys.path.insert(0, %(root)r)
from blender.kit import detail, lookdev as L
T = %(tmp)r
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.mesh.primitive_plane_add(size=0.6, rotation=(1.5708, 0, 0))
ob = bpy.context.object
m = bpy.data.materials.new("tissue"); m.use_nodes = True
g = L._G.on(m)
px = detail.pixel_m(0.3, 50, 960)
g.put(g.p.inputs["Base Color"], g.mixc(g.mapr(g.noise(30 * px, 2.0), 0.35, 0.65), (0.35, 0.06, 0.06, 1), (0.8, 0.4, 0.36, 1)))   # nothing finer than ~10 px
ob.data.materials.append(m)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location, cam.rotation_euler = (0, -0.3, 0), (1.5708, 0, 0)
cam.data.lens = 50
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sc.collection.objects.link(sun)
sun.rotation_euler, sun.data.energy = (1.2, 0, 0.3), 3
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"              # never the GPU in a test
sc.cycles.samples, sc.cycles.use_denoising = 8, True
sc.render.resolution_x, sc.render.resolution_y = 960, 540
for name in ("plain", "grain"):
    if name == "grain":
        detail.grain(m, 3 * px)
    sc.render.filepath = os.path.join(T, name + ".png")
    bpy.ops.render.render(write_still=True)
print("GRAIN-OK")
'''


@needs_blender
def test_grain_takes_a_close_view_out_of_softness_through_the_denoiser(tmp_path):
    from PIL import Image
    import surface_qa
    f = tmp_path / "t.py"
    f.write_text(GRAIN % dict(root=ROOT, tmp=str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "GRAIN-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
    sharp = {k: surface_qa.soft_stats(np.asarray(Image.open(tmp_path / (k + ".png")).convert("RGB"))) for k in ("plain", "grain")}
    assert sharp["plain"]["sharp"] < surface_qa.SOFT < sharp["grain"]["sharp"], sharp
