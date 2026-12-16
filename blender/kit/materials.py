"""PRODUCT MATERIALS — the finishes the craft study saw on real products, as Principled BSDF presets.

WHY. The 2026-11-11 surface measure (references/craft-study.md, P8) put a number on what everyone sees between a B&O
frame and ours: in their films 54-92 % of frames show a large surface the light has MODELLED (a continuous ramp of
>= 25 luma across a region); in ours 10-29 %. A plate's parts carried roughness and coat values, but the ANC earbud
still rendered as a clay model: one flat grey per part. Two things were missing. The finish: each product surface is a
specific manufactured finish (Strebel's "design guide" names a material, a thickness, a finish and a process for every
part — so a film's object should too). And what the finish reflects: a glossy surface is only as interesting as the
studio it mirrors (see `studio.product_light`).

Each preset is a manufactured finish with the values that make it read as that finish under a studio light. `finish`
returns a material; `apply` sets it on objects. Colours are the THING's colours (sRGB hex), never the film's palette.

    m = materials.finish("gloss_plastic", "#f6f6f4", name="shell")
"""
import bpy

# name: the Principled inputs that distinguish it (the rest stay at Blender's defaults). Values chosen per finish:
#   gloss_plastic  injection-moulded, polished tool: low roughness under a clear coat (AirPods, TE keys' tops)
#   satin_plastic  bead-blasted tool: a broad soft sheen (most housings, Nothing's back)
#   soft_touch     rubberised paint: almost no specular, a velvet edge (remote controls, grips)
#   silicone       ear tips, seals: soft, a little subsurface glow at thin edges
#   anodized_alu   bead-blasted then anodised: a satin metal, faintly brushed (MacBook, Beolab, OP-1 field)
#   brushed_steel  long grain highlights across the brush direction
#   polished_metal chrome, stainless trims: a mirror, all of its look is what it reflects
#   copper         refrigerant tube, voice coils: warm metal, mid roughness
#   enamel         painted sheet steel (white goods): a glossy paint over a flat panel
#   pcb            solder mask over a green board: glossy, a little coat
#   ceramic        black chip packages, white ceramics: dense, low-sheen
#   glass          cover glass, lenses, clear polycarbonate (Dyson's bin)
#   fabric         speaker cloth (B&O): matte with sheen at grazing angles
#   wood           oiled oak (B&O lamellas): matte, warm
FINISHES = {
    "gloss_plastic": dict(rough=0.14, coat=1.0, coat_rough=0.04, sss=0.04),
    "satin_plastic": dict(rough=0.38, coat=0.0),
    "soft_touch": dict(rough=0.72, spec=0.25, sheen=0.25),
    "silicone": dict(rough=0.42, sss=0.35, spec=0.35),
    "anodized_alu": dict(rough=0.3, metal=1.0, aniso=0.35),
    "brushed_steel": dict(rough=0.22, metal=1.0, aniso=0.75),
    "polished_metal": dict(rough=0.06, metal=1.0),
    "copper": dict(rough=0.22, metal=1.0, aniso=0.2),
    "enamel": dict(rough=0.2, coat=0.7, coat_rough=0.06),
    "pcb": dict(rough=0.3, coat=0.5, coat_rough=0.1),
    "ceramic": dict(rough=0.32, spec=0.5),
    "glass": dict(rough=0.02, transmission=1.0, ior=1.47),
    "fabric": dict(rough=0.9, spec=0.15, sheen=0.6),
    "wood": dict(rough=0.55, spec=0.35),
}


def _lin(hexc):
    h = hexc.lstrip("#")
    if len(h) != 6:
        raise ValueError("materials: colour must be #rrggbb, got %r" % hexc)
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


def _set(p, names, v):
    """Set the first Principled input that exists under one of `names` (input names moved between Blender 3, 4, 5)."""
    for n in names:
        if n in p.inputs:
            p.inputs[n].default_value = v
            return True
    return False


def finish(kind, colour, name=None, emit=None):
    """A material of the manufactured finish `kind` in `colour` (#rrggbb). `emit` = (#rrggbb, strength) for a part
    that glows (an LED, a lit screen). Raises on an unknown finish: a guessed finish is a wrong object."""
    if kind not in FINISHES:
        raise ValueError("materials: unknown finish %r — one of %s" % (kind, ", ".join(sorted(FINISHES))))
    f = FINISHES[kind]
    m = bpy.data.materials.new(name or kind)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = _lin(colour)
    p.inputs["Roughness"].default_value = f["rough"]
    p.inputs["Metallic"].default_value = f.get("metal", 0.0)
    _set(p, ("Specular IOR Level", "Specular"), f.get("spec", 0.5))
    _set(p, ("Coat Weight", "Clearcoat"), f.get("coat", 0.0))
    _set(p, ("Coat Roughness", "Clearcoat Roughness"), f.get("coat_rough", 0.03))
    _set(p, ("Subsurface Weight", "Subsurface"), f.get("sss", 0.0))
    if f.get("sss"):
        _set(p, ("Subsurface Radius",), (0.6, 0.35, 0.25))
        _set(p, ("Subsurface Scale",), 0.05)
    _set(p, ("Anisotropic",), f.get("aniso", 0.0))
    _set(p, ("Sheen Weight", "Sheen"), f.get("sheen", 0.0))
    _set(p, ("Transmission Weight", "Transmission"), f.get("transmission", 0.0))
    if "ior" in f:
        _set(p, ("IOR",), f["ior"])
    if emit:
        _set(p, ("Emission Color", "Emission"), _lin(emit[0]))
        _set(p, ("Emission Strength",), float(emit[1]))
    return m


def apply(objs, m):
    """Give every object in `objs` the material `m` (replacing what it had)."""
    for ob in objs:
        if ob.type != "MESH":
            continue
        ob.data.materials.clear()
        ob.data.materials.append(m)


def chamfer(ob, width, segments=3):
    """A small bevel on every hard edge so the edge catches a highlight (the craft study: OP-XY's keys, MacBook's lid
    edge). `width` in the object's units; harden normals keep the faces flat between the rounded edges."""
    if width <= 0:
        raise ValueError("materials.chamfer: width must be > 0")
    bev = ob.modifiers.new("chamfer", "BEVEL")
    bev.width = width
    bev.segments = segments
    bev.limit_method = "ANGLE"
    if hasattr(bev, "harden_normals"):
        bev.harden_normals = True
    return bev


def micro(m, low=0.7, high=1.6, scale=3.0):
    """Micro-surface: a broad smudge noise (object space) varies the finish's roughness and coat roughness over a narrow
    band (x `low` .. x `high` of their values), so a large gloss face reflects the studio unevenly, as a moulded or
    painted part does, instead of a perfect CG mirror. Opt-in: on the scanner bench (2026-11-25) it softened the
    strip reflection along a gloss edge, subtle at 1080p; keep it off a hero polished metal or glass (a clean finish
    reads as polish). Returns the material."""
    if not (m and m.use_nodes):
        raise ValueError("materials.micro: a node material from finish() is needed")
    nt = m.node_tree
    p = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if p is None:
        raise ValueError("materials.micro: %s has no Principled BSDF" % m.name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    linked = 0
    for sock in ("Roughness", "Coat Roughness"):
        if sock not in p.inputs or p.inputs[sock].is_linked:
            continue
        if sock == "Coat Roughness" and p.inputs["Coat Weight"].default_value <= 0:
            continue                       # no coat: its roughness shows nothing
        base = p.inputs[sock].default_value
        if base <= 0:
            continue
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = base * low
        mr.inputs["To Max"].default_value = min(1.0, base * high)
        nt.links.new(nz.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], p.inputs[sock])
        linked += 1
    if not linked:
        raise ValueError("materials.micro: %s has no roughness above 0 to vary" % m.name)
    return m


# ------------------------------------------------------------------------------------------- measured materials
# MEASURED — the finishes product films and science explainers need, from measured values (measured.json beside this
# module: physicallybased.info, CC0, plus the carbon-fibre sources), with scan-based imperfections on top.
#
#     m = materials.measured("gold")                               # a polished conductor: F0 + F82 edge tint
#     m = materials.measured("plastic_pc", color="#c8302a", transmission=0, roughness=0.3)   # a pigmented PC part
#     materials.wear(m, "fingerprints", 0.5)                      # roughness from a CC0 scan, stochastically tiled
#     m2 = materials.bake(ob)                                      # the wear baked to UV maps, for the glTF stage
#
# METALS: Base Color = F0, Specular Tint = the F82 edge tint (Blender's Principled metal is the F82-tint model; on
# 2026-12-15 a Cycles render of gold, copper, titanium and chromium put it within 0.04 of the physical-conductor BSDF fed
# the same entry's complex IOR at grazing angles; the Gulbrandsen tint the v1 API calls specularColor was 0.2 off for
# gold). DIELECTRICS: base colour, IOR, transmission. Roughness: the database's (0 = polished); a finish's roughness
# has no measured value: pass `roughness=` and say where it came from. Dispersion (an entry with an Abbe number) is a
# second, Cycles-only material output: three Glass BSDFs at the IOR of 630/532/465 nm (Cauchy fit through n_d and
# V_d), one per colour channel; the active output stays the Principled BSDF, which is what the glTF exporter reads.
# GLTF: a measured material exports as base colour, metallic, roughness, KHR_materials_ior, _transmission, _clearcoat,
# _specular (specularColor carries the F82 tint, but glTF's metal Fresnel is Schlick to white, so three.js drops the edge
# tint) and _anisotropy (a constant; the stage reads it along the UV tangent, not
# Cycles' object axis). Procedural or scan layers (brushed streaks, carbon twill, wear) are Cycles-only until `bake`.
import json as _json
import math
import os as _os

from . import lookdev as _ld

MEASURED_JSON = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "measured.json")
SCANS = _os.path.join(_os.path.expanduser("~"), ".topic-to-video", "assets", "ambientcg")
_FRAUNHOFER = (0.48613, 0.58756, 0.65627)            # F, d, C lines (um): V_d = (n_d - 1) / (n_F - n_C)
_RGB_UM = (0.630, 0.532, 0.465)                      # the wavelengths a channel stands for (as the carbon-fibre data)
_DB = None


def data():
    """measured.json, read once."""
    global _DB
    if _DB is None:
        with open(MEASURED_JSON, encoding="utf-8") as fh:
            _DB = _json.load(fh)
    return _DB


def kinds():
    return sorted(data()["materials"]) + ["brushed_steel", "carbon_fibre"]


def _clamp3(c):
    return tuple(min(1.0, max(0.0, float(x))) for x in c)


def cauchy_ior(n_d, abbe, um):
    """IOR at wavelength `um` from n_d and the Abbe number V_d, by a two-term Cauchy fit n = A + B / um^2."""
    f, d, c = _FRAUNHOFER
    b = (n_d - 1.0) / abbe / (1.0 / f ** 2 - 1.0 / c ** 2)
    return n_d - b / d ** 2 + b / um ** 2


def conductor_f0(n, k, n0=1.0):
    """Normal-incidence reflectance of a conductor (n, k) seen from a medium of index n0."""
    return ((n - n0) ** 2 + k ** 2) / ((n + n0) ** 2 + k ** 2)


def measured(kind, name=None, **over):
    """A Principled material of `kind` (kinds()) from measured values. Overrides: color (#rrggbb sRGB, the THING's
    colour: a pigmented plastic, a car's paint), roughness (a finish; unmeasured, cite it), transmission (0 makes a
    clear plastic an opaque pigmented part). brushed_steel: stainless steel's F0/F82 with hairline grain (_brushed).
    porcelain: a clear glaze over a translucent body (_porcelain). carbon_fibre: see _carbon_fibre. Raises on an
    unknown kind or override."""
    bad = set(over) - {"color", "roughness", "transmission"}
    if bad:
        raise ValueError("materials.measured: unknown override(s) %s (color, roughness, transmission)" % sorted(bad))
    if kind == "carbon_fibre":
        if over:
            raise ValueError("materials.measured: carbon_fibre takes no overrides")
        return _carbon_fibre(name or kind)
    mats = data()["materials"]
    e = mats.get("stainless_steel" if kind == "brushed_steel" else kind)
    if e is None:
        raise ValueError("materials.measured: unknown kind %r — one of %s" % (kind, ", ".join(kinds())))
    metal = bool(e.get("metal"))
    if "transmission" in over and (metal or "transmission" not in e):
        raise ValueError("materials.measured: %s is not a transmissive entry" % kind)
    g = _ld._G(name or kind, "object", 1.0, 0, False)
    col = _lin(over["color"])[:3] if "color" in over else _clamp3(e["color"])
    rough = float(over.get("roughness", e["roughness"]))
    sock = {}
    if kind == "brushed_steel":
        sock.update(_brushed(g, float(over.get("roughness", FINISHES["brushed_steel"]["rough"]))))
        rough = sock.pop("Roughness")
    if metal:
        sock["Specular_Tint"] = (*_clamp3(e["f82_tint"]), 1.0)
    else:
        sock["IOR"] = e["ior"]
        trans = float(over.get("transmission", e.get("transmission", 0.0)))
        sock["Transmission_Weight"] = trans
        if kind == "car_paint":              # the entry is the clear topcoat over a pigmented base (its description)
            sock.update(Coat_Weight=1.0, Coat_IOR=e["ior"], Coat_Roughness=rough)
            rough = 0.5                      # the pigment layer's roughness is not in the data: Blender's default
        elif kind == "porcelain":
            sock.update(_porcelain(e, rough))
            rough = 0.5                      # the body under the glaze: its own sheen is hidden by the matched coat IOR
        if trans > 0 and e.get("abbe"):
            _dispersion(g, e, col, rough)
    return g.done((*col, 1.0), rough, None, 1.0 if metal else 0.0, **sock)


def _brushed(g, r0):
    """Hairline grain: ambientCG Metal009's roughness map (measured.json "grain"), box-tiled in object space. Roughness =
    r0 (the finish's mean, hand-set) + the map's own variation about its median; the same map as a bump (grooves); the
    anisotropy (FINISHES, hand-set) along the hairlines, which box projection lays along object Y, or X on faces that
    face Y (probed by render 2026-12-15). Tile size and groove depth: set on the sheet beside the photo."""
    s = data()["grain"]["brushed"]
    raw = g.rgb3(g.scan(scan_map("brushed"), s["tile_m"]))[0]
    a = [g.m_("ABSOLUTE", c) for c in g.node("ShaderNodeSeparateXYZ", {
        "Vector": g.node("ShaderNodeTexCoord").outputs["Normal"]}).outputs]
    fy = g.m_("GREATER_THAN", a[1], g.m_("MAXIMUM", a[0], a[2]))
    tang = g.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
    g.nt.links.new(g.mixc(fy, (0.0, 1.0, 0.0, 1.0), (1.0, 0.0, 0.0, 1.0)), tang.inputs["Vector"])
    bump = g.node("ShaderNodeBump", {"Height": g.lin(raw, s["depth_m"]), "Distance": 1.0, "Strength": 1.0})
    return {"Roughness": g.m_("MULTIPLY_ADD", raw, 1.0, r0 - s["median"], clamp=True),
            "Anisotropic": FINISHES["brushed_steel"]["aniso"], "Tangent": tang.outputs["Vector"],
            "Normal": bump.outputs["Normal"]}


def _porcelain(e, rough):
    """Glazed porcelain: a clear glaze (the coat) over a translucent white body (subsurface). Measured (measured.json
    "porcelain"): the body's colour (spectrophotometer), IOR 1.5 for glaze and body (Random Walk subsurface scatters at
    the body's IOR), roughness 0 (the glazed surface).
    Hand-set on the sheet, no published value found: the glaze's faint blue-white tint (Coat Tint, which deepens at
    grazing angles: the glaze's visible depth at edges) and the body's scattering distance (Subsurface Scale 1.5 mm,
    red reaching furthest, the warm glow of thin porcelain against a light). glTF carries the coat (KHR_materials_
    clearcoat) and the IOR; subsurface and Coat Tint are Cycles/EEVEE-only (the stage shows an opaque glazed white)."""
    return {"Coat_Weight": 1.0, "Coat_IOR": e["ior"], "Coat_Roughness": rough, "Coat_Tint": (0.93, 0.955, 1.0, 1.0),
            "Subsurface_Weight": 1.0, "Subsurface_Radius": (1.0, 0.8, 0.6), "Subsurface_Scale": 0.0015}


def _dispersion(g, e, col, rough):
    """Cycles-only output: one Glass BSDF per channel at that channel's IOR, summed (white light splits into fire)."""
    acc = None
    for i, um in enumerate(_RGB_UM):
        tint = [0.0, 0.0, 0.0, 1.0]
        tint[i] = col[i]
        gl = g.node("ShaderNodeBsdfGlass", {"Color": tuple(tint), "IOR": cauchy_ior(e["ior"], e["abbe"], um),
                                            "Roughness": rough})
        acc = gl.outputs[0] if acc is None else g.node("ShaderNodeAddShader", {0: acc, 1: gl.outputs[0]}).outputs[0]
    out = g.node("ShaderNodeOutputMaterial", target="CYCLES")
    g.nt.links.new(acc, out.inputs["Surface"])
    g.out.is_active_output = True


def _carbon_fibre(name):
    """2/2 twill carbon fibre under a clear coat. Measured: the fibre's F0 from graphite's optical constants (n, k at
    630/532/465 nm, measured.json) seen from the resin it sits in (n0 = the coat's 1.5: the fibre reflects into
    resin, not air), the 2.0 mm tow pitch (a 3K 200 g/m2 twill), the coat's IOR 1.5. The weave lies in the object
    plane the surface faces most (XY, YZ or XZ by the object-space normal), so a box's sides weave too. Hand-set on
    the material sheet (no published value): fibre roughness 0.4 and anisotropy 0.8 along the visible tow (the fibre
    axis), the tow's rounded profile as a 0.05 mm bump. No F82 data for graphite: Specular Tint stays white."""
    cf = data()["carbon_fibre"]
    ci = cf["fibre_complex_ior"]
    f0 = tuple(conductor_f0(n, k, cf["coat_ior"]) for n, k in zip(ci["n"], ci["k"]))
    p = cf["tow_pitch_m"]
    g = _ld._G(name, "object", 1.0, 0, False)
    x, y, z = g.node("ShaderNodeSeparateXYZ", {"Vector": g.co}).outputs
    a = [g.m_("ABSOLUTE", c) for c in g.node("ShaderNodeSeparateXYZ", {
        "Vector": g.node("ShaderNodeTexCoord").outputs["Normal"]}).outputs]
    fx = g.m_("GREATER_THAN", a[0], g.m_("MAXIMUM", a[1], a[2]))          # faces X: weave in YZ
    fz = g.m_("MULTIPLY", g.m_("SUBTRACT", 1.0, fx), g.m_("GREATER_THAN", a[2], a[1]))   # faces Z: in XY
    u = g.m_("DIVIDE", g.mixf(fx, x, y), p)
    v = g.m_("DIVIDE", g.mixf(fz, z, y), p)
    warp = g.m_("LESS_THAN", g.m_("FLOORED_MODULO", g.m_("SUBTRACT", g.m_("FLOOR", u), g.m_("FLOOR", v)), 4.0), 2.0)
    across = g.mixf(warp, g.m_("FRACT", v), g.m_("FRACT", u))     # 0..1 across the tow on top
    prof = g.m_("SINE", g.m_("MULTIPLY", across, math.pi))         # the tow's rounded cross-section
    bump = g.node("ShaderNodeBump", {"Height": g.lin(prof, 0.00005), "Distance": 1.0, "Strength": 1.0})
    tang = g.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
    g.nt.links.new(g.mixc(fx, (1.0, 0.0, 0.0, 1.0), (0.0, 1.0, 0.0, 1.0)), tang.inputs["Vector"])   # weft along u
    return g.done((*f0, 1.0), 0.4, None, 1.0, Anisotropic=0.8, Anisotropic_Rotation=g.m_("MULTIPLY", warp, 0.25),
                  Tangent=tang.outputs["Vector"], Normal=bump.outputs["Normal"], Coat_Weight=1.0,
                  Coat_IOR=cf["coat_ior"], Coat_Roughness=0.0)


def scan_map(kind):
    """The cached map of imperfection `kind` (measured.json "imperfections") or grain `kind` ("grain"), fetched with
    its licence record by asset_fetch.py when missing. Raises RuntimeError offline."""
    s = data()["imperfections"].get(kind) or data()["grain"][kind]
    p = _os.path.join(SCANS, s["id"], "%s_%s-JPG_%s.jpg" % (s["id"], s["res"].upper(), s["map"]))
    if not _os.path.isfile(p):
        import sys
        sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.dirname(MEASURED_JSON))),
                                         "scripts"))
        import asset_fetch
        try:
            asset_fetch.fetch(_os.path.dirname(_os.path.dirname(SCANS)), "ambientcg", [s["id"]], res=s["res"])
        except Exception as err:  # the network, the service or a refusal: all mean "no scan", said loudly
            raise RuntimeError("scan %s is not cached at %s and could not be fetched: %s" % (s["id"], p, err))
    return p


# the default strength of each layer: a product film's default reads pristine-but-real (picked on the strength ladder,
# kit_bench/materials/wear_ladder.jpg, 2026-12-15); heavier wear is an explicit amount. Scratches are damage: no default.
WEAR = {"fingerprints": 0.25, "smudges": 0.25, "dust": 0.25, "scratches": None}


def wear(m, kind, amount=None, seed=0):
    """An imperfection layer from a CC0 scan (measured.json "imperfections") on the TOP layer of `m` (the coat when it
    has one), stochastically box-tiled in object space at the scan's real size. fingerprints, smudges, dust: a residue
    film scatters light, so the top roughness r rises toward 1 by amount * d * (1 - r), where d is the scan's own
    roughness rise (its map from lo to hi, 0..hi-lo: fingerprints up to 0.18, smudges 0.51, dust 0.54): amount 1 is
    the surface as handled as the scan, not roughness 1 (no colour: a film this thin does not tint metal). scratches:
    grooves, a bump on the top layer's normal, depth amount * 0.01 mm (the map is resolution-limited to ~0.12 mm wide
    lines; set on the sheet). amount 0..1, default WEAR[kind]. Cycles-only until `bake`. Returns m."""
    if kind not in WEAR:
        raise ValueError("materials.wear: unknown kind %r — one of %s" % (kind, ", ".join(WEAR)))
    if amount is None:
        amount = WEAR[kind]
        if amount is None:
            raise ValueError("materials.wear: %s has no default: pass the amount of damage" % kind)
    _ld._unit(amount=amount)
    s = data()["imperfections"][kind]
    g = _ld._G.on(m, seed)
    raw = g.rgb3(g.scan(scan_map(kind), s["tile_m"]))[0]
    coat = g.p.inputs["Coat Weight"]
    top = "Coat " if (coat.is_linked or coat.default_value > 0) else ""
    if kind == "scratches":
        sock = g.p.inputs[top + "Normal"]
        prev = sock.links[0].from_socket if sock.is_linked else None
        cov = g.mapr(raw, s["lo"], s["hi"])                                   # clamped 0..1
        b = g.node("ShaderNodeBump", {"Height": g.lin(cov, -0.00001 * amount), "Distance": 1.0, "Strength": 1.0})
        if prev is not None:
            g.nt.links.new(prev, b.inputs["Normal"])
        g.nt.links.new(b.outputs["Normal"], sock)
        return m
    sock = g.p.inputs[top + "Roughness"]
    r = sock.links[0].from_socket if sock.is_linked else sock.default_value
    d = g.mapr(raw, s["lo"], s["hi"], 0.0, s["hi"] - s["lo"])                # the scan's own rise, clamped
    new = g.add(r, g.m_("MULTIPLY", g.m_("MULTIPLY", d, amount), g.m_("SUBTRACT", 1.0, r)))
    g.nt.links.new(new, sock)
    for n in g.nt.nodes:                       # the Cycles-only dispersion glass follows the surface
        if n.type == "BSDF_GLASS":
            g.nt.links.new(new, n.inputs["Roughness"])
    return m


def bake(ob, res=1024, samples=16):
    """The material of `ob` with every procedural/scan input of its Principled BSDF baked by Cycles to images on the
    object's UV map, for the glTF stage: colour and scalar inputs through an emission bake, Normal / Coat Normal
    through a normal bake; the copy reads them back through Image Texture nodes (roughness from the image's green
    channel, as glTF packs it). Returns the copy (assigned to `ob`; the original is kept). Needs UVs."""
    if not ob.data.uv_layers:
        raise ValueError("materials.bake: %s has no UV map" % ob.name)
    m = ob.active_material
    g = _ld._G.on(m)
    linked = [s for s in g.p.inputs if s.is_linked and s.name != "Tangent"]
    if not linked:
        return m
    m2 = m.copy()
    m2.name = m.name + "_baked"
    nt2 = m2.node_tree
    p2 = next(n for n in nt2.nodes if n.type == "BSDF_PRINCIPLED" and n.name == g.p.name)
    sc = bpy.context.scene
    engine, sc.render.engine = sc.render.engine, "CYCLES"
    smp, sc.cycles.samples = sc.cycles.samples, samples
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    out = g.out
    surf = out.inputs["Surface"].links[0].from_socket
    try:
        for s in linked:
            normal = s.type == "VECTOR"
            img = bpy.data.images.new("%s_%s" % (m2.name, s.name.replace(" ", "_")), res, res, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            tex = m.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = img
            m.node_tree.nodes.active = tex
            if normal:
                tmp = m.node_tree.nodes.new("ShaderNodeBsdfDiffuse")
                m.node_tree.links.new(s.links[0].from_socket, tmp.inputs["Normal"])
            else:
                tmp = m.node_tree.nodes.new("ShaderNodeEmission")
                m.node_tree.links.new(s.links[0].from_socket, tmp.inputs["Color"])
            m.node_tree.links.new(tmp.outputs[0], out.inputs["Surface"])
            bpy.ops.object.bake(type="NORMAL" if normal else "EMIT", margin=8)
            img.pack()
            m.node_tree.nodes.remove(tmp)
            m.node_tree.nodes.remove(tex)
            t2 = nt2.nodes.new("ShaderNodeTexImage")
            t2.image = img
            if normal:
                nm = nt2.nodes.new("ShaderNodeNormalMap")
                nt2.links.new(t2.outputs["Color"], nm.inputs["Color"])
                nt2.links.new(nm.outputs["Normal"], p2.inputs[s.name])
            elif s.type == "RGBA":
                nt2.links.new(t2.outputs["Color"], p2.inputs[s.name])
            else:
                sep = nt2.nodes.new("ShaderNodeSeparateColor")
                nt2.links.new(t2.outputs["Color"], sep.inputs["Color"])
                nt2.links.new(sep.outputs["Green"], p2.inputs[s.name])
    finally:
        m.node_tree.links.new(surf, out.inputs["Surface"])
        sc.render.engine, sc.cycles.samples = engine, smp
    if p2.inputs["Tangent"].is_linked:            # the stage takes anisotropy along the UV tangent
        nt2.links.remove(p2.inputs["Tangent"].links[0])
    ob.data.materials.clear()
    ob.data.materials.append(m2)
    return m2
