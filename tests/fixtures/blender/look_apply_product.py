"""Run in Blender: a small product (a box and a lens ring) and a camera under a Cinematic Product Look's Blender preset
(the base look_blender.py, or a preset's as look.py install writes it), dump what it set as JSON to argv[-1]
(tests/test_look_product_blender.py). argv after "--": <look_blender dir> <out.json>"""
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
args = sys.argv[sys.argv.index("--") + 1:]
sys.path[:0] = [ROOT, args[0]]
import look_blender  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.04))
body = bpy.context.active_object
body.scale = (0.14, 0.04, 0.08)
body.data.materials.append(look_blender.material("matte_plastic"))
bpy.ops.mesh.primitive_cylinder_add(radius=0.025, depth=0.03, location=(0, -0.035, 0.04), rotation=(1.5707963, 0, 0))
ring = bpy.context.active_object
ring.data.materials.append(look_blender.material("anodized_aluminium"))
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
bpy.context.scene.collection.objects.link(cam)
cam.location = (0.3, -0.42, 0.16)
bpy.context.scene.camera = cam
look_blender.lens(cam, "hero")
r = look_blender.apply_look([body, ring], cam)
sc = bpy.context.scene
g = r["ground"]
bsdf = g.data.materials[0].node_tree.nodes["Principled BSDF"]
out = {"view": sc.view_settings.view_transform, "look": sc.view_settings.look, "lights": sorted(o.name for o in r["lights"]),
       "ground_z": min((g.matrix_world @ v.co).z for v in g.data.vertices),
       "low_z": min(min((o.matrix_world @ v.co).z for v in o.data.vertices) for o in (body, ring)),
       "env": [n.image.name for n in sc.world.node_tree.nodes if n.type == "TEX_ENVIRONMENT" and n.image],
       "lens": cam.data.lens, "sensor": cam.data.sensor_width, "ground_color": list(bsdf.inputs["Base Color"].default_value)[:3],
       "roles": [m.name for o in (body, ring) for m in o.data.materials], "preset": look_blender.LOOK.get("preset", "")}
json.dump(out, open(args[-1], "w"))
