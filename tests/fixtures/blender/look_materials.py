"""One ball per material role of the sci_viz Look, each made by look_blender.material(role) (the Blender preset), for
the test that the page's Look.material(role) is what this exports through glTF (tests/test_look_materials.py)."""
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "assets", "looks", "sci_viz"))
import look_blender  # noqa: E402

ROLES = [k for k, v in look_blender.LOOK["materials"].items() if isinstance(v, dict)]


def build(k):
    objs = {}
    for i, role in enumerate(ROLES):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.04, location=(0.1 * i, 0, 0.04))
        ob = bpy.context.active_object
        ob.name = role
        ob.data.materials.append(look_blender.material(role))
        objs[role] = ob
    return {"objects": objs}


def pose(k, t):
    pass
