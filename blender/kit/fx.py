"""Physically scaled effects for a Blender plate: rain (drops, splashes, ripples, lens drops), spray / mist / dust
bursts, atmosphere (aerial haze, god-ray fog, ground fog), water (Ocean modifier with whitecaps, wet puddle surface,
breaking splash) and smoke / steam (a cheap volumetric plume; a small Mantaflow bake).

Every builder is deterministic (`seed`), animates from the scene clock (Geometry Nodes Scene Time, `frame / fps`
drivers, linear keys) and is built at real scale in metres and seconds. Particles (rain, splashes, spray, dust) draw
their own shutter streak as geometry (`_ballistic_group` says why); keyed volumes and the ocean blur in Cycles. The runner's frame reuse sees those clocks and turns itself off (kit/reuse.py `blocked`).
Cost per frame on the bench and when to use which: references/3d-engines.md, "Effects (blender/kit/fx.py)".

The physics helpers at the top are plain Python (numpy only) and are tested on the host without Blender; the builders
need bpy and are meant for Cycles. Drops are water (clear, IOR 1.333) and nothing else: a drop is seen only where
a light reflects or refracts in it, never by an emission or a fake catch-light (the astra trial's runway rain was called CG for exactly that).
In `rain_pass` the drop's colour is that refraction and reflection computed (`drop_phase`: Garg & Nayar's drop optics
over a light probe of the scene and its lamps), not a look choice."""
import math

import numpy as np

try:
    import bpy
except ImportError:          # the host: physics helpers only
    bpy = None

G = 9.81                     # m/s^2
MU_AIR = 1.81e-5             # Pa s, dynamic viscosity of air at 15 C
RHO_WATER = 1000.0           # kg/m^3
MP_N0 = 8000.0               # Marshall-Palmer (1948) intercept, drops per m^3 per mm of diameter
CAPILLARY_SPEED = 0.23       # m/s, the slowest phase speed of water surface waves (wavelength 1.7 cm): a rain ring
CAPILLARY_WAVELENGTH = 0.017


# ----------------------------------------------------------------------------------------------- physics (no bpy)
def mp_lambda(rate):
    """Marshall-Palmer slope (1/mm) for a rain rate in mm/h: N(D) = N0 exp(-lambda D)."""
    if rate <= 0:
        raise ValueError("rain rate must be > 0 mm/h, got %r" % rate)
    return 4.1 * rate ** -0.21


def mp_density(rate, d_min=0.0, d_max=6.0):
    """Drops per m^3 with diameter in [d_min, d_max] mm."""
    lam = mp_lambda(rate)
    return MP_N0 / lam * (math.exp(-lam * d_min) - math.exp(-lam * d_max))


def mp_sample(rate, n, rng, d_min=0.5, d_max=6.0):
    """n drop diameters (mm) from the Marshall-Palmer distribution truncated to [d_min, d_max] (inverse CDF)."""
    lam = mp_lambda(rate)
    a, b = math.exp(-lam * d_min), math.exp(-lam * d_max)
    return -np.log(a - rng.random(n) * (a - b)) / lam


def terminal_velocity(d_mm, rho=RHO_WATER):
    """Fall speed (m/s) in still air at sea level for spheres of diameter d_mm (array or scalar).

    Water: Stokes below 0.1 mm, Atlas et al. (1973) 9.65 - 10.3 exp(-0.6 D) from 0.5 mm (a fit to Gunn & Kinzer 1949,
    flat above ~6 mm where drops break up), linear between (Gunn-Kinzer: 0.2 mm 0.72, 0.3 mm 1.17 m/s). Another
    density (dust, rho = 2650): Stokes, valid for particles below ~0.1 mm."""
    d = np.asarray(d_mm, dtype=float)
    stokes = rho * G * (d * 1e-3) ** 2 / (18 * MU_AIR)
    if rho != RHO_WATER:
        return stokes
    atlas = 9.65 - 10.3 * np.exp(-0.6 * np.minimum(d, 6.0))
    s01 = RHO_WATER * G * 1e-8 / (18 * MU_AIR)
    a05 = 9.65 - 10.3 * math.exp(-0.3)
    mid = s01 + (d - 0.1) / 0.4 * (a05 - s01)
    v = np.where(d <= 0.1, stokes, np.where(d < 0.5, mid, atlas))
    return v if v.ndim else float(v)


def relaxation_time(d_mm, rho=RHO_WATER):
    """Drag relaxation time tau (s) = terminal speed / g: how fast a thrown particle forgets its launch speed."""
    return terminal_velocity(d_mm, rho) / G


def streak_length(speed, fps, shutter=0.5):
    """Length (m) a drop moving at `speed` m/s draws during the shutter (Blender's motion_blur_shutter, in frames)."""
    return speed * shutter / fps


def drop_flux(rate, d_min=0.0, d_max=6.0, n=400):
    """Drops hitting a horizontal m^2 per second with diameter in [d_min, d_max] mm: integral of N(D) v(D) dD."""
    d = np.linspace(d_min, d_max, n)
    f = MP_N0 * np.exp(-mp_lambda(rate) * d) * terminal_velocity(d)
    return float(np.sum((f[1:] + f[:-1]) * 0.5 * np.diff(d)))


def rain_extinction(rate):
    """Extinction coefficient (1/m) of rain: geometric optics (Q_ext = 2) over Marshall-Palmer, pi N0 / lambda^3."""
    return math.pi * MP_N0 / mp_lambda(rate) ** 3 * 1e-6


def koschmieder(visibility_m):
    """Extinction coefficient (1/m) for a meteorological visibility (2 % contrast threshold): 3.912 / V."""
    if visibility_m <= 0:
        raise ValueError("visibility must be > 0 m")
    return 3.912 / visibility_m


def transmittance(beta, distance):
    """Fraction of light surviving `distance` m of a medium with extinction `beta` 1/m (Beer-Lambert)."""
    return np.exp(-beta * np.asarray(distance, dtype=float))


def drag_position(x0, v0, tau, t, wind=(0.0, 0.0, 0.0)):
    """Position after t s of a particle launched at x0 with v0, linear drag (relaxation time tau) and gravity.

    v(t) -> vt = wind + (0, 0, -g tau); x(t) = x0 + vt t + tau (v0 - vt)(1 - exp(-t / tau)). The same closed form the
    Geometry Nodes group evaluates per point (`_ballistic_group`), so what is tested here is what renders."""
    x0, v0 = np.asarray(x0, float), np.asarray(v0, float)
    tau = np.asarray(tau, float)[..., None] if np.ndim(tau) else tau
    t = np.asarray(t, float)[..., None] if np.ndim(t) else t
    vt = np.asarray(wind, float) + np.array([0.0, 0.0, -G]) * tau
    return x0 + vt * t + tau * (v0 - vt) * (1 - np.exp(-t / tau))


def landing_time(z0, vz0, tau, ground=0.0):
    """When a particle launched upward from z0 >= ground comes back down to `ground` (vectorised bisection)."""
    z0, vz0, tau = (np.asarray(a, float) for a in np.broadcast_arrays(z0, vz0, tau))
    vt = -G * tau
    z = lambda t: z0 + vt * t + tau * (vz0 - vt) * (1 - np.exp(-t / tau))  # noqa: E731
    lo, hi = np.full(z0.shape, 1e-4), np.full(z0.shape, 1e-4)
    for _ in range(60):                      # grow hi until it is below ground
        up = z(hi) > ground
        if not up.any():
            break
        hi = np.where(up, hi * 2, hi)
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        above = z(mid) > ground
        lo, hi = np.where(above, mid, lo), np.where(above, hi, mid)
    return hi


def whitecap_fraction(wind10):
    """Fraction of the sea surface covered by whitecaps at a 10 m wind speed (m/s): Monahan & O'Muircheartaigh
    (1980), W = 3.84e-6 U^3.41 (about 1 % at 10 m/s, 4 % at 15 m/s)."""
    return min(1.0, 3.84e-6 * max(wind10, 0.0) ** 3.41)


def plume_radius(z, b0=0.0, alpha=0.1):
    """Radius (m) of a buoyant plume z m above its source: b = b0 + 6/5 alpha z (Morton, Taylor & Turner 1956)."""
    return b0 + 1.2 * alpha * np.asarray(z, dtype=float)


def puff_radius(r0, age, diffusivity):
    """Radius of a dispersing puff: r^2 = r0^2 + 4 K t (turbulent diffusivity K in m^2/s)."""
    return math.sqrt(r0 * r0 + 4 * diffusivity * max(age, 0.0))


# ----------------------------------------------------------------------------------------------- Blender plumbing
# ----------------------------------------------------------------------------------------------- drop optics (no bpy)
WATER_IOR = 1.333


def _fresnel(ci, n=WATER_IOR):
    """Unpolarised Fresnel reflectance from air into index n at incidence cosine ci."""
    ci = np.clip(ci, 0.0, 1.0)
    ct = np.sqrt(1 - (1 - ci ** 2) / n ** 2)
    rs = (ci - n * ct) / (ci + n * ct)
    rp = (n * ci - ct) / (n * ci + ct)
    return 0.5 * (rs ** 2 + rp ** 2)


def drop_phase(bins=180, ior=WATER_IOR, n=400_000):
    """How a raindrop smaller than a pixel turns its environment into its own radiance (Garg & Nayar, "Vision and
    Rain", IJCV 2007, doi:10.1007/s11263-006-0028-6, sec. 4.2; used to light streaks in Garg & Nayar, "Photorealistic
    Rendering of Rain Streaks", SIGGRAPH 2006). A camera ray hitting the spherical drop at impact parameter
    b = sin i (r = asin(b / ior)) leaves it
      - reflected at the surface: Fresnel weight k(i), turned pi - 2i (their L_s);
      - refracted in and out: (1 - k)^2, turned 2 (i - r) <= 82.8 deg (L_r, their eq. 9): the drop's ~165 deg field of
        view (they quote 94 % transmitted; (1 - k)^2 is 96 % at the centre, 88 % averaged over the disc);
      - after N = 1, 2 internal reflections: (1 - k)^2 k^N, turned 2 (i - r) + N (pi - 2r) (L_p);
    and carries the environment radiance from the direction it leaves in. Averaged over the drop's disc (all a
    sub-pixel drop shows): L_drop(v) = integral K(angle(v, w)) L_env(w) dw, v the camera ray. So a drop is a wide-angle
    average of its surroundings, usually much brighter than the background it hides, and a lamp anywhere in its field
    lights it. Returns (bin centres theta in rad on [0, pi], K in 1/sr); integral K dw ~ 0.99."""
    b = np.sqrt((np.arange(n) + 0.5) / n)             # uniform over the disc's area
    i, r = np.arcsin(b), np.arcsin(b / ior)
    k = _fresnel(np.cos(i), ior)
    t = (1 - k) ** 2
    turns = [(np.pi - 2 * i, k), (2 * (i - r), t)] + [(2 * (i - r) + N * (np.pi - 2 * r), t * k ** N) for N in (1, 2)]
    edges = np.linspace(0.0, np.pi, bins + 1)
    K = sum(np.histogram(np.arccos(np.cos(d)), edges, weights=w / n)[0] for d, w in turns)
    return 0.5 * (edges[:-1] + edges[1:]), K / (2 * np.pi * (np.cos(edges[:-1]) - np.cos(edges[1:])))


def equirect_dirs(w, h):
    """Unit world directions (h, w, 3) of an equirect map's texel centres, row 0 at the bottom (Blender's pixel order):
    u = (pi - atan2(y, x)) / 2 pi, v = 1 - acos(z) / pi (+X at the centre, +Y left of it, +Z the top row)."""
    phi = np.pi - 2 * np.pi * (np.arange(w) + 0.5) / w
    th = np.pi * (1 - (np.arange(h) + 0.5) / h)
    T, P = np.meshgrid(th, phi, indexing="ij")
    return np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1)


def drop_radiance(env, view, phase=None):
    """L_drop for camera rays `view` (m, 3; camera -> drop) from an equirect radiance map `env` (h, w, c) laid out
    as `equirect_dirs`: the sum over texels of K(angle) L dOmega (`drop_phase`)."""
    th, K = phase or drop_phase()
    h, w = env.shape[:2]
    D = equirect_dirs(w, h).reshape(-1, 3)
    L = env.reshape(h * w, -1) * ((2 * np.pi / w) * (np.pi / h) * np.sqrt(1 - D[:, 2] ** 2))[:, None]
    view = np.asarray(view, float)
    view = view / np.linalg.norm(view, axis=1, keepdims=True)
    out = np.empty((len(view), L.shape[1]))
    for s in range(0, len(view), 512):
        out[s:s + 512] = np.interp(np.arccos(np.clip(view[s:s + 512] @ D.T, -1, 1)), th, K) @ L
    return out


def _fps(sc):
    return sc.render.fps / sc.render.fps_base


def _span(sc):
    """Scene seconds (Scene Time = frame / fps) from one frame before the first to one after the last."""
    f = _fps(sc)
    return (sc.frame_start - 1) / f, (sc.frame_end + 1) / f


def _material(name):
    m = bpy.data.materials.new(name)
    if hasattr(m, "use_nodes") and not m.use_nodes:
        m.use_nodes = True
    return m


class _Nodes:
    """Terse node building: math(op, a, b) / vec(op, a, b) take sockets or numbers."""

    def __init__(self, tree):
        self.t, self.N, self.L = tree, tree.nodes, tree.links

    def new(self, kind, **props):
        n = self.N.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def put(self, sock, x):
        if x is None:
            return
        if hasattr(x, "is_output"):
            self.L.new(x, sock)
        else:
            sock.default_value = x

    def math(self, op, a, b=None, c=None):
        n = self.new("ShaderNodeMath", operation=op)
        for i, x in enumerate((a, b, c)):
            self.put(n.inputs[i], x)
        return n.outputs[0]

    def vec(self, op, a, b=None, scale=None):
        n = self.new("ShaderNodeVectorMath", operation=op)
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        if scale is not None:
            self.put(n.inputs["Scale"], scale)
        return n.outputs["Value" if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else "Vector"]

    def xyz(self, v):
        n = self.new("ShaderNodeSeparateXYZ")
        self.put(n.inputs[0], v)
        return n.outputs

    def combine(self, x, y, z):
        n = self.new("ShaderNodeCombineXYZ")
        for i, a in enumerate((x, y, z)):
            self.put(n.inputs[i], a)
        return n.outputs[0]

    def clock(self, sc):
        """A Value node holding the scene's seconds (frame / fps; drivers see sub-frames)."""
        n = self.new("ShaderNodeValue")
        fc = n.outputs[0].driver_add("default_value")
        fc.driver.type = "SCRIPTED"
        fc.driver.expression = "frame / %r" % _fps(sc)
        return n.outputs[0]


def _ballistic_group():
    """Drag-ballistic streaks on the scene clock. Each particle is a two-vertex segment: its head at the closed-form
    position now, its tail where it was `lag` s earlier (the shutter). Per-vertex attributes x0 (position), v0, vt,
    tau, t0, life, r, lag, on a hair Curves object: Cycles renders a Curves object's curves as hair, but drops the
    curves a Mesh object's modifier makes (a legacy CURVE instance with no bevel: the 2026-12-13 bench showed no streak).
    Drawn width: a streak thinner than a pixel is drawn `fx_pixel` (radians per pixel) wide at its distance from the
    `fx_camera` object (both set by `_points`)     and its opacity scaled by true / drawn width, so it carries the light of the real sub-pixel drop (no aliasing).

    WHY geometry and not motion blur: Cycles (Blender 5.2, Metal) rendered Scene-Time-driven Geometry Nodes points
    as sharp dots with motion blur on, with or without a `velocity` attribute (bench 2026-12-13). The segment is the
    shutter's integral of a moving drop, and `opac` = D / (D + L) spreads the drop's light over the streak as the
    shutter would, so it is the same picture, renders in any engine and needs no motion blur."""
    ng = bpy.data.node_groups.get("fx_ballistic")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("fx_ballistic", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    b = _Nodes(ng)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")

    def attr(name, vec=False):
        n = b.new("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR" if vec else "FLOAT")
        n.inputs["Name"].default_value = name
        return n.outputs["Attribute"]
    now = b.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    v0, vt, tau, t0, life, r = attr("v0", True), attr("vt", True), attr("tau"), attr("t0"), attr("life"), attr("r")
    raw = b.math("SUBTRACT", b.math("SUBTRACT", now, t0), attr("lag"))
    age = b.math("MAXIMUM", raw, 0.0)
    born = b.math("GREATER_THAN", b.math("SUBTRACT", now, t0), 0.0)
    alive = b.math("MULTIPLY", born, b.math("MAXIMUM", b.math("LESS_THAN", life, 0.0), b.math("LESS_THAN", age, life)))
    decay = b.math("SUBTRACT", 1.0, b.math("EXPONENT", b.math("DIVIDE", b.math("MULTIPLY", age, -1.0), tau)))
    off = b.vec("ADD", b.vec("SCALE", vt, scale=age),
                b.vec("SCALE", b.vec("SUBTRACT", v0, vt), scale=b.math("MULTIPLY", tau, decay)))
    sp = b.new("GeometryNodeSetPosition")
    b.L.new(gi.outputs["Geometry"], sp.inputs["Geometry"])
    b.L.new(off, sp.inputs["Offset"])
    cam = b.new("GeometryNodeObjectInfo", name="fx_camera")
    px = b.new("ShaderNodeValue", name="fx_pixel")
    px.outputs[0].default_value = 0.0
    dist = b.vec("DISTANCE", b.new("GeometryNodeInputPosition").outputs[0], cam.outputs["Location"])
    rd = b.math("MAXIMUM", r, b.math("MULTIPLY", dist, b.math("MULTIPLY", px.outputs[0], 0.5)))
    so = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="POINT")
    so.inputs["Name"].default_value = "opac"
    b.L.new(sp.outputs["Geometry"], so.inputs["Geometry"])
    b.L.new(b.math("MULTIPLY", attr("opac"), b.math("DIVIDE", r, rd)), so.inputs["Value"])
    rad = b.new("GeometryNodeSetCurveRadius")
    b.L.new(so.outputs["Geometry"], rad.inputs["Curve"])
    b.L.new(b.math("MULTIPLY", rd, alive), rad.inputs["Radius"])
    sm = b.new("GeometryNodeSetMaterial")
    b.L.new(rad.outputs["Curve"], sm.inputs["Geometry"])
    b.L.new(sm.outputs["Geometry"], go.inputs["Geometry"])
    return ng


def _points(collection, name, x0, material, cam=None, **attrs):
    """One object of drag-ballistic streaks: attrs v0, vt (n,3), tau, t0, life, r (n,). The streak length is the
    scene's shutter (render.motion_blur_shutter / fps, 0.5 frames if motion blur is off) and at least the drop.
    With `cam`, a streak is drawn at least one pixel wide at the scene's resolution (see `_ballistic_group`).
    An empty set is refused: Blender's add_curves([]) kills the whole process (SIGSEGV) with no Python error, so every
    caller says first why it has none, and this is the last guard."""
    sc = bpy.context.scene
    n = len(x0)
    if n == 0:
        raise ValueError("fx: %s has no points (Blender crashes on an empty curve set); its builder found none to "
                         "draw" % name)
    shutter = (sc.render.motion_blur_shutter if sc.render.use_motion_blur else 0.5) / _fps(sc)
    speed = np.linalg.norm(np.asarray(attrs["v0"], float), axis=1)
    lag = np.maximum(shutter, 2 * np.asarray(attrs["r"], float) / np.maximum(speed, 1e-6))
    opac = 2 * attrs["r"] / (2 * attrs["r"] + speed * lag)
    me = bpy.data.hair_curves.new(name)
    me.add_curves([2] * n)
    me.position_data.foreach_set("vector", np.repeat(np.asarray(x0, np.float32), 2, 0).ravel())
    cols = dict(attrs, lag=np.column_stack([np.zeros(n), lag]).ravel(), opac=np.repeat(opac, 2))
    for k in ("v0", "vt", "tau", "t0", "life", "r", "lag", "opac"):
        a = np.ascontiguousarray(cols[k], dtype=np.float32)
        a = a if k == "lag" or k == "opac" else np.repeat(a, 2, 0)
        assert len(a) == 2 * n, (k, len(a), n)
        vec = a.ndim == 2
        at = me.attributes.new(k, "FLOAT_VECTOR" if vec else "FLOAT", "POINT")
        at.data.foreach_set("vector" if vec else "value", a.ravel())
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    mod = ob.modifiers.new("fx", "NODES")
    mod.node_group = _ballistic_group().copy()     # its own copy: the material sits on the Set Material node
    mod.node_group.name = name + "_nodes"
    sm = next(n for n in mod.node_group.nodes if n.bl_idname == "GeometryNodeSetMaterial")
    sm.inputs["Material"].default_value = material
    if cam is not None:
        _, th, _ = _camera_frame(cam, sc)
        mod.node_group.nodes["fx_camera"].inputs["Object"].default_value = cam
        mod.node_group.nodes["fx_pixel"].outputs[0].default_value = (
            2 * th / (sc.render.resolution_x * sc.render.resolution_percentage / 100))
    if hasattr(sc, "cycles"):   # a ray crosses many see-through streaks; at the bounce limit Cycles ends it black
        sc.cycles.transparent_max_bounces = max(sc.cycles.transparent_max_bounces, 64)
    if hasattr(ob, "cycles"):
        ob.cycles.use_motion_blur = False        # the streak IS the shutter; blurring it again would double it
    return ob


def water_material(name="fx_water"):
    """Clear water: IOR 1.333, no emission. Seen only by what it reflects and refracts."""
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = _material(name)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (1, 1, 1, 1)
    p.inputs["Roughness"].default_value = 0.0
    p.inputs["IOR"].default_value = 1.333
    p.inputs["Transmission Weight"].default_value = 1.0
    _streak_opacity(m)
    return m


def _streak_opacity(m):
    """Mix a streak material with see-through by the streak's `opac` (D / (D + L)): the shutter's averaging. Over the
    shutter a point of the streak sees every side of the round drop, so each hit is shaded with a random sphere normal
    (facing the ray): the lamp glint a drop throws from any side, which a straight tube's normals cannot (they are all
    horizontal). Roughness 0.1 lets light sampling find the small lamps instead of leaving glints to fireflies."""
    nt = m.node_tree
    out = nt.nodes["Material Output"]
    surf = out.inputs["Surface"].links[0].from_socket
    b = _Nodes(nt)
    geo = b.new("ShaderNodeNewGeometry")
    wn = b.new("ShaderNodeTexWhiteNoise", noise_dimensions="3D")
    b.put(wn.inputs["Vector"], b.vec("SCALE", geo.outputs["Position"], scale=4000.0))
    n = b.vec("NORMALIZE", b.vec("SUBTRACT", b.vec("SCALE", wn.outputs["Color"], scale=2.0), (1.0, 1.0, 1.0)))
    n = b.vec("SCALE", n, scale=b.math("SIGN", b.vec("DOT_PRODUCT", n, geo.outputs["Incoming"])))
    p = surf.node
    if p.bl_idname == "ShaderNodeBsdfPrincipled":
        b.put(p.inputs["Normal"], n)
        p.inputs["Roughness"].default_value = max(p.inputs["Roughness"].default_value, 0.1)
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "opac"
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(a.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    nt.links.new(surf, mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


def _camera_frame(cam, sc):
    """World->camera matrix (numpy) and the half-extent tangents of the view."""
    M = np.array(cam.matrix_world.inverted())
    d = cam.data
    W, H = sc.render.resolution_x * sc.render.pixel_aspect_x, sc.render.resolution_y * sc.render.pixel_aspect_y
    fit = d.sensor_fit if d.sensor_fit != "AUTO" else ("HORIZONTAL" if W >= H else "VERTICAL")
    sensor = d.sensor_height if fit == "VERTICAL" and d.sensor_fit != "AUTO" else d.sensor_width
    tan = sensor / 2 / d.lens
    th, tv = (tan, tan * H / W) if fit == "HORIZONTAL" else (tan * W / H, tan)
    return M, th, tv


def _in_view(P, M, th, tv, near, far, margin=0.1):
    c = P @ M[:3, :3].T + M[:3, 3]
    z = -c[:, 2]
    return (z > near) & (z < far) & (np.abs(c[:, 0]) < z * th * (1 + margin)) & (np.abs(c[:, 1]) < z * tv * (1 + margin))


# ----------------------------------------------------------------------------------------------- 1. rain
def rain(collection, cam, rate=5.0, *, far=25.0, near=0.3, d_min=1.0, d_max=6.0, wind=(0.0, 0.0), seed=0,
         density_scale=1.0, max_drops=3_000_000, material=None, region=None):
    """Rain at `rate` mm/h as real drops: Marshall-Palmer diameters, each falling at its own terminal speed (+ wind),
    at the real number density, in the camera's view out to `far` m (beyond, rain is extinction: add it to the haze,
    `rain_extinction`). Drops below d_min mm are left out (they are sub-pixel and dim at 1080p). Streaks are the
    shutter (streak = v x shutter / fps, drawn as geometry: `_ballistic_group`). The camera is the one posed
    now: a camera that travels needs `far` to cover its path or a second call. region=((x0,y0,z0), (x1,y1,z1)): only
    the drops in that box (a second call with a large `far` and a higher d_min puts rain into a distant lamp's
    beam). Refuses more than max_drops loudly."""
    sc = bpy.context.scene
    rng = np.random.default_rng(seed)
    ta, tb = _span(sc)
    T = tb - ta
    M, th, tv = _camera_frame(cam, sc)
    Minv = np.linalg.inv(M)
    corners = np.array([[sx * z * th, sy * z * tv, -z, 1.0] for z in (near, far) for sx in (-1, 1) for sy in (-1, 1)])
    cw = (corners @ Minv.T)[:, :3]
    vmax = float(terminal_velocity(d_max))
    w = np.array([wind[0], wind[1], 0.0])
    up = np.vstack([cw, cw - (w + [0, 0, -vmax]) * T])          # where a drop seen during the clip starts from
    lo, hi = up.min(0), up.max(0)
    if region is not None:                  # only drops inside this box (e.g. a lamp's beam far beyond `far`)
        lo, hi = np.maximum(lo, region[0]), np.minimum(hi, region[1])
        if (hi <= lo).any():
            raise ValueError("rain: region %s does not meet the camera's view to %g m" % (region, far))
    vol = float(np.prod(hi - lo))
    n = int(round(mp_density(rate, d_min, d_max) * vol * density_scale))
    if n > 20 * max_drops:
        raise ValueError("rain: %d drops to sample in %.0f m^3; lower `far`, `density_scale` or raise `d_min`" % (n, vol))
    P = lo + rng.random((n, 3)) * (hi - lo)
    D = mp_sample(rate, n, rng, d_min, d_max)
    V = np.repeat(w[None], n, 0)
    V[:, 2] = -terminal_velocity(D)
    keep = np.zeros(n, bool)
    steps = int(min(64, max(2, math.ceil(vmax * T / 0.25))))
    for t in np.linspace(0, T, steps):
        keep |= _in_view(P + V * t, M, th, tv, near, far)
    P, D, V = P[keep], D[keep], V[keep]
    if not len(P):
        raise ValueError("rain: no drop of %g-%g mm %s comes into the camera's view to %g m over the clip; %s"
                         % (d_min, d_max, "in region %s" % (region,) if region is not None else "",
                            far, "move the region into the view" if region is not None
                            else "raise rate, far or density_scale, or lower d_min"))
    if len(P) > max_drops:
        raise ValueError("rain: %d drops in view > max_drops %d; lower `far`/`density_scale` or raise `d_min`"
                         % (len(P), max_drops))
    k = len(P)
    ob = _points(collection, "fx_rain", P, material or water_material(), cam, v0=V, vt=V, tau=np.full(k, 1.0),
                 t0=np.full(k, ta), life=np.full(k, -1.0), r=D * 0.5e-3)
    ob["fx"] = {"drops": k, "rate_mm_h": rate, "far_m": far, "d_min_mm": d_min}
    return ob


def splashes(collection, cam, rate=5.0, *, ground=0.0, far=12.0, d_min=1.5, ejecta=8, speed=(0.1, 0.3),
             size=(0.1, 0.3), seed=1, max_points=2_000_000, material=None):
    """Impacts of the rain on the ground in view out to `far`: each drop above d_min mm hits at the physical flux
    (drop_flux) at a random time and throws `ejecta` droplets (diameter `size` x D, speed `speed` x its impact speed,
    20-60 deg up) on drag-ballistic arcs that end on the ground. The ejecta numbers are a look choice in the range of
    splash photographs, not a measured law. Crowns are not modelled: at 1/60 s a crown lives about one frame."""
    sc = bpy.context.scene
    if ejecta < 1:
        raise ValueError("splashes: ejecta must be >= 1 droplet an impact, got %r" % (ejecta,))
    rng = np.random.default_rng(seed)
    ta, tb = _span(sc)
    M, th, tv = _camera_frame(cam, sc)
    cx, cy = np.array(cam.matrix_world.translation)[:2]
    area = (2 * far) ** 2
    n = rng.poisson(drop_flux(rate, d_min) * area * (tb - ta))
    if n * ejecta > 20 * max_points:
        raise ValueError("splashes: %d impacts; lower `far` or raise `d_min`" % n)
    H = np.column_stack([cx + (rng.random(n) * 2 - 1) * far, cy + (rng.random(n) * 2 - 1) * far, np.full(n, ground)])
    H = H[_in_view(H, M, th, tv, 0.2, far)]
    n = len(H)
    if not n:
        raise ValueError("splashes: no ground at z=%g in view within %g m of the camera" % (ground, far))
    D = mp_sample(rate, n * 4, rng, d_min, 6.0)          # flux-weighted: keep D with probability v(D) / v_max
    D = D[rng.random(len(D)) < terminal_velocity(D) / terminal_velocity(6.0)][:n]
    assert len(D) == n, "flux-weighted resampling ran short"
    th_hit = ta + rng.random(n) * (tb - ta)
    m = n * ejecta
    if m > max_points:
        raise ValueError("splashes: %d ejecta > max_points %d" % (m, max_points))
    Di = np.repeat(D, ejecta)
    de = Di * rng.uniform(*size, m)
    sp = terminal_velocity(Di) * rng.uniform(*speed, m)
    el, az = np.radians(rng.uniform(20, 60, m)), rng.uniform(0, 2 * math.pi, m)
    v0 = np.column_stack([sp * np.cos(el) * np.cos(az), sp * np.cos(el) * np.sin(az), sp * np.sin(el)])
    tau = relaxation_time(de)
    vt = np.column_stack([np.zeros(m), np.zeros(m), -G * tau])
    x0 = np.repeat(H, ejecta, 0) + [0, 0, 1e-4]
    ob = _points(collection, "fx_splashes", x0, material or water_material(), cam, v0=v0, vt=vt, tau=tau,
                 t0=np.repeat(th_hit, ejecta), life=landing_time(1e-4, v0[:, 2], tau), r=de * 0.5e-3)
    ob["fx"] = {"impacts": n, "ejecta": m}
    return ob


_SOLID = {"MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD"}


def streak_px(P, V, M, th, width_px, shutter_s):
    """On-screen length (px) of the streaks a shutter of `shutter_s` s draws for drops at P (n,3, m) moving at V
    (n,3, m/s), seen by a camera with world->camera matrix M (4x4), half-width tangent th and an image `width_px`
    wide. Returns (length_px, in_front): a drop behind the lens has length 0 and in_front False."""
    P, V = np.asarray(P, float), np.asarray(V, float)
    R, t = M[:3, :3], M[:3, 3]
    a, b = P @ R.T + t, (P - V * shutter_s) @ R.T + t
    ok = (a[:, 2] < -1e-3) & (b[:, 2] < -1e-3)
    f = width_px / 2 / th
    za, zb = np.where(ok, -a[:, 2], 1.0), np.where(ok, -b[:, 2], 1.0)
    d = np.hypot(a[:, 0] / za - b[:, 0] / zb, a[:, 1] / za - b[:, 1] / zb) * f
    return np.where(ok, d, 0.0), ok


VISIBLE_STREAK = 0.02   # display units (0..1 sRGB) a lit streak must stand above its background, per pixel. MEASURED:
                        # in the car-headlight rain reference (ref c_cars_rain_night.jpg, Commons, 1920 px) the rain's
                        # pixels stand 0.020 (95th pct) / 0.039 (99th) above a 9 px across-streak median; the runway
                        # v3 stills, whose rain no judge saw, measure 0.004 / 0.008 there (its grain alone).
READS_MIN = 100         # visible streaks per frame for "rain": the reference shows > 200 in an 800x450 crop.
                        # A raw count per FRAME, not per pixel area: a viewer judges a whole frame at screen size,
                        # whatever its pixels (the reference crop was judged as one picture too), and the same 3-D rain
                        # holds the same drops at 1080p and 4K (visible counts 1213 / 1265 on one scene, the 4 % from
                        # sub-pixel drops covering more of a smaller pixel) and as a 9:16 frame (1178): a phone's 9:16
                        # fills its screen as a 16:9 frame fills a TV. Scaling it by pixel area would ask 4x the
                        # streaks of a 4K frame that looks the same. A 50 % preview under-counts (1029): judge at size.
LAMP_TYPES = ("POINT", "SPOT", "AREA", "SUN")   # what the rain pass lights a drop with (_drop_shader, rain_visibility)


def _lamp_power(L):
    """A lamp's power as Cycles emits it: energy (W, or W/m^2 for a sun) x 2^exposure."""
    return L.energy * 2.0 ** getattr(L, "exposure", 0.0)


def _lamp_check(ob):
    if ob.data.type not in LAMP_TYPES:
        raise ValueError("fx: lamp %r of type %s: the rain pass models only %s" % (ob.name, ob.data.type,
                                                                                    ", ".join(LAMP_TYPES)))


def _srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)


def _env_lookup(env, view):
    """The drop-radiance map `env` ((h, w, 3), equirect_dirs layout, row 0 at the bottom as Blender stores it) along
    unit view directions, nearest texel, as the rain pass's image node reads it (u = 0.5 - atan2(y, x) / 2 pi,
    v = 1 - acos(z) / pi). Returns (n, 3)."""
    h, w = env.shape[:2]
    u = 0.5 - np.arctan2(view[:, 1], view[:, 0]) / (2 * math.pi)
    v = 1.0 - np.arccos(np.clip(view[:, 2], -1, 1)) / math.pi
    return env[np.clip((v * h).astype(int), 0, h - 1), np.clip((u * w).astype(int), 0, w - 1)]


def rain_visibility(P, V, D, M, th, width_px, shutter_s, lamps, background, *, lens_m=None, fstop=None,
                    focus_m=None, exposure=0.0, phase=None, tv=None, env=None):
    """Per drop, how far its streak stands above the background in DISPLAY units per pixel (what a viewer can see):
    the drop's radiance from the lamps (drop optics `drop_phase` K(angle) x irradiance x the lamp colour's luminance)
    x its per-pixel coverage = true width / (drawn width + defocus blur) x the share of the exposure it spends on a
    pixel, D / (D + streak length), the blur from the lens (aperture lens/fstop, |1/z - 1/focus|) at its depth z;
    then through the exposure and an sRGB curve (an approximation of the view transform) against `background`
    (scene-linear luminance behind the drops, e.g. the rain pass's probe median). lamps: dicts {kind (LAMP_TYPES),
    pos, power (W x 2^exposure; a sun's W/m^2), axis (where it shines), cos_cone, blend (spot), lum (its colour's
    luminance)}, lit as the rain pass's shader lights a drop (point / spot P / 4 pi d^2, the spot's edge smoothed by
    its blend; area P cos / pi d^2; sun its strength from -axis); a 5-tuple (pos, power, axis or None, cos_cone, lum)
    is a point (axis None) or a hard-edged spot. env: the rain pass's drop-radiance map (`_env_lookup`), its
    luminance along the view added to every drop, as the pass adds it. Returns dict of arrays: length_px, blur_px,
    coverage, radiance, contrast (display units; 0 outside the frame, tv = th x 9/16 unless given), in_front."""
    P, V, D = np.asarray(P, float), np.asarray(V, float), np.asarray(D, float)
    L, ok = streak_px(P, V, M, th, width_px, shutter_s)
    z = np.maximum(-(P @ M[:3, :3].T + M[:3, 3])[:, 2], 1e-3)
    f_px = width_px / 2 / th
    w = D * f_px / z
    blur = np.zeros(len(P)) if not (lens_m and fstop and focus_m) else \
        (lens_m / fstop) * np.abs(1 / z - 1 / focus_m) * f_px
    seg = np.linalg.norm(V, axis=1) * shutter_s
    cover = np.minimum(w / (np.maximum(w, 1.0) + blur), 1.0) * D / (D + seg)
    th_k, K = phase if phase is not None else drop_phase()
    cam_pos = -M[:3, :3].T @ M[:3, 3]
    view = P - cam_pos
    view /= np.maximum(np.linalg.norm(view, axis=1, keepdims=True), 1e-9)
    rad = np.zeros(len(P))
    if env is not None and len(P):
        e3 = _env_lookup(np.asarray(env, float), view)
        rad += 0.2126 * e3[:, 0] + 0.7152 * e3[:, 1] + 0.0722 * e3[:, 2]
    for lp in lamps:
        if not isinstance(lp, dict):
            pos, power, axis, cos_cone, lum = lp
            lp = dict(kind="POINT" if axis is None else "SPOT", pos=pos, power=power, axis=axis, cos_cone=cos_cone,
                      blend=0.0, lum=lum)
        kind, power, lum = lp["kind"], lp["power"], lp["lum"]
        if kind not in LAMP_TYPES:
            raise ValueError("rain_visibility: lamp kind %r: only %s are modelled" % (kind, ", ".join(LAMP_TYPES)))
        if kind == "SUN":
            ldir = np.broadcast_to(-np.asarray(lp["axis"], float), P.shape)
            e = np.full(len(P), float(power))
        else:
            d = np.asarray(lp["pos"], float) - P
            r = np.maximum(np.linalg.norm(d, axis=1), 1e-3)
            ldir = d / r[:, None]
            t = -ldir @ np.asarray(lp["axis"], float) if lp.get("axis") is not None else None
            if kind == "AREA":
                e = power / (math.pi * r * r) * np.maximum(t, 0.0)
            else:
                e = power / (4 * math.pi * r * r)
            if kind == "SPOT":
                c0 = lp["cos_cone"]
                c1 = c0 + max((1 - c0) * lp.get("blend", 0.0), 1e-6)
                x = np.clip((t - c0) / (c1 - c0), 0.0, 1.0)
                e = e * x * x * (3 - 2 * x)                       # the shader's SMOOTHSTEP map range
        ang = np.arccos(np.clip((ldir * view).sum(1), -1, 1))
        rad += np.interp(ang, th_k, K) * e * lum
    g = 2.0 ** exposure
    tv = th * 9 / 16 if tv is None else tv
    ok = ok & _in_view(P, M, th, tv, 1e-3, 1e12, margin=0.0)
    contrast = (_srgb((background + rad * cover) * g) - _srgb(background * g)) * ok
    return {"length_px": L, "blur_px": blur, "coverage": cover, "radiance": rad, "contrast": contrast,
            "in_front": ok}


def streak_report(scene, objects, lamps=None, *, background, samples=3, min_px=4.0, env=None):
    """Will the viewer SEE the rain? For the camera and lamps posed at `samples` frames over the clip: every drop's
    per-pixel display contrast against `background` (scene-linear luminance behind the rain: rain_pass passes its
    probe's median) by `rain_visibility` (drop optics, coverage spread by the shutter and by the lens's defocus at the
    camera's f-stop and focus, the view's exposure), counted as visible at VISIBLE_STREAK (measured, see there).
    Prints the visible streaks per frame, the lit drops' 99th-percentile contrast and median length, and a WARNING
    under READS_MIN visible streaks. Why contrast and not length: the runway v2 clip's lit streaks were 31 px long and
    the viewer still saw noise (out of focus at f/2.8 and 1.5 % of the exposure per pixel: ~1 code value).
    A WARNING is reliable; a pass is not proof (runway v4 passed with the visible streaks clustered at one or two ground
    lights and the judge saw almost no rain), so the stills still decide.
    It counts what the rain pass renders: every lamp (default: all that render) of LAMP_TYPES lit as its shader lights
    a drop, through 2^exposure, and `env` (the pass's drop-radiance map, which rain_pass passes); without env the
    sky and bounce light are left out and the report says so (an under-count).
    Returns the report (also in scene["fx_streaks"])."""
    sc = scene
    cam = sc.camera
    lamps = [o for o in sc.objects if o.type == "LIGHT" and not o.hide_render] if lamps is None else lamps
    for lo in lamps:
        _lamp_check(lo)
    shutter = (sc.render.motion_blur_shutter if sc.render.use_motion_blur else 0.5) / _fps(sc)
    W = sc.render.resolution_x * sc.render.resolution_percentage / 100
    heads, vel, t0s, rad = [], [], [], []
    for ob in objects:
        a = ob.data.attributes
        n = len(a["position"].data)
        x = np.zeros(n * 3, np.float32); a["position"].data.foreach_get("vector", x)
        v = np.zeros(n * 3, np.float32); a["v0"].data.foreach_get("vector", v)
        t = np.zeros(n, np.float32); a["t0"].data.foreach_get("value", t)
        r = np.zeros(n, np.float32); a["r"].data.foreach_get("value", r)
        heads.append(x.reshape(-1, 3)[0::2]); vel.append(v.reshape(-1, 3)[0::2]); t0s.append(t[0::2])
        rad.append(r[0::2])
    X0, V, T0, D = np.concatenate(heads), np.concatenate(vel), np.concatenate(t0s), 2 * np.concatenate(rad)
    cd = cam.data
    dof = cd.dof.use_dof
    phase = drop_phase()
    f0 = sc.frame_current
    vis, p99, lens = [], [], []
    for f in np.linspace(sc.frame_start, sc.frame_end, samples).round().astype(int):
        sc.frame_set(int(f))
        t = (f - 1) / _fps(sc)
        P = X0 + V * np.maximum(t - T0, 0.0)[:, None]
        M, th, tv = _camera_frame(cam, sc)
        inview = _in_view(P, M, th, tv, 0.05, 1e9, margin=0.0)
        lp = []
        for lo in lamps:
            mw, L = lo.matrix_world, lo.data
            spot = L.type == "SPOT"
            lp.append(dict(kind=L.type, pos=tuple(mw.translation), power=_lamp_power(L),
                           axis=tuple(-mw.col[2].xyz.normalized()), cos_cone=math.cos(L.spot_size / 2) if spot else -1.0,
                           blend=L.spot_blend if spot else 0.0,
                           lum=0.2126 * L.color[0] + 0.7152 * L.color[1] + 0.0722 * L.color[2]))
        r = rain_visibility(P[inview], V[inview], D[inview], M, th, W, shutter, lp, background, tv=tv, env=env,
                            lens_m=cd.lens / 1000 if dof else None, fstop=cd.dof.aperture_fstop if dof else None,
                            focus_m=cd.dof.focus_distance if dof else None, exposure=sc.view_settings.exposure,
                            phase=phase)
        c = r["contrast"]
        vis.append(int((c >= VISIBLE_STREAK).sum()))
        lit = c > 0.1 * c.max() if len(c) and c.max() > 0 else np.zeros(len(c), bool)
        p99.append(float(np.percentile(c, 99.9)) if len(c) else 0.0)
        lens.append(float(np.median(r["length_px"][lit])) if lit.any() else 0.0)
    sc.frame_set(f0)
    rep = {"visible_per_frame": int(np.median(vis)), "contrast_p999": float(np.median(p99)),
           "lit_length_px": float(np.median(lens)), "background": float(background)}
    rep["reads"] = rep["visible_per_frame"] >= READS_MIN and rep["lit_length_px"] >= min_px
    rep["env"] = env is not None
    print("[fx] rain visibility: %d streaks a frame stand >= %.2f above the background (need %d); brightest 0.1 %% "
          "%.4f; lit streaks %.1f px long; background %.4f%s" % (rep["visible_per_frame"], VISIBLE_STREAK, READS_MIN,
                                                                rep["contrast_p999"], rep["lit_length_px"], background,
                                                                "" if env is not None else
                                                                "; lamps only (no probe given: sky and bounce left out)"))
    if not rep["reads"]:
        print("[fx] WARNING: the rain will read as noise, not rain (%d visible streaks a frame, %.1f px): lit drops "
              "must be near a strong light AND in focus -- focus nearer or stop down, bring a light near the lens"
              % (rep["visible_per_frame"], rep["lit_length_px"]))
    sc["fx_streaks"] = rep
    return rep


def _is_solid(ob):
    """An object the camera sees as a surface (a volume-only mesh, a light or an empty is not)."""
    if ob.type not in _SOLID:
        return False
    mats = [s.material for s in ob.material_slots if s.material]
    return not mats or any(n.bl_idname == "ShaderNodeOutputMaterial" and n.inputs["Surface"].is_linked
                           for m in mats for n in m.node_tree.nodes)


def _light_probe(sc, at, hide, res=128, samples=32):
    """The scene's radiance around `at` as an equirect map (res x res/2, `equirect_dirs` layout, scene-linear numpy):
    one small beauty render with the `hide` objects hidden and the lamps themselves not seen (their light reaches the
    drops analytically, `_drop_shader`, with the right direction for every drop instead of the probe's)."""
    import os
    import tempfile
    from mathutils import Matrix
    r, cy = sc.render, sc.cycles
    lamps = [o for o in sc.objects if o.type == "LIGHT"]
    saved = [(o, a, getattr(o, a)) for o, a in [
        (sc, "camera"), (r, "resolution_x"), (r, "resolution_y"), (r, "resolution_percentage"), (r, "pixel_aspect_x"),
        (r, "pixel_aspect_y"), (r, "use_compositing"), (r, "use_motion_blur"), (r, "filepath"), (r, "film_transparent"),
        (r.image_settings, "file_format"), (r.image_settings, "color_depth"), (cy, "samples"), (cy, "film_exposure")]
        + [(o, "visible_camera") for o in lamps] + [(o, "hide_render") for o in hide]]
    cam = bpy.data.objects.new("fx_probe", bpy.data.cameras.new("fx_probe"))
    sc.collection.objects.link(cam)
    cam.data.type, cam.data.panorama_type = "PANO", "EQUIRECTANGULAR"
    # Cycles' equirect: image centre = the camera's view (-Z local), up = +Y local; this pose maps it to +X / +Z world
    cam.matrix_world = Matrix(((0, 0, -1, at[0]), (-1, 0, 0, at[1]), (0, 1, 0, at[2]), (0, 0, 0, 1)))
    path = os.path.join(tempfile.mkdtemp(prefix="fx_probe"), "probe.exr")
    try:
        sc.camera = cam
        r.resolution_x, r.resolution_y, r.resolution_percentage = res, res // 2, 100
        r.pixel_aspect_x = r.pixel_aspect_y = 1.0
        r.use_compositing = r.use_motion_blur = r.film_transparent = False
        r.image_settings.file_format, r.filepath = "OPEN_EXR", path
        cy.samples, cy.film_exposure = samples, 1.0
        for o in lamps:
            o.visible_camera = False
        for o in hide:
            o.hide_render = True
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(path)
        env = np.array(img.pixels[:], np.float32).reshape(res // 2, res, 4)[..., :3].copy()
        bpy.data.images.remove(img)
    finally:
        for o, a, v in saved:
            setattr(o, a, v)
        bpy.data.cameras.remove(cam.data)
    assert np.isfinite(env).all() and env.max() > 0, "rain_pass: the light probe rendered black"
    return env


def _float_image(name, rgb):
    """A float image holding `rgb` (h, w, 3), read raw by image texture nodes."""
    h, w = rgb.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.concatenate([rgb, np.ones((h, w, 1))], -1).astype(np.float32).ravel())
    return img


def _driven_xyz(b, ob, channels):
    """A Combine XYZ whose inputs are drivers on `ob`'s WORLD-space transform channels (LOC_* in m, ROT_* as XYZ
    Euler): a shader constant that follows a moving lamp per frame (and per motion-blur step)."""
    c = b.new("ShaderNodeCombineXYZ")
    for sock, ch in zip(c.inputs, channels):
        fc = sock.driver_add("default_value")
        dr = fc.driver
        dr.type = "AVERAGE"
        var = dr.variables.new()
        var.type = "TRANSFORMS"
        t = var.targets[0]
        t.id, t.transform_type, t.transform_space = ob, ch, "WORLD_SPACE"
        if ch.startswith("ROT"):
            t.rotation_mode = "XYZ"
    return c.outputs[0]


def _drop_shader(m, env, phase, lamps):
    """The rain-pass version of a `_streak_opacity` material: opaque emission of the drop's own radiance (Garg &
    Nayar, `drop_phase`), its opacity written to the AOV fx_opac and its coverage (1) to fx_cov instead of mixed
    with see-through. Radiance = the probe convolved with the drop's kernel (`env`: an equirect image, looked up
    along the camera ray) + for each lamp K(angle between the camera ray and the drop->lamp direction) x the lamp's
    irradiance at the drop (point / spot: power / 4 pi d^2 inside the cone; area: power cos / pi d^2; sun: strength:
    Cycles' own units, measured). Lamps are not shadowed by scene objects here. Every lamp's position and axis are
    drivers on its EVALUATED world transform, so whatever moves it (keys, a parent, a constraint, a driver, a rig)
    the shader reads where it is at each frame; no list of the ways a lamp can move to keep up to date."""
    nt = m.node_tree
    if any(n.bl_idname == "ShaderNodeOutputAOV" for n in nt.nodes):
        return
    mix = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeMixShader" and n.inputs[1].is_linked
                and n.inputs[1].links[0].from_node.bl_idname == "ShaderNodeBsdfTransparent"), None)
    if mix is None or not mix.inputs["Fac"].is_linked:
        raise ValueError("rain_pass: material %r is not a streak material (no _streak_opacity mix)" % m.name)
    opac = mix.inputs["Fac"].links[0].from_socket
    nt.links.remove(mix.inputs["Fac"].links[0])
    mix.inputs["Fac"].default_value = 1.0
    b = _Nodes(nt)
    geo = b.new("ShaderNodeNewGeometry")
    P, v = geo.outputs["Position"], b.vec("SCALE", geo.outputs["Incoming"], scale=-1.0)      # v: camera -> drop

    def tex(img, u, w):
        t = b.new("ShaderNodeTexImage", interpolation="Linear", extension="EXTEND")
        t.image = img
        b.put(t.inputs["Vector"], b.combine(u, w, 0.0))
        return t.outputs["Color"]
    x = b.xyz(v)
    col = tex(env, b.math("SUBTRACT", 0.5, b.math("DIVIDE", b.math("ARCTAN2", x[1], x[0]), 2 * math.pi)),
              b.math("SUBTRACT", 1.0, b.math("DIVIDE", b.math("ARCCOSINE", x[2]), math.pi)))
    for ob in lamps:
        L = ob.data
        at = _driven_xyz(b, ob, ("LOC_X", "LOC_Y", "LOC_Z"))       # where it is, each frame
        rot = b.new("ShaderNodeVectorRotate", rotation_type="EULER_XYZ")
        rot.inputs["Vector"].default_value = (0.0, 0.0, -1.0)
        b.put(rot.inputs["Rotation"], _driven_xyz(b, ob, ("ROT_X", "ROT_Y", "ROT_Z")))
        axis = rot.outputs["Vector"]                               # where it shines, each frame
        _lamp_check(ob)
        power = _lamp_power(L)
        if L.type == "SUN":
            ldir, E = b.vec("SCALE", axis, scale=-1.0), power
        else:
            d = b.vec("SUBTRACT", at, P)
            ldir = b.vec("NORMALIZE", d)
            inv_d2 = b.math("DIVIDE", 1.0, b.vec("DOT_PRODUCT", d, d))
            t = b.math("MULTIPLY", b.vec("DOT_PRODUCT", ldir, axis), -1.0)          # cos from the lamp's axis
            if L.type == "POINT":
                E = b.math("MULTIPLY", inv_d2, power / (4 * math.pi))
            elif L.type == "SPOT":
                c0 = math.cos(L.spot_size / 2)
                mr = b.new("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
                b.put(mr.inputs["Value"], t)
                mr.inputs["From Min"].default_value = c0
                mr.inputs["From Max"].default_value = c0 + max((1 - c0) * L.spot_blend, 1e-6)
                E = b.math("MULTIPLY", b.math("MULTIPLY", inv_d2, power / (4 * math.pi)), mr.outputs["Result"])
            elif L.type == "AREA":
                E = b.math("MULTIPLY", b.math("MULTIPLY", inv_d2, power / math.pi), b.math("MAXIMUM", t, 0.0))
            else:
                raise ValueError("rain_pass: lamp %r of type %s" % (ob.name, L.type))
        k = tex(phase, b.math("DIVIDE", b.math("ARCCOSINE", b.vec("DOT_PRODUCT", ldir, v)), math.pi), 0.5)
        col = b.vec("ADD", col, b.vec("MULTIPLY", b.vec("SCALE", k, scale=E), tuple(L.color)))
    em = b.new("ShaderNodeEmission")
    b.put(em.inputs["Color"], col)
    nt.links.new(em.outputs[0], mix.inputs[2])
    for name, val in (("fx_opac", opac), ("fx_cov", 1.0)):
        o = nt.nodes.new("ShaderNodeOutputAOV")
        o.aov_name = name
        b.put(o.inputs["Value"], val)


def rain_pass(scene, objects, *, samples=8, name="fx_rain", probe_at=None, probe_res=128, probe_samples=32):
    """Render the `rain` / `splashes` objects as their own view layer and composite them with deterministic opacity
    (how production renders rain). In the beauty render a streak is a ~1 % see-through hair, and Cycles' stochastic
    transparency needs hundreds of spp before that coverage stops reading as sparkle (bench 2026-12-13). Here:

    - view layer `name`: the streaks OPAQUE (coverage converges through pixel filtering at normal spp), every solid
      held out (rain sits behind and in front of objects), no world in camera rays, no denoiser (OIDN erases sub-pixel
      streaks). A streak's colour is the drop's radiance by Garg & Nayar's drop optics (`drop_phase`, `_drop_shader`):
      a ~165 deg wide-angle average of a light probe rendered once at `probe_at` (default: the camera; rain hidden,
      `probe_res` x probe_res/2, `probe_samples` spp) plus every lamp, by its direction from each drop. Shading a thin
      refractive hair in Cycles did not reproduce it (the rain came out within ~1 code value of the background, bench
      2026-12-13). The probe is fixed at build time: a camera or lamps that move far need a new pass. The streak
      material writes AOVs fx_cov (coverage) and fx_opac (coverage x D / (D + L) x true / drawn width).
    - the beauty layer(s) no longer see the rain and keep their denoiser.
    - the compositor (no extra samples): out = rain x fx_opac / fx_cov + beauty x (1 - A), A = fx_opac (the rain's
      alpha, node `fx_rain_alpha`). An existing compositor tree gets this spliced in before its output.

    Streak length stays speed x shutter (render.motion_blur_shutter = the camera's shutter angle / 360) and rain
    beyond `far` stays in the haze; haze in front of a drop dims it in the rain layer as in the beauty. `samples`: the
    rain layer's (coverage converges through the pixel filter and a streak's own noise is scaled by its opacity,
    a few %, so 8 is enough; 0 = the scene's).
    Scene edits: objects linked straight to the scene collection move into child collections fx_solids / fx_lit (a
    view layer can hold out only collections); every other top-level collection with a solid in it is held out in
    the rain layer, so keep volumes and lights out of those. Prints `streak_report` (and its WARNING when the
    lit rain cannot be seen; background = the probe's median luminance). Returns the rain view layer."""
    sc = scene
    if name in sc.view_layers:
        raise ValueError("rain_pass: scene already has a view layer %r" % name)
    mats = set()
    cam = sc.camera
    env = _light_probe(sc, tuple(probe_at or cam.matrix_world.translation), objects, probe_res, probe_samples)
    lum = 0.2126 * env[..., 0] + 0.7152 * env[..., 1] + 0.0722 * env[..., 2]
    th, K = drop_phase()
    h, w = env.shape[:2]
    drop_env = drop_radiance(env, equirect_dirs(w, h).reshape(-1, 3), (th, K)).reshape(h, w, 3)
    streak_report(sc, [o for o in objects if "v0" in o.data.attributes], background=float(np.median(lum)), env=drop_env)
    env_img = _float_image(name + "_drop_env", drop_env)
    phase_img = _float_image(name + "_drop_phase", np.repeat(K[None, :, None], 3, -1))
    lamps = [o for o in sc.objects if o.type == "LIGHT" and not o.hide_render]
    rc = bpy.data.collections.new(name)
    sc.collection.children.link(rc)
    for ob in objects:
        sm = [n for md in ob.modifiers if md.type == "NODES" for n in md.node_group.nodes
              if n.bl_idname == "GeometryNodeSetMaterial"]
        if not sm:
            raise ValueError("rain_pass: %r is not an fx streak object" % ob.name)
        mats.update(n.inputs["Material"].default_value for n in sm)
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        rc.objects.link(ob)
        ob.visible_shadow = False       # rain casts no shadow on the scene
    for m in mats:
        _drop_shader(m, env_img, phase_img, lamps)
    loose = list(sc.collection.objects)
    if loose:
        cs, cl = bpy.data.collections.new("fx_solids"), bpy.data.collections.new("fx_lit")
        sc.collection.children.link(cs)
        sc.collection.children.link(cl)
        for ob in loose:
            sc.collection.objects.unlink(ob)
            (cs if _is_solid(ob) else cl).objects.link(ob)
    beauty = [vl for vl in sc.view_layers if vl.use]
    lay = sc.view_layers.new(name)
    for vl in beauty + [lay]:
        for lc in vl.layer_collection.children:
            if lc.collection == rc:
                lc.exclude = vl != lay
            elif vl == lay and any(_is_solid(o) for o in lc.collection.all_objects):
                lc.holdout = True
    lay.use_sky = False
    lay.samples = samples
    lay.cycles.use_denoising = False
    for a in ("fx_opac", "fx_cov"):
        aov = lay.aovs.add()
        aov.name, aov.type = a, "VALUE"
    # compositor
    ng = sc.compositing_node_group
    if ng is None:
        ng = bpy.data.node_groups.new("fx_compositor", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        sc.compositing_node_group = ng
    out = next((n for n in ng.nodes if n.bl_idname == "NodeGroupOutput"), None) or ng.nodes.new("NodeGroupOutput")
    if out.inputs[0].is_linked:
        src = out.inputs[0].links[0].from_socket
        ng.links.remove(out.inputs[0].links[0])
    else:
        rb = ng.nodes.new("CompositorNodeRLayers")
        rb.scene, rb.layer = sc, beauty[0].name
        src = rb.outputs["Image"]
    rl = ng.nodes.new("CompositorNodeRLayers")
    rl.scene, rl.layer = sc, name
    b = _Nodes(ng)
    alpha = b.math("MINIMUM", rl.outputs["fx_opac"], 1.0)
    alpha.node.name = "fx_rain_alpha"
    mul = b.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    a_in, b_in = [s for s in mul.inputs if s.type == "RGBA"]
    mul.inputs[0].default_value = 1.0
    b.put(a_in, rl.outputs["Image"])
    b.put(b_in, b.math("DIVIDE", rl.outputs["fx_opac"], rl.outputs["fx_cov"]))     # 0 / 0 -> 0 in Blender
    sa = b.new("CompositorNodeSetAlpha")
    sa.inputs["Type"].default_value = "Replace Alpha"         # the colour is premultiplied already ("Apply
    b.put(sa.inputs["Image"], next(s for s in mul.outputs if s.type == "RGBA"))
    b.put(sa.inputs["Alpha"], alpha)                                # Mask", the default, made it A^2 x rain: unseen)
    over = b.new("CompositorNodeAlphaOver")
    b.put(over.inputs["Background"], src)
    b.put(over.inputs["Foreground"], sa.outputs["Image"])
    b.put(out.inputs[0], over.outputs["Image"])
    sc.render.use_compositing = True
    return lay


def lens_drops(cam, n=12, *, size=(0.002, 0.006), dist=0.06, seed=2):
    """Water drops on a filter in front of the lens: a plane parented to the camera, clear water where a drop sits,
    nothing elsewhere. They read as drops only out of focus: give the camera depth of field on the subject."""
    sc = bpy.context.scene
    _, th, tv = _camera_frame(cam, sc)
    cam.data.clip_start = min(cam.data.clip_start, dist * 0.5)
    me = bpy.data.meshes.new("fx_lens_drops")
    hw, hh = dist * th * 1.05, dist * tv * 1.05
    me.from_pydata([(-hw, -hh, -dist), (hw, -hh, -dist), (hw, hh, -dist), (-hw, hh, -dist)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new("fx_lens_drops", me)
    sc.collection.objects.link(ob)
    ob.parent = cam
    m = _material("fx_lens_drops")
    b = _Nodes(m.node_tree)
    out = m.node_tree.nodes["Material Output"]
    m.node_tree.nodes.remove(m.node_tree.nodes["Principled BSDF"])
    rng = np.random.default_rng(seed)
    co = b.new("ShaderNodeTexCoord").outputs["Object"]
    height = None
    for i in range(n):                      # each drop a dome: h = sqrt(1 - (d / r)^2)
        r = rng.uniform(*size)
        c = (rng.uniform(-hw, hw), rng.uniform(-hh, hh), -dist)
        d = b.math("DIVIDE", b.vec("DISTANCE", co, c), r)
        h = b.math("POWER", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", d, d)), 0.0), 0.5)
        h = b.math("MULTIPLY", h, r)
        height = h if height is None else b.math("MAXIMUM", height, h)
    bump = b.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 1.0
    b.L.new(height, bump.inputs["Height"])
    glass = b.new("ShaderNodeBsdfGlass")
    glass.inputs["IOR"].default_value = 1.333
    glass.inputs["Roughness"].default_value = 0.0
    b.L.new(bump.outputs["Normal"], glass.inputs["Normal"])
    mix = b.new("ShaderNodeMixShader")
    b.L.new(b.math("GREATER_THAN", height, 1e-5), mix.inputs["Fac"])
    b.L.new(b.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    b.L.new(glass.outputs[0], mix.inputs[2])
    b.L.new(mix.outputs[0], out.inputs["Surface"])
    me.materials.append(m)
    return ob


# ----------------------------------------------------------------------------------------------- 2. spray, mist, dust
def burst(collection, origin, n, *, t0=0.0, speed=(2.0, 6.0), direction=(0, 0, 1), spread=30.0, d=(0.2, 2.0),
          rho=RHO_WATER, seed=3, name="fx_burst", material=None):
    """n particles thrown at t0 (scene seconds) from origin: speed range m/s, a cone of `spread` deg about
    `direction`, diameters log-uniform in `d` mm, density rho (water 1000; dust 2650 with d in 0.01-0.1 mm). Each
    flies with linear drag (relaxation time from its own fall speed) and gravity until it lands back on z = origin."""
    if n < 1:
        raise ValueError("%s: n must be >= 1 particle, got %r" % (name, n))
    rng = np.random.default_rng(seed)
    dia = np.exp(rng.uniform(math.log(d[0]), math.log(d[1]), n))
    k = np.asarray(direction, float)
    k /= np.linalg.norm(k)
    a = np.cross(k, [1.0, 0, 0] if abs(k[0]) < 0.9 else [0, 1.0, 0])
    a /= np.linalg.norm(a)
    bb = np.cross(k, a)
    cos_t = 1 - rng.random(n) * (1 - math.cos(math.radians(spread)))      # uniform over the cone's solid angle
    sin_t, ph = np.sqrt(1 - cos_t ** 2), rng.uniform(0, 2 * math.pi, n)
    dirs = k * cos_t[:, None] + (a * np.cos(ph)[:, None] + bb * np.sin(ph)[:, None]) * sin_t[:, None]
    v0 = dirs * rng.uniform(*speed, n)[:, None]
    tau = relaxation_time(dia, rho)
    vt = np.column_stack([np.zeros(n), np.zeros(n), -G * tau])
    x0 = np.repeat(np.asarray(origin, float)[None], n, 0)
    life = landing_time(0.0, v0[:, 2], tau, ground=-1e-3)
    return _points(collection, name, x0, material or water_material(), v0=v0, vt=vt, tau=tau,
                   t0=np.full(n, t0), life=life, r=dia * 0.5e-3)


def _volume_material(name, color=(1, 1, 1), absorption=(0, 0, 0), anisotropy=0.0):
    m = _material(name)
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1)
    v.inputs["Absorption Color"].default_value = (*absorption, 1)
    v.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(v.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return m, v


def _box(collection, name, lo, hi):
    """A box mesh whose object coordinates are world metres (object at the origin, scale 1)."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    vs = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    fs = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    return ob


def puff(collection, origin, *, t0=0.0, velocity=(0, 0, 2.0), r0=0.3, diffusivity=0.05, drag_tau=0.4,
         density=2.0, color=(0.9, 0.92, 0.95), absorption=(0, 0, 0), seed=4, name="fx_puff"):
    """A volumetric puff (mist or dust) born at t0: carried by `velocity` slowing with relaxation time drag_tau,
    growing r^2 = r0^2 + 4 K t, its density falling as (r0 / r)^3 (the same mass in a larger ball), broken up by
    animated 4D noise. Keyed per frame (location, scale, density), so motion blur and frame reuse see it."""
    sc = bpy.context.scene
    fps = _fps(sc)
    ob = _box(collection, name, (-1, -1, -1), (1, 1, 1))
    m, v = _volume_material(name, color, absorption)
    b = _Nodes(m.node_tree)
    co = b.new("ShaderNodeTexCoord").outputs["Object"]
    fall = b.math("EXPONENT", b.math("MULTIPLY", b.math("POWER", b.vec("LENGTH", co), 2.0), -4.0))
    noise = b.new("ShaderNodeTexNoise", noise_dimensions="4D")
    noise.inputs["Scale"].default_value = 2.5
    noise.inputs["Detail"].default_value = 6.0
    b.L.new(co, noise.inputs["Vector"])
    noise.inputs["W"].default_value = seed * 7.31
    b.L.new(b.math("ADD", b.math("MULTIPLY", b.clock(sc), 0.6), seed * 7.31), noise.inputs["W"])
    shape = b.math("MAXIMUM", b.math("MULTIPLY", b.math("SUBTRACT", noise.outputs["Fac"], 0.42), 4.0), 0.0)
    dens = b.new("ShaderNodeValue")
    b.L.new(b.math("MULTIPLY", b.math("MULTIPLY", fall, shape), dens.outputs[0]), v.inputs["Density"])
    ob.data.materials.append(m)
    o = np.asarray(origin, float)
    for f in range(sc.frame_start - 1, sc.frame_end + 2):
        age = f / fps - t0
        a = max(age, 0.0)
        r = puff_radius(r0, a, diffusivity)
        ob.location = drag_position(o, velocity, drag_tau, a) if age > 0 else o
        ob.scale = (2 * r,) * 3 if age > 0 else (1e-3,) * 3
        dens.outputs[0].default_value = density * (r0 / r) ** 3 if age > 0 else 0.0
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("scale", frame=f)
        dens.outputs[0].keyframe_insert("default_value", frame=f)
    return ob


def dust_kickup(collection, origin, *, t0=0.0, n=4000, speed=(0.5, 3.0), seed=5, color=(0.55, 0.47, 0.38)):
    """Dust thrown up from the ground: mineral grains (rho 2650, 20-150 um) that fall back fast, and a tan puff that
    lingers and spreads. Returns (grains, puff)."""
    mat = bpy.data.materials.get("fx_dust_grain") or _material("fx_dust_grain")
    p = mat.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = 0.9
    if not any(n.bl_idname == "ShaderNodeMixShader" for n in mat.node_tree.nodes):
        _streak_opacity(mat)
    grains = burst(collection, origin, n, t0=t0, speed=speed, spread=55.0, d=(0.02, 0.15), rho=2650.0, seed=seed,
                   name="fx_dust_grains", material=mat)
    cloud = puff(collection, (origin[0], origin[1], origin[2] + 0.2), t0=t0, velocity=(0, 0, 1.2), r0=0.25,
                 diffusivity=0.08, density=1.5, color=color, absorption=(0.15, 0.18, 0.22), seed=seed,
                 name="fx_dust_puff")
    return grains, cloud


# ----------------------------------------------------------------------------------------------- 3. atmosphere
def haze(collection, lo, hi, *, visibility=2000.0, beta=None, anisotropy=0.7, color=(1, 1, 1), name="fx_haze"):
    """Aerial perspective: a homogeneous scattering medium filling the box lo..hi (metres) with extinction
    beta = koschmieder(visibility) 1/m (or beta given), so contrast falls as exp(-beta d). Aerosol forward
    scattering g ~ 0.7. A sun or spot through it draws god-rays; for visible shafts use beta 0.01-0.05 (visibility
    80-400 m). Homogeneous: Cycles samples it without ray marching (cheap)."""
    ob = _box(collection, name, lo, hi)
    m, v = _volume_material(name, color, anisotropy=anisotropy)
    v.inputs["Density"].default_value = beta if beta is not None else koschmieder(visibility)
    ob.data.materials.append(m)
    ob["fx_beta"] = v.inputs["Density"].default_value
    return ob


def ground_fog(collection, lo, hi, *, beta0=0.08, height=1.5, breakup=0.6, seed=6, name="fx_ground_fog"):
    """A fog layer lying on the ground (z = lo[2]): extinction beta0 1/m at the ground falling as exp(-z / height),
    broken up by slow 4D noise (`breakup` 0..1). Heterogeneous: Cycles ray-marches it (costs more than haze)."""
    sc = bpy.context.scene
    ob = _box(collection, name, lo, hi)
    m, v = _volume_material(name, anisotropy=0.6)
    b = _Nodes(m.node_tree)
    z = b.xyz(b.new("ShaderNodeTexCoord").outputs["Object"])[2]
    prof = b.math("EXPONENT", b.math("DIVIDE", b.math("SUBTRACT", lo[2], z), height))
    noise = b.new("ShaderNodeTexNoise", noise_dimensions="4D")
    noise.inputs["Scale"].default_value = 0.15
    noise.inputs["Detail"].default_value = 3.0
    b.L.new(b.new("ShaderNodeTexCoord").outputs["Object"], noise.inputs["Vector"])
    b.L.new(b.math("ADD", b.math("MULTIPLY", b.clock(sc), 0.03), seed * 3.1), noise.inputs["W"])
    var = b.math("ADD", 1.0 - breakup, b.math("MULTIPLY", noise.outputs["Fac"], 2 * breakup))
    b.L.new(b.math("MULTIPLY", b.math("MULTIPLY", prof, var), beta0), v.inputs["Density"])
    ob.data.materials.append(m)
    return ob


# ----------------------------------------------------------------------------------------------- 4. water
def ocean(collection, *, size=200, resolution=12, wind=10.0, spectrum="PIERSON_MOSKOWITZ", choppiness=1.0,
          repeat=1, seed=7, name="fx_ocean"):
    """Blender's Ocean modifier (FFT waves from the chosen spectrum at a 10 m wind of `wind` m/s), time keyed
    linear on the scene clock, with whitecaps: the modifier's foam map thresholded so the foam-covered fraction of
    the surface equals whitecap_fraction(wind) (Monahan & O'Muircheartaigh) on the first frame."""
    sc = bpy.context.scene
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    mod = ob.modifiers.new("ocean", "OCEAN")
    mod.geometry_mode = "GENERATE"
    mod.spatial_size = int(size)
    mod.resolution = int(resolution)
    if hasattr(mod, "viewport_resolution"):
        mod.viewport_resolution = int(resolution)
    mod.repeat_x = mod.repeat_y = int(repeat)
    mod.wind_velocity = float(wind)
    mod.spectrum = spectrum
    mod.choppiness = choppiness
    mod.random_seed = int(seed)
    mod.use_normals = True
    mod.use_foam = True
    mod.foam_layer_name = "foam"
    fps = _fps(sc)
    for f in (sc.frame_start - 1, sc.frame_end + 1):
        mod.time = f / fps
        ob.keyframe_insert('modifiers["ocean"].time', frame=f)
    for fc in _fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    sc.frame_set(sc.frame_start)
    W = whitecap_fraction(wind)
    best = (math.inf, 1.0, 0.0)
    for cov in np.arange(0.05, 0.85, 0.05):  # the foam coverage whose map best resolves the top W of the sea
        mod.foam_coverage = float(cov)
        bpy.context.view_layer.update()
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        em = ev.to_mesh()
        at = em.attributes.get("foam")
        if at is None:
            raise RuntimeError("ocean: the modifier wrote no foam layer")
        foam = np.zeros(len(at.data) * 4, np.float32)
        at.data.foreach_get("color", foam)
        ev.to_mesh_clear()
        foam = foam[0::4]
        if W <= 0:
            break
        q = float(np.quantile(foam, 1 - W))
        err = abs((foam > q).mean() - W) / W          # byte-quantised ties and saturation at 1 make this miss
        best = min(best, (err, q, float(cov)))
    err, thr, cov = best if W > 0 else (0.0, 1.0, 0.0)
    if err > 0.35:
        raise RuntimeError("ocean: no foam coverage resolves a whitecap fraction of %.4f (best off by %.0f %%)"
                           % (W, err * 100))
    mod.foam_coverage = cov
    m = _material(name)
    b = _Nodes(m.node_tree)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.004, 0.018, 0.024, 1)
    p.inputs["Roughness"].default_value = 0.035
    p.inputs["IOR"].default_value = 1.333
    a = b.new("ShaderNodeAttribute", attribute_name="foam")
    mr = b.new("ShaderNodeMapRange")
    b.L.new(a.outputs["Fac"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value = thr
    mr.inputs["From Max"].default_value = thr + max(0.05, (1 - thr) * 0.5)
    tex = b.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 6.0
    tex.inputs["Detail"].default_value = 8.0
    mask = b.math("MULTIPLY", mr.outputs[0], b.math("MULTIPLY", tex.outputs["Fac"], 1.6), )
    p.inputs["Base Color"].default_value = (0.004, 0.018, 0.024, 1)
    mixc = b.new("ShaderNodeMix", data_type="RGBA")
    b.L.new(b.math("MINIMUM", mask, 1.0), mixc.inputs["Factor"])
    mixc.inputs["A"].default_value = (0.004, 0.018, 0.024, 1)
    mixc.inputs["B"].default_value = (0.85, 0.88, 0.88, 1)
    b.L.new(mixc.outputs["Result"], p.inputs["Base Color"])
    b.L.new(b.math("ADD", 0.035, b.math("MULTIPLY", b.math("MINIMUM", mask, 1.0), 0.6)), p.inputs["Roughness"])
    me.materials.append(m)
    ob["fx"] = {"whitecap_fraction": W, "foam_threshold": thr, "foam_coverage": cov}
    return ob


def _fcurves(idb):
    """Every fcurve on an ID's action (Blender 5 actions keep them in layers/strips/channelbags)."""
    act = idb.animation_data and idb.animation_data.action
    if not act:
        return []
    if hasattr(act, "fcurves") and not hasattr(act, "layers"):
        return list(act.fcurves)
    out = []
    for layer in act.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                out += list(bag.fcurves)
    return out


def _source(b, sock):
    """What feeds an input: its link's socket, else a node holding its value."""
    if sock.is_linked:
        return sock.links[0].from_socket
    if sock.type == "RGBA":
        n = b.new("ShaderNodeRGB")
        n.outputs[0].default_value = sock.default_value
        return n.outputs[0]
    n = b.new("ShaderNodeValue")
    n.outputs[0].default_value = sock.default_value
    return n.outputs[0]


def rain_ripples(b, sc, rate, *, d_min=1.0, per_cell=1.5, decay=None, seed=8):
    """A bump height field of rain rings: one impact site per Voronoi cell, each ringing `per_cell` times a second,
    the cell area set so the rings arrive at the physical flux of drops above d_min mm; a ring travels at 0.23 m/s
    (the slowest capillary wave), 1.7 cm wavelength, fading before it reaches the cell edge."""
    flux = drop_flux(rate, d_min)
    cell = math.sqrt(per_cell / flux)
    decay = decay or 0.5 * cell / CAPILLARY_SPEED
    pos = b.new("ShaderNodeNewGeometry").outputs["Position"]
    vor = b.new("ShaderNodeTexVoronoi", voronoi_dimensions="2D")
    vor.inputs["Scale"].default_value = 1.0 / cell
    b.L.new(b.vec("ADD", pos, (seed * 13.7, seed * 5.3, 0)), vor.inputs["Vector"])
    rnd = b.new("ShaderNodeSeparateColor")
    b.L.new(vor.outputs["Color"], rnd.inputs[0])
    t = b.clock(sc)
    cyc = b.math("FRACT", b.math("ADD", b.math("MULTIPLY", t, per_cell), rnd.outputs[0]))
    age = b.math("DIVIDE", cyc, per_cell)
    x = b.math("SUBTRACT", b.math("MULTIPLY", vor.outputs["Distance"], cell), b.math("MULTIPLY", age, CAPILLARY_SPEED))
    k = 2 * math.pi / CAPILLARY_WAVELENGTH
    env = b.math("EXPONENT", b.math("MULTIPLY", b.math("MULTIPLY", x, x), -1.0 / CAPILLARY_WAVELENGTH ** 2))
    ring = b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", x, k)), env)
    ring = b.math("MULTIPLY", ring, b.math("EXPONENT", b.math("DIVIDE", age, -decay)))
    return b.math("MULTIPLY", ring, 0.0015)           # metres of ring height


def puddle_surface(material, *, coverage=0.35, scale=1.5, darken=0.55, film_roughness=0.5, rain_rate=None,
                   seed=9):
    """Make a Principled material wet: the whole surface darkened (water filling pores) and its roughness cut by
    film_roughness; puddles (a noise mask of about `coverage`, `scale` m blobs) are flat water, roughness 0.02, the
    base bump drowned. With rain_rate (mm/h), rain rings ripple the puddles at the physical impact rate."""
    sc = bpy.context.scene
    b = _Nodes(material.node_tree)
    p = next(n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    col, rough = _source(b, p.inputs["Base Color"]), _source(b, p.inputs["Roughness"])
    nrm = p.inputs["Normal"].links[0].from_socket if p.inputs["Normal"].is_linked else None
    noise = b.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.0 / scale
    noise.inputs["Detail"].default_value = 4.0
    b.L.new(b.vec("ADD", b.new("ShaderNodeNewGeometry").outputs["Position"], (seed * 9.1, seed * 2.7, 0)),
            noise.inputs["Vector"])
    thr = 0.5 + 0.12 * _norm_ppf(1 - coverage)          # noise Fac ~ N(0.5, ~0.12): an approximate coverage
    wet = b.math("MULTIPLY", b.math("SUBTRACT", noise.outputs["Fac"], thr), 40.0, )
    puddle = b.new("ShaderNodeClamp")
    b.L.new(wet, puddle.inputs["Value"])
    pm = puddle.outputs[0]
    dark = b.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    dark.inputs["Factor"].default_value = 1.0
    b.L.new(col, dark.inputs["A"])
    b.L.new(b.math("ADD", darken, b.math("MULTIPLY", pm, -0.25 * darken)), dark.inputs["B"])
    b.L.new(dark.outputs["Result"], p.inputs["Base Color"])
    r_film = b.math("MULTIPLY", rough, film_roughness)
    b.L.new(b.math("ADD", b.math("MULTIPLY", r_film, b.math("SUBTRACT", 1.0, pm)), b.math("MULTIPLY", pm, 0.02)),
            p.inputs["Roughness"])
    flat = b.new("ShaderNodeNewGeometry").outputs["Normal"]
    if rain_rate:
        bump = b.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 1.0
        b.L.new(rain_ripples(b, sc, rain_rate, seed=seed), bump.inputs["Height"])
        flat = bump.outputs["Normal"]
    if nrm is not None or rain_rate:
        mix = b.new("ShaderNodeMix", data_type="VECTOR")
        b.L.new(pm, mix.inputs["Factor"])
        b.L.new(nrm or b.new("ShaderNodeNewGeometry").outputs["Normal"], mix.inputs[4])
        b.L.new(flat, mix.inputs[5])
        b.L.new(mix.outputs[1], p.inputs["Normal"])
    return material


def _norm_ppf(q):
    from statistics import NormalDist
    return NormalDist().inv_cdf(min(max(q, 1e-6), 1 - 1e-6))


def water_splash(collection, origin, *, t0=0.0, n=6000, speed=(2.0, 7.0), spread=25.0, seed=10, foam_radius=2.0):
    """A breaking-wave / breach splash: n water droplets (0.3-4 mm) thrown up in a cone, a mist puff over them and a
    foam patch on the water that spreads and fades. Returns (droplets, mist, foam)."""
    sc = bpy.context.scene
    fps = _fps(sc)
    drops = burst(collection, origin, n, t0=t0, speed=speed, spread=spread, d=(0.3, 4.0), seed=seed,
                  name="fx_splash_drops")
    mist = puff(collection, (origin[0], origin[1], origin[2] + 0.8), t0=t0, velocity=(0, 0, 3.0), r0=0.6,
                diffusivity=0.25, drag_tau=0.5, density=1.2, seed=seed, name="fx_splash_mist")
    bpy.ops.mesh.primitive_circle_add(vertices=48, radius=1.0, fill_type="NGON", location=(origin[0], origin[1],
                                                                                           origin[2] + 0.01))
    foam = bpy.context.active_object
    foam.name = "fx_splash_foam"
    if foam.users_collection[0] is not collection:
        for c in foam.users_collection:
            c.objects.unlink(foam)
        collection.objects.link(foam)
    m = _material("fx_splash_foam")
    b = _Nodes(m.node_tree)
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.85, 0.88, 0.88, 1)
    p.inputs["Roughness"].default_value = 0.6
    co = b.new("ShaderNodeTexCoord").outputs["Object"]
    tex = b.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 5.0
    tex.inputs["Detail"].default_value = 10.0
    b.L.new(co, tex.inputs["Vector"])
    edge = b.math("SUBTRACT", 1.0, b.vec("LENGTH", co))
    cover = b.new("ShaderNodeValue")
    mask = b.math("GREATER_THAN", b.math("MULTIPLY", tex.outputs["Fac"], b.math("MINIMUM", b.math("MULTIPLY", edge, 4.0),
                                                                               1.0)), cover.outputs[0])
    mix = b.new("ShaderNodeMixShader")
    b.L.new(mask, mix.inputs["Fac"])
    b.L.new(b.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    b.L.new(p.outputs[0], mix.inputs[2])
    b.L.new(mix.outputs[0], m.node_tree.nodes["Material Output"].inputs["Surface"])
    foam.data.materials.append(m)
    for f in range(sc.frame_start - 1, sc.frame_end + 2):
        age = f / fps - t0
        r = foam_radius * min(1.0, max(age, 0.0) / 1.2) ** 0.5 if age > 0 else 1e-3
        foam.scale = (r, r, 1)
        cover.outputs[0].default_value = 0.45 + 0.4 * min(1.0, max(age, 0.0) / 6.0) if age > 0 else 2.0
        foam.keyframe_insert("scale", frame=f)
        cover.outputs[0].keyframe_insert("default_value", frame=f)
    return drops, mist, foam


# ----------------------------------------------------------------------------------------------- 5. smoke, steam
def plume(collection, base, *, height=6.0, b0=0.15, alpha=0.1, rise=1.5, wind=(0.0, 0.0), density=4.0,
          kind="steam", seed=11, name="fx_plume"):
    """A cheap buoyant plume from `base`: radius b = b0 + 6/5 alpha z (MTT), bent downwind by wind / rise, density
    falling as (b0 / b)^2 (the flux spread over a wider section), turbulence from 4D noise advected upward at `rise`
    m/s. kind "steam" scatters white; "smoke" absorbs (grey-brown). No simulation, no cache."""
    sc = bpy.context.scene
    bend = (wind[0] / rise, wind[1] / rise)
    top = plume_radius(height, b0, alpha) * 2.2
    lo = (base[0] - top + min(0, bend[0] * height), base[1] - top + min(0, bend[1] * height), base[2])
    hi = (base[0] + top + max(0, bend[0] * height), base[1] + top + max(0, bend[1] * height), base[2] + height)
    ob = _box(collection, name, lo, hi)
    col, absn = ((0.95, 0.95, 0.95), (0, 0, 0)) if kind == "steam" else ((0.25, 0.24, 0.22), (0.6, 0.62, 0.65))
    m, v = _volume_material(name, col, absn, anisotropy=0.3)
    b = _Nodes(m.node_tree)
    co = b.new("ShaderNodeTexCoord").outputs["Object"]
    x, y, z = b.xyz(co)
    zr = b.math("MAXIMUM", b.math("SUBTRACT", z, base[2]), 0.0)
    bz = b.math("ADD", b0, b.math("MULTIPLY", zr, 1.2 * alpha))
    dx = b.math("SUBTRACT", x, b.math("ADD", base[0], b.math("MULTIPLY", zr, bend[0])))
    dy = b.math("SUBTRACT", y, b.math("ADD", base[1], b.math("MULTIPLY", zr, bend[1])))
    rr = b.math("DIVIDE", b.math("ADD", b.math("MULTIPLY", dx, dx), b.math("MULTIPLY", dy, dy)), b.math("MULTIPLY", bz,
                                                                                                         bz))
    prof = b.math("MULTIPLY", b.math("EXPONENT", b.math("MULTIPLY", rr, -1.0)),
                  b.math("POWER", b.math("DIVIDE", b0, bz), 2.0))
    t = b.clock(sc)
    adv = b.vec("SUBTRACT", co, b.combine(0.0, 0.0, b.math("MULTIPLY", t, rise)))
    noise = b.new("ShaderNodeTexNoise", noise_dimensions="4D")
    noise.inputs["Scale"].default_value = 1.2 / max(b0, 0.05)
    noise.inputs["Detail"].default_value = 6.0
    b.L.new(adv, noise.inputs["Vector"])
    b.L.new(b.math("ADD", b.math("MULTIPLY", t, 0.25), seed * 4.3), noise.inputs["W"])
    turb = b.math("MAXIMUM", b.math("MULTIPLY", b.math("SUBTRACT", noise.outputs["Fac"], 0.35), 3.0), 0.0)
    fade = b.math("SUBTRACT", 1.0, b.math("POWER", b.math("DIVIDE", zr, height), 3.0))
    b.L.new(b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", prof, turb), fade), density), v.inputs["Density"])
    ob.data.materials.append(m)
    return ob


def smoke_sim(collection, origin, cache_dir, *, size=2.0, res=48, temperature=1.5, seed=12):
    """A small Mantaflow gas bake (domain `size` m, `res` voxels on the long side) from a sphere at origin, cached to
    cache_dir (put it in the film folder). Bakes now, over the scene's frames; returns (domain, seconds baked)."""
    import time
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_uv_sphere_add(radius=size * 0.06, location=(origin[0], origin[1], origin[2] + size * 0.08))
    em = bpy.context.active_object
    em.name = "fx_smoke_emitter"
    em.modifiers.new("fluid", "FLUID").fluid_type = "FLOW"
    fl = em.modifiers["fluid"].flow_settings
    fl.flow_type, fl.flow_behavior, fl.temperature = "SMOKE", "INFLOW", temperature
    em.hide_render = True
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(origin[0], origin[1], origin[2] + size * 0.75))
    dom = bpy.context.active_object
    dom.name = "fx_smoke_domain"
    dom.scale = (size * 0.5, size * 0.5, size * 1.5)
    dom.modifiers.new("fluid", "FLUID").fluid_type = "DOMAIN"
    ds = dom.modifiers["fluid"].domain_settings
    ds.domain_type, ds.resolution_max = "GAS", int(res)
    ds.cache_directory = cache_dir
    ds.cache_type = "ALL"
    ds.cache_frame_start, ds.cache_frame_end = sc.frame_start, sc.frame_end
    if hasattr(ds, "noise_seed"):
        ds.noise_seed = seed
    m, v = _volume_material("fx_smoke_sim", (0.3, 0.3, 0.3), (0.5, 0.5, 0.55), anisotropy=0.2)
    v.inputs["Density"].default_value = 5.0
    dom.data.materials.append(m)
    for o in (em, dom):
        for c in list(o.users_collection):
            if c is not collection:
                c.objects.unlink(o)
        if collection not in o.users_collection:
            collection.objects.link(o)
    t = time.time()
    with bpy.context.temp_override(object=dom, active_object=dom, selected_objects=[dom]):
        bpy.ops.fluid.bake_all()
    return dom, round(time.time() - t, 1)
