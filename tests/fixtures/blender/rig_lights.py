"""Dump what blender/kit/studio lights a fixed two-object scene with, per case, as JSON (tests/test_rigs.py).
    blender -b --factory-startup --python rig_lights.py -- <out.json> '<cases JSON>'
A case is ["product_light", {kwargs}] or ["rig", name, {overrides}]. Each case starts from an empty scene."""
import json
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
from blender.kit import studio  # noqa: E402

out, cases = sys.argv[sys.argv.index("--") + 1:][:2]
res = []
for case in json.loads(cases):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0.3, 0.8, 0.2))
    a = bpy.context.object
    a.scale = (0.4, 0.2, 0.3)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, location=(-0.2, 0.6, 0.15))
    b = bpy.context.object
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.location = (1.5, -3.0, 1.2)
    cam.rotation_euler = (Vector((0.1, 0.7, 0.2)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    if case[0] == "product_light":
        lights = studio.product_light([a, b], cam, **case[1])
    else:
        lights = studio.rig(case[1], [a, b], cam, **case[2])
    bpy.context.view_layer.update()
    nt = sc.world.node_tree
    maps = [n for n in nt.nodes if n.type == "MAPPING"]
    env = [n for n in nt.nodes if n.type == "TEX_ENVIRONMENT"][0]
    res.append(dict(
        case=case, view=sc.view_settings.view_transform, look=sc.view_settings.look,
        world=dict(strength=round(nt.nodes["Background"].inputs["Strength"].default_value, 6),
                   rotation=round(maps[0].inputs["Rotation"].default_value[2], 6) if maps else 0.0,
                   image=os.path.basename(env.image.filepath)),
        lights=[dict(name=L.name, type=L.data.type, shape=L.data.shape, size=round(L.data.size, 6),
                     size_y=round(L.data.size_y, 6), energy=round(L.data.energy, 4),
                     color=[round(c, 6) for c in L.data.color], parent=L.parent.name if L.parent else None,
                     matrix=[round(v, 6) for row in L.matrix_world for v in row]) for L in lights]))
with open(out, "w") as fh:
    json.dump(res, fh, indent=1)
