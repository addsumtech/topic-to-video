"""A product studio for a device plate: a real studio photographed all round (an HDRI, Poly Haven CC0) as the light
and as what metal and glass mirror; a seamless sweep (a photographer's cyclorama: the floor curves up into the wall,
so there is no horizon line); a few soft boxes out of frame for the edges to catch.

Measured on the WorkBuddy spike (2026-11-07): three soft boxes alone left the aluminium clean but EMPTY — the user read
it as "not a real MacBook"; the HDRI is what the metal needed. A world of one flat colour drew a desk-to-wall horizon
line across the frame; the sweep removed it. Under AgX a screen's whites rendered grey: a device plate is viewed under
Standard (docskit.standard_view on the WorkBuddy film said the same of paper)."""
import math
import os

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
HDRI = os.path.join(HERE, "hdri", "studio_small_09_1k.hdr")


def _srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def world(strength=0.8, hdri=HDRI, rotation=0.0):
    """The HDRI as the world: a file path, or a library id (blender/kit/hdri.py, fetched to the cache if missing).
    `rotation` (radians about Z) turns it; hdri.rotation(id, azimuth, "blender") puts its key at a world azimuth."""
    sc = bpy.context.scene
    w = bpy.data.worlds.new("studio")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    if os.path.sep not in hdri:
        from . import hdri as library
        hdri = library.path(hdri)
    if not os.path.isfile(hdri):
        raise RuntimeError("the studio HDRI %s is missing — the kit ships it (blender/kit/hdri/)" % hdri)
    nt = w.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdri, check_existing=True)
    if rotation:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value[2] = rotation
        nt.links.new(nt.nodes.new("ShaderNodeTexCoord").outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    sc.view_settings.view_transform = "Standard"
    try:
        sc.view_settings.look = "None"
    except TypeError:
        pass
    return w


def sweep(ground="#c8d0cd", depth=60.0, rise=8.0, wall=40.0, half_width=80.0):
    """The cyclorama: a floor running from the lens (`depth` units toward it) into a quarter-circle of radius `rise`
    that turns up into a wall. Its colour is the ground the shot dissolves into."""
    prof = [(-depth + i * (depth + 6) / 40, 0.0) for i in range(41)]
    prof += [(6 + rise * math.sin(math.radians(90 * i / 24)), rise * (1 - math.cos(math.radians(90 * i / 24))))
             for i in range(1, 25)]
    prof += [(6 + rise, rise + i * wall / 10) for i in range(1, 11)]
    bm = bmesh.new()
    rows = [[bm.verts.new((x, y, z)) for y, z in prof] for x in (-half_width, half_width)]
    for j in range(len(prof) - 1):
        bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    me = bpy.data.meshes.new("sweep")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("sweep", me)
    bpy.context.scene.collection.objects.link(ob)
    for poly in me.polygons:
        poly.use_smooth = True
    m = bpy.data.materials.new("sweep")
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*_srgb(ground), 1)
    p.inputs["Roughness"].default_value = 0.55
    me.materials.append(m)
    return ob


def softboxes(target, scale=0.35):
    """Three soft boxes the lens never sees, aimed at `target`: above, left and behind. `scale` sets their share of the
    light (the HDRI does most of it)."""
    out = []
    for name, loc, size, energy in (("box_top", (0, -1.5, 9), (10, 6), 220), ("box_left", (-7, -2, 3), (3, 6), 160),
                                    ("box_back", (2, 7, 4), (8, 3), 90)):
        loc = Vector(loc) + Vector(target) - Vector((0, 0, 0.8))
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
        bx = bpy.context.object
        bx.name = name
        bx.scale = (size[0], size[1], 1)
        bx.rotation_euler = (Vector(target) - loc).to_track_quat("Z", "Y").to_euler()
        em = bpy.data.materials.new(name)
        em.use_nodes = True
        nt = em.node_tree
        nt.nodes.remove(nt.nodes["Principled BSDF"])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Strength"].default_value = scale * energy / (size[0] * size[1])
        nt.links.new(e.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
        bx.data.materials.append(em)
        bx.visible_camera = False
        out.append(bx)
    return out


def tune_cycles(samples=24):
    """Cycles as the spike measured it (~25 s a 1920x1080 frame on an M4's GPU at 24 samples): adaptive sampling,
    OIDN, fewer bounces, no caustics, persistent data (only the camera and the screen's picture change)."""
    sc = bpy.context.scene
    if sc.render.engine != "CYCLES":
        return
    sc.cycles.samples = int(samples)
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.04
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    # OIDN on the GPU (Metal on Apple Silicon): 25.6 -> 19.8 s a 1080p frame of the scanner bench at 24 spp, the
    # picture unchanged (2026-11-25). Keep the light tree on: off, the same frame took 46.7 s.
    if hasattr(sc.cycles, "denoising_use_gpu"):
        sc.cycles.denoising_use_gpu = True
    sc.cycles.use_light_tree = True
    sc.cycles.max_bounces, sc.cycles.glossy_bounces, sc.cycles.diffuse_bounces = 6, 4, 3
    sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
    sc.render.use_persistent_data = True


def product_light(objs, cam, strength=1.7, hdri_strength=0.7, key_side=-1, rim_strength=1.0, view="agx"):
    """The product studio of the craft study's films, around the objects `objs`, placed from the CAMERA:
      * the studio HDRI as what gloss and metal mirror (the WorkBuddy spike: soft boxes alone left metal EMPTY);
      * a broad soft KEY high on `key_side` (-1 = the lens' left) — the ramp across every large surface;
      * two tall STRIP lights behind-left and behind-right — the long gradient reflections and the rim that cut
        a curved product's silhouette out of its ground (B&O's lamellas in raking light, AirPods' edge lines);
      * a horizontal strip overhead — a highlight along every top edge and chamfer;
      * a weak FILL low on the other side so the shadow side keeps its form.
    Measured why (2026-11-11): under a flat-colour world with one key and one rim the ANC earbud rendered as a clay
    model (craft-study surface measure: 0 % modelled frames). Sizes and energies scale with the objects' extent,
    so the balance holds at any scene scale. `strength` scales every light alike. Returns the light objects.
    `view`: "agx" (white, light and glossy products: AgX keeps the highlight that draws an edge) or "neutral" (a
    product in a brand colour: Khronos PBR Neutral, made for product photography, kept a #e4572e shell at saturation
    0.72 where AgX gave 0.61, the target 0.80; on a white shell it went creamy and flattened the edge highlight —
    the scanner bench, 2026-11-25)."""
    from . import rigs
    lo, hi = _bounds(objs, "studio.product_light")
    world(strength=hdri_strength)
    _view(view, "studio.product_light")
    # product_soft's table (rigs.json) with the key and fill on `key_side` and the rims scaled; the HDRI unturned
    rig = rigs.get("product_soft", strength=strength)
    for L in rig["lights"]:
        if L["name"] in ("key", "fill"):
            L["at"][1] *= -key_side
        if L["name"] in ("strip_l", "strip_r"):
            L["irr"] *= rim_strength
    return _build(rigs.place(rig, lo, hi, cam.matrix_world.translation), "pl_", rig["lights"])


def rig(name, objs, cam, **overrides):
    """Light rig `name` (blender/kit/rigs.json; references/3d-engines.md says which for what) around the objects
    `objs`, placed from the camera: its HDRI as the world, turned so the HDRI's key sits at the rig's key azimuth, its
    view transform, its area lights. `overrides` change the rig's top-level fields (hdri, hdri_strength, key_azimuth,
    view, strength). The page builds the same rig with st.rig(name, subject, {cam}). Returns the light objects
    (turn_light swings them)."""
    from . import rigs
    lo, hi = _bounds(objs, "studio.rig")
    r = rigs.get(name, **overrides)
    R = rigs.place(r, lo, hi, cam.matrix_world.translation)
    world(strength=R["hdri_strength"], hdri=R["hdri"], rotation=R["rotation"]["blender"])
    _view(R["view"], "studio.rig")
    return _build(R, "rig_", r["lights"])


def _bounds(objs, who):
    objs = [o for o in objs if o.type == "MESH"]
    if not objs:
        raise ValueError("%s: no mesh objects to light" % who)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _view(view, who):
    sc = bpy.context.scene
    if view not in ("agx", "neutral"):
        raise ValueError('%s: view is "agx" or "neutral", not %r' % (who, view))
    try:
        if view == "neutral":
            sc.view_settings.view_transform = "Khronos PBR Neutral"
            sc.view_settings.look = "None"
        else:
            sc.view_settings.view_transform = "AgX"
            sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        if view == "neutral":
            raise RuntimeError("%s: this Blender has no Khronos PBR Neutral view (Blender 4.2+)" % who)


def _build(R, prefix, specs):
    """Blender area lights for a placement (rigs.place), hung from one empty at the subject's centre so turn_light()
    can swing the whole studio round it."""
    sc = bpy.context.scene
    centre = Vector(R["centre"])
    pivot = bpy.data.objects.new(prefix + "rig", None)
    sc.collection.objects.link(pivot)
    pivot.location = centre
    pivot.rotation_mode = "QUATERNION"
    pivot["up"] = tuple(R["frame_up"])
    out = []
    for L, spec in zip(R["lights"], specs):
        loc = Vector(L["pos"])
        data = bpy.data.lights.new(prefix + L["name"], "AREA")
        data.shape = "RECTANGLE"
        data.size, data.size_y = L["w"], L["h"]
        data.energy = L["energy"]
        data.color = L["color"]
        ob = bpy.data.objects.new(prefix + L["name"], data)
        sc.collection.objects.link(ob)
        # aim -Z at the centre; `long` is the local axis kept toward world up (rigs.json)
        ob.parent = pivot
        ob.location = loc - centre
        ob.rotation_euler = (centre - loc).to_track_quat("-Z", spec["long"]).to_euler()
        out.append(ob)
    return out


def turn_light(lights, degrees):
    """Swing the whole product studio (product_light's return) round the subject about the frame's up axis, by
    `degrees` from where product_light put it (absolute, not cumulative: call it per frame from pose()).
    WHY (craft study 2026-11-11): in the product films the light MOVES on a still product — B&O's raking light
    travels along the lamellas, Apple's strip reflections slide down a phone's edge — and a highlight that travels
    is what tells the eye "this is a hard, finished surface". A still render never shows it. The camera does not
    move, so a registered plate stays registered."""
    pivots = {o.parent for o in lights}
    if len(pivots) != 1 or None in pivots or "up" not in next(iter(pivots)):
        raise ValueError("studio.turn_light: pass the lights product_light returned (one pivot)")
    pivot = pivots.pop()
    from mathutils import Quaternion
    pivot.rotation_quaternion = Quaternion(Vector(tuple(pivot["up"])), math.radians(float(degrees)))
