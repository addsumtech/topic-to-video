"""A small scene for the export-mapping test: brushed steel (anisotropy), a glazed coat at Blender's default coat
roughness 0.03, and a solid glass ball (transmission) of radius 0.05."""
import bpy


def build(k):
    from blender.kit import materials as M
    bpy.ops.mesh.primitive_cylinder_add(radius=0.03, depth=0.12, location=(-0.2, 0, 0.06))
    steel = bpy.context.active_object
    M.apply([steel], M.finish("brushed_steel", "#c6c6c8", "steel"))           # rough 0.22, anisotropic 0.75
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.04, location=(0, 0, 0.04))
    egg = bpy.context.active_object
    glaze = M.finish("ceramic", "#f1ede4", "glaze")
    p = glaze.node_tree.nodes["Principled BSDF"]
    p.inputs["Coat Weight"].default_value, p.inputs["Coat Roughness"].default_value = 1.0, 0.03
    M.apply([egg], glaze)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.05, location=(0.2, 0, 0.05))
    ball = bpy.context.active_object
    M.apply([ball], M.finish("glass", "#ffffff", "glass"))
    return {"objects": {"steel": steel, "egg": egg, "ball": ball}}


def pose(k, t):
    pass
