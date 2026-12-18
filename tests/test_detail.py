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
