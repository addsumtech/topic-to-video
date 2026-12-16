"""A small scene for the AO-atlas test: one smooth ball standing on the ground, so almost all of its surface sees open
sky and its baked occlusion must read near white (only the contact point darkens); beside it a wall the scene builds
but does not export (a room, a sweep: on the page that is the probe's light, not the model's occlusion)."""
import bpy


def build(k):
    from blender.kit import materials as M
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.3, location=(0, 4, 0.3))
    ball = bpy.context.active_object
    for f in ball.data.polygons:
        f.use_smooth = True
    M.apply([ball], M.finish("satin_plastic", "#e8e8e6", "shell"))
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0.45, 4, 1.0))
    wall = bpy.context.active_object
    wall.scale = (0.05, 2.0, 2.0)
    return {"objects": {"ball": ball}}


def pose(k, t):
    pass
