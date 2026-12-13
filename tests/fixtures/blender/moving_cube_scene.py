"""A test scene for blender/runner.py's motion blur: a cube that pose() slides fast across the frame, with motion
blur on. Nothing is keyed here; the runner must make pose()'s motion visible to the shutter."""
import bpy


def build(k):
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    cube = bpy.context.object
    cube.name = "mover"
    bpy.ops.object.light_add(type="SUN")
    k.scene.render.use_motion_blur = True
    k.scene.render.motion_blur_shutter = 1.0
    return {"objects": {"mover": cube}, "anchors": {}}


def pose(k, t):
    bpy.data.objects["mover"].location = (-1.5 + 9.0 * t, 6.0, 0.0)    # 0.3 m a frame at 30 fps
