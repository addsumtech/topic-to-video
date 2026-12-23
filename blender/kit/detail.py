"""DETAIL — the finish pass a builder runs on a hero model (imported or self-built) so it stops reading as CG because it
is pristine (references/3d-engines.md, "The standard"). `scripts/model_check.py` MEASURES the tells (razor edges,
faceting, clay); this module FIXES them, sized to the shot:

    r = model_check.measure(model_check.read_model(glb), screen_px=1000)     # host side
    p = detail.plan(r)                    # plain Python: what to run and how wide, from the findings at that size
    # inside Blender:
    detail.edges(objs, p["bevel_m"])                       # bevel >= 1.5 px at the shot + harden / weighted normals
    detail.smooth(curved_objs, p["subdivide"])             # only when faceting was found
    m = detail.material("cover", "car_paint", "#f3f2ef", roughness=0.22)   # measured library first (materials.py)
    detail.wear(m, edge=0.3, cavity=0.4, scans={"fingerprints": 0.2, "smudges": 0.15, "dust": 0.2})
    detail.seams(m, [dict(point=(0, -0.5, 0), normal=(0, 1, 0), width=0.004)], space_ob=rig)
    detail.grain(m, 3 * detail.pixel_m(cam_distance, cam.data.lens))       # a close view: detail at ~3 px, in the colour
    detail.bake(objs, ppu=1000 / 3.85)                     # only for a GLB (the stage, model_check): Cycles-only layers
    # then model_check again: the razor / faceting / clay findings must be gone

Rules it keeps (each from a trial):
  - conservative wear: a near-new product (Phase 1) shows wear only where a highlight sweeps it, so the scan layers
    raise ROUGHNESS (materials.wear), edge wear is a light scuff, and cavity grime stays inside the crevices;
  - seams only where the real object has them: a panel gap the caller read off the reference (a plane through the
    model), or where two of the model's parts meet (the cavity layer darkens that join); never an invented part;
  - no text, brand or warning label with words: nothing here draws a glyph.
Cycles only (the Bevel and AO nodes); EEVEE and the glTF stage see the layers only after `bake`.
"""
import math

PX_EDGE = 1.5          # bevel width in screen pixels: model_check reads a bevel under 1 px as razor; 1.5 px keeps an
                       # edge highlight through the strip's foreshortening on a slanted face
MIN_EDGE_M = 0.0005    # a moulded or machined edge break is >= 0.5 mm: never bevel narrower, however far the camera
WEAR_DEFAULT = {"fingerprints": 0.2, "smudges": 0.15, "dust": 0.2}   # under materials.WEAR's 0.25: a whole hero model
                       # carries the layers on every face at once (picked on the scanner, 2026-12-18)


# ---- plain Python ----------------------------------------------------------------------------------------------

def bevel_width(extent_m, screen_px, px=PX_EDGE):
    """The bevel width (m) that is `px` screen pixels wide when the model's largest dimension `extent_m` spans
    `screen_px` pixels (model_check's --screen-px), never under MIN_EDGE_M."""
    if extent_m <= 0 or screen_px <= 0 or px <= 0:
        raise ValueError("detail.bevel_width: extent, screen size and px must be > 0")
    return max(px * extent_m / screen_px, MIN_EDGE_M)


def pixel_m(distance_m, lens_mm, width_px=1920, sensor_mm=36.0):
    """The size (m) of one screen pixel on a surface `distance_m` from the lens."""
    if min(distance_m, lens_mm, width_px, sensor_mm) <= 0:
        raise ValueError("detail.pixel_m: distance, lens, width and sensor must be > 0")
    return distance_m * sensor_mm / lens_mm / width_px


def plan(r):
    """What the finish pass must do, from a model_check.measure() result at the shot's --screen-px: bevel_m (always
    given: the width a NEW bevel needs at that size), edges (razor finding), subdivide (0, or 1 for faceting; measure
    again and raise it if the finding stays), wear (clay findings: no texture, one flat material), and the findings
    it acted on."""
    f = r.get("findings", [])
    has = lambda p: [x for x in f if x.startswith(p)]
    clay = has("materials: no texture map") + has("materials: one flat material")
    return {"bevel_m": bevel_width(max(r["bbox"]), r["screen_px"]),
            "edges": bool(has("razor edges")),
            "subdivide": 1 if has("faceting") else 0,
            "wear": bool(clay),
            "acted_on": has("razor edges") + has("faceting") + clay}


def check_seam(s):
    """A seam plane, validated: point (3), normal (3, any length), width m (the gap), depth m, within ((min3), (max3))
    or None. Returns it with a unit normal."""
    allowed = {"point", "normal", "width", "depth", "within"}
    if set(s) - allowed:
        raise ValueError("detail.seams: unknown keys %s" % sorted(set(s) - allowed))
    p, n = tuple(map(float, s["point"])), tuple(map(float, s["normal"]))
    k = math.sqrt(sum(x * x for x in n))
    if len(p) != 3 or len(n) != 3 or k == 0:
        raise ValueError("detail.seams: point and normal are 3-vectors, the normal non-zero: %r" % (s,))
    w, d = float(s.get("width", 0.004)), float(s.get("depth", 0.002))
    if not (0 < w < 0.05 and 0 < d < 0.05):
        raise ValueError("detail.seams: a panel gap is 0-5 cm wide and deep, got width %g depth %g" % (w, d))
    within = s.get("within")
    if within is not None:
        lo, hi = tuple(map(float, within[0])), tuple(map(float, within[1]))
        if len(lo) != 3 or len(hi) != 3 or any(a >= b for a, b in zip(lo, hi)):
            raise ValueError("detail.seams: within is ((x0, y0, z0), (x1, y1, z1)) with each min < max")
        within = (lo, hi)
    return {"point": p, "normal": tuple(x / k for x in n), "width": w, "depth": d, "within": within}


# ---- inside Blender --------------------------------------------------------------------------------------------

def _meshes(objs):
    return [o for o in objs if o.type == "MESH"]


def unit_m(ob, who):
    """Metres per local unit of `ob` (its world scale, parents and all): the ONE conversion for a width in metres handed
    to anything that works in an object's own units (a Bevel modifier's width, a seam's gap in its rig's space). A cm
    model (scale 0.01) or an inches rig (0.0254) gets the same metres as a scale-1 part. A non-uniform scale has no
    single answer (a local width is a different metre width per axis), so it is refused, naming `who` and the object."""
    k = ob.matrix_world.to_3x3().col
    s = [v.length for v in k]
    if max(s) - min(s) > 1e-6 * max(s):
        raise ValueError("%s: %s's world scale must be uniform for a width in metres, got %s; apply the scale "
                         "(Object > Apply > Scale) or pass a uniformly scaled object"
                         % (who, ob.name, tuple(round(x, 6) for x in s)))
    if s[0] <= 0:
        raise ValueError("%s: %s has zero scale" % (who, ob.name))
    return s[0]


def edges(objs, width, segments=3, angle=30.0):
    """Every hard edge (> `angle` deg) gets a bevel `width` m wide (plan()["bevel_m"]) with hardened normals, so it
    catches a highlight at the shot's size and the faces beside it stay flat; an object that already has a bevel at
    least that wide keeps it and gets a face-area Weighted Normal instead (big faces shade flat, the rounds blend).
    `width` is world metres whatever the object's or its rig's scale (unit_m: the modifier works in local units; a
    non-uniformly scaled object is refused). Returns the modifiers added."""
    import bpy
    if width <= 0:
        raise ValueError("detail.edges: width must be > 0")
    added = []
    for ob in _meshes(objs):
        local = width / unit_m(ob, "detail.edges")
        have = [m for m in ob.modifiers if m.type == "BEVEL" and m.width >= local * 0.999]
        if have:
            wn = ob.modifiers.new("detail_wnormal", "WEIGHTED_NORMAL")
            wn.keep_sharp, wn.weight = True, 50
            added.append(wn)
            continue
        for p in ob.data.polygons:          # harden normals needs smooth shading to split from
            p.use_smooth = True
        b = ob.modifiers.new("detail_bevel", "BEVEL")
        b.width, b.segments, b.limit_method = local, segments, "ANGLE"
        b.angle_limit = math.radians(angle)
        b.harden_normals = True
        b.miter_outer = "MITER_ARC"
        added.append(b)
    if added:
        bpy.context.view_layer.update()
    return added


def smooth(objs, levels=1):
    """Faceting (plan()["subdivide"]): smooth shading and a Catmull-Clark subdivision of `levels` FIRST in the stack
    (so a later bevel rounds the smoothed form), on curved parts only — the caller picks them: a box would melt."""
    if levels < 1:
        return []
    out = []
    for ob in _meshes(objs):
        for p in ob.data.polygons:
            p.use_smooth = True
        s = ob.modifiers.new("detail_subsurf", "SUBSURF")
        s.levels = s.render_levels = int(levels)
        while ob.modifiers[0] != s:
            ob.modifiers.move(ob.modifiers.find(s.name), 0)
        out.append(s)
    return out


def material(name, kind, colour, roughness=None, coat=None, coat_rough=None, clear=False):
    """A part's material: `kind` from the measured library first (materials.kinds(): its IOR / F0 measured; a clear
    plastic made an opaque pigmented part unless `clear`), else a manufactured finish (materials.FINISHES: fabric,
    soft_touch, ...). colour #rrggbb is the THING's colour; roughness the finish (cite it: it is not measured);
    coat / coat_rough a clear coat where the real finish has one (painted covers, gloss mouldings)."""
    from . import materials as M
    if kind in M.kinds():
        over = {"color": colour}
        if roughness is not None:
            over["roughness"] = roughness
        e = M.data()["materials"].get(kind, {})
        if "transmission" in e and not clear:
            over["transmission"] = 0.0
        m = M.measured(kind, name, **over)
    elif kind in M.FINISHES:
        m = M.finish(kind, colour, name)
        if roughness is not None:
            m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = roughness
    else:
        raise ValueError("detail.material: %r is neither a measured kind (%s) nor a finish (%s)"
                         % (kind, ", ".join(M.kinds()), ", ".join(sorted(M.FINISHES))))
    p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    if coat is not None:
        p.inputs["Coat Weight"].default_value = coat
    if coat_rough is not None:
        p.inputs["Coat Roughness"].default_value = coat_rough
    return m


def assign(mapping):
    """{material: [objects]} -> each object gets that material (the caller maps parts to materials)."""
    from . import materials as M
    for m, objs in mapping.items():
        M.apply(objs, m)


def _top(g, what):
    """The top layer's socket `what` ("Roughness" / "Normal"): the coat's when the material has one."""
    coat = g.p.inputs["Coat Weight"]
    return g.p.inputs[("Coat " if (coat.is_linked or coat.default_value > 0) else "") + what]


def _chain_bump(g, height, sockets):
    """A Bump of `height` (m) onto each socket, chained after whatever normal it already had."""
    for sock in sockets:
        prev = sock.links[0].from_socket if sock.is_linked else None
        b = g.node("ShaderNodeBump", {"Height": height, "Distance": 1.0, "Strength": 1.0})
        if prev is not None:
            g.nt.links.new(prev, b.inputs["Normal"])
        g.nt.links.new(b.outputs["Normal"], sock)


def _scalar(sock):
    return sock.links[0].from_socket if sock.is_linked else sock.default_value


def _colour(sock):
    return sock.links[0].from_socket if sock.is_linked else tuple(sock.default_value)


def wear(m, edge=0.0, cavity=0.0, scans=None, edge_radius=0.006, cavity_dist=0.025, grime="#6f665b", seed=0):
    """Wear layers on a part's material (a near-new product: keep them low; 0..1 each).
    edge: handling scuff on convex edges (Bevel-node curvature within `edge_radius` m, broken by a 1.5 cm noise):
      roughness up by 0.25 x edge and the colour toward `grime` by 8 % x edge — reads only where a highlight crosses.
    cavity: grime where parts meet and in crevices (1 - AO within `cavity_dist` m): the colour toward `grime` by
      35 % x cavity, roughness up by 0.2 x cavity.
    scans: {fingerprints|smudges|dust|scratches: amount} through materials.wear (CC0 ambientCG scans, roughness of the
      top layer); None = WEAR_DEFAULT, {} = none. Returns m."""
    from . import lookdev as L
    from . import materials as M
    L._unit(edge=edge, cavity=cavity)
    g = L._G.on(m, seed)
    base = g.p.inputs["Base Color"]
    if edge > 0 or cavity > 0:
        col, rough = _colour(base), _scalar(g.p.inputs["Roughness"])
        dirt = 0.0
        add_r = 0.0
        if edge > 0:
            e = g.m_("MULTIPLY", g.edge(edge_radius), g.mapr(g.noise(0.015, 3.0), 0.35, 0.65), clamp=True)
            dirt = g.lin(e, 0.08 * edge)
            add_r = g.lin(e, 0.25 * edge)
        if cavity > 0:
            c = g.mapr(g.cavity(cavity_dist), 0.05, 0.6, smooth=True)
            dirt = g.add(dirt, g.lin(c, 0.35 * cavity)) if edge > 0 else g.lin(c, 0.35 * cavity)
            add_r = g.add(add_r, g.lin(c, 0.2 * cavity)) if edge > 0 else g.lin(c, 0.2 * cavity)
        g.put(base, g.mixc(g.m_("MINIMUM", dirt, 1.0), col, grime))
        g.put(g.p.inputs["Roughness"], g.m_("MINIMUM", g.add(rough, add_r), 1.0))
    for kind, amount in (WEAR_DEFAULT if scans is None else scans).items():
        M.wear(m, kind, amount, seed=seed)
    return m


def grain(m, size, amount=0.5, stretch=None, rest=None, seed=0):
    """Detail at the finest size the shot shows, in the COLOUR: a fractal noise whose features are ~`size` metres (3 px:
    pixel_m) darkens the base colour in its lows and lightens it in its highs, by up to `amount`.
    `stretch`: a coordinate scale for fibres or grain, the long axis the smallest entry ((1, 1, 0.1): along z).
    `rest`: on a mesh that DEFORMS, the name of a point attribute holding each vertex's position at rest, in metres;
    without it the detail swims over the surface as it moves (a rigid object needs none).
    WHY (heartbeat film, 2026-12-23): tissue whose finest detail was ~10 px looked out of focus in a close view, and
    detail put in the bump alone was smoothed away again by the denoiser at 8 samples: it keeps what the ALBEDO shows.
    Measured there by surface_qa's `sharp`: 0.25-0.32 -> 0.41-0.51. Returns m."""
    from . import lookdev as L
    L._pos(size=size)
    L._unit(amount=amount)
    g = L._G.on(m, seed)
    co = g.node("ShaderNodeAttribute", attribute_name=rest).outputs["Vector"] if rest else None
    n = g.noise(size, detail=4.0, rough=0.6, co=co, stretch=stretch)
    base = g.p.inputs["Base Color"]
    col = _colour(base)
    col = g.mixc(g.lin(g.mapr(n, 0.52, 0.34, smooth=True), amount), col, g.mul(col, (0.3, 0.3, 0.3, 1.0)))
    col = g.mixc(g.lin(g.mapr(n, 0.54, 0.72, smooth=True), 0.4 * amount), col, (1.0, 1.0, 1.0, 1.0), "SCREEN")
    g.put(base, col)
    return m


def seams(m, planes, space_ob=None, shadow=0.7):
    """Panel gaps on material `m`: each plane (check_seam: point, normal, width m, depth m, within box) cuts a groove
    `width` wide where the surface crosses it — a bump `depth` deep on the base and the coat normal, the colour
    darkened by `shadow` in the gap (a real gap is dark: its walls hide the light), the gloss gone inside it.
    Points and boxes are in `space_ob`'s local space (the model's rig, so the seams ride with it), or world when None;
    the width is always metres. Only
    seams the real object has (read off the reference). Returns m."""
    from . import lookdev as L
    if not planes:
        return m
    pl = [check_seam(s) for s in planes]
    g = L._G.on(m)
    unit = 1.0                                         # metres per unit of the space the planes are given in
    if space_ob is None:
        co = g.node("ShaderNodeNewGeometry").outputs["Position"]
    else:
        tc = g.node("ShaderNodeTexCoord")
        tc.object = space_ob
        co = tc.outputs["Object"]
        unit = unit_m(space_ob, "detail.seams")       # an inches rig (X-57): 0.0254, so a 4 mm gap is 0.157 units
    sep = g.node("ShaderNodeSeparateXYZ", {"Vector": co}).outputs
    groove = None
    for s in pl:
        d = g.m_("ABSOLUTE", g.v("DOT_PRODUCT", g.v("SUBTRACT", co, s["point"]), s["normal"]))
        w = s["width"] / unit                                                   # the gap in the rig's units
        gv = g.mapr(d, w / 2, w * 0.15, smooth=True)                            # 1 in the gap, 0 off it
        if s["within"] is not None:
            for i in range(3):
                lo, hi = s["within"][0][i], s["within"][1][i]
                gv = g.m_("MULTIPLY", gv, g.m_("MULTIPLY", g.m_("GREATER_THAN", sep[i], lo),
                                                 g.m_("LESS_THAN", sep[i], hi)))
        groove = gv if groove is None else g.m_("MAXIMUM", groove, gv)
    base = g.p.inputs["Base Color"]
    g.put(base, g.mixc(g.m_("MULTIPLY", groove, shadow), _colour(base), (0.0, 0.0, 0.0, 1.0)))
    top_r = _top(g, "Roughness")
    g.put(top_r, g.mixf(groove, _scalar(top_r), 0.9))
    depth = max(s["depth"] for s in pl)
    socks = [g.p.inputs["Normal"]]
    if _top(g, "Normal") is not g.p.inputs["Normal"]:
        socks.append(_top(g, "Normal"))
    _chain_bump(g, g.lin(groove, -depth), socks)
    return m


def bake_res(area_m2, ppu, fill=0.6, lo=128, hi=4096):
    """The square map size that gives >= 1 texel per screen pixel on a part of `area_m2` at `ppu` screen pixels per
    metre, when its UV islands cover `fill` of the map (Smart UV Project packs ~0.6): a power of two in lo..hi."""
    need = ppu * math.sqrt(max(area_m2, 0.0) / fill)
    r = lo
    while r < need and r < hi:
        r *= 2
    return r


def bake(objs, ppu=None, res=1024, samples=8):
    """For a GLB (the glTF stage, model_check): UV-unwrap objects that have no UV map (Smart UV Project) and bake each
    one's Cycles-only inputs to image maps (materials.bake), at `res`, or sized per part for 1 texel per screen pixel
    when `ppu` (screen px per metre at the shot) is given (bake_res). Returns {object name: baked material}."""
    import bpy
    from . import materials as M
    out = {}
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in _meshes(objs):
        if not ob.data.uv_layers:
            bpy.ops.object.select_all(action="DESELECT")
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(island_margin=0.01)
            bpy.ops.object.mode_set(mode="OBJECT")
        if ob.active_material is None:
            continue
        r = res
        if ppu:
            me = ob.evaluated_get(dg).to_mesh()
            k = abs(ob.matrix_world.to_3x3().determinant()) ** (2.0 / 3.0)
            r = bake_res(sum(p.area for p in me.polygons) * k, ppu)
            ob.evaluated_get(dg).to_mesh_clear()
        out[ob.name] = M.bake(ob, res=r, samples=samples)
    return out
