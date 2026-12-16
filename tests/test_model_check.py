"""model_check: the measurements that told a toy or clay model from a real one, on synthetic GLBs with a known answer
(no Blender, no network): razor vs chamfered edges, a low-poly vs a dense sphere, a model in the wrong units, no
material / no texture / a texture too small for the screen, and flipped faces."""
import io
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import model_check as mc  # noqa: E402


def write_glb(path, P, F, N=None, UV=None, material="plain", tex_px=None, extra=None):
    """A one-mesh GLB: P (V,3), F (T,3), optional N, UV; material None (none), 'plain' (a flat colour) or textured
    with a tex_px square PNG."""
    blobs, views, accs = [], [], []

    def add(arr, typ, comp, target=None):
        raw = np.ascontiguousarray(arr).tobytes()
        off = sum(len(b) for b in blobs)
        blobs.append(raw + b"\0" * (-len(raw) % 4))
        views.append(dict({"buffer": 0, "byteOffset": off, "byteLength": len(raw)},
                          **({"target": target} if target else {})))
        a = {"bufferView": len(views) - 1, "componentType": comp, "count": len(arr), "type": typ}
        if typ == "VEC3" and comp == 5126:
            a.update(min=arr.min(0).tolist(), max=arr.max(0).tolist())
        accs.append(a)
        return len(accs) - 1

    at = {"POSITION": add(P.astype(np.float32), "VEC3", 5126)}
    if N is not None:
        at["NORMAL"] = add(N.astype(np.float32), "VEC3", 5126)
    if UV is not None:
        at["TEXCOORD_0"] = add(UV.astype(np.float32), "VEC2", 5126)
    prim = {"attributes": at, "indices": add(F.astype(np.uint32).ravel(), "SCALAR", 5125)}
    g = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "scene": 0, "nodes": [{"mesh": 0}],
         "meshes": [{"primitives": [prim]}], "accessors": accs, "bufferViews": views}
    if material:
        m = {"name": material, "pbrMetallicRoughness": {"baseColorFactor": [0.8, 0.8, 0.8, 1]}}
        if tex_px:
            png = io.BytesIO()
            Image.new("RGB", (tex_px, tex_px), (200, 180, 160)).save(png, "PNG")
            blobs.append(png.getvalue() + b"\0" * (-len(png.getvalue()) % 4))
            views.append({"buffer": 0, "byteOffset": sum(len(b) for b in blobs[:-1]), "byteLength": len(png.getvalue())})
            g.update(images=[{"bufferView": len(views) - 1, "mimeType": "image/png"}], textures=[{"source": 0}])
            m["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
        g["materials"] = [m]
        prim["material"] = 0
    g.update(extra or {})
    binb = b"".join(blobs)
    g["buffers"] = [{"byteLength": len(binb)}]
    js = json.dumps(g).encode()
    js += b" " * (-len(js) % 4)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb)))
        fh.write(struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(binb), b"BIN\0") + binb)
    return path


def hull_flat(points, size=1.0):
    """A convex solid from its corner points, flat-shaded (every face its own vertices and normal, as Blender exports
    a mesh with sharp edges), with a planar UV per face covering 0..1 over `size`."""
    from scipy.spatial import ConvexHull
    h = ConvexHull(points)
    P, N, UV, F = [], [], [], []
    for s, eq in zip(h.simplices, h.equations):
        a, b, c = points[s]
        if np.dot(np.cross(b - a, c - a), eq[:3]) < 0:
            s = s[[0, 2, 1]]
        n = eq[:3]
        u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        F.append(np.arange(3) + len(P))
        for p in points[s]:
            P.append(p)
            N.append(n)
            UV.append([p @ u / size + 0.5, p @ v / size + 0.5])
    return np.array(P), np.array(F), np.array(N), np.array(UV)


def cube(chamfer=0.0, s=1.0):
    a, b = s / 2 - chamfer, s / 2
    if not chamfer:
        return np.array([[x, y, z] for x in (-b, b) for y in (-b, b) for z in (-b, b)])
    pts = set()
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                for big in range(3):
                    p = [a * sx, a * sy, a * sz]
                    p[big] = b * (sx, sy, sz)[big]
                    pts.add(tuple(p))
    return np.array(sorted(pts))


def uv_sphere(seg, rings, r=0.5):
    """A smooth-shaded sphere with shared vertices (normal = position)."""
    P = [[0, r, 0]]
    for i in range(1, rings):
        th = np.pi * i / rings
        for j in range(seg):
            ph = 2 * np.pi * j / seg
            P.append([r * np.sin(th) * np.cos(ph), r * np.cos(th), r * np.sin(th) * np.sin(ph)])
    P.append([0, -r, 0])
    P = np.array(P)
    idx = lambda i, j: 1 + (i - 1) * seg + j % seg  # noqa: E731
    F = [[0, idx(1, j + 1), idx(1, j)] for j in range(seg)]
    for i in range(1, rings - 1):
        for j in range(seg):
            F += [[idx(i, j), idx(i, j + 1), idx(i + 1, j)], [idx(i, j + 1), idx(i + 1, j + 1), idx(i + 1, j)]]
    F += [[len(P) - 1, idx(rings - 1, j), idx(rings - 1, j + 1)] for j in range(seg)]
    return P, np.array(F), P / r


def check(path, **kw):
    return mc.measure(mc.read_model(str(path)), **kw)


def test_a_cube_with_no_bevel_has_razor_edges_and_a_chamfered_one_does_not(tmp_path):
    P, F, N, UV = hull_flat(cube())
    razor = check(write_glb(tmp_path / "razor.glb", P, F, N, UV, tex_px=2048))
    assert razor["razor_share"] > 0.99 and any(f.startswith("razor edges") for f in razor["findings"]), razor
    P, F, N, UV = hull_flat(cube(chamfer=0.02))
    bev = check(write_glb(tmp_path / "bevel.glb", P, F, N, UV, tex_px=2048))
    assert bev["razor_share"] == 0 and bev["subpx_bevel_share"] == 0 and bev["findings"] == [], bev
    # the same 2 cm chamfer is under a pixel when the cube is 30 px on screen: it reads razor at that size
    small = check(tmp_path / "bevel.glb", screen_px=30)
    assert small["subpx_bevel_share"] > 0.9 and any("under 1 px" in f for f in small["findings"]), small


def test_a_low_poly_sphere_shows_its_facets_and_a_dense_one_does_not(tmp_path):
    low = check(write_glb(tmp_path / "low.glb", *uv_sphere(12, 6), material="plain"))
    assert low["facet_share"] > 0.5 and any(f.startswith("faceting") for f in low["findings"]), low
    dense = check(write_glb(tmp_path / "dense.glb", *uv_sphere(128, 64), material="plain"))
    assert dense["facet_share"] == 0 and not any(f.startswith("faceting") for f in dense["findings"]), dense
    assert dense["razor_share"] == 0 and dense["open_edges"] == 0 and dense["nonmanifold_edges"] == 0


def test_a_model_in_the_wrong_units_and_proportions_is_named(tmp_path):
    P, F, N, UV = hull_flat(cube())
    P = P * [0.02, 0.03, 0.02] * 100              # a 2 x 3 x 2 cm earbud modelled with cm read as m
    r = check(write_glb(tmp_path / "bud.glb", P, F, N, UV, tex_px=2048), size=mc.parse_size("2 x 3 x 2 cm"))
    assert abs(r["scale"] - 100) < 1e-6 and any("cm read as m" in f for f in r["findings"]), r
    r = check(tmp_path / "bud.glb", size=mc.parse_size("2 x 2 x 2 m"))   # right size, wrong shape
    assert any("proportions off" in f for f in r["findings"]) and not any("unit slip" in f for f in r["findings"])
    assert not any(f.startswith("scale") for f in check(tmp_path / "bud.glb", size=mc.parse_size("200 x 300 x 200 cm"))
                   ["findings"])


def test_materials_and_texture_density(tmp_path):
    P, F, N, UV = hull_flat(cube(chamfer=0.02))
    none = check(write_glb(tmp_path / "none.glb", P, F, N, UV, material=None))
    assert any("no material" in f for f in none["findings"])
    clay = check(write_glb(tmp_path / "clay.glb", P, F, N, UV, material="plain"))
    assert any("reads as clay" in f for f in clay["findings"]), clay
    soft = check(write_glb(tmp_path / "soft.glb", P, F, N, UV, tex_px=64))      # 64 texels over a 1080 px cube
    assert soft["texel_per_px_median"] < 0.1 and any(f.startswith("texture") for f in soft["findings"]), soft
    sharp = check(tmp_path / "soft.glb", screen_px=32)                            # the same at 32 px is sharp
    assert sharp["texel_per_px_median"] > 1 and not any(f.startswith("texture") for f in sharp["findings"]), sharp


def test_flipped_faces_are_found_and_an_unreadable_file_exits_2(tmp_path, capsys):
    P, F, N, UV = hull_flat(cube(chamfer=0.02))
    big = np.argmax(np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1))
    F[big] = F[big][[0, 2, 1]]
    r = check(write_glb(tmp_path / "flip.glb", P, F, N, UV, tex_px=2048))
    assert r["flipped_faces"] == 1 and any("flipped" in f for f in r["findings"]), r
    assert mc.main([str(tmp_path / "flip.glb")]) == 0
    draco = write_glb(tmp_path / "d.glb", P, F, N, UV, extra={"extensionsUsed": ["KHR_draco_mesh_compression"]})
    (tmp_path / "junk.glb").write_bytes(b"not a model")
    assert mc.main([str(draco)]) == 2 and mc.main([str(tmp_path / "junk.glb")]) == 2
    assert "compressed" in capsys.readouterr().err
