"""Run in Blender: build a rod and a camera, apply the sci_viz Look's Blender preset, dump what it set as JSON to
argv[-1] (tests/test_look_blender.py)."""
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path[:0] = [ROOT, os.path.join(ROOT, "assets", "looks", "sci_viz")]
import look_blender  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cylinder_add(radius=0.006, depth=0.06, location=(0, 0, 0.006), rotation=(0, 1.5707963, 0))
rod = bpy.context.active_object
rod.data.materials.append(look_blender.material("neutral_paint"))
cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
bpy.context.scene.collection.objects.link(cam)
cam.location = (0.08, -0.31, 0.12)
bpy.context.scene.camera = cam
look_blender.lens(cam, "medium")
r = look_blender.apply_look([rod], cam)
sc = bpy.context.scene
g = r["ground"]
zs = [(g.matrix_world @ v.co).z for v in g.data.vertices]
lowest_rod = min((rod.matrix_world @ v.co).z for v in rod.data.vertices)
world = sc.world.node_tree.nodes
env = [n.image.name for n in world if n.type == "TEX_ENVIRONMENT" and n.image]
out = {"view": sc.view_settings.view_transform, "look": sc.view_settings.look, "exposure": sc.view_settings.exposure,
       "lights": sorted(o.name for o in r["lights"]), "verts": len(g.data.vertices), "ground_z": min(zs),
       "rod_z": lowest_rod, "env": env, "lens": cam.data.lens, "sensor": cam.data.sensor_width,
       "ground_color": list(g.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)[:3],
       "normal_z": g.data.polygons[0].normal.z, "size": r["size"],
       "specular": g.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value,
       "spreads": [o.data.spread for o in r["lights"] if o.type == "LIGHT" and o.data.type == "AREA"]}
json.dump(out, open(sys.argv[-1], "w"))
