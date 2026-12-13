"""Scattering as Geometry Nodes INSTANCES (references/3d-engines.md, "Rocks, scatter, terrain").

The points are drawn in numpy (vectorised: a million candidates in about a second) and handed to Blender as ONE
point mesh whose Geometry Nodes modifier instances a collection of variants on them -- no Python object per rock.

`points(bbox, density, seed, camera=, zfn=, weight=, keep=)` draws a power-law population (cumulative N(>D) =
density * D^-alpha per m^2, D in metres) cell by cell. With a camera nothing is drawn behind it or outside the frame
(plus `margin`, for shadows cast into it), and at each point the smallest size drawn is the one still `min_px` pixels
across there -- so the count follows what the frame can show, not the area. `weight` multiplies the density (build
it from `near` (around sites), `along` (chains), `steeper` (slopes above a threshold)); `keep` is an exclusion mask.
With `zfn` each rock is tilted onto the ground's plane under its footprint (so its soil skirt lies along the slope,
not across it), sunk by the deepest dip below that plane (so nothing floats), and left out above `max_slope`.
`instance(name, pts, collection)` makes the point mesh and its modifier. Deterministic for a seed."""
import math

import numpy as np

from .rocks import power_law


class Camera:
    """A pinhole camera in Blender's convention (looks down its local -Z, +Y up). R: world-from-camera rotation."""

    def __init__(self, pos, R, hfov, width, height):
        self.pos, self.R = np.asarray(pos, float), np.asarray(R, float)
        self.w, self.h, self.hfov = width, height, hfov
        self.f = width / (2 * math.tan(hfov / 2))              # focal length in pixels

    @classmethod
    def look(cls, pos, target, hfov, width, height):
        fwd = np.asarray(target, float) - np.asarray(pos, float)
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, [0, 0, 1.0])
        right /= np.linalg.norm(right)
        return cls(pos, np.stack([right, np.cross(right, fwd), -fwd], 1), hfov, width, height)

    @classmethod
    def from_bpy(cls, cam, scene):
        r = scene.render
        w, h = r.resolution_x * r.resolution_percentage // 100, r.resolution_y * r.resolution_percentage // 100
        m = cam.matrix_world
        return cls(tuple(m.translation), [list(row) for row in m.to_3x3().normalized()], cam.data.angle_x, w, h)

    def project(self, x, y, z):
        """(u, v) pixel coordinates (v down) and depth along the view axis of world points."""
        P = np.stack([np.asarray(x, float), np.asarray(y, float), np.asarray(z, float)], -1) - self.pos
        c = P @ self.R
        d = -c[..., 2]
        dd = np.where(d > 1e-9, d, 1e-9)
        return self.w / 2 + self.f * c[..., 0] / dd, self.h / 2 - self.f * c[..., 1] / dd, d

    def visible(self, x, y, z, margin=0.15):
        u, v, d = self.project(x, y, z)
        return (d > 0) & (np.abs(u - self.w / 2) <= self.w / 2 * (1 + margin)) & \
            (np.abs(v - self.h / 2) <= self.h / 2 * (1 + margin))


def near(x, y, sites, radius, gain):
    """1 + gain * sum of Gaussian bumps of `radius` m around sites (n, 2): clusters."""
    s = np.asarray(sites, float).reshape(-1, 2)
    assert len(s) <= 5000, "near() is for a few thousand sites at most"
    acc = np.zeros(np.shape(x))
    for sx, sy in s:
        acc += np.exp(-((x - sx) ** 2 + (y - sy) ** 2) / radius ** 2)
    return 1 + gain * acc


def along(x, y, line, width, gain):
    """1 + gain inside a band of `width` m around a polyline (n, 2): rock chains, a talus line, a rim."""
    p = np.asarray(line, float)
    dmin = np.full(np.shape(x), np.inf)
    for a, b in zip(p[:-1], p[1:]):
        ab = b - a
        t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / max(ab @ ab, 1e-12), 0, 1)
        dmin = np.minimum(dmin, np.hypot(x - a[0] - t * ab[0], y - a[1] - t * ab[1]))
    return 1 + gain * np.exp(-(dmin / width) ** 2)


def slope_deg(zfn, x, y, h=1.0):
    gx = (zfn(x + h, y) - zfn(x - h, y)) / (2 * h)
    gy = (zfn(x, y + h) - zfn(x, y - h)) / (2 * h)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def steeper(slope, threshold, gain, soft=5.0):
    """1 + gain where the slope (deg) passes threshold (a smooth step `soft` deg wide): talus on steep ground."""
    t = np.clip((np.asarray(slope) - threshold) / soft + 0.5, 0, 1)
    return 1 + gain * t * t * (3 - 2 * t)


def points(bbox, density, seed, camera=None, zfn=None, weight=None, keep=None, dmin=0.05, dmax=4.0, alpha=2.5,
           min_px=1.5, cell=2.0, margin=0.15, nvar=1, tilt_deg=4.0, max_slope=35.0, max_n=2_000_000):
    """A deterministic population over bbox (x0, y0, x1, y1). Returns dict of arrays x y z D rot (n, 3: x-tilt,
    y-tilt, yaw radians) variant. Refuses (AssertionError) a draw over max_n rather than hang Blender."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = bbox
    gx, gy = np.meshgrid(np.arange(x0 + cell / 2, x1, cell), np.arange(y0 + cell / 2, y1, cell))
    gx, gy = gx.ravel(), gy.ravel()
    gz = zfn(gx, gy) if zfn else np.zeros_like(gx)
    lo = np.full(gx.shape, float(dmin))
    if camera is not None:
        # a cell counts if its centre or a corner is in frame (+margin); its smallest size is set at its FARTHEST
        # depth, so every rock drawn in it is at least min_px across wherever it lands; points are culled again below
        _, _, d = camera.project(gx, gy, gz)
        h = cell / 2
        vis = np.logical_or.reduce([camera.visible(gx + a, gy + b, gz, margin)
                                    for a, b in ((0, 0), (-h, -h), (-h, h), (h, -h), (h, h))]) & (d > -cell)
        d = np.maximum(d, 0)
        lo = np.where(vis, np.maximum(dmin, min_px * (d + cell) / camera.f), np.inf)
    w = np.ones_like(gx) if weight is None else np.broadcast_to(weight(gx, gy), gx.shape)
    lam = density * w * np.where(lo < dmax, np.minimum(lo, dmax) ** -alpha - dmax ** -alpha, 0.0) * cell * cell
    n = rng.poisson(lam)
    total = int(n.sum())
    assert total <= max_n, "scatter would draw %d instances (max_n %d): raise dmin/min_px or lower density" % (
        total, max_n)
    idx = np.repeat(np.arange(gx.size), n)
    x = gx[idx] + rng.uniform(-cell / 2, cell / 2, total)
    y = gy[idx] + rng.uniform(-cell / 2, cell / 2, total)
    D = power_law(total, lo[idx], dmax, alpha, rng)
    rot = np.stack([np.radians(rng.normal(0, tilt_deg, total)), np.radians(rng.normal(0, tilt_deg, total)),
                    rng.uniform(0, 2 * np.pi, total)], 1)
    var = rng.integers(0, nvar, total)
    ok = np.ones(total, bool) if keep is None else np.asarray(keep(x, y), bool)
    if camera is not None:
        ok &= camera.visible(x, y, zfn(x, y) if zfn else np.zeros_like(x), margin)
    x, y, D, rot, var = x[ok], y[ok], D[ok], rot[ok], var[ok]
    z = np.zeros_like(x)
    if zfn:   # rest on the ground's plane under the footprint and skirt (0.7 D), sunk by its worst bump below it
        a = np.arange(6) * np.pi / 3
        dx, dy = [0.7 * D * math.cos(t) for t in a], [0.7 * D * math.sin(t) for t in a]
        zc = zfn(x, y)
        ring = np.stack([zfn(x + u, y + v) for u, v in zip(dx, dy)])
        gx = (ring[0] - ring[3]) / (1.4 * D)
        gy = ((ring[1] + ring[2]) - (ring[4] + ring[5])) / (2 * 1.4 * D * math.sin(np.pi / 3))
        ok = np.degrees(np.arctan(np.hypot(gx, gy))) <= max_slope   # no boulder rests on a cliff
        resid = ring - (zc + gx * np.stack(dx) + gy * np.stack(dy))
        z = zc + np.minimum(resid.min(0), 0)
        c, s_ = np.cos(rot[:, 2]), np.sin(rot[:, 2])                # the slope in the rock's own (pre-yaw) frame
        g1, g2 = c * gx + s_ * gy, -s_ * gx + c * gy
        rot[:, 0] += np.arcsin(g2 / np.sqrt(1 + g1 ** 2 + g2 ** 2))
        rot[:, 1] += np.arctan(-g1)
        x, y, z, D, rot, var = x[ok], y[ok], z[ok], D[ok], rot[ok], var[ok]
    return dict(x=x, y=y, z=z, D=D, rot=rot, variant=var)


# ------------------------------------------------------------------ Blender side
def instance(name, pts, collection):
    """One point mesh carrying rot / scale / variant attributes, and a Geometry Nodes modifier that instances
    `collection`'s children on it (variant picks the child). Returns the object."""
    import bpy
    n = len(pts["x"])
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set("co", np.stack([pts["x"], pts["y"], pts["z"]], 1).astype(np.float32).ravel())
    me.attributes.new("rot", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", pts["rot"].astype(np.float32).ravel())
    me.attributes.new("scale", "FLOAT", "POINT").data.foreach_set("value", pts["D"].astype(np.float32))
    me.attributes.new("variant", "INT", "POINT").data.foreach_set("value", pts["variant"].astype(np.int32))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_scatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = collection
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = N.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True

    def attr(nm, typ):
        a = N.new("GeometryNodeInputNamedAttribute")
        a.data_type = typ
        a.inputs["Name"].default_value = nm
        return a.outputs["Attribute"]
    e2r = N.new("FunctionNodeEulerToRotation")
    L.new(attr("rot", "FLOAT_VECTOR"), e2r.inputs["Euler"])
    L.new(gi.outputs[0], iop.inputs["Points"])
    L.new(ci.outputs[0], iop.inputs["Instance"])
    L.new(attr("variant", "INT"), iop.inputs["Instance Index"])
    L.new(e2r.outputs["Rotation"], iop.inputs["Rotation"])
    L.new(attr("scale", "FLOAT"), iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs[0])
    mod = ob.modifiers.new("scatter", "NODES")
    mod.node_group = ng
    return ob
