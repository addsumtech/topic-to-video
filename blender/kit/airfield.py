"""A runway's paint and lights to the standard, for a photoreal airfield shot (references/3d-engines.md, "Effects" and
"Photoreal shots"). Why: the astra trial's runway (2026-12-13) was laid out by eye in one-off code and judged CG 97 %.

The numbers are ICAO Annex 14 Vol I as transposed in EASA CS-ADR-DSN Issue 7 (ED Decision 2025/004/R; public:
https://www.easa.europa.eu/en/downloads/141978/en), clause in brackets; FAA AC 150/5340-30J where EASA gives none.
A value marked ASSUMED is not in either document (a look choice or a typical fixture size): change it freely.

Frame: the runway runs along +Y from its threshold at y = 0 to its far end at y = length, centreline x = 0, pavement
z = 0. "Approach" traffic lands toward +Y; the reciprocal lands toward -Y. A light's beams are listed per direction of
travel of the traffic that sees them: beam "+y" points toward -Y (seen by traffic moving +Y, or a camera looking +Y).

Pure python (layout, beam, units) is testable without Blender; `build` and friends need bpy.
"""
import math

import numpy as np

# ---------------------------------------------------------------------------------------------------- the standard
PAINT = {
    "threshold_from_edge": 6.0,      # stripes begin 6 m from the threshold                      [L.535(b)(1)]
    "threshold_len": 30.0,           # stripe length >= 30 m                                      [L.535, Fig L-1]
    "threshold_stripes": {18: 4, 23: 6, 30: 8, 45: 12, 60: 16},   # runway width -> stripes      [L.535(b)(3)]
    "threshold_alpha_max": 1.8,      # stripe width = gap ~1.8 m, double gap at the centreline   [Fig L-1]
    "threshold_edge_clear": 3.0,     # stripes stop 3 m from the edge (or 27 m from the CL)       [L.535(b)(2)]
    "designation_gap": 12.0,         # designation begins 12 m after the threshold stripes        [Fig L-1]
    "designation_h": 9.0,            # digits 9 m long                                            [L.525, Fig L-2]
    "cl_stripe": 30.0, "cl_gap": 20.0,   # stripe + gap 50-75 m, stripe >= 30 m                  [L.530(c), Fig L-1]
    "cl_width": {"II": 0.9, "III": 0.9, "I": 0.45, "NPA": 0.45, "VFR": 0.30},                  # [L.530(c)]
    "side_width": 0.9,               # outer edge on the runway edge, >= 0.9 m wide on runways >= 30 m  [L.550(b)]
    "aim_start": 400.0, "aim_len": 45.0, "aim_width": 6.0, "aim_inner": 18.0,   # LDA >= 2400 m [L.540, Table L-1]
    "tdz_step": 150.0, "tdz_pairs": 6, "tdz_len": 22.5, "tdz_width": 3.0,      # pattern A     [L.545(b), (c)(1)]
    "tdz_clear_of_aim": 50.0,        # pairs within 50 m of the aiming point are left out         [L.545(b)]
}
LIGHTS = {
    "edge_spacing": 60.0,            # <= 60 m on an instrument runway                            [M.675(b)(4)]
    "edge_offset": 1.0,              # on the edge or <= 3 m outside it: 1.0 m ASSUMED             [M.675(b)(2)]
    "edge_height": 0.35,             # FAA elevated edge light standard height 14 in              [AC 150/5340-30J 11.5.4.6]
    "edge_caution": 600.0,           # yellow over the last 600 m (or a third of the runway)       [M.675(c)(1)]
    "edge_cd": 10000.0,              # main beam minimum average, 45 m runway                     [Fig U-13]
    "edge_toe": 3.5,                 # main beam toe-in, degrees                                   [Fig U-13]
    "cl_spacing": 15.0, "cl_offset": 0.6,      # ~15 m, offset <= 60 cm                           [M.690(c)]
    "cl_red_white": 900.0, "cl_red": 300.0,    # alternate red/white from 900 m, red last 300 m   [M.690(d)]
    "cl_cd": 5000.0,                 # ASSUMED (the TDZ figure's value; the CL figure was not read)
    "tdz_extent": 900.0, "tdz_spacing": 30.0, "tdz_lights": 3, "tdz_pitch": 1.5,   # [M.695(b)-(c)]
    "tdz_cd": 5000.0, "tdz_toe": 4.0,          # main beam min average, toe-in                     [Fig U-9]
    "threshold_spacing": 3.0,        # CAT II/III: uniformly <= 3 m between the edge rows          [M.680(b)(3)]
    "end_spacing": 6.0,              # >= 6 lights, <= 6 m apart (CAT III)                          [M.685(b)-(c)]
    "threshold_cd": 10000.0, "end_cd": 2500.0, # ASSUMED (threshold/end isocandela figures not read)
    "taxi_edge_spacing": 60.0, "taxi_cl_spacing": 30.0,   # blue edge <= 60 m, green CL <= 30 m    [M.720(c), M.710(c)]
    "taxi_cd": 200.0,                # ASSUMED
    "red_factor": 0.15, "yellow_factor": 0.40,  # coloured main beams vs white                     [Fig U-13 note]
    "beam_h": 5.0, "beam_v": 4.0, "beam_elev": 3.5,   # main beam half-widths / centre elevation, deg: ASSUMED shape
    "spill": 0.05,                   # off-beam floor (the 500 cd contour of a 10000 cd beam)       [Fig U-13 contours]
}
# Filter tints over a tungsten-halogen lamp (Blackbody node at `temp_k`): ASSUMED, picked from night photos. ICAO
# fixes the colours as chromaticity areas (Annex 14 App. 1), not as RGB.
TINT = {"white": (1.0, 1.0, 1.0), "yellow": (1.0, 0.72, 0.18), "red": (1.0, 0.06, 0.03), "green": (0.12, 1.0, 0.45),
        "blue": (0.10, 0.28, 1.0)}
HALOGEN_K = 2850.0                   # ASSUMED: a tungsten-halogen lamp; an LED fixture is ~4000-5000 K
LM_PER_W = 683.0                     # Blender's radiometric watt: 1 W/sr = 683 cd at 555 nm (the Cycles convention)


LDA_MIN = 2400.0   # PAINT's aiming point (400 m, 18 m apart) is Table L-1's LDA >= 2400 m column [L.540], and its six
                   # TDZ pairs are L.545(b)'s count for that LDA: a shorter runway takes other numbers, not these


def _check(width, length):
    """The sizes PAINT's clauses hold for, else a refusal naming the clause (a runway of any size is not scaled: the
    other columns of Table L-1 and L.545(b) are not transcribed here)."""
    if not (18.0 <= width <= 60.0):
        raise ValueError("airfield: runway width %.1f m outside 18-60 m" % width)
    if length < LDA_MIN:
        raise ValueError("airfield: runway length %.0f m: the aiming point and touchdown zone numbers are CS ADR-DSN "
                         "L.540 Table L-1's and L.545(b)'s for a landing distance >= %.0f m; a shorter runway needs "
                         "that table's other columns (not transcribed here)" % (length, LDA_MIN))
    need = 2 * (PAINT["aim_inner"] / 2 + PAINT["aim_width"] + PAINT["side_width"])
    if width < need:
        raise ValueError("airfield: runway width %.1f m: L.540 Table L-1's aiming marks (%.0f m apart, %.0f m wide) "
                         "and the %.1f m side stripes [L.550(b)] need >= %.1f m of pavement"
                         % (width, PAINT["aim_inner"], PAINT["aim_width"], PAINT["side_width"], need))


def threshold_stripes(width):
    """Stripe centres x and the stripe width for a runway `width` m wide [L.535]: stripes and gaps alike, the centre
    gap doubled, the outer stripes ending 3 m from the edge (or 27 m from the centreline)."""
    n = PAINT["threshold_stripes"].get(int(round(width)))
    if n is None:
        raise ValueError("airfield: the standard tabulates threshold stripes for widths %s, not %g"
                         % (sorted(PAINT["threshold_stripes"]), width))
    half = min(width / 2 - PAINT["threshold_edge_clear"], 27.0)
    a = min(PAINT["threshold_alpha_max"], half / n)        # n/2 stripes + n/2 gaps + half the double gap per side
    xs = [s * (a + (2 * i + 0.5) * a) for s in (-1, 1) for i in range(n // 2)]
    return sorted(xs), a


def runway_layout(width=45.0, length=3000.0, cat="II", ends=("approach", "reciprocal")):
    """Every marking and light of a precision runway, as data. Returns {"paint": [(kind, cx, cy, w, l)], "lights":
    [{"kind", "x", "y", "z", "elevated", "beams": [(dir, tint, cd, toe_deg)]}], "width", "length"}; dir is +1
    for a beam seen by traffic moving +Y (pointing -Y), -1 for the reciprocal. Both ends are marked like the
    threshold at y = 0, mirrored. Only where the clauses hold (`_check`): length >= LDA_MIN, width that fits the
    aiming marks inside the side stripes (45 or 60 m of the tabulated widths); touchdown zone lights only on a CAT II
    or III runway [M.695(a)]."""
    _check(width, length)
    if cat not in PAINT["cl_width"]:
        raise ValueError("airfield: cat %r not in %s" % (cat, sorted(PAINT["cl_width"])))
    P, L = PAINT, LIGHTS
    paint, lights = [], []
    half = width / 2

    def at(end, y):                     # a distance from an end's threshold -> world y
        return y if end == "approach" else length - y

    xs, a = threshold_stripes(width)
    sw = P["side_width"]
    paint += [("side", s * (half - sw / 2), length / 2, sw, length) for s in (-1, 1)]
    for end in ends:
        t0 = P["threshold_from_edge"]
        for x in xs:
            paint.append(("threshold", x, at(end, t0 + P["threshold_len"] / 2), a, P["threshold_len"]))
        aim0 = P["aim_start"]
        for s in (-1, 1):
            paint.append(("aiming", s * (P["aim_inner"] / 2 + P["aim_width"] / 2), at(end, aim0 + P["aim_len"] / 2),
                          P["aim_width"], P["aim_len"]))
        for k in range(1, P["tdz_pairs"] + 1):
            y0 = k * P["tdz_step"]
            if y0 + P["tdz_len"] > aim0 - P["tdz_clear_of_aim"] and y0 < aim0 + P["aim_len"] + P["tdz_clear_of_aim"]:
                continue
            for s in (-1, 1):
                paint.append(("tdz", s * (P["aim_inner"] / 2 + P["tdz_width"] / 2), at(end, y0 + P["tdz_len"] / 2),
                              P["tdz_width"], P["tdz_len"]))
    c0 = P["threshold_from_edge"] + P["threshold_len"] + 2 * P["designation_gap"] + P["designation_h"]
    y = c0
    while y + P["cl_stripe"] <= length - c0:
        paint.append(("centreline", 0.0, y + P["cl_stripe"] / 2, P["cl_width"][cat], P["cl_stripe"]))
        y += P["cl_stripe"] + P["cl_gap"]

    def edge_tint(y, d):                # yellow over the last 600 m (or a third) of the direction of travel
        left = length - y if d > 0 else y
        return "yellow" if left < min(L["edge_caution"], length / 3) else "white"

    def cl_tint(y, d, i):
        left = length - y if d > 0 else y
        if left < L["cl_red"]:
            return "red"
        if left < L["cl_red_white"]:
            return "red" if i % 2 else "white"
        return "white"

    def cd(tint, base):
        return base * {"red": L["red_factor"], "yellow": L["yellow_factor"]}.get(tint, 1.0)

    n_edge = int(math.ceil(length / L["edge_spacing"]))
    for i in range(n_edge + 1):
        y = length * i / n_edge                          # evenly, <= 60 m, a light row at each end
        for s in (-1, 1):
            beams = [(d, edge_tint(y, d), cd(edge_tint(y, d), L["edge_cd"]), s * L["edge_toe"]) for d in (1, -1)]
            lights.append(dict(kind="edge", x=s * (half + L["edge_offset"]), y=y, z=L["edge_height"], elevated=True,
                               beams=beams))
    n_cl = int(round(length / L["cl_spacing"]))
    for i in range(1, n_cl):
        y = length * i / n_cl
        beams = [(d, cl_tint(y, d, i), cd(cl_tint(y, d, i), L["cl_cd"]), 0.0) for d in (1, -1)]
        lights.append(dict(kind="centreline", x=L["cl_offset"], y=y, z=0.0, elevated=False, beams=beams))
    # TDZ lights: CAT II / III only [M.695(a), cited from memory, not re-read; consistent with UK CAA RA3515 Table 1 (TDZ
    # required for CAT II, not CAT I) and the FAA AIM 2-1 (TDZ on some precision approach runways)]
    for end in (ends if cat in ("II", "III") else ()):
        d = 1 if end == "approach" else -1
        y = L["tdz_spacing"]
        while y <= L["tdz_extent"] + 1e-6:
            for s in (-1, 1):
                for j in range(L["tdz_lights"]):
                    x = s * (P["aim_inner"] / 2 + j * L["tdz_pitch"])
                    lights.append(dict(kind="tdz", x=x, y=at(end, y), z=0.0, elevated=False,
                                       beams=[(d, "white", L["tdz_cd"], s * L["tdz_toe"])]))
            y += L["tdz_spacing"]
    n_th = int(math.ceil(width / L["threshold_spacing"]))
    for end in ends:
        d = 1 if end == "approach" else -1
        y = at(end, 0.0)
        for i in range(n_th + 1):
            x = -half + width * i / n_th
            lights.append(dict(kind="threshold", x=x, y=y, z=0.0, elevated=False,
                               beams=[(d, "green", L["threshold_cd"], 0.0), (-d, "red", L["end_cd"], 0.0)]))
    return {"paint": paint, "lights": lights, "width": width, "length": length, "cat": cat}


def taxiway_lights(x, y0, y1, *, side_half=11.5):
    """A straight parallel taxiway at cross position x from y0 to y1: blue edge lights <= 60 m both sides, green
    centreline <= 30 m [M.710, M.720], omnidirectional. side_half: half the taxiway width (11.5 m ASSUMED, code E)."""
    out = []
    n = max(1, int(math.ceil(abs(y1 - y0) / LIGHTS["taxi_edge_spacing"])))
    for i in range(n + 1):
        y = y0 + (y1 - y0) * i / n
        for s in (-1, 1):
            out.append(dict(kind="taxi_edge", x=x + s * side_half, y=y, z=LIGHTS["edge_height"], elevated=True,
                            beams=[(0, "blue", LIGHTS["taxi_cd"], 0.0)]))
    n = max(1, int(math.ceil(abs(y1 - y0) / LIGHTS["taxi_cl_spacing"])))
    for i in range(n + 1):
        out.append(dict(kind="taxi_cl", x=x, y=y0 + (y1 - y0) * i / n, z=0.0, elevated=False,
                        beams=[(0, "green", LIGHTS["taxi_cd"], 0.0)]))
    return out


# ---------------------------------------------------------------------------------------------------- photometry
def beam_axis(d, toe_deg, elev_deg=None):
    """The unit main-beam axis of a beam for direction of travel d (+1: points -Y), toed in by toe_deg toward the
    centreline (positive toe on a light at +x turns the beam toward -x) and raised by elev_deg."""
    e = math.radians(LIGHTS["beam_elev"] if elev_deg is None else elev_deg)
    t = math.radians(toe_deg)
    return np.array([-math.sin(t) * math.cos(e), -d * math.cos(t) * math.cos(e), math.sin(e)])


def beam_weight(view, axis, beam_h=None, beam_v=None, spill=None):
    """Relative intensity toward unit vector(s) `view` (light -> viewer) of a beam with unit `axis`: an elliptical
    Gaussian in the horizontal and vertical angles off the axis (1 on it, exp(-1) at beam_h / beam_v degrees), never
    below `spill`. The shader in `fixture_material` computes the same expression. d = 0 beams are omnidirectional."""
    bh = math.radians(LIGHTS["beam_h"] if beam_h is None else beam_h)
    bv = math.radians(LIGHTS["beam_v"] if beam_v is None else beam_v)
    sp = LIGHTS["spill"] if spill is None else spill
    v = np.atleast_2d(np.asarray(view, float))
    ax = np.asarray(axis, float)
    ev = np.arcsin(np.clip(v[:, 2], -1, 1))
    ea = math.asin(max(-1.0, min(1.0, ax[2])))
    h_ax = ax[:2] / max(1e-9, np.hypot(*ax[:2]))
    hv = v[:, :2] / np.maximum(1e-9, np.hypot(v[:, 0], v[:, 1]))[:, None]
    dh = np.arccos(np.clip(hv @ h_ax, -1, 1))
    w = np.exp(-(dh / bh) ** 2 - ((ev - ea) / bv) ** 2)
    return np.maximum(w, sp)


def emission_strength(cd, area_m2):
    """Cycles emission strength (W/m^2) for a lambertian emitter of projected area `area_m2` to show `cd` candela:
    radiance = strength / pi (W/m^2/sr), intensity = radiance x area, 683 lm/W."""
    if area_m2 <= 0:
        raise ValueError("airfield: emitter area must be > 0")
    return math.pi * cd / (LM_PER_W * area_m2)


def spot_power(cd):
    """Blender spot/point light power (W) whose intensity inside the cone is `cd` candela: I = P / (4 pi) W/sr."""
    return 4.0 * math.pi * cd / LM_PER_W


# ---------------------------------------------------------------------------------------------------- Blender
DOME_R = {"edge": 0.09, "taxi_edge": 0.06, "centreline": 0.10, "tdz": 0.10, "threshold": 0.10, "taxi_cl": 0.08}
# ASSUMED fixture sizes (elevated edge head ~18 cm, inset lens ~20 cm), close to common fixtures.


def _attr_node(nt, name, kind="GEOMETRY"):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name, a.attribute_type = name, kind
    return a


def fixture_material(name="airfield_lamp", temp_k=HALOGEN_K):
    """Glass lens whose emission follows each face's beams (face attributes fx_axis_a/b, fx_rgb_a/b, fx_s_a/b: the
    main-beam axis, tint and emission strength of two beams) with `beam_weight`'s Gaussian toward the viewer
    (the incoming ray). Blackbody `temp_k` under the tint."""
    import bpy
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, Lk = nt.nodes, nt.links
    N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    geo = N.new("ShaderNodeNewGeometry")
    bb = N.new("ShaderNodeBlackbody")
    bb.inputs[0].default_value = temp_k

    def math_(op, a, b=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Lk.new(v, n.inputs[i])
        return n.outputs[0]

    def vec(op, a, b=None):
        n = N.new("ShaderNodeVectorMath")
        n.operation = op
        Lk.new(a, n.inputs[0])
        if b is not None:
            if isinstance(b, (tuple, list)):
                n.inputs[1].default_value = b
            else:
                Lk.new(b, n.inputs[1])
        return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]

    def sep(v):
        s = N.new("ShaderNodeSeparateXYZ")
        Lk.new(v, s.inputs[0])
        return s.outputs

    view = geo.outputs["Incoming"]                       # points from the surface toward the viewer
    vz = sep(view)[2]
    ev = math_("ARCSINE", vz)
    vh = vec("NORMALIZE", vec("MULTIPLY", view, (1.0, 1.0, 0.0)))
    bh, bv = math.radians(LIGHTS["beam_h"]), math.radians(LIGHTS["beam_v"])
    total = None
    for tag in ("a", "b"):
        ax = _attr_node(nt, "fx_axis_" + tag).outputs["Vector"]
        ea = math_("ARCSINE", sep(ax)[2])
        ah = vec("NORMALIZE", vec("MULTIPLY", ax, (1.0, 1.0, 0.0)))
        dh = math_("ARCCOSINE", math_("MINIMUM", math_("MAXIMUM", vec("DOT_PRODUCT", vh, ah), -1.0), 1.0))
        g = math_("ADD", math_("POWER", math_("DIVIDE", dh, bh), 2.0),
                  math_("POWER", math_("DIVIDE", math_("SUBTRACT", ev, ea), bv), 2.0))
        w = math_("MAXIMUM", math_("EXPONENT", math_("MULTIPLY", g, -1.0)), LIGHTS["spill"])
        omni = math_("LESS_THAN", vec("LENGTH", ax), 0.5)    # a zero axis: omnidirectional
        w = math_("MAXIMUM", w, omni)
        s = math_("MULTIPLY", w, _attr_node(nt, "fx_s_" + tag).outputs["Fac"])
        tint = N.new("ShaderNodeMix")
        tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
        tint.inputs["Factor"].default_value = 1.0
        Lk.new(bb.outputs[0], tint.inputs["A"])
        Lk.new(_attr_node(nt, "fx_rgb_" + tag).outputs["Color"], tint.inputs["B"])
        em = N.new("ShaderNodeEmission")
        Lk.new(tint.outputs["Result"], em.inputs["Color"])
        Lk.new(s, em.inputs["Strength"])
        if total is None:
            total = em.outputs[0]
        else:
            add = N.new("ShaderNodeAddShader")
            Lk.new(total, add.inputs[0])
            Lk.new(em.outputs[0], add.inputs[1])
            total = add.outputs[0]
    glass = N.new("ShaderNodeBsdfPrincipled")
    glass.inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
    glass.inputs["Roughness"].default_value = 0.05
    add = N.new("ShaderNodeAddShader")
    Lk.new(glass.outputs[0], add.inputs[0])
    Lk.new(total, add.inputs[1])
    Lk.new(add.outputs[0], out.inputs["Surface"])
    return m


def _beam_attrs(light, rng, jitter):
    """(axis, rgb, cd) for two beam slots; an empty slot has cd 0."""
    slots = []
    for d, tint, cd, toe in light["beams"][:2]:
        da, de = light.get("aim", (0.0, 0.0))           # a fixture's own aim error, deg (real fixtures drift)
        ax = (0.0, 0.0, 0.0) if d == 0 else tuple(beam_axis(d, toe + da, LIGHTS["beam_elev"] + de))
        slots.append((ax, TINT[tint], cd * (1 + jitter * (2 * rng.random() - 1))))
    while len(slots) < 2:
        slots.append(((0.0, 0.0, 1.0), (0.0, 0.0, 0.0), 0.0))
    return slots


def build_lights(collection, lights, *, name="airfield_lights", seed=0, jitter=0.15, housing=None):
    """One mesh of every fixture: an elevated light is a 25 mm stem + a domed lens at its height `z` over the light's
    `ground` (z of the pavement there, default 0: set it on a crowned or sloped runway), an inset light a
    flush lens; the lens faces carry the beam attributes `fixture_material` reads (emission per face). `jitter`
    spreads each fixture's intensity (real lamps age apart); a light's optional "aim" =
    (toe, elevation) error in degrees turns its beams and its `lamps` spot off the standard's axis. Returns the object."""
    import bpy
    rng = np.random.default_rng(seed)
    V, F, Fm, attrs = [], [], [], {k: [] for k in ("fx_axis_a", "fx_axis_b", "fx_rgb_a", "fx_rgb_b", "fx_s_a", "fx_s_b")}
    seg = 10
    for li in lights:
        r = DOME_R.get(li["kind"], 0.1)
        slots = _beam_attrs(li, rng, jitter)
        area = math.pi * r * r
        cx, cy, zg = li["x"], li["y"], li.get("ground", 0.0)
        z = zg + li["z"]
        if li.get("elevated"):                           # stem (housing material)
            b = len(V)
            for k in range(6):
                t = 2 * math.pi * k / 6
                V += [(cx + 0.0125 * math.cos(t), cy + 0.0125 * math.sin(t), zg - 0.02),
                      (cx + 0.0125 * math.cos(t), cy + 0.0125 * math.sin(t), z - 0.05)]
            for k in range(6):
                k2 = (k + 1) % 6
                F.append((b + 2 * k, b + 2 * k2, b + 2 * k2 + 1, b + 2 * k + 1))
                Fm.append(1)
                for key in attrs:
                    attrs[key].append(None)
            zb, hdome = z - 0.05, 0.05
        else:
            zb, hdome = zg, 0.015
        b = len(V)                                       # lens: a ring of `seg` + an apex
        for k in range(seg):
            t = 2 * math.pi * k / seg
            V.append((cx + r * math.cos(t), cy + r * math.sin(t), zb + 0.002))
        V.append((cx, cy, zb + hdome))
        for k in range(seg):
            F.append((b + k, b + (k + 1) % seg, b + seg))
            Fm.append(0)
            for tag, (ax, rgb, cd) in zip(("a", "b"), slots):
                attrs["fx_axis_" + tag].append(ax)
                attrs["fx_rgb_" + tag].append(rgb)
                attrs["fx_s_" + tag].append(emission_strength(cd, area) if cd > 0 else 0.0)
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    me.update()
    for key, vals in attrs.items():
        kind = "FLOAT" if key.startswith("fx_s") else "FLOAT_VECTOR"
        at = me.attributes.new(key, kind, "FACE")
        if kind == "FLOAT":
            at.data.foreach_set("value", [0.0 if v is None else v for v in vals])
        else:
            flat = [c for v in vals for c in (v if v is not None else (0.0, 0.0, 1.0))]
            at.data.foreach_set("vector", flat)
    me.polygons.foreach_set("material_index", Fm)
    me.materials.append(fixture_material())
    if housing is None:
        housing = bpy.data.materials.new("airfield_housing")
        housing.use_nodes = True
        p = housing.node_tree.nodes["Principled BSDF"]
        p.inputs["Base Color"].default_value = (0.55, 0.42, 0.05, 1)   # ASSUMED: yellow-painted frangible stem
        p.inputs["Roughness"].default_value = 0.45
    me.materials.append(housing)
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    ob.visible_shadow = False                            # a 2 cm lens shadows nothing anyone sees
    return ob


def build_paint(collection, paint, material, *, name="airfield_paint", z=0.002, piece=6.0):
    """The markings as flat quads `z` m over the pavement, cut into pieces <= `piece` m long (so a displacement or
    a world-space mask bends them with the ground), UV u across / v along in metres. `paint_over` makes their
    material. Returns the object."""
    import bpy
    V, F, UV = [], [], []
    for kind, cx, cy, w, l in paint:
        n = max(1, int(math.ceil(l / piece)))
        b = len(V)
        for i in range(n + 1):
            y = cy - l / 2 + l * i / n
            V += [(cx - w / 2, y, z), (cx + w / 2, y, z)]
            UV += [(0.0, l * i / n), (w, l * i / n)]
        for i in range(n):
            F.append((b + 2 * i, b + 2 * i + 1, b + 2 * i + 3, b + 2 * i + 2))
    me = bpy.data.meshes.new(name)
    me.from_pydata(V, [], F)
    uv = me.uv_layers.new(name="UVMap")
    loops = [UV[vi] for p in me.polygons for vi in p.vertices]
    uv.data.foreach_set("uv", [c for t in loops for c in t])
    me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    return ob


def paint_over(material, *, colour=(0.62, 0.62, 0.6), rough=0.55, wear=0.25, seed=3, name="airfield_paint"):
    """A copy of a pavement material with white marking paint over it: base colour mixed toward `colour` (linear;
    ASSUMED from reference photos: beaded white paint) and roughness toward `rough` where the paint holds; `wear`
    0..1 of it chipped back to the pavement by a 2-scale world noise (traffic, rubber removal). Put
    `fx.puddle_surface` on the copy too, with the pavement's seed, so puddles run across the paint."""
    m = material.copy()
    m.name = name
    nt = m.node_tree
    N, Lk = nt.nodes, nt.links
    p = next(n for n in N if n.bl_idname == "ShaderNodeBsdfPrincipled")
    pos = N.new("ShaderNodeNewGeometry").outputs["Position"]
    mask = None
    for scale, w in ((0.35, 0.6), (3.0, 0.4)):
        nz = N.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 1.0 / scale
        nz.inputs["Detail"].default_value = 6.0
        off = N.new("ShaderNodeVectorMath")
        off.inputs[1].default_value = (seed * 7.3 + scale, seed * 3.1, 0.0)
        Lk.new(pos, off.inputs[0])
        Lk.new(off.outputs[0], nz.inputs["Vector"])
        mul = N.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = w
        Lk.new(nz.outputs["Fac"], mul.inputs[0])
        if mask is None:
            mask = mul.outputs[0]
        else:
            add = N.new("ShaderNodeMath")
            Lk.new(mask, add.inputs[0])
            Lk.new(mul.outputs[0], add.inputs[1])
            mask = add.outputs[0]
    mr = N.new("ShaderNodeMapRange")                    # noise ~N(0.5, 0.1): the wear quantile sets the edge
    lo = 0.5 + 0.1 * _norm_ppf(max(1e-3, min(1 - 1e-3, wear)))
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = lo - 0.02, lo + 0.02
    Lk.new(mask, mr.inputs["Value"])
    held = mr.outputs["Result"]
    for sock, val in (("Base Color", tuple(colour) + (1.0,)), ("Roughness", rough)):
        inp = p.inputs[sock]
        src = inp.links[0].from_socket if inp.is_linked else None
        mix = N.new("ShaderNodeMix")
        mix.data_type = "RGBA" if sock == "Base Color" else "FLOAT"
        Lk.new(held, mix.inputs["Factor"])
        a_in, b_in = (mix.inputs["A"], mix.inputs["B"]) if sock == "Base Color" else (mix.inputs[2], mix.inputs[3])
        if src is not None:
            Lk.new(src, a_in)
        else:
            a_in.default_value = inp.default_value
        b_in.default_value = val
        Lk.new(mix.outputs["Result"] if sock == "Base Color" else mix.outputs[0], inp)
    return m


def _norm_ppf(q):
    from statistics import NormalDist
    return NormalDist().inv_cdf(q)


def rubber(material, length, *, zone=(150.0, 900.0), half_width=9.0, amount=0.6, seed=5):
    """Tyre rubber deposits in both touchdown zones of a runway along +Y (y = 0 and y = length): the base colour
    darkened and the roughness lowered in streaks along Y, densest on the main-gear tracks either side of the
    centreline, fading out by `zone` m from each threshold. amount 0..1. Edits `material` in place."""
    nt = material.node_tree
    N, Lk = nt.nodes, nt.links
    p = next(n for n in N if n.bl_idname == "ShaderNodeBsdfPrincipled")
    pos = N.new("ShaderNodeNewGeometry").outputs["Position"]
    sep = N.new("ShaderNodeSeparateXYZ")
    Lk.new(pos, sep.inputs[0])
    x, y = sep.outputs[0], sep.outputs[1]

    def m_(op, a, b):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Lk.new(v, n.inputs[i])
        return n.outputs[0]

    dist = m_("MINIMUM", y, m_("SUBTRACT", length, y))                   # distance to the nearer threshold
    along = N.new("ShaderNodeMapRange")
    along.inputs[1].default_value, along.inputs[2].default_value = zone[1], zone[0]
    Lk.new(dist, along.inputs[0])
    edge = N.new("ShaderNodeMapRange")                                   # none before the touchdown point
    edge.inputs[1].default_value, edge.inputs[2].default_value = zone[0] * 0.4, zone[0]
    Lk.new(dist, edge.inputs[0])
    across = N.new("ShaderNodeMapRange")
    across.inputs[1].default_value, across.inputs[2].default_value = half_width, half_width * 0.3
    Lk.new(m_("ABSOLUTE", x, 0.0), across.inputs[0])
    streak = N.new("ShaderNodeTexNoise")                                 # stretched 40:1 along Y
    streak.inputs["Detail"].default_value = 8.0
    sc = N.new("ShaderNodeVectorMath")
    sc.operation = "MULTIPLY"
    sc.inputs[1].default_value = (2.0, 0.05, 1.0)
    off = N.new("ShaderNodeVectorMath")
    off.inputs[1].default_value = (seed * 1.7, seed * 11.0, 0.0)
    Lk.new(pos, off.inputs[0])
    Lk.new(off.outputs[0], sc.inputs[0])
    Lk.new(sc.outputs[0], streak.inputs["Vector"])
    s = N.new("ShaderNodeMapRange")
    s.inputs[1].default_value, s.inputs[2].default_value = 0.4, 0.65
    Lk.new(streak.outputs["Fac"], s.inputs[0])
    k = m_("MULTIPLY", m_("MULTIPLY", along.outputs[0], edge.outputs[0]),
           m_("MULTIPLY", across.outputs[0], s.outputs[0]))
    k = m_("MULTIPLY", k, amount)
    for sock, factor in (("Base Color", 0.35), ("Roughness", 0.75)):
        inp = p.inputs[sock]
        src = inp.links[0].from_socket if inp.is_linked else None
        mix = N.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        Lk.new(k, mix.inputs["Factor"])
        if src is not None:
            Lk.new(src, mix.inputs["A"])
        else:
            dv = inp.default_value
            mix.inputs["A"].default_value = tuple(dv) if sock == "Base Color" else (dv, dv, dv, 1.0)
        mix.inputs["B"].default_value = (factor, factor, factor, 1.0)
        res = mix.outputs["Result"]
        if sock == "Roughness":
            bw = N.new("ShaderNodeRGBToBW")
            Lk.new(res, bw.inputs[0])
            res = bw.outputs[0]
        Lk.new(res, inp)
    return material


def lamps(collection, lights, cam_xy, radius, *, temp_k=HALOGEN_K, name="airfield_lamp"):
    """Real spot lights for the fixtures within `radius` m of `cam_xy`, so they light the rain, the ground and a
    passing aircraft (the lens meshes are only seen and reflected). One spot per beam, at its main-beam cd
    (`spot_power`), aimed along the beam axis, cone 2.5 x the beam's horizontal half-width. Returns the lamps."""
    import bpy
    from mathutils import Vector
    out = []
    bb = _blackbody_rgb(temp_k)
    for li in lights:
        if math.hypot(li["x"] - cam_xy[0], li["y"] - cam_xy[1]) > radius:
            continue
        for d, tint, cd, toe in li["beams"]:
            L = bpy.data.lights.new(name, "SPOT" if d else "POINT")
            L.energy = spot_power(cd)
            L.color = tuple(a * b for a, b in zip(bb, TINT[tint]))
            L.shadow_soft_size = DOME_R.get(li["kind"], 0.1)
            o = bpy.data.objects.new(name, L)
            o.location = (li["x"], li["y"], li.get("ground", 0.0) + li["z"] + 0.04)
            o.visible_camera = o.visible_glossy = False   # the lens mesh is what is seen and mirrored
            if d:
                L.spot_size = math.radians(2.5 * 2 * LIGHTS["beam_h"])
                L.spot_blend = 0.8
                da, de = li.get("aim", (0.0, 0.0))
                ax = Vector(tuple(beam_axis(d, toe + da, LIGHTS["beam_elev"] + de)))
                o.rotation_euler = ax.to_track_quat("-Z", "Y").to_euler()
            collection.objects.link(o)
            out.append(o)
    return out


def _blackbody_rgb(temp_k):
    """Linear Rec.709 colour of a blackbody, normalised to max 1 (Krystek-style fit via CIE 1960 uv; good to a few
    % over 1667-25000 K): enough to tint a lamp; the lens shader uses Blender's own Blackbody node."""
    t = float(temp_k)
    if not 1000 <= t <= 40000:
        raise ValueError("airfield: colour temperature %g K out of range" % t)
    u = (0.860117757 + 1.54118254e-4 * t + 1.28641212e-7 * t * t) / (1 + 8.42420235e-4 * t + 7.08145163e-7 * t * t)
    v = (0.317398726 + 4.22806245e-5 * t + 4.20481691e-8 * t * t) / (1 - 2.89741816e-5 * t + 1.61456053e-7 * t * t)
    x, y = 3 * u / (2 * u - 8 * v + 4), 2 * v / (2 * u - 8 * v + 4)
    X, Y, Z = x / y, 1.0, (1 - x - y) / y
    r = 3.2404542 * X - 1.5371385 * Y - 0.4985314 * Z
    g = -0.9692660 * X + 1.8760108 * Y + 0.0415560 * Z
    b = 0.0556434 * X - 0.2040259 * Y + 1.0572252 * Z
    c = np.clip([r, g, b], 0, None)
    return tuple(float(v) for v in c / c.max())


def flood_masts(collection, positions, *, height=25.0, lumens=180000.0, temp_k=4000.0, tilt=20.0, name="apron_mast"):
    """Apron floodlight masts (a pole + a lamp head) at (x, y) positions, each a spot aimed down `tilt` deg past
    vertical toward the origin-facing side, `lumens` (ASSUMED: a 4-head LED mast) spread over its cone, `temp_k`
    (LED ~4000 K; high-pressure sodium ~2000 K). The head's lens is an emitter so it shows and reflects."""
    import bpy
    out = []
    col = _blackbody_rgb(temp_k)
    lens = bpy.data.materials.new(name + "_lens")
    lens.use_nodes = True
    pn = lens.node_tree.nodes
    pr = pn["Principled BSDF"]
    pr.inputs["Emission Color"].default_value = col + (1.0,)
    pr.inputs["Emission Strength"].default_value = 400.0
    pr.inputs["Base Color"].default_value = (0.05, 0.05, 0.05, 1)
    pole = bpy.data.materials.new(name + "_pole")
    pole.use_nodes = True
    pole.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.25, 0.25, 1)
    pole.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
    for i, (x, y) in enumerate(positions):
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.25, depth=height, location=(x, y, height / 2))
        p = bpy.context.active_object
        p.name = "%s_pole_%d" % (name, i)
        p.data.materials.append(pole)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, height + 0.4))
        h = bpy.context.active_object
        h.name = "%s_head_%d" % (name, i)
        h.scale = (2.4, 0.5, 0.25)
        h.data.materials.append(lens)
        for o in (p, h):
            for c in o.users_collection:
                c.objects.unlink(o)
            collection.objects.link(o)
        L = bpy.data.lights.new(name, "SPOT")
        cone = math.radians(110)
        sr = 2 * math.pi * (1 - math.cos(cone / 2))
        L.energy = 4 * math.pi * (lumens / sr) / LM_PER_W
        L.color = col
        L.spot_size, L.spot_blend, L.shadow_soft_size = cone, 0.6, 0.8
        o = bpy.data.objects.new("%s_lamp_%d" % (name, i), L)
        o.location = (x, y, height)
        o.rotation_euler = (math.radians(tilt), 0, math.atan2(x, -y) if (x or y) else 0.0)
        collection.objects.link(o)
        out += [p, h, o]
    return out
