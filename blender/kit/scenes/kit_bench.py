"""KIT BENCH scene — one fixed table-top scene that Blender Cycles renders and the three.js stage renders from the GLB
this same script exports, so both engines see the same geometry, materials, camera and light (scripts/kit_bench.py
runs it; references/3d-engines.md "Look development").

On it: a 24-patch ColorChecker on a matte black board and an 18 % grey card; a chrome sphere, a brushed-steel cylinder
(anisotropic), a gloss plastic cube in a brand colour (#e4572e), a satin plastic block with a printed mark, a glazed
ceramic egg, a glass sphere in front of a printed card (refraction), a Poly Haven leather scan swatch, a glossy
painted trefoil knot (highlight flow); on the kit's sweep under the kit's product light (studio.product_light).
Metres, floor at z = 0, the camera looks +Y. The layout is a bench choice, not a measured chart size.

params (JSON): cam "hero" | "macro"; part "all" (render) | "props" | "sweep" (what --glb exports); patches [24 linear
sRGB triples, chart order]; size [W, H] (the frame the dumped regions are in); pattern (the printed card's PNG);
swatch (a Poly Haven texture folder); dump (a path: write the lights, cameras and the patch/crop pixel regions there
as JSON, Y-up like glTF, for the stage page and the metrics); rig (a light rig, rigs.json: else the product light);
ground (the sweep's colour).
"""
import json
import math

# lens mm on a 36 mm sensor (Blender's default, horizontal fit), position and aim point
CAMS = {"hero": dict(lens=50, loc=(0.0, -1.62, 0.46), at=(0.0, 0.04, 0.07)),
        "macro": dict(lens=100, loc=(0.36, -1.0, 0.27), at=(0.33, -0.15, 0.035))}
SWATCH_TILE_M = 0.4     # Poly Haven brown_leather: 400 x 400 mm (api.polyhaven.com/info/brown_leather "dimensions")
# 100 % crops for the sheet: object -> the camera it is judged in
CROPS = {"chrome": "hero", "steel": "hero", "glass": "hero", "swatch": "macro", "mark": "macro"}
CROP_PX = 240


def _yup(v):
    return [round(v[0], 6), round(v[2], 6), round(-v[1], 6)]


def build(k):
    import bpy
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    from blender.kit import lookdev
    M, S = k.materials, k.studio
    p = k.params
    sc = k.scene
    if len(p.get("patches", [])) != 24:
        raise SystemExit("kit_bench scene: params.patches must hold the 24 ColorChecker colours")

    def mat(name, rgb, rough):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Roughness"].default_value = rough
        return m

    def obj(ob, name, m=None):
        ob.name = name
        if m is not None:
            ob.data.materials.clear()
            ob.data.materials.append(m)
        return ob

    def cube(name, size, loc, m, rot=(0, 0, 0)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
        ob = bpy.context.active_object
        ob.scale = size
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        return obj(ob, name, m)

    def plane(name, w, h, loc, rot, m):
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
        ob = bpy.context.active_object
        ob.scale = (w, h, 1)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        return obj(ob, name, m)

    def smooth(ob):
        for f in ob.data.polygons:
            f.use_smooth = True
        return ob

    props = []
    tilt = math.radians(-12)                      # the charts lean back 12 degrees
    lift = 0.08                                   # on a stand, so the front row hides no patch from either camera
    props.append(cube("stand", (0.50, 0.06, lift), (-0.20, 0.25, lift / 2), mat("stand", (0.03, 0.03, 0.03), 0.9)))
    # the ColorChecker: matte patches (roughness 0.9: a bench choice, no published value) on a matte black board
    chart = bpy.data.objects.new("chart", None)
    sc.collection.objects.link(chart)
    chart.location, chart.rotation_euler = (-0.30, 0.24, lift), (tilt, 0, 0)
    board = cube("cc_board", (0.27, 0.006, 0.19), (0, 0, 0.095), mat("cc_board", (0.012, 0.012, 0.012), 0.9))
    board.parent = chart
    props.append(board)
    patches = []
    for i, rgb in enumerate(p["patches"]):
        r, c = divmod(i, 6)
        pt = plane("cc_%02d" % (i + 1), 0.036, 0.036, (-0.105 + 0.042 * c, -0.0035, 0.158 - 0.042 * r),
                   (math.pi / 2, 0, 0), mat("cc_%02d" % (i + 1), rgb, 0.9))
        pt.parent = chart
        patches.append(pt)
    props += patches
    # an 18 % grey card (Kodak R-27 reflects 18 %): linear albedo 0.18
    grey_parent = bpy.data.objects.new("grey", None)
    sc.collection.objects.link(grey_parent)
    grey_parent.location, grey_parent.rotation_euler = (-0.02, 0.24, lift), (tilt, 0, 0)
    grey = cube("grey_card", (0.11, 0.004, 0.15), (0, 0, 0.075), mat("grey18", (0.18, 0.18, 0.18), 0.9))
    grey.parent = grey_parent
    props.append(grey)
    # a printed card behind a glass sphere: the pattern refracts (inverted) through the sphere
    card_parent = bpy.data.objects.new("card", None)
    sc.collection.objects.link(card_parent)
    card_parent.location, card_parent.rotation_euler = (0.31, 0.30, 0.0), (tilt, 0, 0)
    back = cube("card_back", (0.24, 0.004, 0.17), (0, 0.0025, 0.085), mat("card_back", (0.6, 0.6, 0.6), 0.8))
    back.parent = card_parent
    pm = mat("card_print", (1, 1, 1), 0.8)
    tex = pm.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(p["pattern"], check_existing=True)
    pm.node_tree.links.new(tex.outputs["Color"], pm.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    face = plane("card_print", 0.24, 0.17, (0, -0.0001, 0.085), (math.pi / 2, 0, 0), pm)
    face.parent = card_parent
    props += [back, face]
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.055, location=(0.31, 0.15, 0.055))
    glass = smooth(obj(bpy.context.active_object, "glass", M.finish("glass", "#ffffff")))
    # chrome: chromium F0 (0.549, 0.556, 0.554) linear (Hoffman 2013, "Background: Physics and Math of Shading",
    # SIGGRAPH course notes, metal F0 table) -> sRGB #c4c5c4
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.05, location=(-0.44, -0.08, 0.05))
    chrome = smooth(obj(bpy.context.active_object, "chrome", M.finish("polished_metal", "#c4c5c4")))
    # brushed steel: iron F0 (0.562, 0.565, 0.578) linear (same table) -> sRGB #c6c6c8
    bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=0.032, depth=0.13, location=(-0.30, -0.06, 0.065))
    steel = smooth(obj(bpy.context.active_object, "steel", M.finish("brushed_steel", "#c6c6c8")))
    M.chamfer(steel, 0.002)
    # glossy painted trefoil knot: x = sin t + 2 sin 2t, z = cos t - 2 cos 2t, depth = -sin 3t
    cu = bpy.data.curves.new("knot", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = "3D", 0.011, 8, 24
    sp = cu.splines.new("BEZIER")
    n, s = 120, 0.02
    sp.bezier_points.add(n - 1)
    pts = [(math.sin(t) + 2 * math.sin(2 * t), -math.sin(3 * t), math.cos(t) - 2 * math.cos(2 * t))
           for t in (2 * math.pi * i / n for i in range(n))]
    zc = -min(q[2] for q in pts) * s + 0.011
    for q, bp in zip(pts, sp.bezier_points):
        bp.co = (-0.13 + q[0] * s, -0.05 + q[1] * s, zc + q[2] * s)
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    sp.use_cyclic_u = True
    knot = bpy.data.objects.new("knot", cu)
    sc.collection.objects.link(knot)
    cu.materials.append(M.finish("enamel", "#1d4f91", name="paint"))
    # glazed ceramic: the kit's ceramic body under a clear glaze coat (coat 1.0, coat roughness 0.03: bench choices)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.042, location=(0.03, -0.07, 0.042 * 1.3))
    egg = bpy.context.active_object
    egg.scale = (1, 1, 1.3)
    cer = M.finish("ceramic", "#f1ede4", name="glazed_ceramic")
    cb = cer.node_tree.nodes["Principled BSDF"]
    cb.inputs["Coat Weight"].default_value, cb.inputs["Coat Roughness"].default_value = 1.0, 0.03
    egg = smooth(obj(egg, "ceramic", cer))
    gloss = cube("gloss", (0.07, 0.07, 0.07), (0.17, -0.12, 0.035), M.finish("gloss_plastic", "#e4572e"),
                 rot=(0, 0, math.radians(20)))
    M.chamfer(gloss, 0.004)
    satin = cube("satin", (0.11, 0.05, 0.045), (0.31, -0.17, 0.0225), M.finish("satin_plastic", "#e8e6e1"))
    M.chamfer(satin, 0.003)
    # the printed mark: pad-printed ink 0.1 mm proud of the block's front face
    tc = bpy.data.curves.new("mark", "FONT")
    tc.body, tc.size, tc.extrude, tc.align_x, tc.align_y = "KIT BENCH", 0.012, 0.00005, "CENTER", "CENTER"
    mark = bpy.data.objects.new("mark", tc)
    sc.collection.objects.link(mark)
    mark.location, mark.rotation_euler = (0.31, -0.17 - 0.025 - 0.00005, 0.0225), (math.pi / 2, 0, 0)
    tc.materials.append(M.finish("satin_plastic", "#1c1c1c", name="ink"))
    # the scan swatch: a 0.12 m leather tile tilted 30 degrees to the lens, UVs at the scan's real scale
    swm = lookdev.pbr_set(p["swatch"], SWATCH_TILE_M, tiling="uv", macro=0.0, name="swatch")
    sw = plane("swatch", 0.12, 0.12, (0.45, -0.13, 0.035), (math.radians(30), 0, 0), swm)
    for lp in sw.data.uv_layers.active.data:
        lp.uv = (lp.uv[0] * 0.12 / SWATCH_TILE_M, lp.uv[1] * 0.12 / SWATCH_TILE_M)
    sw.modifiers.new("thickness", "SOLIDIFY").thickness = 0.004
    props += [glass, chrome, steel, knot, egg, gloss, satin, mark, sw]

    sweep = S.sweep(ground=p.get("ground", "#c8d0cd"), depth=4.0, rise=1.5, wall=4.0, half_width=5.0)
    cam = k.camera

    def aim(name):
        c = CAMS[name]
        cam.data.lens, cam.data.sensor_width = c["lens"], 36.0
        cam.location = c["loc"]
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = (Vector(c["at"]) - Vector(c["loc"])).to_track_quat("-Z", "Y")
        bpy.context.view_layer.update()

    aim("hero")                                    # the studio is placed from the hero camera, kept for both
    # params.rig: a named light rig (rigs.json, scripts/rig_bench.py) instead of the product light
    lights = S.rig(p["rig"], props, cam) if p.get("rig") else S.product_light(props, cam)
    S.tune_cycles()
    if p.get("dump"):
        bpy.context.view_layer.update()
        W, H = p["size"]                           # the bench frame (an --glb run renders nothing, at 64 x 64)
        keep = sc.render.resolution_x, sc.render.resolution_y
        sc.render.resolution_x, sc.render.resolution_y = W, H

        def px(v):
            q = world_to_camera_view(sc, cam, v)
            return (q.x * W, (1 - q.y) * H)

        def box(ob, inset=1.0):
            pts = [px(ob.matrix_world @ (Vector(c) * inset)) for c in ob.bound_box]
            return [round(min(x for x, _ in pts)), round(min(y for _, y in pts)),
                    round(max(x for x, _ in pts)), round(max(y for _, y in pts))]
        cams, regions = {}, {}
        for name, c in CAMS.items():
            aim(name)
            cams[name] = dict(pos=_yup(c["loc"]), look=_yup(c["at"]), lens=c["lens"],
                              vfov=math.degrees(2 * math.atan(18.0 / c["lens"] * H / W)))
            # each patch's central half: a sample free of its edges
            regions[name] = dict(patches=[box(o, 0.5) for o in patches], grey=box(grey, 0.5),
                                 crops={o: [round(v) for v in px(dict(chrome=chrome, steel=steel, glass=glass,
                                                                      swatch=sw, mark=mark)[o].matrix_world.translation)]
                                        for o, cn in CROPS.items() if cn == name})
        sc.render.resolution_x, sc.render.resolution_y = keep
        out = []
        for L in lights:
            # w along the light's local X, h along its local Y (`up`, the direction of the h side)
            out.append(dict(name=L.name, pos=_yup(L.matrix_world.translation),
                            aim=_yup(L.parent.matrix_world.translation),
                            up=_yup(L.matrix_world.to_3x3().normalized() @ Vector((0, 1, 0))),
                            w=L.data.size, h=L.data.size_y, energy=L.data.energy, color=list(L.data.color)))
        env = sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value
        extra = {}
        if p.get("rig"):                         # what the page's st.rig is checked against
            from blender.kit import rigs
            lo, hi = S._bounds(props, "kit_bench")
            R = rigs.place(rigs.get(p["rig"]), lo, hi, CAMS["hero"]["loc"])
            extra = dict(rig=p["rig"], bounds=dict(min=_yup(lo), max=_yup(hi)), hdri=R["hdri"], rotation=R["rotation"])
        with open(p["dump"], "w") as fh:
            json.dump(dict(world_strength=env, view=sc.view_settings.view_transform, look=sc.view_settings.look,
                           size=[W, H], lights=out, cams=cams, regions=regions, crop_px=CROP_PX, **extra), fh, indent=1)
    aim(p.get("cam", "hero"))
    part = p.get("part", "all")
    chosen = {"all": props + [sweep], "props": props, "sweep": [sweep]}[part]
    return {"objects": {o.name: o for o in chosen}, "anchors": {}}


def pose(k, t):
    pass
