"""A generated room plate behind a modelled object (references/3d-engines.md, "A generated room behind a modelled
object"; the Phase 5 pilot, film_work/visual_system/phase5/plate_run/). The plate is SEEN (composited in linear behind
the render, its pixels kept through the inverse of the view) and LIGHTS (projected from the fitted camera onto a proxy
room the lens never sees, plus lamps where the plate's lamps are).

    va = vanishing_point(segments_a); vb = vanishing_point(segments_b)    # agent: 2+ edges per wall direction, pixels
    fit = fit_camera((w, h), va, vb, (corner_x, corner_floor_y, corner_top_y), height=1.5,
                     verticals=[((x0, y0), (x1, y1)), ...], walls_square=True)   # agent: see fit_camera
    draw_check(plate_png, fit, check_png)          # host: the fitted room edges drawn back on the plate; look at it
    # inside Blender:
    to_linear(plate_png, plate_exr)                # through the inverse view; the round-trip error /255 per band
    place_camera(cam, fit)
    made = build(fit, plate_exr, lamps, ceiling=2.9)
    bpy.ops.render.render(write_still=True)        # to a multilayer EXR (build sets the output)
    composite(render_exr, plate_exr, out_png)

The fit's world: the floor is z = 0, the camera stands at (0, 0, height) level, looking +Y (right = +X), the principal
point on the vertical centre line. One picture has no scale: `height` (the plate prompt's camera height) gives the room
its metres. fit_camera, vanishing_point and draw_check are plain Python (PIL for the drawing); the rest needs bpy.
"""
import math

VIEW, LOOK = "AgX", "AgX - Medium High Contrast"     # the kit's view (render.configure)
PITCH_MAX_DEG = 1.0     # a fit is refused past this pitch: on a 1080p plate a pitch moves the wall top ~11 px a degree
                        # off the fitted room (audit 2026-12-18: -4 deg 46 px, -8 deg 88 px); 2 px of noise on four
                        # vertical edges measured a level camera within 0.1 deg (16:9, 1:1, 4K synthetic plates)


def vanishing_point(segments):
    """The least-squares crossing of 2+ image segments ((x0, y0), (x1, y1)) that run along one room direction."""
    a11 = a12 = a22 = b1 = b2 = 0.0
    for (x0, y0), (x1, y1) in segments:
        nx, ny = y1 - y0, x0 - x1                    # the segment's normal; its line is n . p = n . p0
        k = math.hypot(nx, ny)
        nx, ny = nx / k, ny / k
        c = nx * x0 + ny * y0
        a11, a12, a22, b1, b2 = a11 + nx * nx, a12 + nx * ny, a22 + ny * ny, b1 + nx * c, b2 + ny * c
    det = a11 * a22 - a12 * a12
    if len(segments) < 2 or abs(det) < 1e-9:
        raise ValueError("a vanishing point needs 2+ segments that are not parallel")
    return ((a22 * b1 - a12 * b2) / det, (a11 * b2 - a12 * b1) / det)


def pitch_deg(size, f, horizon, verticals):
    """The camera's pitch (deg, down < 0) from plate edges that are vertical in the room (`verticals`: segments
    ((x0, y0), (x1, y1)) along the corner, a door frame, a window side). A level camera draws them parallel to the
    plate's sides; a pitched one makes them converge on a vertical vanishing point straight above or below the centre,
    f / (sin p cos p) from the horizon, so each edge leans by (its x at the horizon - centre) / that distance."""
    w, _ = size
    cx = w / 2
    num = den = 0.0
    for (x0, y0), (x1, y1) in verticals:
        if abs(y1 - y0) < 0.05 * size[1]:
            raise ValueError("fit_camera: vertical edge %r is not vertical or too short (< 5 %% of the height)"
                             % (((x0, y0), (x1, y1)),))
        lean = (x1 - x0) / (y1 - y0)                       # dx per dy
        u = x0 + lean * (horizon - y0) - cx                # its x at the horizon, from the centre
        num, den = num + lean * u, den + u * u
    if den < (0.1 * w) ** 2:
        raise ValueError("fit_camera: no vertical edge 10 %% of the width off the centre (%d given): the pitch "
                         "cannot be measured; give the corner and a door or window side away from the middle"
                         % len(verticals))
    a = num / den                                          # 1 / (horizon - vertical VP)
    return math.degrees(0.5 * math.asin(max(-1.0, min(1.0, 2 * f * a))))


def fit_camera(size, vp_a, vp_b, corner, height, *, verticals, walls_square):
    """A LEVEL camera (a vertical lens shift puts the horizon off the centre) from the vanishing points of two wall
    directions and the room corner where those walls meet, `corner` = (x, floor y, wall-top y) in plate pixels.
    Refuses, loudly: a rolled camera (the two vanishing points at different heights), a PITCHED one (`verticals`: 1+
    plate edges that are vertical in the room, at least one 10 % of the width off the centre; they converge past
    PITCH_MAX_DEG, `pitch_deg`), both vanishing points on one side, a corner floor above the horizon.
    Perpendicular walls are ASSUMED, not checked: two vanishing points fit walls at any angle (at 80 / 100 deg the
    lens comes out +22 / -16 % and the corner depth +/-20 %, and draw_check still lands on every edge), so the caller
    must state it, walls_square=True, only for a rectangular room (the plate prompt asked for one; a bay window or an
    angled wall is not). Returns a JSON-able dict (with pitch_deg measured and the assumption recorded)."""
    if walls_square is not True:
        raise ValueError("fit_camera: the fit assumes the two walls are perpendicular, which their vanishing points "
                         "cannot show; pass walls_square=True only for a rectangular room, got %r" % (walls_square,))
    w, h = size
    cx = w / 2
    if abs(vp_a[1] - vp_b[1]) > 0.02 * h:
        raise ValueError("the vanishing points sit %.0f px apart in height: the camera is not level" %
                         abs(vp_a[1] - vp_b[1]))
    f2 = -(vp_a[0] - cx) * (vp_b[0] - cx)
    if f2 <= 0:
        raise ValueError("both vanishing points lie on one side of the centre: not two perpendicular walls")
    f, hz = math.sqrt(f2), (vp_a[1] + vp_b[1]) / 2
    xc, yf, yt = corner
    if yf <= hz:
        raise ValueError("the corner's floor point is not below the horizon (y %.0f vs %.0f)" % (yf, hz))
    p = pitch_deg(size, f, hz, verticals)
    if abs(p) > PITCH_MAX_DEG:
        raise ValueError("fit_camera: the vertical edges converge: the camera is pitched %.1f deg (over %.1f), which "
                         "a level camera with a lens shift cannot reproduce (the wall top lands ~11 px a degree off at "
                         "1080p); ask for a level camera in the plate prompt" % (p, PITCH_MAX_DEG))
    depth = f * height / (yf - hz)
    dirs = [[math.sin(t), math.cos(t)] for t in (math.atan((vp[0] - cx) / f) for vp in (vp_a, vp_b))]
    return dict(size=[w, h], f=f, cx=cx, horizon=hz, height=height, dirs=dirs, pitch_deg=p,
                walls_square="assumed by the caller",
                lens=36.0 * f / w,                   # mm on a 36 mm sensor fitted to the width
                shift_y=(hz - h / 2) / w,            # in widths; horizon ABOVE the centre: negative (pilot: 283 px)
                corner=[depth * (xc - cx) / f, depth], walltop=height * (yf - yt) / (yf - hz))


def project(fit, p):
    """A world point (x, y, z) to plate pixels."""
    x, y, z = p
    return (fit["cx"] + fit["f"] * x / y, fit["horizon"] - fit["f"] * (z - fit["height"]) / y)


def at(fit, xy, z):
    """The world point at height z seen at plate pixel xy (a lamp on the ceiling, a spot on the floor)."""
    t = (z - fit["height"]) * fit["f"] / (fit["horizon"] - xy[1])
    return (t * (xy[0] - fit["cx"]) / fit["f"], t, z)


def draw_check(plate_png, fit, out_png):
    """The fitted room edges (both walls' floor and top lines, the corner) in red on the plate: they must land on its
    baseboards and corner before anything is lit."""
    from PIL import Image, ImageDraw
    im = Image.open(plate_png).convert("RGB")
    dr = ImageDraw.Draw(im)
    cx, cy = fit["corner"]
    def edge(a, b, n=120):
        pts = [tuple(a[i] + (b[i] - a[i]) * k / n for i in range(3)) for k in range(n + 1)]
        dr.line([project(fit, p) for p in pts if p[1] > 0.3], fill=(255, 0, 0), width=3)
    for z in (0.0, fit["walltop"]):
        for d in fit["dirs"]:                        # each wall runs from the corner back toward the lens
            edge((cx - 12 * d[0], cy - 12 * d[1], z), (cx, cy, z))
    edge((cx, cy, 0.0), (cx, cy, fit["walltop"]), 2)
    im.save(out_png)


def _view(inverse=False):
    import os
    import bpy
    import PyOpenColorIO as ocio
    cfg = ocio.Config.CreateFromFile(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "colormanagement",
                                                  "config.ocio"))
    g = ocio.GroupTransform()
    g.appendTransform(ocio.LookTransform(src="Linear Rec.709", dst="Linear Rec.709", looks=LOOK))
    g.appendTransform(ocio.DisplayViewTransform(src="Linear Rec.709", display="sRGB", view=VIEW))
    return cfg.getProcessor(g, ocio.TRANSFORM_DIR_INVERSE if inverse else ocio.TRANSFORM_DIR_FORWARD
                            ).getDefaultCPUProcessor()


def _read(path):
    import numpy as np
    import OpenImageIO as oiio
    return np.asarray(oiio.ImageBuf(path).get_pixels(oiio.FLOAT), np.float32)


def _write(path, px, fmt):
    import numpy as np
    import OpenImageIO as oiio
    h, w, c = px.shape
    o = oiio.ImageOutput.create(path)
    o.open(path, oiio.ImageSpec(w, h, c, fmt))
    o.write_image(np.ascontiguousarray(px))
    o.close()


ROUNDTRIP_WARN = 3.0    # /255: a plate band whose 99th-percentile round-trip error passes this gets a WARNING. ~1 %
                        # of the range, about where a flat colour's step shows in 8 bits; the pilot's room was 0.02
SAT_BANDS = ((0.0, 0.2, "grey"), (0.2, 0.6, "tinted"), (0.6, 1.01, "saturated"))   # (max - min) / max of a pixel


def to_linear(png, exr):
    """The plate (display sRGB) to the scene-linear EXR that the kit's view maps back onto it. The view cannot make
    every display colour (AgX never reaches a display-saturated primary, and the inverse is clamped at 0), so the
    round trip is reported where it fails: returns {mean (/255, the pilot: 0.02), channel_max [r, g, b] /255, bands:
    {grey | tinted | saturated: {share, mean, p99, max} /255}} by each pixel's saturation (SAT_BANDS), and prints a
    WARNING naming every band whose p99 passes ROUNDTRIP_WARN (a saturated green ramp came back 120/255 off)."""
    import numpy as np
    import OpenImageIO as oiio
    disp = _read(png)[..., :3]
    lin = disp.reshape(-1, 3).copy()                 # applyRGB works in place
    _view(inverse=True).applyRGB(lin)
    lin = np.maximum(lin, 0).reshape(disp.shape)
    _write(exr, lin, oiio.FLOAT)
    back = _read(exr).reshape(-1, 3).copy()
    _view().applyRGB(back)
    e = np.abs(np.clip(back, 0, 1) - disp.reshape(-1, 3)) * 255
    d = disp.reshape(-1, 3)
    mx = d.max(1)
    sat = np.where(mx > 0, (mx - d.min(1)) / np.maximum(mx, 1e-9), 0.0)
    pe = e.max(1)
    bands = {}
    for lo, hi, name in SAT_BANDS:
        m = (sat >= lo) & (sat < hi)
        if m.any():
            bands[name] = {"share": float(m.mean()), "mean": float(pe[m].mean()),
                           "p99": float(np.percentile(pe[m], 99)), "max": float(pe[m].max())}
    rep = {"mean": float(e.mean()), "channel_max": [float(x) for x in e.max(0)], "bands": bands}
    bad = {k: v for k, v in bands.items() if v["p99"] > ROUNDTRIP_WARN}
    for k, v in bad.items():
        print("[roomplate] WARNING: %s pixels (%.0f %% of %s) come back %.1f/255 off at the 99th percentile (max "
              "%.0f): the view cannot make those colours, so the composite shifts them; desaturate the plate there "
              "or accept it" % (k, 100 * v["share"], png, v["p99"], v["max"]))
    return rep


def place_camera(cam, fit):
    """The fitted camera: level at the fit's height looking +Y, the lens and the vertical shift that put the horizon
    where the plate has it."""
    cd = cam.data
    cd.sensor_fit, cd.sensor_width = "HORIZONTAL", 36.0
    cd.lens, cd.shift_x, cd.shift_y = fit["lens"], 0.0, fit["shift_y"]
    cd.clip_start, cd.clip_end = 0.05, 100
    cam.location, cam.rotation_euler = (0, 0, fit["height"]), (math.pi / 2, 0, 0)


def build(fit, plate_exr, lamps, ceiling, unseen=1.4, floor_roughness=0.22):
    """The plate set-up around a scene that already holds the object, for Cycles: the proxy room (the two plate walls
    through the fitted corner, two unseen walls past the lens, the ceiling at `ceiling` m) emitting the plate projected
    from the fitted camera, `unseen` x the plate's mean where the plate shows nothing; a proxy floor that REFLECTS the
    plate's colour (an emissive one lit the object from below); the camera-only catcher floor (`floor_roughness`: the
    plate floor's gloss); every proxy surface a shadow catcher (unflagged, the room counted as inserted and the floor
    brightened 1.12x); `lamps` = [{at: (x, y) plate px, z: m, kind: "area"|"spot", size: m, energy: W, color}] where
    the plate's lamps are; a black world, the kit's view, the shadow-catcher pass and a multilayer EXR output."""
    import bpy
    import numpy as np
    from mathutils import Vector
    sc = bpy.context.scene
    assert sc.render.engine == "CYCLES", "shadow catchers are Cycles only"
    img = bpy.data.images.load(plate_exr, check_existing=True)
    img.colorspace_settings.name = "Linear Rec.709"          # the file holds scene-linear values
    mean = np.array(img.pixels[:], np.float32).reshape(-1, 4)[:, :3].mean(0)
    proj = bpy.data.objects.new("plate_projector", None)    # the projector stays at the fitted pose if the camera moves
    sc.collection.objects.link(proj)
    proj.location, proj.rotation_euler = (0, 0, fit["height"]), (math.pi / 2, 0, 0)
    w, h = fit["size"]

    def material(name, fallback, albedo=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        n, L = m.node_tree.nodes, m.node_tree.links
        n.remove(n["Principled BSDF"])
        tc, sep = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeSeparateXYZ")
        tc.object = proj
        L.new(tc.outputs["Object"], sep.inputs[0])

        def op(kind, x, y):
            o = n.new("ShaderNodeMath")
            o.operation = kind
            for i, s in enumerate((x, y)):
                if isinstance(s, (int, float)):
                    o.inputs[i].default_value = s
                else:
                    L.new(s, o.inputs[i])
            return o.outputs[0]
        nz = op("MULTIPLY", sep.outputs["Z"], -1.0)          # depth in front of the projector
        u = op("ADD", op("MULTIPLY", op("DIVIDE", sep.outputs["X"], nz), fit["f"] / w), fit["cx"] / w)
        v = op("ADD", op("MULTIPLY", op("DIVIDE", sep.outputs["Y"], nz), fit["f"] / h), 1 - fit["horizon"] / h)
        uv = n.new("ShaderNodeCombineXYZ")
        L.new(u, uv.inputs[0])
        L.new(v, uv.inputs[1])
        tex = n.new("ShaderNodeTexImage")
        tex.image, tex.extension, tex.interpolation = img, "CLIP", "Linear"
        L.new(uv.outputs[0], tex.inputs["Vector"])
        mix = n.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        L.new(op("MULTIPLY", tex.outputs["Alpha"], op("GREATER_THAN", nz, 0.05)), mix.inputs["Factor"])
        mix.inputs["A"].default_value = (*fallback, 1)
        L.new(tex.outputs["Color"], mix.inputs["B"])
        col = mix.outputs["Result"]
        if albedo:
            k = n.new("ShaderNodeMix")
            k.data_type, k.blend_type = "RGBA", "MULTIPLY"
            k.inputs["Factor"].default_value = 1.0
            L.new(col, k.inputs["A"])
            k.inputs["B"].default_value = (albedo, albedo, albedo, 1)
            sh = n.new("ShaderNodeBsdfDiffuse")
            L.new(k.outputs["Result"], sh.inputs["Color"])
        else:
            sh = n.new("ShaderNodeEmission")
            L.new(col, sh.inputs["Color"])
        L.new(sh.outputs[0], n["Material Output"].inputs["Surface"])
        return m

    def quad(name, pts, mat, cam_vis=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(p) for p in pts], [], [(0, 1, 2, 3)])
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        sc.collection.objects.link(ob)
        ob.visible_camera = cam_vis
        ob.is_shadow_catcher = True
        return ob

    # room axes: u along the first wall direction, v along the second; the plate walls through the corner, the unseen
    # ones 2 m behind and 4 m beside the lens (the pilot's box)
    da, db = Vector((*fit["dirs"][0], 0)), Vector((*fit["dirs"][1], 0))
    C = Vector((*fit["corner"], 0))
    uc, vc = C.dot(da), C.dot(db)
    us, vs = (uc, -math.copysign(2.0, uc)), (vc, -math.copysign(4.0, vc))
    P = {(i, j): us[i] * da + vs[j] * db for i in (0, 1) for j in (0, 1)}
    up = Vector((0, 0, ceiling))
    room = material("plate_room", tuple(unseen * mean))
    walls = [quad("plate_wall_%d" % k, [P[p], P[q], P[q] + up, P[p] + up], room)
             for k, (p, q) in enumerate((((0, 0), (0, 1)), ((0, 0), (1, 0)), ((1, 1), (0, 1)), ((1, 1), (1, 0))))]
    walls.append(quad("plate_ceiling", [P[(0, 0)] + up, P[(0, 1)] + up, P[(1, 1)] + up, P[(1, 0)] + up], room))
    # the floor's albedo: its radiance x 1.25 (the pilot's vinyl); 0.55 x the mean where the plate shows no floor
    floor = quad("plate_floor", [P[k] + Vector((0, 0, -0.003)) for k in ((0, 0), (0, 1), (1, 1), (1, 0))],
                 material("plate_floor", tuple(0.55 * mean), albedo=1.25))
    cm = bpy.data.materials.new("plate_catcher")
    cm.use_nodes = True
    p = cm.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.55, 0.55, 0.56, 1)
    p.inputs["Roughness"].default_value = floor_roughness
    catcher = quad("plate_catcher", [P[k] for k in ((0, 0), (0, 1), (1, 1), (1, 0))], cm, cam_vis=True)
    catcher.visible_diffuse = catcher.visible_glossy = catcher.visible_transmission = False
    catcher.visible_volume_scatter = False                   # the object sees the proxy floor, the lens this one
    made = []
    for i, L in enumerate(lamps):
        ld = bpy.data.lights.new("plate_%s_%d" % (L["kind"], i), "AREA" if L["kind"] == "area" else "SPOT")
        if L["kind"] == "area":
            ld.shape, ld.size = "SQUARE", L["size"]
        else:                                                # a downlight
            ld.shadow_soft_size, ld.spot_size, ld.spot_blend = L["size"], math.radians(80), 0.6
        ld.energy, ld.color = L["energy"], L.get("color", (1, 1, 1))
        lo = bpy.data.objects.new(ld.name, ld)
        sc.collection.objects.link(lo)
        lo.location = Vector(at(fit, L["at"], L["z"])) - Vector((0, 0, 0.01))   # pointing down
        made.append(lo)
    world = bpy.data.worlds.new("plate_black")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    sc.world = world
    sc.view_settings.view_transform, sc.view_settings.look = VIEW, LOOK
    sc.render.film_transparent = True
    bpy.context.view_layer.cycles.use_pass_shadow_catcher = True
    sc.render.image_settings.media_type = "MULTI_LAYER_IMAGE"
    sc.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    sc.render.image_settings.color_depth = "32"
    return dict(walls=walls, floor=floor, catcher=catcher, lamps=made, projector=proj)


def composite(render_exr, plate_exr, out_png, seed=0):
    """The render over the plate in linear (plate x shadow catcher under it), the view applied once, and the plate's
    own grain given to the CG pixels (the render is denoised clean; the grain is the flattest tiles' noise)."""
    import numpy as np
    import OpenImageIO as oiio
    inp, parts, k = oiio.ImageInput.open(render_exr), {}, 0
    while inp.seek_subimage(k, 0):                           # Blender 5 writes one EXR part per pass
        s = inp.spec()
        parts[s.getattribute("name").split(".", 1)[1]] = inp.read_image(k, 0, 0, s.nchannels, "float")
        k += 1
    inp.close()
    comb, scp = parts["Combined"], parts["Shadow Catcher"][..., :3]
    h, w = comb.shape[:2]
    buf = oiio.ImageBuf(plate_exr)
    if (buf.spec().width, buf.spec().height) != (w, h):
        buf = oiio.ImageBufAlgo.resize(buf, roi=oiio.ROI(0, w, 0, h, 0, 1, 0, 3))
    plate = np.asarray(buf.get_pixels(oiio.FLOAT), np.float32)[..., :3]
    a = np.clip(comb[..., 3:4], 0, 1)
    out = np.ascontiguousarray((comb[..., :3] + (1 - a) * plate * scp).reshape(-1, 3), np.float32)
    fwd = _view()
    fwd.applyRGB(out)
    disp = plate.reshape(-1, 3).copy()
    fwd.applyRGB(disp)
    lum = disp.reshape(h, w, 3).mean(-1)
    hp = lum[1:-1, 1:-1] - (lum[:-2, 1:-1] + lum[2:, 1:-1] + lum[1:-1, :-2] + lum[1:-1, 2:] + 4 * lum[1:-1, 1:-1]) / 8
    t = max(4, min(64, min(h, w) // 8))
    tiles = hp[:hp.shape[0] // t * t, :hp.shape[1] // t * t].reshape(hp.shape[0] // t, t, hp.shape[1] // t, t)
    grain = float(np.percentile(tiles.std(axis=(1, 3)), 5) * 1.6)   # the high-pass sees ~0.6 of the noise's std
    g = np.random.default_rng(seed).normal(0, grain, (h + 2, w, 1)).astype(np.float32)
    g = 0.25 * g[:-2] + 0.5 * g[1:-1] + 0.25 * g[2:]            # grain is not single-pixel
    disp = np.clip(out.reshape(h, w, 3) + a * g, 0, 1)
    _write(out_png, np.round(disp * 255).astype(np.uint8), oiio.UINT8)
    return grain
