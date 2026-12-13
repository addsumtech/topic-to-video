"""Irregular rocks that SIT on the ground (references/3d-engines.md, "Rocks, scatter, terrain").

Why: the astra trial's rocks were cut icospheres buried 25-55 % of their height; where the cuts met near the top the
part left above ground was a pyramid, and a low sun drew each one as a CONE with a needle shadow. Here each clast is a
lumpy ellipsoid cut by fracture planes (one of them its bottom face, the face it rests on), lightly displaced and
smoothed at the edges, then buried only 5-30 % so the ground cuts it near its widest section, and a soil skirt meets
it. Every candidate is measured and redrawn if it would read as a cone or a spike (`measure`): visible height <= 0.9
of its narrow width, and its top fifth still >= 0.35 of that width.

`make(kind, seed)` -> dict(v, f, mat) in units where the widest horizontal extent is 1 and z = 0 is the ground
(material 0 = rock, 1 = soil skirt); `power_law` draws sizes; `to_object` / `library` need bpy, nothing else does.
Deterministic: the same (kind, seed) gives the same mesh on any machine."""
import functools
import math
import zlib

import numpy as np

# b, c: the horizontal and vertical axes relative to the long one; cuts: how many fracture planes; depth: their
# distance from the centre (unit sphere, smaller = a deeper cut); vert: the share of cuts that are near-vertical
# joints; lump: low-frequency radial lumpiness; noise: small-scale displacement; smooth: edge-rounding passes (the
# bevel: 1 = a slight one, many = weathered); bury: share of the height under the ground; skirt: soil ramp height /
# visible height.
TYPES = {
    "breccia":   dict(b=(0.65, 0.95), c=(0.50, 0.80), cuts=(8, 13), depth=(0.35, 0.75), vert=0.3, lump=0.12,
                      noise=0.008, smooth=1, bury=(0.06, 0.20), skirt=0.04),
    "basalt":    dict(b=(0.60, 0.90), c=(0.45, 0.70), cuts=(6, 9), depth=(0.40, 0.75), vert=0.7, lump=0.05,
                      noise=0.005, smooth=1, bury=(0.08, 0.22), skirt=0.04),
    "granite":   dict(b=(0.65, 0.95), c=(0.55, 0.85), cuts=(3, 6), depth=(0.50, 0.80), vert=0.7, lump=0.08,
                      noise=0.008, smooth=10, bury=(0.05, 0.18), skirt=0.03),
    "sandstone": dict(b=(0.60, 0.90), c=(0.25, 0.40), cuts=(4, 7), depth=(0.50, 0.85), vert=0.8, lump=0.04,
                      noise=0.005, smooth=3, bury=(0.10, 0.25), skirt=0.05),
}
MAX_ASPECT, MIN_TOP = 0.9, 0.35


def power_law(n, dmin, dmax, alpha, rng):
    """n sizes in [dmin, dmax] with cumulative N(>D) ~ D^-alpha (boulder fields: alpha 2-3.5). dmin may be an array
    (one lower bound per draw, e.g. the smallest size still >= 1.5 px at that point)."""
    lo = np.asarray(dmin, float) ** -alpha
    assert np.all(np.asarray(dmin) < dmax) and alpha > 0, "need dmin < dmax and alpha > 0"
    return (lo - rng.random(n) * (lo - dmax ** -alpha)) ** (-1.0 / alpha)


@functools.lru_cache(maxsize=4)
def _icosphere(sub):
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    vs = [np.array(p, float) / np.linalg.norm(p) for p in v]
    for _ in range(sub):
        mid, nf = {}, []

        def m(i, j):
            k = (min(i, j), max(i, j))
            if k not in mid:
                p = vs[i] + vs[j]
                vs.append(p / np.linalg.norm(p))
                mid[k] = len(vs) - 1
            return mid[k]
        for a, b, c in f:
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        f = nf
    return np.array(vs), np.array(f, np.int32)


def _normals(v, f):
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    n = np.zeros_like(v)
    for k in range(3):
        np.add.at(n, f[:, k], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _smooth(v, f, passes, lam=0.25):
    """Laplacian passes: a flat facet stays flat (its neighbours are coplanar), an edge rounds -- the bevel."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    e = np.unique(np.sort(e, axis=1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(v))[:, None]
    for _ in range(passes):
        s = np.zeros_like(v)
        np.add.at(s, e[:, 0], v[e[:, 1]])
        np.add.at(s, e[:, 1], v[e[:, 0]])
        v = v + lam * (s / deg - v)
    return v


def _waves(p, rng, n, kmin, kmax):
    k = rng.normal(size=(n, 3))
    k *= (rng.uniform(kmin, kmax, n) / np.linalg.norm(k, axis=1))[:, None]
    ph = rng.uniform(0, 2 * np.pi, n)
    return (np.sin(p @ k.T + ph) / np.linalg.norm(k, axis=1)).sum(1) * kmin / math.sqrt(n)


def measure(v):
    """(aspect, top) of a rock in ground units (z = 0 the ground): visible height over its narrow horizontal width,
    and the narrow width of its top fifth over the same. A cone has top ~0.2, a spike aspect > 1."""
    ext = lambda q: min(np.ptp(q[:, 0]), np.ptp(q[:, 1]))  # noqa: E731  (in the rock's own axes: no yaw yet)
    hv = v[:, 2].max()
    top = v[v[:, 2] >= 0.8 * hv]
    return hv / ext(v), (ext(top) if len(top) > 2 else 0.0) / ext(v)


def _skirt(v, hs, bins=48):
    """Soil rings from just inside the rock's ground section out to 1.35x its radius, the outer ring a little under
    the ground so the skirt blends into whatever surface the rock is set on."""
    hv = v[:, 2].max()
    band = v[np.abs(v[:, 2]) < 0.12 * hv]
    th = np.arctan2(band[:, 1], band[:, 0])
    r = np.hypot(band[:, 0], band[:, 1])
    b = ((th + np.pi) / (2 * np.pi) * bins).astype(int) % bins
    rho = np.full(bins, np.nan)
    for k in range(bins):
        if np.any(b == k):
            rho[k] = r[b == k].max()
    ok = ~np.isnan(rho)
    assert ok.sum() >= bins // 4, "the rock has no ground section to put a skirt on"
    idx = np.arange(bins)
    rho = np.interp(idx, idx[ok], rho[ok], period=bins)
    rho = (np.roll(rho, 1) + rho + np.roll(rho, -1)) / 3
    w = rho.mean()
    a = -np.pi + (idx + 0.5) * 2 * np.pi / bins
    rings = [(0.7 * rho, -0.05 * hv), (rho + 0.01 * w, hs), (rho + 0.08 * w, 0.4 * hs), (rho + 0.20 * w, 0.1 * hs),
             (rho + 0.35 * w, -0.004)]
    sv = np.concatenate([np.stack([rr * np.cos(a), rr * np.sin(a), np.full(bins, z)], 1) for rr, z in rings])
    sf = []
    for i in range(len(rings) - 1):
        for k in range(bins):
            p, q = i * bins + k, i * bins + (k + 1) % bins
            sf += [(p, q, q + bins), (p, q + bins, p + bins)]
    return sv, np.array(sf, np.int32)


def make(kind="breccia", seed=0, sub=4):
    """One rock of `kind` (TYPES). Returns dict(v, f, mat, aspect, top): widest extent 1, z = 0 the ground."""
    P = TYPES[kind]
    rng = np.random.default_rng([seed, zlib.crc32(kind.encode())])
    V0, F = _icosphere(sub)
    for _ in range(64):
        v = V0 * (1 + P["lump"] * _waves(V0, rng, 6, 1.5, 3.0))[:, None]
        planes = []
        for _c in range(rng.integers(P["cuts"][0], P["cuts"][1] + 1)):
            n = rng.normal(size=3)
            if rng.random() < P["vert"]:
                n[2] *= 0.25                                   # a near-vertical joint face
            planes.append((n / np.linalg.norm(n), rng.uniform(*P["depth"])))
        tilt, az = math.radians(rng.uniform(0, 10)), rng.uniform(0, 2 * np.pi)
        planes.append((np.array([math.sin(tilt) * math.cos(az), math.sin(tilt) * math.sin(az), -math.cos(tilt)]),
                       rng.uniform(0.55, 0.8)))               # the face it rests on
        for _p in range(3):
            for n, d in planes:
                v = v - np.clip(v @ n - d, 0, None)[:, None] * n
        v = v * np.array([1.0, rng.uniform(*P["b"]), rng.uniform(*P["c"])])
        v = v + (P["noise"] * _waves(v, rng, 10, 12.0, 40.0))[:, None] * _normals(v, F)
        v = _smooth(v, F, P["smooth"])
        v[:, :2] -= (v[:, :2].max(0) + v[:, :2].min(0)) / 2
        v /= max(np.ptp(v[:, 0]), np.ptp(v[:, 1]))
        z0, z1 = v[:, 2].min(), v[:, 2].max()
        v[:, 2] -= z0 + rng.uniform(*P["bury"]) * (z1 - z0)
        aspect, top = measure(v)
        if aspect <= MAX_ASPECT and top >= MIN_TOP:
            break
    else:
        raise AssertionError("%s seed %d: no draw in 64 passed the cone/spike bounds" % (kind, seed))
    sv, sf = _skirt(v, P["skirt"] * v[:, 2].max())
    yaw = rng.uniform(0, 2 * np.pi)
    c, s = math.cos(yaw), math.sin(yaw)
    allv = np.concatenate([v, sv]) @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    return dict(v=allv, f=np.concatenate([F, sf + len(v)]), mat=np.r_[np.zeros(len(F), int), np.ones(len(sf), int)],
                aspect=aspect, top=top)


# ------------------------------------------------------------------ Blender side
def to_object(name, rock, materials=(), sharp_deg=35.0, collection=None):
    """A mesh object at the origin from make(); materials = (rock, soil). Edges sharper than sharp_deg stay crisp."""
    import bpy
    me = bpy.data.meshes.new(name)
    v, f = rock["v"], rock["f"]
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.astype(np.float32).ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.astype(np.int32).ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(0, f.size, 3, dtype=np.int32))
    me.polygons.foreach_set("material_index", rock["mat"].astype(np.int32))
    me.update()
    me.validate()
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(sharp_deg))
    for m in materials:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def library(kind, n, seed=0, materials=(), name=None):
    """n variants of `kind` in a collection NOT linked to the scene (for scatter.instance): objects rock_000..."""
    import bpy
    col = bpy.data.collections.new(name or "rocks_%s" % kind)
    for i in range(n):
        to_object("%s_%03d" % (col.name, i), make(kind, seed * 1000 + i), materials, collection=col)
    return col
