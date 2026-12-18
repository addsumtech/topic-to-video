"""LOOK DEVELOPMENT — physically based, multi-scale, non-repeating materials for photoreal shots, and a Poly Haven
texture set imported correctly. Cycles (edge wear and crevice dirt use the Bevel and AO nodes, which EEVEE lacks).

WHY. The astra trial (2026-12-13, film_work/astra_trial) wrote each shot's materials from scratch and the realism judge
read them as CG: regolith speckle repeating in rows, wet asphalt and aircraft skin reading CG. Every recipe here keeps
four rules (references/3d-engines.md, "Look development"):
  multi-scale    macro albedo patches (metres), meso breakup (cm), micro grain (mm): a real surface varies at every
                 distance the camera can stand at; one noise reads as a CG fill at all but one of them.
  no repetition  no tiled image or single noise: every texture layer samples its own domain (random 3D rotation and
                 offset, `_G.dom`), sizes sit at non-integer ratios, a domain warp bends cell rows; a texture set gets
                 box projection plus a second 180-degree-turned, offset sample blended by a noise (`pbr_set`).
  measured       base colour (linear, Rec.709 luminance = the albedo) and roughness inside published ranges, cited
                 per recipe; where no table exists the comment says the value was set from the reference photos.
  references     a look is accepted only beside a real photo of the material (scripts/lookdev_bench.py).
Heights are in METRES (the Displacement node in world space): bump by default, true displacement with
`displace=True` on a dense or adaptively subdivided mesh. `space`: "world" (terrain, ground: sizes in metres whatever
the object's scale) or "object" (props; `units` = metres per object unit).

    m = lookdev.asphalt(wetness=0.6, puddles=0.5, tyre_polish=0.4)
    m = lookdev.pbr_set("film/assets/polyhaven/asphalt_02", tile_m=3.0, disp_m=0.02)
    lookdev.RECIPES["granite"](lichen=0.3)
"""
import glob
import math
import os

import bpy

from . import color

LUM = (0.2126, 0.7152, 0.0722)          # Rec.709 luminance of a linear colour
_AXIS = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
# conductor F0, linear sRGB (Hoffman, "Physics and Math of Shading", SIGGRAPH 2015 course; physicallybased.info)
F0_IRON = (0.531, 0.512, 0.496)
F0_ALUMINIUM = (0.913, 0.922, 0.924)


def _unit(**kw):
    for k, v in kw.items():
        if not 0.0 <= float(v) <= 1.0:
            raise ValueError("lookdev: %s must be in 0..1, got %r" % (k, v))


def _pos(**kw):
    for k, v in kw.items():
        if not float(v) > 0.0:
            raise ValueError("lookdev: %s must be > 0, got %r" % (k, v))


def _rgb(c):
    """#rrggbb (sRGB) or a linear (r, g, b) -> linear RGBA."""
    if isinstance(c, str):
        return color.hexc(c)
    if len(c) != 3:
        raise ValueError("lookdev: a colour is #rrggbb or linear (r, g, b), got %r" % (c,))
    return (float(c[0]), float(c[1]), float(c[2]), 1.0)


def tone(c, albedo):
    """The hue of `c` scaled so its linear Rec.709 luminance is `albedo` (broadband albedo ~ base colour luminance)."""
    r = _rgb(c)
    y = sum(a * b for a, b in zip(r, LUM))
    if y <= 0:
        raise ValueError("lookdev: black has no hue to tone")
    return tuple(min(1.0, x * albedo / y) for x in r[:3]) + (1.0,)


class _G:
    """A material's node graph: numbers/tuples become default values, sockets become links."""

    def __init__(self, name, space, units, seed, displace):
        if space not in ("object", "world"):
            raise ValueError("lookdev: space is 'object' or 'world', got %r" % (space,))
        _pos(units=units)
        self.m = bpy.data.materials.new(name)
        self.m.use_nodes = True
        self.nt = self.m.node_tree
        for n in list(self.nt.nodes):
            if n.type != "OUTPUT_MATERIAL":
                self.nt.nodes.remove(n)
        self.out = next(n for n in self.nt.nodes if n.type == "OUTPUT_MATERIAL")
        self.p = self.node("ShaderNodeBsdfPrincipled")
        self.nt.links.new(self.p.outputs["BSDF"], self.out.inputs["Surface"])
        co = (self.node("ShaderNodeNewGeometry").outputs["Position"] if space == "world"
              else self.node("ShaderNodeTexCoord").outputs["Object"])
        self.co = co if units == 1.0 else self.v("SCALE", co, scale=float(units))
        self.seed, self.k, self.displace = int(seed), 0, bool(displace)

    @classmethod
    def on(cls, m, seed=0):
        """A graph over an EXISTING node material (object space in METRES on whatever object renders it: see
        _metric_co), to add layers to it: its Principled BSDF is the one wired to the active output; new layers'
        domains continue after the material's own (k = its Mapping-node count), so no two layers share a lattice."""
        if not (m and m.use_nodes):
            raise ValueError("lookdev: %r is not a node material" % (m and m.name,))
        g = cls.__new__(cls)
        g.m, g.nt = m, m.node_tree
        g.out = next((n for n in g.nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        lk = g.out.inputs["Surface"].links if g.out else ()
        if not lk or lk[0].from_node.type != "BSDF_PRINCIPLED":
            raise ValueError("lookdev: %s has no Principled BSDF on its active output" % m.name)
        g.p = lk[0].from_node
        g.co = g._metric_co()
        g.seed, g.displace = int(seed), False
        g.k = sum(n.type == "MAPPING" for n in g.nt.nodes)
        return g

    def _metric_co(self):
        """Object coordinates in metres, so a layer sized in metres (a scan's tile, a noise's blob) is that size on a
        cm model (scale 0.01) or an inches rig (0.0254) too. A material is shared by objects of any scale, so the
        conversion runs in the shader, per object: each object axis scaled by the length of that axis in the world
        (Vector Transform object -> world of a unit vector), which turns with the object but not its size, so the
        layer stays stuck to the surface as the object moves. Exact for scale x rotation (no shear)."""
        lengths = []
        for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
            t = self.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
            t.inputs["Vector"].default_value = e
            lengths.append(self.v("LENGTH", t.outputs["Vector"]))
        k = self.node("ShaderNodeCombineXYZ")
        for i, sock in enumerate(lengths):
            self.nt.links.new(sock, k.inputs[i])
        return self.v("MULTIPLY", self.node("ShaderNodeTexCoord").outputs["Object"], k.outputs[0])

    def scan(self, path, tile_m):
        """A scanned map (Non-Color) as stochastic box tiling, `tile_m` metres per tile: two box-projected samples, the
        second turned 180 degrees and offset by an irrational fraction of a tile, blended by a 2.3-tile noise (as
        `pbr_set`), so the tile grid never lines up into rows. Returns the Color socket."""
        _pos(tile_m=tile_m)
        img = bpy.data.images.load(path, check_existing=True)
        img.colorspace_settings.name = "Non-Color"
        v0 = self.v("SCALE", self.co, scale=1.0 / tile_m)
        v1 = self.node("ShaderNodeMapping", {"Vector": v0, "Scale": (-1.0, -1.0, -1.0),
                                             "Location": (0.3819, 0.6180, 0.2360)}).outputs[0]
        outs = []
        for vec in (v0, v1):
            t = self.node("ShaderNodeTexImage", {"Vector": vec}, image=img, interpolation="Cubic")
            t.projection, t.projection_blend = "BOX", 0.25
            outs.append(t.outputs["Color"])
        return self.mixc(self.mapr(self.noise(2.3 * tile_m, 2.0), 0.46, 0.54), outs[0], outs[1])

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, str):
            sock.default_value = _rgb(v)
        elif isinstance(v, (tuple, list)) and len(v) == 3 and len(sock.default_value) == 4:
            sock.default_value = (*v, 1.0)
        else:
            sock.default_value = v

    def node(self, typ, ins=None, **attrs):
        nd = self.nt.nodes.new(typ)
        for k, v in attrs.items():
            setattr(nd, k, v)
        for k, v in (ins or {}).items():
            self.put(nd.inputs[k], v)
        return nd

    def m_(self, op, a, b=None, c=None, clamp=False):
        nd = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.put(nd.inputs[i], v)
        return nd.outputs[0]

    def add(self, *xs):
        acc = xs[0]
        for x in xs[1:]:
            acc = self.m_("ADD", acc, x)
        return acc

    def lin(self, x, k, c=0.0):
        """x * k + c"""
        return self.m_("MULTIPLY_ADD", x, k, c)

    def v(self, op, a, b=None, scale=None):
        nd = self.node("ShaderNodeVectorMath", operation=op)
        self.put(nd.inputs[0], a)
        if b is not None:
            self.put(nd.inputs[1], b)
        if scale is not None:
            self.put(nd.inputs["Scale"], scale)
        return nd.outputs[1] if op in ("DOT_PRODUCT", "DISTANCE", "LENGTH") else nd.outputs[0]

    def _mix(self, kind, f, a, b, blend="MIX"):
        nd = self.node("ShaderNodeMix", data_type=kind)
        if kind == "RGBA":
            nd.blend_type = blend
        ia, ib, io, t = {"FLOAT": (2, 3, 0, "VALUE"), "RGBA": (6, 7, 2, "RGBA")}[kind]
        assert nd.inputs[ia].type == t and nd.outputs[io].type == t, "Mix node socket layout changed in this Blender"
        self.put(nd.inputs[0], f)
        self.put(nd.inputs[ia], a)
        self.put(nd.inputs[ib], b)
        return nd.outputs[io]

    def mixf(self, f, a, b):
        return self._mix("FLOAT", f, a, b)

    def mixc(self, f, a, b, blend="MIX"):
        return self._mix("RGBA", f, a, b, blend)

    def mul(self, c, k):
        """colour c x scalar or colour k"""
        return self.mixc(1.0, c, k, "MULTIPLY")

    def mapr(self, x, a, b, c=0.0, d=1.0, smooth=False):
        nd = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP" if smooth else "LINEAR")
        for i, v in enumerate((x, a, b, c, d)):
            self.put(nd.inputs[i], v)
        return nd.outputs[0]

    def dom(self, co=None, stretch=None, yaw=None):
        """This layer's own domain: a random 3D rotation and an offset of ~100 m (golden-ratio sequence on the layer
        index and the seed), so no two layers share a lattice and no lattice axis lines up with the scene's. With
        `stretch` (a coordinate scale, the long axis = the smallest entry) the rotation is about the long axis only,
        so streaks keep their direction; `yaw` turns the long axis in the XY plane first."""
        self.k += 1
        k, s = self.k, self.seed
        if yaw is not None:
            co = self.node("ShaderNodeMapping", {"Vector": co if co is not None else self.co,
                                                  "Rotation": (0.0, 0.0, float(yaw))}).outputs[0]
        rot = [2 * math.pi * ((k * 0.6180339887 * (i + 1) + s * 0.1234 * (i + 1)) % 1.0) for i in range(3)]
        if stretch is not None:
            long_axis = min(range(3), key=lambda i: stretch[i])
            rot = [rot[i] if i == long_axis else 0.0 for i in range(3)]
        loc = tuple(97.0 * ((k * 0.7548776662 * (i + 1) + s * 0.5698402910) % 1.0) for i in range(3))
        mp = self.node("ShaderNodeMapping", {"Vector": co if co is not None else self.co, "Location": loc,
                                             "Rotation": tuple(rot), "Scale": tuple(stretch or (1.0, 1.0, 1.0))})
        return mp.outputs[0]

    def noise(self, size, detail=3.0, rough=0.55, distortion=0.0, co=None, stretch=None, yaw=None, out="Fac"):
        """Perlin fBm whose features are ~`size` metres."""
        return self.node("ShaderNodeTexNoise", {"Vector": self.dom(co, stretch, yaw), "Scale": 1.0 / size,
                                                "Detail": detail, "Roughness": rough,
                                                "Distortion": distortion}).outputs[out]

    def vor(self, size, feature="F1", rnd=1.0, co=None):
        """Voronoi cells ~`size` metres; outputs (Distance in cell units, Color = a random colour per cell)."""
        return self.node("ShaderNodeTexVoronoi", {"Vector": self.dom(co), "Scale": 1.0 / size, "Randomness": rnd},
                         feature=feature).outputs

    def rgb3(self, c):
        o = self.node("ShaderNodeSeparateColor", {"Color": c}).outputs
        return o[0], o[1], o[2]

    def warp(self, amount, size):
        """co + a smooth vector noise of `size` metres, +-`amount` metres: bends straight cell rows and lattices."""
        n = self.noise(size, detail=2.0, out="Color")
        d = self.v("SUBTRACT", n, (0.5, 0.5, 0.5))
        return self.v("ADD", self.co, self.v("SCALE", d, scale=2 * amount))

    def ramp(self, x, stops, constant=False):
        nd = self.node("ShaderNodeValToRGB")
        cr = nd.color_ramp
        cr.interpolation = "CONSTANT" if constant else "LINEAR"
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for el, (pos, c) in zip(cr.elements, stops):
            el.position = pos
            el.color = _rgb(c) if not (isinstance(c, tuple) and len(c) == 4) else c
        self.put(nd.inputs["Fac"], x)
        return nd.outputs["Color"]

    def edge(self, radius=0.01):
        """0..1 on convex/concave hard edges: the Bevel node's rounded normal against the true normal (45 deg = 1)."""
        bev = self.node("ShaderNodeBevel", {"Radius": radius}, samples=8)
        geo = self.node("ShaderNodeNewGeometry")
        d = self.v("DOT_PRODUCT", bev.outputs["Normal"], geo.outputs["True Normal"])
        return self.mapr(d, 1.0, 0.71)

    def cavity(self, distance=0.03):
        """0..1 in crevices and seams (1 - ambient occlusion within `distance` metres)."""
        ao = self.node("ShaderNodeAmbientOcclusion", {"Distance": distance}, samples=8, only_local=True)
        return self.m_("SUBTRACT", 1.0, ao.outputs["AO"])

    def done(self, base, rough, height=None, metal=0.0, **sock):
        self.put(self.p.inputs["Base Color"], base)
        self.put(self.p.inputs["Roughness"], rough)
        self.put(self.p.inputs["Metallic"], metal)
        for k, v in sock.items():
            self.put(self.p.inputs[k.replace("_", " ")], v)
        if height is not None:
            d = self.node("ShaderNodeDisplacement", {"Height": height, "Midlevel": 0.0, "Scale": 1.0}, space="WORLD")
            self.nt.links.new(d.outputs[0], self.out.inputs["Displacement"])
        meth = "BOTH" if self.displace else "BUMP"
        if hasattr(self.m, "displacement_method"):
            self.m.displacement_method = meth
        else:
            self.m.cycles.displacement_method = meth
        return self.m


def _wet(g, base, rough, height, lows, wetness, porosity, puddles=0.0, puddle_size=5.0, relief=0.006):
    """Wetness (0 dry .. 1 soaked). A water film darkens a porous surface by internal reflection in the film (Lekner &
    Dorf 1988, Applied Optics 27:1278: dry sand/soil roughly halves its albedo when wet), more the more porous it is,
    and fills the LOW points first (`lows`, 0 = lowest .. 1), where roughness drops to a water film's ~0.05.
    Puddles (0..1) lie in the dips of a macro height field of `puddle_size` metres (that field is added to the height,
    +-`relief`/2 m, so water sits where the ground is low), flat (the bump stops) and mirror-smooth (0.015), with a
    damp darker rim around each. Returns (base, rough, height)."""
    if wetness <= 0:
        return base, rough, height
    damp = 1.0 - 0.5 * porosity * wetness
    base = g.mul(base, (damp, damp, damp, 1.0))
    film = g.mapr(lows, wetness + 0.1, wetness - 0.1)
    base = g.mixc(film, base, g.mul(base, (0.82, 0.82, 0.82, 1.0)))
    rough = g.mixf(film, g.m_("MULTIPLY", rough, 1.0 - 0.3 * wetness), 0.05)
    if puddles > 0:
        field = g.add(g.lin(g.noise(puddle_size, 2.0, 0.5), 0.72), g.lin(g.noise(puddle_size * 0.27, 2.0, 0.5), 0.28))
        height = g.add(height, g.lin(field, relief, -0.5 * relief))
        thr = 0.36 + 0.14 * puddles * wetness            # ~2 % of the ground at 0.1, ~40 % at 1 (measured on the bench)
        pud = g.mapr(field, thr, thr - 0.012)
        rim = g.m_("SUBTRACT", g.mapr(field, thr + 0.05, thr), pud, clamp=True)
        base = g.mixc(rim, base, g.mul(base, (0.72, 0.72, 0.72, 1.0)))
        rough = g.mixf(rim, rough, g.m_("MULTIPLY", rough, 0.55))
        base = g.mixc(pud, base, g.mul(base, (0.6, 0.6, 0.62, 1.0)))
        rough = g.mixf(pud, rough, 0.015)
        height = g.mixf(pud, height, (thr - 0.5) * relief)
    return base, rough, height


def _scratches(g, amount, length=0.05):
    """Micro scratches: iso-lines of a noise stretched 40:1 along three in-plane directions, kept only where a 7 cm
    noise says so, so they cluster like handling wear instead of a uniform hatch. Returns a 0..1 mask."""
    if amount <= 0:
        return 0.0
    acc = None
    for yaw in (0.4, 1.7, 2.75):
        n = g.noise(length, detail=1.0, stretch=(1.0, 40.0, 40.0), yaw=yaw)
        line = g.mapr(g.m_("ABSOLUTE", g.m_("SUBTRACT", n, 0.5)), 0.012, 0.0)
        acc = line if acc is None else g.m_("MAXIMUM", acc, line)
    sparse = g.mapr(g.noise(0.07, 2.0), 0.62 - 0.22 * amount, 0.7 - 0.22 * amount)
    return g.m_("MULTIPLY", acc, sparse)


# ---------------------------------------------------------------------------------------------------- natural ground
def lunar_regolith(name="lunar_regolith", albedo=0.12, variation=0.25, craters=0.6, clods=0.5, space="world",
                   units=1.0, seed=0, displace=False):
    """Lunar soil. albedo: normal albedo 0.07 (mare) .. 0.16+ (highland) (Lucey et al. 2006, Rev. Mineral. Geochem.
    60:83; the Moon's mean geometric albedo ~0.12); variation: +- macro patches (30 m / 6 m: mare/highland mixing,
    fresh vs mature soil); craters 0..1: share of 0.7 m and 2.6 m cells holding a degraded bowl (depth/diameter up to
    ~0.15, raised rim, brighter fresh rim); clods 0..1: 6 cm clods and pebbles. Roughness 1 plus Oren-Nayar diffuse
    roughness 1: regolith is a fairy-castle powder with no gloss (its opposition surge is not modelled)."""
    _unit(variation=variation, craters=craters, clods=clods)
    if not 0.03 <= albedo <= 0.4:
        raise ValueError("lookdev: lunar albedo is 0.03..0.4, got %r" % albedo)
    g = _G(name, space, units, seed, displace)
    patch = g.add(g.lin(g.noise(30.0, 2.0), 0.6), g.lin(g.noise(6.3, 3.0), 0.4))
    k = g.mapr(patch, 0.3, 0.7, 1.0 - variation, 1.0 + variation)
    h = g.lin(g.noise(17.0, 3.0), 0.12, -0.06)
    for size, sh in ((0.71, 0.0), (2.63, 0.0)):
        o = g.vor(size)
        r, pres, deg = g.rgb3(o["Color"])
        R = g.lin(r, 0.25, 0.12)
        here = g.m_("LESS_THAN", pres, craters)
        bowl = g.mapr(o["Distance"], 0.0, R, 1.0, 0.0, smooth=True)
        bell = g.m_("SUBTRACT", 1.0, g.m_("DIVIDE", g.m_("ABSOLUTE", g.m_("SUBTRACT", o["Distance"], R)),
                                         g.m_("MULTIPLY", R, 0.4)), clamp=True)
        depth = g.m_("MULTIPLY", g.m_("MULTIPLY", R, 0.3 * size), g.lin(deg, 0.8, 0.2))   # 0.15 x diameter x fresh
        crater = g.m_("MULTIPLY", g.m_("SUBTRACT", g.m_("MULTIPLY", bell, 0.25), bowl), depth)
        h = g.add(h, g.m_("MULTIPLY", crater, here))
        k = g.m_("MULTIPLY", k, g.lin(g.m_("MULTIPLY", g.m_("MULTIPLY", bell, here), deg), 0.18, 1.0))
    o = g.vor(0.061)
    r, pres, _ = g.rgb3(o["Color"])
    clod = g.m_("MULTIPLY", g.mapr(o["Distance"], 0.0, g.lin(r, 0.25, 0.1), 1.0, 0.0, smooth=True),
                g.m_("LESS_THAN", pres, 0.35 * clods))
    h = g.add(h, g.lin(clod, 0.009))
    k = g.m_("MULTIPLY", k, g.lin(clod, 0.12, 1.0))
    h = g.add(h, g.lin(g.noise(0.023, 6.0), 0.004, -0.002), g.lin(g.noise(0.0041, 3.0), 0.0008, -0.0004))
    k = g.m_("MULTIPLY", k, g.lin(g.noise(0.0093, 3.0), 0.16, 0.92))
    base = g.mul(tone((1.0, 0.93, 0.84), albedo), k)
    _set_any(g.p, ("Diffuse Roughness",), 1.0)
    return g.done(base, 1.0, h)


def desert_sand(name="desert_sand", albedo=0.36, hue="#c9a77c", ripples=0.8, ripple_dir=30.0, wavelength=0.09,
                pebbles=0.0, wetness=0.0, space="world", units=1.0, seed=0, displace=False):
    """Desert sand / soil. albedo: dry sand 0.30-0.45, wet 0.20-0.30 (Oke, Boundary Layer Climates, 2nd ed. 1987,
    albedo table); hue: quartz grains with an iron-oxide coat (set from the reference photos); ripples 0..1: wind
    ripples of `wavelength` m (wind ripples are a few cm to ~0.2 m apart, ripple index ~15-20: Bagnold 1941) crossing
    at `ripple_dir` degrees, warped and faded in 2.5 m fields so no row runs on; pebbles 0..1: a gravel lag of 1-3 cm
    stones (desert pavement / soil); wetness 0..1 (_wet, porosity 1)."""
    _unit(ripples=ripples, pebbles=pebbles, wetness=wetness)
    _pos(wavelength=wavelength)
    g = _G(name, space, units, seed, displace)
    k = g.mapr(g.add(g.lin(g.noise(12.0, 2.0), 0.6), g.lin(g.noise(2.6, 3.0), 0.4)), 0.3, 0.7, 0.86, 1.12)
    h = g.lin(g.noise(3.7, 3.0), 0.02, -0.01)
    rip = 0.0
    if ripples > 0:
        co = g.node("ShaderNodeMapping", {"Vector": g.warp(0.35 * wavelength, 0.71),
                                          "Rotation": (0.0, 0.0, math.radians(ripple_dir))}).outputs[0]
        wv = g.node("ShaderNodeTexWave", {"Vector": co, "Scale": 0.31416 / wavelength, "Distortion": 1.5,
                                          "Detail": 2.0, "Detail Scale": 0.7}, wave_type="BANDS",
                    bands_direction="X", wave_profile="SAW").outputs["Fac"]
        amp = g.mapr(g.noise(2.5, 2.0), 0.35, 0.65, 0.2 * ripples, ripples)
        rip = g.m_("MULTIPLY", g.lin(wv, 1.0, -0.5), amp)
        h = g.add(h, g.lin(rip, wavelength / 12.0))
        k = g.m_("MULTIPLY", k, g.lin(rip, 0.12, 1.0))          # crests coarser/lighter, troughs a dark mineral lag
    gr = g.vor(0.0007)
    k = g.m_("MULTIPLY", k, g.lin(g.rgb3(gr["Color"])[0], 0.16, 0.92))
    h = g.add(h, g.lin(g.noise(0.0031, 4.0), 0.0005, -0.00025))
    base = g.mul(tone(hue, albedo), k)
    rough = g.lin(g.noise(0.4, 2.0), 0.08, 0.86)
    if pebbles > 0:
        o = g.vor(0.022)
        r, pres, c = g.rgb3(o["Color"])
        st = g.m_("MULTIPLY", g.mapr(o["Distance"], 0.0, g.lin(r, 0.25, 0.15), 1.0, 0.0, smooth=True),
                  g.m_("LESS_THAN", pres, g.lin(g.noise(1.3, 2.0), 0.9 * pebbles)))
        h = g.add(h, g.lin(st, 0.008))
        stone = g.ramp(c, [(0.0, "#4a3f36"), (0.5, "#8a7864"), (1.0, "#b9a58a")])
        base = g.mixc(st, base, stone)
        rough = g.mixf(st, rough, 0.6)
    base, rough, h = _wet(g, base, rough, h, g.lin(rip, 1.0, 0.5) if ripples > 0 else 0.5, wetness, 1.0)
    _set_any(g.p, ("Diffuse Roughness",), 0.6)
    return g.done(base, rough, h)


def granite(name="granite", tint="grey", grain=0.003, weathering=0.5, lichen=0.0, wetness=0.0, space="world",
            units=1.0, seed=0, displace=False):
    """Granite: interlocking crystals of feldspar (white, or pink in `tint`="pink"), quartz (glassy grey) and biotite /
    hornblende (black, glinting), grain mm-scale (granite is coarse-grained, crystals 1-10 mm). Mineral colours and
    shares set from the reference photos (no single published albedo; the rock's luminance comes out ~0.3).
    weathering 0..1: duller, lower mineral contrast, iron staining in 0.8 m / 0.2 m patches, grains standing proud;
    lichen 0..1: crustose patches (grey-green and yellow), wetness 0..1 (_wet, porosity 0.35: crystalline rock darkens
    less than sand)."""
    _unit(weathering=weathering, lichen=lichen, wetness=wetness)
    _pos(grain=grain)
    if tint not in ("grey", "pink"):
        raise ValueError("lookdev: granite tint is 'grey' or 'pink', got %r" % (tint,))
    g = _G(name, space, units, seed, displace)
    feld = "#bdb6ab" if tint == "grey" else "#b98f80"
    a, b = g.vor(grain), g.vor(grain * 1.71)
    pick = g.mapr(g.noise(0.083, 2.0), 0.45, 0.55)
    ra, ga, _ = g.rgb3(a["Color"])
    rb, gb, _ = g.rgb3(b["Color"])
    r, gv = g.mixf(pick, ra, rb), g.mixf(pick, ga, gb)
    mineral = g.ramp(r, [(0.0, "#2b2926"), (0.11, "#77736d"), (0.40, feld)], constant=True)
    base = g.mul(mineral, g.lin(gv, 0.22, 0.89))
    base = g.mixc(0.45 * weathering, base, "#9d968b")
    stain = g.mapr(g.add(g.lin(g.noise(0.8, 3.0), 0.6), g.lin(g.noise(0.19, 3.0), 0.4)), 0.5, 0.65)
    base = g.mixc(g.m_("MULTIPLY", stain, 0.55 * weathering), base, g.mul(base, "#c79f74"))
    base = g.mul(base, g.mapr(g.add(g.lin(g.noise(9.0, 2.0), 0.5), g.lin(g.noise(2.1, 2.0), 0.5)), 0.3, 0.7, 0.78, 1.15))
    rough = g.add(g.ramp(r, [(0.0, (0.35,) * 3 + (1,)), (0.11, (0.3,) * 3 + (1,)), (0.4, (0.55,) * 3 + (1,))],
                         constant=True), 0.3 * weathering)
    rough = g.m_("MINIMUM", g.m_("MULTIPLY", g.rgb3(rough)[0], 1.0), 0.95)
    h = g.add(g.lin(g.m_("GREATER_THAN", r, 0.4), 0.0002 + 0.0004 * weathering),
              g.lin(g.noise(0.031, 4.0), 0.002, -0.001), g.lin(g.noise(0.43, 3.0), 0.012, -0.006))
    lows = g.noise(0.031, 4.0)
    if lichen > 0:
        lm = g.mapr(g.add(g.lin(g.noise(0.13, 4.0, 0.6), 0.7), g.lin(g.noise(0.031, 3.0), 0.3)),
                    0.66 - 0.2 * lichen, 0.68 - 0.2 * lichen)
        lc = g.mixc(g.mapr(g.noise(0.31, 2.0), 0.4, 0.6), "#a5a68e", "#c9b35c")
        base = g.mixc(lm, base, g.mul(lc, g.lin(g.noise(0.008, 3.0), 0.3, 0.8)))
        rough = g.mixf(lm, rough, 0.92)
        h = g.add(h, g.lin(lm, 0.0006))
    base, rough, h = _wet(g, base, rough, h, lows, wetness, 0.35)
    return g.done(base, rough, h)


def basalt(name="basalt", albedo=0.075, vesicles=0.3, weathering=0.3, wetness=0.0, space="world", units=1.0, seed=0,
           displace=False):
    """Basalt: fine-grained dark volcanic rock. albedo ~0.05-0.10 (fresh basalt / lava flows; set and checked against
    the reference photos); vesicles 0..1: gas-bubble holes 1-6 mm; weathering 0..1: brown oxidation patches, duller
    (fresh fracture ~0.55 roughness, weathered ~0.8); a sprinkle of pale plagioclase / green olivine specks;
    wetness 0..1 (_wet, porosity 0.3)."""
    _unit(vesicles=vesicles, weathering=weathering, wetness=wetness)
    if not 0.02 <= albedo <= 0.25:
        raise ValueError("lookdev: basalt albedo is 0.02..0.25, got %r" % albedo)
    g = _G(name, space, units, seed, displace)
    k = g.mapr(g.add(g.lin(g.noise(3.1, 2.0), 0.6), g.lin(g.noise(0.53, 3.0), 0.4)), 0.3, 0.7, 0.85, 1.15)
    k = g.m_("MULTIPLY", k, g.lin(g.noise(0.0011, 3.0), 0.12, 0.94))
    base = g.mul(tone("#3b3a3a", albedo), k)
    sp = g.vor(0.0021)
    r, pres, _ = g.rgb3(sp["Color"])
    speck = g.m_("MULTIPLY", g.m_("LESS_THAN", pres, 0.05), g.mapr(sp["Distance"], 0.25, 0.15))
    base = g.mixc(speck, base, g.mixc(r, "#77806a", "#a09d94"))
    ox = g.mapr(g.add(g.lin(g.noise(0.51, 3.0), 0.7), g.lin(g.noise(0.09, 3.0), 0.3)), 0.52, 0.68)
    base = g.mixc(g.m_("MULTIPLY", ox, 0.8 * weathering), base, g.mul(base, "#d39a72"))
    rough = g.add(g.lin(g.noise(0.21, 3.0), 0.1, 0.5), 0.25 * weathering)
    h = g.add(g.lin(g.noise(0.047, 4.0), 0.006, -0.003), g.lin(g.noise(0.61, 3.0), 0.02, -0.01))
    if vesicles > 0:
        v = g.vor(0.0059)
        r2, pres2, _ = g.rgb3(v["Color"])
        hole = g.m_("MULTIPLY", g.mapr(v["Distance"], 0.0, g.lin(r2, 0.25, 0.2), 1.0, 0.0, smooth=True),
                    g.m_("LESS_THAN", pres2, g.lin(g.noise(0.12, 2.0), 0.9 * vesicles)))
        h = g.add(h, g.lin(hole, -0.002))
        base = g.mixc(hole, base, g.mul(base, (0.45, 0.45, 0.45, 1.0)))
    base, rough, h = _wet(g, base, rough, h, g.noise(0.047, 4.0), wetness, 0.3)
    return g.done(base, rough, h)


# ---------------------------------------------------------------------------------------------------- built ground
def concrete(name="concrete", age=0.5, aggregate=0.4, bugholes=0.5, stains=0.4, wetness=0.0, puddles=0.0,
             space="world", units=1.0, seed=0, displace=False):
    """Cast concrete. albedo new ~0.35-0.40, weathered ~0.20-0.30 (US EPA, Reducing Urban Heat Islands: Compendium,
    "Cool Pavements", 2008); `age` 0..1 runs between them and exposes aggregate (`aggregate` 0..1, 4-12 mm stones);
    bugholes 0..1: 2-8 mm air pockets; stains 0..1: run-off streaks that hang along Z (on walls) and 3 m patches;
    roughness ~0.85-0.95 (set from the references); wetness/puddles 0..1 (_wet, porosity 0.8)."""
    _unit(age=age, aggregate=aggregate, bugholes=bugholes, stains=stains, wetness=wetness, puddles=puddles)
    g = _G(name, space, units, seed, displace)
    k = g.mapr(g.add(g.lin(g.noise(3.1, 2.0), 0.4), g.lin(g.noise(0.27, 3.0, 0.65), 0.6)), 0.3, 0.7, 0.8, 1.12)
    streak = g.mapr(g.noise(0.6, 3.0, stretch=(1.0, 1.0, 0.12)), 0.5, 0.7)
    k = g.m_("MULTIPLY", k, g.lin(streak, -0.25 * stains * (0.3 + 0.7 * age), 1.0))
    k = g.m_("MULTIPLY", k, g.lin(g.noise(0.0013, 3.0), 0.1, 0.95))
    base = g.mul(tone("#b9b5ad", 0.37 - 0.14 * age), k)
    rough = g.lin(g.noise(0.17, 3.0), 0.08, 0.85)
    o = g.vor(0.0083)
    r, pres, c = g.rgb3(o["Color"])
    stone = g.m_("MULTIPLY", g.mapr(o["Distance"], 0.0, g.lin(r, 0.2, 0.25), 1.0, 0.0, smooth=True),
                 g.m_("LESS_THAN", pres, aggregate * (0.15 + 0.7 * age)))
    base = g.mixc(stone, base, g.ramp(c, [(0.0, "#6d6a64"), (0.6, "#a39d92"), (1.0, "#cfc8bb")]))
    rough = g.mixf(stone, rough, 0.62)
    h = g.add(g.lin(stone, 0.0004), g.lin(g.noise(0.0017, 4.0), 0.0004, -0.0002),
              g.lin(g.noise(0.21, 3.0), 0.002, -0.001))
    if bugholes > 0:
        b = g.vor(0.023)
        rb, pb, _ = g.rgb3(b["Color"])
        hole = g.m_("MULTIPLY", g.mapr(b["Distance"], 0.0, g.lin(rb, 0.14, 0.06), 1.0, 0.0, smooth=True),
                    g.m_("LESS_THAN", pb, 0.35 * bugholes))
        h = g.add(h, g.lin(hole, -0.0018))
        base = g.mixc(hole, base, g.mul(base, (0.55, 0.55, 0.55, 1.0)))
    base, rough, h = _wet(g, base, rough, h, g.noise(0.21, 3.0), wetness, 0.8, puddles)
    return g.done(base, rough, h)


def asphalt(name="asphalt", age=0.6, wetness=0.0, puddles=0.4, tyre_polish=0.0, wheel_paths=(-0.9, 0.9),
            path_axis="x", cracks=0.2, space="world", units=1.0, seed=0, displace=False):
    """Asphalt (dense-graded). albedo new ~0.04-0.06, aged ~0.10-0.18 (US EPA Heat Island Compendium, "Cool
    Pavements", 2008): `age` 0..1 greys the binder and exposes the 4-12 mm aggregate chips (light grey, polished by
    traffic: roughness ~0.55 vs binder ~0.85). wetness 0..1 and puddles 0..1 (_wet, porosity 0.5: puddles in 5 m dips,
    damp rims); tyre_polish 0..1: wheel paths along `path_axis` at the cross offsets `wheel_paths` (m), 0.7 m wide,
    wobbling: chips polished smoother, rubber-darkened, an oil-drip band between them; cracks 0..1: a 1.2 m crack
    network (Voronoi edges, warped), 3 mm wide where a 4 m noise allows."""
    _unit(age=age, wetness=wetness, puddles=puddles, tyre_polish=tyre_polish, cracks=cracks)
    if path_axis not in ("x", "y"):
        raise ValueError("lookdev: path_axis is 'x' or 'y', got %r" % (path_axis,))
    g = _G(name, space, units, seed, displace)
    k = g.mapr(g.add(g.lin(g.noise(4.1, 2.0), 0.6), g.lin(g.noise(0.73, 3.0), 0.4)), 0.3, 0.7, 0.85, 1.12)
    binder = g.mul(tone("#2b2a29", 0.045 + 0.09 * age), k)
    pick = g.mapr(g.noise(0.071, 2.0), 0.45, 0.55)
    a, b = g.vor(0.0113), g.vor(0.0067)
    ra, pa, ca = g.rgb3(a["Color"])
    rb, pb, cb = g.rgb3(b["Color"])
    d = g.mixf(pick, g.m_("DIVIDE", a["Distance"], g.lin(ra, 0.3, 0.3)), g.m_("DIVIDE", b["Distance"],
                                                                            g.lin(rb, 0.3, 0.3)))
    expose = 0.45 + 0.45 * age
    chip = g.m_("MULTIPLY", g.mapr(d, 0.75, 1.0, 1.0, 0.0, smooth=True),
                g.m_("LESS_THAN", g.mixf(pick, pa, pb), expose))
    stone = g.mul(g.ramp(g.mixf(pick, ca, cb), [(0.0, "#3e3c3a"), (0.5, "#6f6c67"), (1.0, "#9a958c")]), k)
    stone = g.mixc(0.6 - 0.5 * age, stone, binder)                # new: chips still binder-coated
    base = g.mixc(chip, binder, stone)
    rough = g.mixf(chip, g.lin(g.noise(0.3, 2.0), 0.08, 0.81), 0.55)
    h = g.add(g.lin(chip, 0.0015), g.lin(g.noise(0.0021, 3.0), 0.0006, -0.0003),
              g.lin(g.noise(0.31, 3.0), 0.003, -0.0015))
    if tyre_polish > 0:
        sep = g.node("ShaderNodeSeparateXYZ", {"Vector": g.co}).outputs
        cross = sep[1] if path_axis == "x" else sep[0]
        cross = g.add(cross, g.lin(g.noise(7.0, 2.0), 0.5, -0.25))
        band = 0.0
        for off in wheel_paths:
            band = g.m_("MAXIMUM", band, g.mapr(g.m_("ABSOLUTE", g.m_("SUBTRACT", cross, off)), 0.35, 0.15,
                                                 smooth=True))
        mid = g.mapr(g.m_("ABSOLUTE", g.m_("SUBTRACT", cross, sum(wheel_paths) / len(wheel_paths))), 0.45, 0.1,
                     smooth=True)
        pol = g.m_("MULTIPLY", band, tyre_polish)
        rough = g.mixf(pol, rough, g.m_("MULTIPLY", rough, 0.6))
        base = g.mixc(pol, base, g.mul(base, (0.78, 0.78, 0.78, 1.0)))
        base = g.mixc(g.m_("MULTIPLY", g.m_("MULTIPLY", mid, g.mapr(g.noise(0.4, 3.0), 0.45, 0.6)), tyre_polish),
                      base, g.mul(base, (0.6, 0.6, 0.6, 1.0)))
    if cracks > 0:
        e = g.node("ShaderNodeTexVoronoi", {"Vector": g.dom(g.warp(0.12, 0.5)), "Scale": 1 / 1.2},
                   feature="DISTANCE_TO_EDGE").outputs["Distance"]
        cr = g.m_("MULTIPLY", g.mapr(e, 0.004, 0.0), g.mapr(g.noise(4.0, 2.0), 0.62 - 0.2 * cracks,
                                                          0.66 - 0.2 * cracks))
        base = g.mixc(cr, base, (0.008, 0.008, 0.008, 1.0))
        h = g.add(h, g.lin(cr, -0.003))
    base, rough, h = _wet(g, base, rough, h, g.m_("SUBTRACT", 1.0, chip), wetness, 0.5, puddles)
    return g.done(base, rough, h)


# ---------------------------------------------------------------------------------------------------- manufactured
def painted_metal(name="painted_metal", colour="#d9dbd8", gloss=0.6, clearcoat=0.3, panel=(1.2, 0.55),
                  seam=0.0015, rivet_pitch=0.025, panel_axes="xz", edge_wear=0.2, dirt=0.3, space="object",
                  units=1.0, seed=0, displace=False):
    """Painted sheet metal (aircraft skin, vehicles, machinery). colour: the paint; gloss 0..1 -> paint roughness
    0.45..0.08 (gloss enamel/polyurethane ~0.1-0.2, satin ~0.3-0.4: set from the references); clearcoat 0..1 coat
    weight (coat roughness 0.03-0.06, broken up). Panels `panel` (w, h) m on the `panel_axes` plane (object space: the
    skin's length and girth directions), each column's horizontal seams staggered, each panel a slightly different
    tint/gloss (repainted, replaced); seam: groove width m; rivet_pitch: rows of 0.25 mm domed rivets 12 mm off each
    vertical seam (0 = none). edge_wear 0..1: paint chipped off hard edges (Bevel mask x 2 cm noise) to a primer ring
    and bare aluminium; dirt 0..1: grime in seams and crevices (AO within 3 cm) and streaks hanging along Z."""
    _unit(gloss=gloss, clearcoat=clearcoat, edge_wear=edge_wear, dirt=dirt)
    _pos(panel_w=panel[0], panel_h=panel[1], seam=seam)
    if len(panel_axes) != 2 or any(a not in "xyz" for a in panel_axes) or panel_axes[0] == panel_axes[1]:
        raise ValueError("lookdev: panel_axes is two of x, y, z, got %r" % (panel_axes,))
    g = _G(name, space, units, seed, displace)
    sep = g.node("ShaderNodeSeparateXYZ", {"Vector": g.co}).outputs
    u, v = sep["xyz".index(panel_axes[0])], sep["xyz".index(panel_axes[1])]
    pw, ph = panel
    col = g.m_("FLOOR", g.m_("DIVIDE", u, pw))
    stag = g.node("ShaderNodeTexWhiteNoise", {"Vector": g.node("ShaderNodeCombineXYZ", {"X": col, "Y": 7.3}).outputs[0]},
                  noise_dimensions="3D").outputs["Value"]
    vs = g.add(v, g.m_("MULTIPLY", stag, ph))
    row = g.m_("FLOOR", g.m_("DIVIDE", vs, ph))
    pid = g.node("ShaderNodeTexWhiteNoise", {"Vector": g.node("ShaderNodeCombineXYZ", {"X": col, "Y": row}).outputs[0]},
                 noise_dimensions="3D").outputs["Color"]
    pr, pg, _ = g.rgb3(pid)

    def dist(x, period):                       # metres to the nearest seam line of this period
        return g.m_("MULTIPLY", g.m_("ABSOLUTE", g.m_("SUBTRACT", g.m_("FRACT", g.add(g.m_("DIVIDE", x, period), 0.5)),
                                                                   0.5)), period)
    du, dv = dist(u, pw), dist(vs, ph)
    seamm = g.m_("MAXIMUM", g.mapr(du, seam, seam * 0.5), g.mapr(dv, seam, seam * 0.5))
    h = g.lin(seamm, -0.0004)
    if rivet_pitch > 0:
        dr = g.v("LENGTH", g.node("ShaderNodeCombineXYZ", {"X": g.m_("SUBTRACT", du, 0.012),
                                                             "Y": dist(v, rivet_pitch)}).outputs[0])
        h = g.add(h, g.lin(g.mapr(dr, 0.0028, 0.0, smooth=True), 0.00025))
    paint = g.mul(_rgb(colour), g.m_("MULTIPLY", g.lin(pr, 0.12, 0.94), g.lin(g.noise(0.6, 3.0), 0.1, 0.95)))
    prough = 0.45 - 0.37 * gloss
    rough = g.add(g.lin(pg, 0.06, prough - 0.03), g.lin(g.noise(0.15, 3.0), 0.08 * (0.3 + prough), 0.0))
    h = g.add(h, g.lin(g.noise(0.0016, 2.0), 0.000006, -0.000003))          # orange peel, seen in reflections
    grime = g.add(g.lin(g.mapr(g.noise(0.4, 3.0, stretch=(1.0, 1.0, 0.1)), 0.45, 0.7), 0.8),
                  g.lin(g.cavity(0.03), 1.4), g.lin(seamm, 0.6))
    gm = g.m_("MULTIPLY", g.m_("MINIMUM", grime, 1.0), dirt)
    base = g.mixc(g.m_("MULTIPLY", gm, 0.75), paint, g.mixc(0.5, paint, "#4b4338", "MULTIPLY"))
    rough = g.mixf(gm, rough, g.m_("MINIMUM", g.add(rough, 0.25), 0.9))
    metal = 0.0
    if edge_wear > 0:
        wear_n = g.noise(0.021, 4.0)
        f = g.add(g.edge(0.008), g.lin(wear_n, 0.6, -0.3))
        chip = g.mapr(f, 1.05 - 0.75 * edge_wear, 1.1 - 0.75 * edge_wear)
        primer = g.m_("SUBTRACT", g.mapr(f, 0.95 - 0.75 * edge_wear, 1.0 - 0.75 * edge_wear), chip, clamp=True)
        base = g.mixc(primer, base, "#9b9d8c")
        base = g.mixc(chip, base, F0_ALUMINIUM)
        rough = g.mixf(chip, rough, 0.32)
        metal = chip
        h = g.add(h, g.lin(chip, -0.00008))
    coat_r = g.lin(g.noise(0.09, 3.0), 0.04, 0.03)
    return g.done(base, rough, h, metal, Coat_Weight=clearcoat, Coat_Roughness=coat_r)


def steel(name="steel", rust=0.0, rough=0.35, grind_axis="x", pitting=0.3, space="object", units=1.0, seed=0,
          displace=False):
    """Carbon steel, bare to rusted. Bare: a conductor, F0 = iron (0.531, 0.512, 0.496) (Hoffman 2015 /
    physicallybased.info), roughness `rough` with rolling/grinding streaks along `grind_axis` and dull oxide tint
    patches. rust 0..1: iron oxide (a dielectric, roughness ~0.9, dark brown to orange, colours set from the
    reference photos) spreading from edges and crevices first and through a three-scale noise (0.4 m / 8 cm / 1.5 cm),
    raised and flaky, with a dark bleed halo onto the metal; pitting 0..1: 3 mm pits under the rust."""
    _unit(rust=rust, rough=rough, pitting=pitting)
    if grind_axis not in _AXIS:
        raise ValueError("lookdev: grind_axis is x, y or z, got %r" % (grind_axis,))
    g = _G(name, space, units, seed, displace)
    st = [40.0, 40.0, 40.0]
    st["xyz".index(grind_axis)] = 1.0
    streak = g.noise(0.06, 2.0, stretch=tuple(st))
    r_bare = g.add(g.lin(streak, 0.16, rough - 0.08), g.lin(g.noise(0.12, 3.0), 0.08, -0.04))
    tint = g.mapr(g.noise(0.35, 3.0), 0.45, 0.7)
    bare = g.mixc(g.m_("MULTIPLY", tint, 0.5), F0_IRON, (0.33, 0.32, 0.31, 1.0))
    h = g.lin(streak, 0.000004)
    if rust <= 0:
        return g.done(bare, r_bare, h, 1.0)
    field = g.add(g.lin(g.noise(0.4, 4.0), 0.55), g.lin(g.noise(0.08, 4.0), 0.3), g.lin(g.noise(0.015, 3.0), 0.15),
                  g.lin(g.edge(0.01), 0.35), g.lin(g.cavity(0.04), 0.3))
    t0 = 1.05 - 0.8 * rust
    rm = g.mapr(field, t0, t0 + 0.04)
    halo = g.m_("SUBTRACT", g.mapr(field, t0 - 0.08, t0), rm, clamp=True)
    rc = g.ramp(g.noise(0.03, 4.0), [(0.3, (0.075, 0.03, 0.015)), (0.55, (0.28, 0.095, 0.03)),
                                     (0.75, (0.45, 0.18, 0.05))])
    base = g.mixc(halo, bare, (0.12, 0.06, 0.035, 1.0))
    base = g.mixc(rm, base, rc)
    rgh = g.mixf(rm, g.mixf(halo, r_bare, 0.6), g.lin(g.noise(0.01, 3.0), 0.1, 0.85))
    metal = g.m_("SUBTRACT", 1.0, g.m_("MAXIMUM", rm, g.m_("MULTIPLY", halo, 0.6)))
    h = g.add(h, g.m_("MULTIPLY", rm, g.lin(g.noise(0.006, 4.0), 0.0006, 0.0001)))
    if pitting > 0:
        p = g.vor(0.0031)
        pr, pp, _ = g.rgb3(p["Color"])
        pit = g.m_("MULTIPLY", g.mapr(p["Distance"], 0.0, g.lin(pr, 0.25, 0.15), 1.0, 0.0, smooth=True),
                   g.m_("MULTIPLY", g.m_("LESS_THAN", pp, 0.5 * pitting), rm))
        h = g.add(h, g.lin(pit, -0.0004))
    return g.done(base, rgh, h, metal)


def aluminium(name="aluminium", brush=0.7, brush_axis="x", rough=0.28, scratches=0.3, smudges=0.3, anodised=None,
              space="object", units=1.0, seed=0, displace=False):
    """Aluminium, brushed or bead-blasted. F0 (0.913, 0.922, 0.924) (Hoffman 2015 / physicallybased.info); brush 0..1:
    anisotropy along `brush_axis` (a constant object-space tangent) plus 0.8 mm-wide, 3 cm-long roughness streaks
    (0 = blasted, isotropic); rough: mean roughness (brushed ~0.2-0.35); scratches 0..1 (_scratches); smudges 0..1:
    3 cm / 12 cm handling smudges in roughness; anodised: None or a dye colour #rrggbb tinting the metal."""
    _unit(brush=brush, rough=rough, scratches=scratches, smudges=smudges)
    if brush_axis not in _AXIS:
        raise ValueError("lookdev: brush_axis is x, y or z, got %r" % (brush_axis,))
    g = _G(name, space, units, seed, displace)
    st = [38.0, 38.0, 38.0]
    st["xyz".index(brush_axis)] = 1.0
    streak = g.noise(0.03, 3.0, stretch=tuple(st))
    r = g.add(g.lin(streak, 0.12 * brush, rough - 0.06 * brush),
              g.lin(g.add(g.lin(g.noise(0.03, 3.0), 0.5), g.lin(g.noise(0.12, 3.0), 0.5)), 0.2 * smudges,
                    -0.1 * smudges))
    sc = _scratches(g, scratches)
    r = g.mixf(sc, r, 0.55)
    base = F0_ALUMINIUM if anodised is None else g.mul(F0_ALUMINIUM, _rgb(anodised))
    tang = g.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
    tang.inputs["Vector"].default_value = _AXIS[brush_axis]
    h = g.add(g.lin(streak, 0.000004 * brush), g.lin(sc, -0.000005))
    return g.done(base, r, h, 1.0, Anisotropic=0.8 * brush, Tangent=tang.outputs["Vector"])


def glass(name="glass", tint="#f2f8f5", rough=0.0, ior=1.52, smudges=0.2, dust=0.1, space="object", units=1.0,
          seed=0, displace=False):
    """Soda-lime glass, IOR 1.52 (float glass n_D ~1.52); tint: transmission colour (float glass is faintly green
    from iron); rough: base roughness; smudges 0..1: roughness up to +0.06 in 3 cm / 12 cm smears and 3 mm dried
    water-spot rings; dust 0..1: 0.5 mm specks, rough and scattering."""
    _unit(rough=rough, smudges=smudges, dust=dust)
    if not 1.0 < ior < 2.5:
        raise ValueError("lookdev: glass ior is 1..2.5, got %r" % ior)
    g = _G(name, space, units, seed, displace)
    sm = g.mapr(g.add(g.lin(g.noise(0.03, 4.0), 0.5), g.lin(g.noise(0.12, 3.0), 0.5)), 0.5, 0.75)
    w = g.vor(0.0032)
    wr, wp, _ = g.rgb3(w["Color"])
    ring = g.m_("MULTIPLY", g.mapr(g.m_("ABSOLUTE", g.m_("SUBTRACT", w["Distance"], g.lin(wr, 0.2, 0.15))), 0.04, 0.0),
                g.m_("LESS_THAN", wp, 0.4 * smudges))
    r = g.add(rough, g.lin(sm, 0.06 * smudges), g.lin(ring, 0.12))
    d = g.vor(0.0005)
    dp = g.m_("MULTIPLY", g.m_("LESS_THAN", g.rgb3(d["Color"])[1], 0.15 * dust), g.mapr(d["Distance"], 0.3, 0.2))
    r = g.mixf(dp, r, 0.5)
    trans = g.mixf(dp, 1.0, 0.3)
    base = g.mixc(dp, _rgb(tint), (0.5, 0.48, 0.45, 1.0))
    return g.done(base, r, None, 0.0, IOR=ior, Transmission_Weight=trans)


def rubber(name="rubber", colour="#1c1c1c", wear=0.4, bloom=0.3, dust=0.2, space="object", units=1.0, seed=0,
           displace=False):
    """Carbon-black filled rubber (tyres, seals, grips): near-black (colour set from the reference photos), roughness
    ~0.6-0.85 with a moulded 0.3 mm texture; wear 0..1: abraded hard edges a little glossier and darker; bloom 0..1:
    the brownish-grey dull film antiozonant wax leaves as rubber ages, in 10 cm patches; dust 0..1: grey dust in
    crevices (AO within 2 cm)."""
    _unit(wear=wear, bloom=bloom, dust=dust)
    g = _G(name, space, units, seed, displace)
    base = g.mul(_rgb(colour), g.mapr(g.noise(0.25, 3.0), 0.3, 0.7, 0.85, 1.15))
    r = g.lin(g.noise(0.04, 3.0), 0.12, 0.62)
    bm = g.m_("MULTIPLY", g.mapr(g.add(g.lin(g.noise(0.1, 4.0), 0.7), g.lin(g.noise(0.02, 3.0), 0.3)), 0.42, 0.66),
              bloom)
    base = g.mixc(bm, base, "#4d463f")
    r = g.mixf(bm, r, 0.9)
    if wear > 0:
        e = g.m_("MULTIPLY", g.mapr(g.add(g.edge(0.006), g.lin(g.noise(0.015, 3.0), 0.5, -0.25)), 0.6, 0.9), wear)
        base = g.mixc(e, base, g.mul(base, (0.7, 0.7, 0.7, 1.0)))
        r = g.mixf(e, r, 0.42)
    dm = g.m_("MULTIPLY", g.m_("MINIMUM", g.add(g.lin(g.cavity(0.02), 1.5), g.lin(g.noise(0.05, 3.0), 0.3, -0.15)),
                               1.0), dust)
    base = g.mixc(dm, base, "#7f7a72")
    r = g.mixf(dm, r, 0.95)
    h = g.add(g.lin(g.noise(0.0003, 2.0), 0.00002, -0.00001), g.lin(g.noise(0.02, 3.0), 0.0002, -0.0001))
    return g.done(base, r, h)


def plastic(name="plastic", colour="#e6e4de", rough=0.3, ior=1.5, scratches=0.3, smudges=0.3, age=0.2, dust=0.2,
            space="object", units=1.0, seed=0, displace=False):
    """Moulded plastic in use, not new. ior: 1.49 (PMMA) .. 1.59 (polycarbonate), ABS ~1.53; rough: the moulded
    finish; scratches 0..1 (_scratches); smudges 0..1: fingerprints (3 cm cells, 0.45 mm warped ridge rings, oily so
    lower roughness) and 12 cm handling smears; age 0..1: UV yellowing and chalky dullness; dust 0..1 in crevices."""
    _unit(rough=rough, scratches=scratches, smudges=smudges, age=age, dust=dust)
    if not 1.3 <= ior <= 1.7:
        raise ValueError("lookdev: plastic ior is 1.3..1.7, got %r" % ior)
    g = _G(name, space, units, seed, displace)
    base = g.mixc(0.5 * age, _rgb(colour), g.mul(_rgb(colour), "#f2dfae"))
    base = g.mul(base, g.mapr(g.noise(0.3, 2.0), 0.3, 0.7, 0.97, 1.03))
    r = g.add(rough, 0.18 * age, g.lin(g.noise(0.12, 3.0), 0.12 * smudges, -0.06 * smudges))
    if smudges > 0:
        f = g.vor(0.03)
        fr, fp, _ = g.rgb3(f["Color"])
        blob = g.m_("MULTIPLY", g.mapr(f["Distance"], g.lin(fr, 0.15, 0.25), 0.1, smooth=True),
                    g.m_("LESS_THAN", fp, 0.5 * smudges))
        ridge = g.node("ShaderNodeTexWave", {"Vector": g.dom(), "Scale": 0.31416 / 0.00045, "Distortion": 6.0,
                                             "Detail": 2.0, "Detail Scale": 0.1}, wave_type="RINGS").outputs["Fac"]
        r = g.mixf(blob, r, g.lin(ridge, 0.12, rough * 0.55))
    sc = _scratches(g, scratches)
    r = g.mixf(sc, r, g.m_("MINIMUM", g.add(r, 0.3), 0.9))
    dm = g.m_("MULTIPLY", g.m_("MINIMUM", g.lin(g.cavity(0.02), 1.5), 1.0), dust)
    base = g.mixc(dm, base, "#8f8a80")
    r = g.mixf(dm, r, 0.9)
    h = g.add(g.lin(sc, -0.000006), g.lin(g.noise(0.0008, 2.0), 0.000004, -0.000002))
    return g.done(base, r, h, 0.0, IOR=ior)


def fabric(name="fabric", colour="#3e4b5d", pitch=0.0012, sheen=0.6, fuzz=0.4, wear=0.2, space="object", units=1.0,
           seed=0, displace=False):
    """Woven fabric (canvas, cotton). A plain weave at thread `pitch` m (canvas ~1 mm, shirting ~0.3 mm) bent by a
    domain warp, every thread its own thickness and shade (slubs: noise stretched along the thread); sheen 0..1:
    Principled sheen (fibres scatter at grazing angles); fuzz 0..1: sheen roughness and a lifted, lighter haze;
    wear 0..1: faded, lighter patches where the cloth rubs (12 cm noise) and on edges. Roughness ~0.85-0.95."""
    _unit(sheen=sheen, fuzz=fuzz, wear=wear)
    _pos(pitch=pitch)
    g = _G(name, space, units, seed, displace)
    co = g.warp(0.3 * pitch, 0.05)

    def threads(axis):                         # profile 0..1 across the threads laid along the OTHER axis
        return g.node("ShaderNodeTexWave", {"Vector": co, "Scale": 0.31416 / pitch, "Distortion": 0.6,
                                             "Detail": 0.0}, wave_type="BANDS", bands_direction=axis,
                      wave_profile="SIN").outputs["Fac"]
    warp_t, weft_t = threads("Y"), threads("X")
    over = g.m_("GREATER_THAN", g.m_("MULTIPLY", g.m_("SINE", g.m_("MULTIPLY", g.node("ShaderNodeSeparateXYZ", {
        "Vector": co}).outputs[0], math.pi / pitch)), g.m_("SINE", g.m_("MULTIPLY", g.node(
            "ShaderNodeSeparateXYZ", {"Vector": co}).outputs[1], math.pi / pitch))), 0.0)
    slub_a = g.noise(0.04, 2.0, co=co, stretch=(1.0, 30.0, 30.0))
    slub_b = g.noise(0.04, 2.0, co=co, stretch=(30.0, 1.0, 30.0))
    hy = g.mixf(over, g.m_("MULTIPLY", weft_t, g.lin(slub_b, 0.6, 0.7)), g.m_("MULTIPLY", warp_t,
                                                                             g.lin(slub_a, 0.6, 0.7)))
    shade = g.mixf(over, g.lin(slub_b, 0.3, 0.85), g.lin(slub_a, 0.3, 0.85))
    base = g.mul(_rgb(colour), g.m_("MULTIPLY", shade, g.lin(hy, 0.25, 0.8)))
    wm = g.m_("MULTIPLY", g.add(g.mapr(g.noise(0.12, 3.0), 0.5, 0.7), g.lin(g.edge(0.01), 0.8)), wear)
    base = g.mixc(g.m_("MINIMUM", wm, 1.0), base, g.mixc(0.45, base, "#d8d4cc"))
    base = g.mixc(0.15 * fuzz, base, "#cfcac2", "SCREEN")
    h = g.add(g.lin(hy, 0.3 * pitch), g.lin(g.noise(0.2, 3.0), 0.002, -0.001))
    r = g.lin(g.noise(0.05, 3.0), 0.06, 0.86)
    return g.done(base, r, h, 0.0, Sheen_Weight=sheen, Sheen_Roughness=0.3 + 0.5 * fuzz)


def _set_any(p, names, v):
    for n in names:
        if n in p.inputs:
            p.inputs[n].default_value = v
            return True
    return False


# ---------------------------------------------------------------------------------------------------- texture sets
_MAPS = {"diff": ("_diff_", "_col_", "_color_", "_albedo_", "_basecolor_", "_color."), "rough": ("_rough_", "_roughness."),
         "nor": ("_nor_gl_", "_normalgl."), "disp": ("_disp_", "_height_", "_displacement."),
         "ao": ("_ao_", "_ambientocclusion.")}       # Poly Haven <id>_<map>_<res>; ambientCG <id>_<res>-JPG_<Map>


def find_maps(folder):
    """{diff, rough, nor, disp, ao} -> path from a Poly Haven texture folder (asset_fetch.py's naming,
    <id>_<map>_<res>.<ext>); raises FileNotFoundError without a colour map. A DirectX normal (nor_dx) is ignored:
    Blender's Normal Map node takes the OpenGL convention."""
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, "*"))):
        b = "_" + os.path.basename(f).lower()
        if b.endswith(".json"):
            continue
        for k, keys in _MAPS.items():
            if k not in out and any(s in b for s in keys):
                out[k] = f
    if "diff" not in out:
        raise FileNotFoundError("lookdev: no colour map (diff/col/albedo) in %s" % folder)
    return out


def pbr_set(folder, tile_m, disp_m=0.0, tiling="stochastic", normal_strength=1.0, macro=0.12, ao=0.0,
            name=None, space="world", units=1.0, seed=0, displace=False):
    """A scanned texture set as a material. tile_m: the real width one texture tile covers (m; Poly Haven gives it on
    the asset page, e.g. asphalt_02 ~3 m) — a guessed tile is a wrong grain size; disp_m: the height in metres the
    displacement map's 0..1 range spans (midlevel 0.5); colour map sRGB, every other map Non-Color.
    tiling: "uv" (the UV map; the normal map at `normal_strength`), "box" (object/world-space box projection, no UVs
    needed), "stochastic" (box projection twice — the second sample turned 180 degrees and offset by an irrational
    fraction of a tile — blended by a 2.3-tile noise, so the tile grid never lines up into rows). Box and stochastic
    take the surface detail from the HEIGHT map as bump (a tangent-space normal map is wrong once the texture is
    projected or turned) and refuse a set without one. macro 0..1: +- albedo variation from a 7-tile noise on top;
    ao 0..1: multiply the AO map into the colour (keep low: the renderer computes occlusion itself)."""
    _pos(tile_m=tile_m)
    _unit(macro=macro, ao=ao)
    if tiling not in ("uv", "box", "stochastic"):
        raise ValueError("lookdev: tiling is uv, box or stochastic, got %r" % (tiling,))
    if disp_m < 0:
        raise ValueError("lookdev: disp_m must be >= 0, got %r" % disp_m)
    maps = find_maps(folder)
    if tiling != "uv" and "disp" not in maps and disp_m > 0:
        raise ValueError("lookdev: %s tiling takes detail from the displacement map and %s has none" % (tiling,
                                                                                                         folder))
    g = _G(name or os.path.basename(os.path.normpath(folder)), space, units, seed, displace)
    if tiling == "uv":
        vecs = [g.v("SCALE", g.node("ShaderNodeTexCoord").outputs["UV"], scale=1.0)]
    else:
        v0 = g.v("SCALE", g.co, scale=1.0 / tile_m)
        vecs = [v0]
        if tiling == "stochastic":
            vecs.append(g.node("ShaderNodeMapping", {"Vector": v0, "Scale": (-1.0, -1.0, -1.0),
                                                     "Location": (0.3819, 0.6180, 0.2360)}).outputs[0])
    blend = g.mapr(g.noise(2.3 * tile_m, 2.0), 0.46, 0.54) if len(vecs) > 1 else None

    def sample(path, srgb):
        outs = []
        img = bpy.data.images.load(path, check_existing=True)
        img.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
        for vec in vecs:
            t = g.node("ShaderNodeTexImage", {"Vector": vec}, image=img, interpolation="Cubic" if not srgb else "Linear")
            if tiling != "uv":
                t.projection, t.projection_blend = "BOX", 0.25
            outs.append(t.outputs["Color"])
        return outs[0] if blend is None else g.mixc(blend, outs[0], outs[1])

    base = sample(maps["diff"], True)
    if macro > 0:
        base = g.mul(base, g.mapr(g.noise(7.0 * tile_m, 2.0), 0.3, 0.7, 1.0 - macro, 1.0 + macro))
    if ao > 0 and "ao" in maps:
        base = g.mixc(ao, base, sample(maps["ao"], False), "MULTIPLY")
    rough = g.rgb3(sample(maps["rough"], False))[0] if "rough" in maps else 0.8
    h = None
    if "disp" in maps and disp_m > 0:
        h = g.lin(g.rgb3(sample(maps["disp"], False))[0], disp_m, -0.5 * disp_m)
    extra = {}
    if tiling == "uv" and "nor" in maps:
        nm = g.node("ShaderNodeNormalMap", {"Color": sample(maps["nor"], False), "Strength": normal_strength})
        extra["Normal"] = nm.outputs["Normal"]
    return g.done(base, rough, h, **extra)


RECIPES = {f.__name__: f for f in (lunar_regolith, desert_sand, granite, basalt, concrete, asphalt, painted_metal,
                                   steel, aluminium, glass, rubber, plastic, fabric)}
