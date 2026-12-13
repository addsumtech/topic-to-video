"""blender/kit rocks.py, scatter.py, terrain.py: the numpy parts run here without Blender; one Blender smoke test
builds a terrain, a rock library and a Geometry Nodes scatter and counts the instances."""
import math
import os
import struct
import subprocess
import sys
import zlib

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from blender.kit import rocks, scatter, terrain  # noqa: E402
from test_blender_runner import BLENDER, needs_blender  # noqa: E402


# ------------------------------------------------------------------ rocks
def test_rocks_are_deterministic():
    a, b = rocks.make("basalt", 7), rocks.make("basalt", 7)
    assert np.array_equal(a["v"], b["v"]) and np.array_equal(a["f"], b["f"])
    assert not np.array_equal(a["v"], rocks.make("basalt", 8)["v"])


@pytest.mark.parametrize("kind", sorted(rocks.TYPES))
def test_rocks_no_cone_no_spike_and_seated(kind):
    for s in range(24):
        r = rocks.make(kind, s)
        assert r["aspect"] <= rocks.MAX_ASPECT and r["top"] >= rocks.MIN_TOP, (kind, s, r["aspect"], r["top"])
        rock = r["v"][np.unique(r["f"][r["mat"] == 0])]
        assert rock[:, 2].min() < 0 < rock[:, 2].max()              # cut by the ground: it sits, it does not float
        assert max(np.ptp(rock[:, 0]), np.ptp(rock[:, 1])) <= 1.5    # unit size (widest extent 1 before the yaw)
        skirt = r["v"][np.unique(r["f"][r["mat"] == 1])]
        rim = skirt[np.hypot(skirt[:, 0], skirt[:, 1]) >= np.hypot(skirt[:, 0], skirt[:, 1]).max() * 0.999]
        assert (rim[:, 2] < 0).all()                                 # the skirt's outer edge dives under the ground
        f = r["f"][r["mat"] == 0]
        e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
        assert (np.unique(e, axis=0, return_counts=True)[1] == 2).all()   # a closed solid: no holes in the rock


def test_measure_flags_a_cone():
    t = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    base = np.stack([0.5 * np.cos(t), 0.5 * np.sin(t), np.zeros_like(t)], 1)
    cone = np.concatenate([base, [[0, 0, 0.8]], 0.05 * base + [0, 0, 0.75]])
    aspect, top = rocks.measure(cone)
    assert top < rocks.MIN_TOP


def test_power_law_slope_and_bounds():
    rng = np.random.default_rng(0)
    D = rocks.power_law(200000, 0.1, 5.0, 2.5, rng)
    assert D.min() >= 0.1 and D.max() <= 5.0
    n1, n2 = (D > 0.2).sum(), (D > 0.4).sum()
    assert abs(math.log(n1 / n2, 2) - 2.5) < 0.1


# ------------------------------------------------------------------ scatter
def _cam():
    return scatter.Camera.look((0, 0, 1.7), (50, 0, 0), math.radians(50), 960, 540)


def test_scatter_deterministic_in_front_and_above_min_px():
    cam = _cam()
    kw = dict(camera=cam, dmin=0.02, dmax=3.0, cell=1.0, nvar=8)
    a = scatter.points((-100, -100, 200, 100), 0.02, 3, **kw)
    b = scatter.points((-100, -100, 200, 100), 0.02, 3, **kw)
    assert all(np.array_equal(a[k], b[k]) for k in a) and len(a["x"]) > 500
    u, v, d = cam.project(a["x"], a["y"], a["z"])
    assert (d > 0).all()                                            # nothing behind the camera
    assert (a["D"] * cam.f / d >= 1.5 * 0.999).all()                # nothing below 1.5 px
    assert (np.abs(u - 480) <= 480 * 1.3).all()                     # nothing far outside the frame
    assert a["variant"].min() >= 0 and a["variant"].max() == 7


def test_scatter_clusters_masks_and_slopes():
    near = lambda x, y: scatter.near(x, y, [(0, 0)], 5.0, 20.0)   # noqa: E731
    p = scatter.points((-50, -50, 50, 50), 0.05, 1, weight=near, keep=lambda x, y: x > -40, dmin=0.1)
    r = np.hypot(p["x"], p["y"])
    assert (p["x"] > -40).all()
    assert (r < 5).sum() / (np.pi * 25) > 8 * (r > 30).sum() / (1e4 * 0.8 - np.pi * 900)
    w = scatter.along(np.array([0.0, 0.0]), np.array([0.0, 10.0]), [(-5, 0), (5, 0)], 1.0, 3.0)
    assert w[0] == pytest.approx(4.0) and w[1] == pytest.approx(1.0)
    assert scatter.steeper(np.array([0.0, 40.0]), 25, 4)[1] == pytest.approx(5.0)


def test_scatter_seats_every_rock_on_a_slope():
    zfn = lambda x, y: 0.4 * x + 0.1 * np.sin(y)                  # noqa: E731
    p = scatter.points((0, 0, 30, 30), 0.05, 2, zfn=zfn, dmin=0.2, tilt_deg=0)
    assert len(p["x"]) > 50
    for t in np.arange(6) * np.pi / 3:                              # the tilted footprint is never above the ground
        dx, dy = 0.7 * p["D"] * np.cos(t), 0.7 * p["D"] * np.sin(t)
        assert (p["z"] + 0.4 * dx - 0.1 * np.abs(dy) <= zfn(p["x"] + dx, p["y"] + dy) + 1e-9).all()
    a, b, c = p["rot"].T                                            # the rock's up axis is the plane's normal
    up = np.stack([np.cos(c) * np.cos(a) * np.sin(b) + np.sin(c) * np.sin(a),
                   np.sin(c) * np.cos(a) * np.sin(b) - np.cos(c) * np.sin(a), np.cos(a) * np.cos(b)], 1)
    n = np.array([-0.4, 0, 1]) / math.hypot(0.4, 1)
    assert (up @ n > math.cos(math.radians(7))).all()
    steep = scatter.points((0, 0, 30, 30), 0.05, 2, zfn=lambda x, y: 1.2 * x, dmin=0.2)
    assert len(steep["x"]) == 0                                     # 50 deg: past max_slope, no rock


def test_scatter_refuses_an_explosion():
    with pytest.raises(AssertionError, match="max_n"):
        scatter.points((0, 0, 100, 100), 1.0, 0, dmin=0.01, max_n=1000)


# ------------------------------------------------------------------ terrain: the TIFF reader
def _tiff(path, z, tile=None, comp=1, pred=1, geo=(1000.0, 5000.0, 2.0)):
    """A minimal little-endian GeoTIFF writer for the reader's tests (tiles or one strip per row block)."""
    H, W = z.shape
    dt = z.dtype
    fmt = 3 if dt.kind == "f" else (2 if dt.kind == "i" else 1)
    bw, bh = (tile, tile) if tile else (W, 8)
    blocks = []
    for bi in range(0, H, bh):
        for bj in range(0, W, bw):
            a = np.zeros((bh, bw), dt)
            part = z[bi:bi + bh, bj:bj + bw]
            a[:part.shape[0], :part.shape[1]] = part
            if not tile:
                a = a[:part.shape[0]]
            if pred == 3:
                b = a.astype(">" + dt.str[1:]).view(np.uint8).reshape(a.shape[0], bw, -1).transpose(0, 2, 1).reshape(a.shape[0], -1)
                raw = np.diff(b, axis=1, prepend=0).astype(np.uint8).tobytes()
            elif pred == 2:
                raw = np.diff(a, axis=1, prepend=0).astype(dt).tobytes()
            else:
                raw = a.tobytes()
            blocks.append(zlib.compress(raw) if comp == 8 else raw)
    tags = [(256, 4, [W]), (257, 4, [H]), (258, 3, [dt.itemsize * 8]), (259, 3, [comp]), (277, 3, [1]),
            (317, 3, [pred]), (339, 3, [fmt]), (33550, 12, [geo[2], geo[2], 0.0]),
            (33922, 12, [0.0, 0.0, 0.0, geo[0], geo[1], 0.0])]
    tags += [(322, 4, [bw]), (323, 4, [bh])] if tile else [(278, 4, [bh])]
    data_at = 8
    offs, pos = [], data_at
    for b in blocks:
        offs.append(pos)
        pos += len(b)
    tags += [(324 if tile else 273, 4, offs), (325 if tile else 279, 4, [len(b) for b in blocks])]
    tags.sort()
    ifd = pos
    extra = ifd + 2 + 12 * len(tags) + 4
    ent, tail = b"", b""
    for tag, typ, vals in tags:
        ch = {3: "H", 4: "I", 12: "d"}[typ]
        payload = struct.pack("<" + ch * len(vals), *vals)
        if len(payload) <= 4:
            ent += struct.pack("<HHI", tag, typ, len(vals)) + payload.ljust(4, b"\0")
        else:
            ent += struct.pack("<HHII", tag, typ, len(vals), extra + len(tail))
            tail += payload
    with open(path, "wb") as fh:
        fh.write(b"II" + struct.pack("<HI", 42, ifd) + b"".join(blocks) + struct.pack("<H", len(tags)) + ent +
                 b"\0\0\0\0" + tail)


@pytest.mark.parametrize("tile,comp,pred,dt", [(16, 8, 3, "f4"), (None, 1, 1, "f4"), (None, 8, 2, "i2"),
                                                (32, 1, 2, "u2")])
def test_tiff_window_matches_the_raster(tmp_path, tile, comp, pred, dt):
    rng = np.random.default_rng(0)
    z = (rng.normal(size=(70, 50)) * 100).astype(dt)
    p = str(tmp_path / "dem.tif")
    _tiff(p, z, tile, comp, pred)
    info = terrain.open_tiff(p)
    assert info["geo"] == (1000.0, 5000.0, 2.0, 2.0)
    w = terrain.read_window(info, 13, 7, 61, 44)
    assert np.array_equal(w, z[13:61, 7:44].astype(np.float64))
    zz, x0, y0, d = terrain.window(info, 1000 + 25 * 2, 5000 - 30 * 2, 10)
    assert d == 2.0 and x0 == 1000 + (int((50 - 10) / 2) + 0.5) * 2


def test_lzw_strips_written_by_pillow(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    z = np.round(np.random.default_rng(1).normal(size=(40, 33)) * 3, 1).astype(np.float32)
    p = str(tmp_path / "lzw.tif")
    Image.fromarray(np.tile(z, (1, 1))).save(p, compression="tiff_lzw")
    info = terrain.open_tiff(p)
    assert info["levels"][0]["comp"] == 5 and info["geo"] is None
    assert np.array_equal(terrain.read_window(info, 0, 0, 40, 33), z.astype(np.float64))


# ------------------------------------------------------------------ terrain: heights
def test_cubic_has_no_crease_at_grid_nodes():
    z = np.random.default_rng(2).normal(size=(12, 12))
    c = np.full(2, 5.0)
    e = 1e-4
    for node in (4.0, 6.0):
        left = (terrain.cubic(z, c[:1], [node]) - terrain.cubic(z, c[:1], [node - e])) / e
        right = (terrain.cubic(z, c[:1], [node + e]) - terrain.cubic(z, c[:1], [node])) / e
        assert abs(left - right)[0] < 1e-2                         # C1: the slope does not jump (bilinear's does)
    assert terrain.cubic(z, [3.0], [7.0])[0] == pytest.approx(z[3, 7])


def test_roughness_recovers_the_hurst_exponent_and_calibration_matches():
    for H in (0.5, 0.8):
        f = terrain.calibrated(512, 1.0, H, 2.0, 1.0, 2.0, 512.0, 4).astype(np.float64)
        R = terrain.roughness(f, 1.0)
        assert abs(R["H"] - H) < 0.15, (H, R)
    full = terrain.calibrated(512, 0.25, 0.7, 0.3, 1.0, 0.5, 128.0, 5).astype(np.float64)
    assert terrain.roughness(full, 0.25)["sig"][2] == pytest.approx(0.3, rel=0.12)   # lag 4 cells = 1 m = d


def test_terrain_matches_data_inside_and_has_no_edge_outside():
    rng = np.random.default_rng(3)
    z = np.cumsum(np.cumsum(rng.normal(size=(80, 80)), 0), 1) * 0.05 + 300
    T = terrain.Terrain(z, 1000.0, 2000.0, 1.0, seed=1, pad=16, fine_cell=0.1, fine_extent=60, fine_center=(1040, 1960))
    assert T(1040.0, 1960.0, cell=2.0) == pytest.approx(z[40, 40], abs=1e-6)
    x = np.linspace(1050, 1200, 3001)                               # walk out of the window to the east
    h = T(x, np.full_like(x, 1960.0), cell=2.0)
    assert np.abs(np.diff(h)).max() < 0.5                           # no step anywhere: the edge does not show
    fine = T(x[:200] - 30, np.full(200, 1960.0), 0.0) - T(x[:200] - 30, np.full(200, 1960.0), 2.0)
    assert 0 < np.std(fine) < T.rough["s"] * 2                      # relief below the data, at the data's scale


def test_craters_bowl_rim_and_freshness():
    rng = np.random.default_rng(0)
    fresh = terrain.crater_layer((0, 0, 100, 100), 0.5, (np.array([40.0]), np.array([50.0]), np.array([50.0]), np.array([1.0])), rng)[0]
    old = terrain.crater_layer((0, 0, 100, 100), 0.5, (np.array([40.0]), np.array([50.0]), np.array([50.0]), np.array([0.0])), rng)[0]
    assert fresh[100, 100] < old[100, 100] < 0                      # a bowl, deeper when fresh
    assert fresh[100, 140] > 0 and abs(fresh[0, 0]) < 1e-9          # a raised rim at r = D/2, nothing far away
    D, cx, cy, f = terrain.crater_sites((0, 0, 2000, 2000), 5, 200, np.random.default_rng(1))
    assert (np.diff(D) <= 0).all() and len(D) > 100 and 0 <= f.min() and f.max() <= 1


def test_fan_grid_and_sphere():
    T = terrain.Terrain(np.zeros((100, 100)) + 10, 0.0, 99.0, 1.0)
    cam = scatter.Camera.look((50, 50, 11.7), (90, 50, 10), math.radians(50), 960, 540)
    X, Y, cell = terrain.fan(T, cam, 400, px=4)
    r = np.hypot(X - 50, Y - 50)[:, 0]
    assert (np.diff(r) > 0).all() and r[-1] >= 400 and cell.min() >= 0.03 - 1e-9 and cell.max() <= 2.0 + 1e-9
    u, v, d = cam.project(X[-1], Y[-1], np.full(X.shape[1], 10.0))
    assert u.min() < 0 and u.max() > 960                            # the far row spans the whole frame
    assert terrain.grid_faces(3, 4).shape == (12, 3)
    x, y, z = terrain.to_sphere(np.array([1000.0]), np.array([0.0]), np.array([0.0]), 6.371e6)
    assert z[0] == pytest.approx(-1000.0 ** 2 / (2 * 6.371e6), rel=1e-3)


# ------------------------------------------------------------------ Blender smoke
SMOKE = r'''
import sys, math, bpy, numpy as np
sys.path.insert(0, %r)
from blender.kit import rocks, scatter, terrain
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 320, 180, 100
z = np.cumsum(np.random.default_rng(0).normal(size=(60, 60)), 0) * 0.05
T = terrain.Terrain(z, 0.0, 59.0, 1.0, pad=8)
bpy.ops.object.camera_add(location=(10, 30, T(10.0, 30.0) + 1.7))
cam_ob = bpy.context.active_object
sc.camera = cam_ob
cam = scatter.Camera.look(tuple(cam_ob.location), (50, 30, float(T(50.0, 30.0))), cam_ob.data.angle_x, 320, 180)
from mathutils import Matrix
cam_ob.matrix_world = Matrix([list(cam.R[0]) + [cam.pos[0]], list(cam.R[1]) + [cam.pos[1]], list(cam.R[2]) + [cam.pos[2]], [0, 0, 0, 1]])
bpy.context.view_layer.update()
cam = scatter.Camera.from_bpy(cam_ob, sc)
ground = terrain.build("ground", T, cam, 120, px=6)
assert len(ground.data.polygons) > 1000
lib = rocks.library("granite", 4, seed=1)
assert len(lib.objects) == 4 and all(len(o.data.polygons) > 1000 for o in lib.objects)
pts = scatter.points((0, 0, 60, 60), 0.05, 1, camera=cam, zfn=T, dmin=0.1, nvar=4)
ob = scatter.instance("rocks", pts, lib)
dg = bpy.context.evaluated_depsgraph_get()
n = sum(1 for i in dg.object_instances if i.is_instance and i.parent and i.parent.name == "rocks")
assert n == len(pts["x"]) > 10, (n, len(pts["x"]))
print("GROUND-OK", n)
''' % ROOT


@needs_blender
def test_blender_terrain_rocks_scatter_smoke(tmp_path):
    f = tmp_path / "t.py"
    f.write_text(SMOKE)
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "GROUND-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-3000:]
