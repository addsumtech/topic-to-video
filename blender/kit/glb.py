"""GLB FOR THREE.JS — a Blender-built object exported for a film page's 3D stage (Stage3D.glb), optionally with its
ambient occlusion baked by Cycles into a second UV set (the hybrid: Blender's light, three.js's speed and page).

    glb.export(objs, "/film/models/scanner.glb", ao=2048)   # -> {"glb": path, "ao": ".../scanner_ao.png" | None}

WHY (measured on an MRI scanner rendered both ways, 2026-11-25, film_work/three_vs_blender):
- glTF's sheen has no weight. The exporter writes Principled "Sheen Tint" (white by default) as sheenColorFactor and
  drops "Sheen Weight", so a 0.25 sheen arrives in three.js as a full white one: a dark plinth and a slate fabric
  pad rendered light grey. Export folds the weight into the tint (and puts every input it changes back afterwards).
- glTF and Blender define other things differently too, measured on the kit bench (2026-12-15) and mapped here:
  ANISOTROPY: Cycles stretches the GGX lobe both ways (aspect = sqrt(1 - 0.9 a); alpha/aspect along the tangent,
  alpha*aspect across), glTF only roughens the tangent (alphaT = mix(alpha, 1, s^2)); the exporter copies a to s, so
  brushed steel (r 0.22, a 0.75) reached three 7x rougher along the tangent (0.58 against 0.085) and read as a matte
  grey tube. Export writes the roughness and strength that give Cycles' two alphas. COAT ROUGHNESS: the exporter skips
  a coat roughness equal to Blender's default 0.03, and glTF's default is 0 (a glazed ceramic arrived mirror-sharp).
  VOLUME: transmission exported with no thickness is a thin sheet in three (a glass ball showed the card behind it
  upright and undistorted; Cycles inverts and bends it); export adds KHR_materials_volume with the thickness of the
  material's own geometry (its smallest extent: a solid ball's diameter, a pane's thickness).
- The baked AO atlas gave the three.js render the contact darkening Cycles has (bore interior, base joints) for one
  ~100 s bake per model, not per frame. It darkens what the environment light reaches (three.js aoMap), so the page
  lights the model with an HDRI (Stage3D.hdri) for it to show.
The scene is left as it was: the bake works on a joined duplicate that is deleted afterwards (everything else, the
originals too, is hidden from render while it bakes: the duplicate occluded itself on its coplanar twin).
"""
import json
import math
import os
import struct

import bpy
import numpy as np

from . import render as _render


RENDERABLE = ("MESH", "CURVE", "FONT", "SURFACE", "META")


def _meshes(objs):
    out, seen = [], set()

    def walk(o):
        if o.name in seen:
            return
        seen.add(o.name)
        if o.type in RENDERABLE and not o.hide_render:
            out.append(o)
        for c in o.children:
            walk(c)
    for o in objs:
        walk(o)
    return out


def _gltf_fixups(mats):
    """Set the Principled inputs the glTF exporter would carry wrongly (module doc); returns [(socket, old value)] to
    put back after the export."""
    undo = []

    def put(sock, v):
        undo.append((sock, sock.default_value if not hasattr(sock.default_value, "__len__") else tuple(sock.default_value)))
        sock.default_value = v
    for m in mats:
        if not (m and m.use_nodes):
            continue
        for p in m.node_tree.nodes:
            if p.type != "BSDF_PRINCIPLED":
                continue
            i = p.inputs
            w = i["Sheen Weight"].default_value
            if 0 < w < 1 and not i["Sheen Weight"].is_linked:
                t = tuple(i["Sheen Tint"].default_value)
                put(i["Sheen Tint"], (t[0] * w, t[1] * w, t[2] * w, t[3]))
                put(i["Sheen Weight"], 1.0)
            a, r = i["Anisotropic"], i["Roughness"]
            if a.default_value > 0 and not a.is_linked and not r.is_linked:
                alpha = r.default_value ** 2
                aspect = math.sqrt(1 - 0.9 * min(a.default_value, 1.0))
                ax, ay = alpha / aspect, alpha * aspect                  # Cycles: along / across the tangent
                put(r, math.sqrt(ay))
                put(a, math.sqrt(max(ax - ay, 0.0) / (1 - ay)))          # glTF: alphaT = ay + s^2 (1 - ay)
            c = i["Coat Roughness"]
            if i["Coat Weight"].default_value > 0 and not c.is_linked and abs(c.default_value - 0.03) <= 1e-5:
                put(c, 0.03 + 2e-5)                                      # written, not taken for the default
    return undo


def _volume_thickness(model):
    """{material name: thickness (mesh units)} for every transmissive material of the model: the smallest extent of
    the faces carrying it."""
    out = {}
    me = model.data
    for k, m in enumerate(me.materials):
        if not (m and m.use_nodes):
            continue
        tw = [p.inputs["Transmission Weight"] for p in m.node_tree.nodes if p.type == "BSDF_PRINCIPLED"]
        if not any(s.is_linked or s.default_value > 0 for s in tw):
            continue
        vs = {v for f in me.polygons if f.material_index == k for v in f.vertices}
        if vs:
            co = [me.vertices[v].co for v in vs]
            out[m.name] = min(max(c[j] for c in co) - min(c[j] for c in co) for j in range(3))
    return out


def _add_volume(path, thickness):
    """Write KHR_materials_volume {thicknessFactor} into the exported GLB's materials named in `thickness`."""
    if not thickness:
        return
    with open(path, "rb") as fh:
        b = fh.read()
    n = struct.unpack("<I", b[12:16])[0]
    if b[:4] != b"glTF" or b[16:20] != b"JSON":
        raise RuntimeError("glb.export: %s is not a GLB the exporter wrote" % path)
    doc = json.loads(b[20:20 + n])
    hit = 0
    for m in doc.get("materials", []):
        t = thickness.get(m.get("name"))
        if t and "KHR_materials_transmission" in m.get("extensions", {}):
            m["extensions"].setdefault("KHR_materials_volume", {})["thicknessFactor"] = round(t, 6)
            hit += 1
    if not hit:
        return
    used = doc.setdefault("extensionsUsed", [])
    if "KHR_materials_volume" not in used:
        used.append("KHR_materials_volume")
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    rest = b[20 + n:]
    with open(path, "wb") as fh:
        fh.write(b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + len(rest)) + struct.pack("<I", len(js)) + b"JSON"
                 + js + rest)


def export(objs, path, ao=0, ao_distance=0.6, ao_samples=128, ground=True):
    """Export the objects (and their children) to `path` (.glb), modifiers applied. `ao` > 0 bakes Cycles ambient
    occlusion at that resolution into a second UV set (TEXCOORD_1) and writes <path>_ao.png beside it: occlusion by
    the exported objects only (export together what shades each other). `ground` adds a floor under their lowest point
    (contact darkening where they stand), for a page lit by the HDRI alone; a page whose floor or sweep is in its
    Stage3D.probe room gets that light from the probe, so bake without it (ground=False, blender_clip --no-ao-ground)."""
    if not path.endswith(".glb"):
        raise ValueError("glb.export: the path must end in .glb (%s)" % path)
    parts = _meshes(objs)
    if not parts:
        raise ValueError("glb.export: none of the objects is (or has) a renderable mesh")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    sc = bpy.context.scene
    view = bpy.context.view_layer
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.select_set(True)
    view.objects.active = parts[0]
    bpy.ops.object.duplicate()
    dups = list(bpy.context.selected_objects)
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.convert(target="MESH")            # bevels, booleans, text: real geometry
    view.objects.active = dups[0]
    if len(dups) > 1:
        bpy.ops.object.join()
    model = view.objects.active
    model.name = os.path.splitext(os.path.basename(path))[0]
    ao_path = None
    try:
        if ao:
            ao_path = os.path.splitext(path)[0] + "_ao.png"
            # the bake sees the model alone (and the ground plane, `ground`). The originals stand exactly where the
            # joined copy is: visible, every ray started on a coplanar twin and hit it at random (a lone ball baked to
            # median 102/255 instead of near white). Anything else the scene built (a sweep, a room) is lit on the
            # page by Stage3D.probe, so occluding with it would darken twice (kit bench, 2026-12-15).
            shown = [o for o in sc.objects if o is not model and not o.hide_render and o.type in RENDERABLE]
            for o in shown:
                o.hide_render = True
            try:
                _bake_ao(sc, model, int(ao), ao_path, ao_distance, ao_samples, ground)
            finally:
                for o in shown:
                    o.hide_render = False
        undo = _gltf_fixups(model.data.materials)
        try:
            bpy.ops.object.select_all(action="DESELECT")
            model.select_set(True)
            bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                                      export_lights=False, export_cameras=False)
        finally:
            for sock, v in reversed(undo):
                sock.default_value = v
        _add_volume(path, _volume_thickness(model))
    finally:
        me = model.data
        bpy.data.objects.remove(model, do_unlink=True)
        if me.users == 0:
            bpy.data.meshes.remove(me)
    return {"glb": path, "ao": ao_path}


def _bake_ao(sc, model, res, out, distance, samples, ground):
    layers = model.data.uv_layers
    if layers.new(name="ao") is None:
        raise RuntimeError("glb.export: the model already has the maximum number of UV sets; cannot add the AO atlas")
    # by index: a layer reference taken before new() dangles after it (the collection reallocates)
    layers.active_index = len(layers) - 1
    bpy.ops.object.select_all(action="DESELECT")
    model.select_set(True)
    bpy.context.view_layer.objects.active = model
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    model.data.uv_layers.active_index = 0   # the atlas is TEXCOORD_1; the model's own UVs stay TEXCOORD_0
    floor = None
    if ground:
        zmin = min((model.matrix_world @ v.co).z for v in model.data.vertices)
        bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, zmin))
        floor = bpy.context.active_object
    img = bpy.data.images.new(model.name + "_ao", res, res, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    added = []
    for m in model.data.materials:
        if not (m and m.use_nodes):
            continue
        n = m.node_tree.nodes.new("ShaderNodeTexImage")
        n.image = img
        m.node_tree.nodes.active = n
        added.append((m, n))
    if not added:
        raise RuntimeError("glb.export: the model has no node materials to bake its AO through")
    saved = _render.snapshot(sc)
    size = (sc.render.resolution_x, sc.render.resolution_y)
    cyc = (sc.cycles.samples, sc.cycles.device) if hasattr(sc, "cycles") else None
    world = sc.world
    try:
        _render.configure(sc, "cycles", "rgb", 64, 64, samples=samples)
        if sc.world is None:
            sc.world = bpy.data.worlds.new("ao_bake")
        dist = sc.world.light_settings.distance
        sc.world.light_settings.distance = distance
        bpy.ops.object.select_all(action="DESELECT")
        model.select_set(True)
        bpy.context.view_layer.objects.active = model
        bpy.ops.object.bake(type="AO", margin=16, uv_layer="ao")
        sc.world.light_settings.distance = dist
        px = np.empty(len(img.pixels), np.float32)
        img.pixels.foreach_get(px)
        if px.max() <= 0.0:
            # seen once on a busy GPU (2026-12-15): the bake returned without error and an all-black image
            raise RuntimeError("glb.export: the AO bake came out empty (all black); bake again")
        img.filepath_raw = out
        img.file_format = "PNG"
        img.save()
    finally:
        _render.restore(sc, saved)
        sc.render.resolution_x, sc.render.resolution_y = size
        if cyc:
            sc.cycles.samples, sc.cycles.device = cyc
        sc.world = world
        for m, n in added:
            m.node_tree.nodes.remove(n)
        bpy.data.images.remove(img)
        if floor is not None:
            fm = floor.data
            bpy.data.objects.remove(floor, do_unlink=True)
            bpy.data.meshes.remove(fm)
