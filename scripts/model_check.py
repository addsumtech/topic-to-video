#!/usr/bin/env python3
"""model_check — measures a 3D model for what makes a built object read as a toy or as clay, for its builder to read.

    python3 scripts/model_check.py <model.glb|.gltf|.blend> [--size "W x H x D m"] [--screen-px N]

--size       the real object's size (m, cm or mm; W x H x D along glTF x, y, z = Blender x, z, y): the model's box is
             compared with it.
--screen-px  how many pixels the model's largest dimension spans on screen in the shot (default 1080: a hero that
             fills a 1080p frame's height). Faceting, sub-pixel bevels and texture density are judged at that size.

It prints numbers and FINDING lines; it is not a gate (exit 0 whatever it finds, 2 when the file cannot be read).
A .blend is exported to a temporary GLB by Blender first (modifiers applied), so it is measured as it will render.
Draco / meshopt-compressed GLBs are not read: fetch the uncompressed file (Smithsonian lists one per package).

What it measures, each against a threshold whose cause is written beside it (THRESHOLDS below):
  scale       the bounding box against --size: wrong units (a 4 m earbud, a model in cm read as m) or proportions;
  razor edges hard edges (dihedral > 30 deg) with split normals and no bevel/chamfer strip beside them, and bevels
              narrower than a pixel at --screen-px: a real manufactured edge is rounded and catches a highlight;
  faceting    smooth-shaded curved surfaces whose polygon outline departs from the curve by more than 1 px;
  materials   faces with no material, no texture map on any material, one flat material over many parts (clay);
  texture     texels per on-screen pixel at --screen-px (a texture drawn past its own pixels reads soft);
  topology    non-manifold edges, inconsistent winding, faces whose winding opposes their normals (flipped),
              degenerate faces, loose vertices, points/lines.
Known limit: a thin plate's narrow side face counts as a bevel strip, so a razor-edged thin plate is under-reported.

WHY. The astra trial's (2026-12-13) aircraft read as a toy (hand-built, low detail, wrong proportions) and the MRI
baseline's knee coil, modelled from one photo, read as an untextured clay block; nothing measured either before a
reviewer saw it.
"""
import argparse
import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile

import numpy as np

# THRESHOLDS — each from the cause it guards against.
HARD_DEG = 30.0        # Blender's auto-smooth default: an edge turning more than this is a designed edge, not a curve
SPLIT_DEG = 1.0        # two corner normals further apart than this are a shading split (exporters copy them exactly)
NARROW = 0.05          # a region narrower than 5 % of the model's size beside a hard edge is its bevel/chamfer strip:
                       # a product's edge break is a few mm on a 10-30 cm part; anything wider is a face of the form
RAZOR_SHARE = 0.10     # a manufactured part has every visible edge broken; 10 % of hard-edge length is left for
                       # edges meant sharp (blades, seams where parts meet)
FACET_PX = 1.0         # the screen-space error budget of real-time LOD (Nanite keeps a cluster's error under a pixel):
                       # an outline further than 1 px from the true curve shows its polygon
FACET_SHARE = 0.05     # the share of curved-surface edge length allowed past FACET_PX before it reads low-poly
SCALE_TOL = 0.10       # a declared size is given to ~2 significant figures (rounding <= 5 %): past 10 % it is wrong
FLAT_SHARE = 0.50      # one untextured material over half the surface and 3+ separate parts is the clay look
TEXEL_PER_PX = 1.0     # under one texel per screen pixel the texture is magnified: it reads soft
PX_DEFAULT = 1080

_COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
_UNITS = {"m": 1.0, "cm": 0.01, "mm": 0.001}
_UNIT_SLIPS = [(100, "cm read as m"), (1000, "mm read as m"), (39.37, "inches read as m"), (3.281, "feet read as m"),
               (0.01, "m read as cm"), (0.001, "m read as mm"), (0.0254, "m read as inches")]


class Unreadable(Exception):
    pass


# ---- glTF reading ----------------------------------------------------------------------------------------------

def _load(path):
    """(gltf json, [buffer bytes], base dir)."""
    data = open(path, "rb").read()
    base = os.path.dirname(os.path.abspath(path))
    if data[:4] == b"glTF":
        bufs, off, g = [], 12, None
        while off + 8 <= len(data):
            ln, kind = struct.unpack("<I4s", data[off:off + 8])
            chunk = data[off + 8:off + 8 + ln]
            if kind == b"JSON":
                g = json.loads(chunk)
            elif kind == b"BIN\x00":
                bufs.append(chunk)
            off += 8 + ln
        if g is None:
            raise Unreadable("%s: a GLB with no JSON chunk" % path)
    else:
        try:
            g = json.loads(data)
        except ValueError:
            raise Unreadable("%s is neither a GLB nor glTF JSON" % path)
        bufs = []
    out = []
    for i, b in enumerate(g.get("buffers") or []):
        uri = b.get("uri")
        if uri is None:
            out.append(bufs[0] if bufs else b"")
        elif uri.startswith("data:"):
            import base64
            out.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            from urllib.parse import unquote
            out.append(open(os.path.join(base, unquote(uri)), "rb").read())
    bad = {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression"} & set(
        g.get("extensionsUsed") or [])
    if bad:
        raise Unreadable("%s is compressed (%s): fetch the uncompressed file, or decompress it "
                         "(npx @gltf-transform/cli copy in.glb out.glb)" % (path, ", ".join(sorted(bad))))
    return g, out, base


def _accessor(g, bufs, i):
    a = g["accessors"][i]
    if a.get("sparse"):
        raise Unreadable("sparse accessors are not read")
    dt, n = np.dtype(_COMP[a["componentType"]]), _NCOMP[a["type"]]
    if "bufferView" not in a:
        return np.zeros((a["count"], n))
    bv = g["bufferViews"][a["bufferView"]]
    stride = bv.get("byteStride") or dt.itemsize * n
    arr = np.ndarray((a["count"], n), dtype=dt.newbyteorder("<"), buffer=bufs[bv["buffer"]],
                     offset=bv.get("byteOffset", 0) + a.get("byteOffset", 0), strides=(stride, dt.itemsize))
    arr = arr.astype(np.float64)
    if a.get("normalized") and dt.kind in "iu":
        arr /= np.iinfo(dt).max
    return arr


def _node_matrix(nd):
    if "matrix" in nd:
        return np.array(nd["matrix"], float).reshape(4, 4).T
    x, y, z, w = nd.get("rotation", [0, 0, 0, 1])
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = r * np.array(nd.get("scale", [1, 1, 1]), float)
    m[:3, 3] = nd.get("translation", [0, 0, 0])
    return m


def _tris(mode, idx):
    if mode == 4:
        return idx.reshape(-1, 3)
    if mode == 5:                       # strip: every other triangle reversed to keep the winding
        t = np.stack([idx[:-2], idx[1:-1], idx[2:]], 1)
        t[1::2] = t[1::2][:, [1, 0, 2]]
        return t
    return np.stack([np.full(len(idx) - 2, idx[0]), idx[1:-1], idx[2:]], 1)   # fan


def _image_size(g, bufs, base, i):
    from PIL import Image
    im = g["images"][i]
    if "bufferView" in im:
        bv = g["bufferViews"][im["bufferView"]]
        o = bv.get("byteOffset", 0)
        raw = bufs[bv["buffer"]][o:o + bv["byteLength"]]
    elif im.get("uri", "").startswith("data:"):
        import base64
        raw = base64.b64decode(im["uri"].split(",", 1)[1])
    else:
        from urllib.parse import unquote
        raw = open(os.path.join(base, unquote(im["uri"])), "rb").read()
    return Image.open(io.BytesIO(raw)).size


def _material_maps(g, bufs, base):
    """Per material: (names of its texture maps, (w, h, texCoord, uv scale) of the map that sets its look)."""
    out = []
    for m in g.get("materials") or []:
        pbr = m.get("pbrMetallicRoughness") or {}
        slots = [("baseColor", pbr.get("baseColorTexture")), ("metallicRoughness", pbr.get("metallicRoughnessTexture")),
                 ("normal", m.get("normalTexture")), ("occlusion", m.get("occlusionTexture")),
                 ("emissive", m.get("emissiveTexture"))]
        slots = [(k, t) for k, t in slots if t]
        main = None
        if slots:
            t = slots[0][1]                  # baseColor when there is one: the map the eye reads detail from
            tex = g["textures"][t["index"]]
            src = tex.get("source")
            for ext in (tex.get("extensions") or {}).values():
                src = ext.get("source", src)
            w, h = _image_size(g, bufs, base, src)
            sc = ((t.get("extensions") or {}).get("KHR_texture_transform") or {}).get("scale", [1, 1])
            main = (w, h, t.get("texCoord", 0), abs(sc[0] * sc[1]))
        out.append(([k for k, _ in slots], main))
    return out


def read_model(path):
    """The model as world-space arrays: P (V,3), N (V,3; NaN where a primitive has no normals), UV {set: (V,2)},
    F (T,3) vertex ids, fmat (T,) material (-1 none), finst (T,) mesh instance; plus materials and loose counts."""
    g, bufs, base = _load(path)
    P, N, UV, F, fmat, finst = [], [], {}, [], [], []
    loose = {"points_lines": 0, "unreferenced": 0}
    nv, inst = 0, 0
    scene = (g.get("scenes") or [{}])[g.get("scene", 0)] if g.get("scenes") else {}
    kids = {c for nd in g.get("nodes") or [] for c in nd.get("children") or []}
    roots = scene.get("nodes") if scene else [i for i in range(len(g.get("nodes") or [])) if i not in kids]
    stack = [(i, np.eye(4)) for i in roots or []]
    while stack:
        i, parent = stack.pop()
        nd = g["nodes"][i]
        m = parent @ _node_matrix(nd)
        stack += [(c, m) for c in nd.get("children") or []]
        if "mesh" not in nd:
            continue
        nm = np.linalg.inv(m[:3, :3]).T
        flip = np.linalg.det(m[:3, :3]) < 0
        for pr in g["meshes"][nd["mesh"]]["primitives"]:
            if "KHR_draco_mesh_compression" in (pr.get("extensions") or {}):
                raise Unreadable("%s has Draco-compressed meshes: fetch the uncompressed file" % path)
            at = pr["attributes"]
            p = _accessor(g, bufs, at["POSITION"])[:, :3]
            mode = pr.get("mode", 4)
            if mode < 4:
                loose["points_lines"] += len(p)
                continue
            idx = _accessor(g, bufs, pr["indices"])[:, 0].astype(np.int64) if "indices" in pr else np.arange(len(p))
            t = _tris(mode, idx)
            if flip:
                t = t[:, [0, 2, 1]]
            loose["unreferenced"] += len(p) - len(np.unique(t))
            P.append(p @ m[:3, :3].T + m[:3, 3])
            if "NORMAL" in at:
                n = _accessor(g, bufs, at["NORMAL"])[:, :3] @ nm.T
                N.append(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12))
            else:
                N.append(np.full_like(p, np.nan))
            for k in range(4):
                key = "TEXCOORD_%d" % k
                UV.setdefault(k, [])
                UV[k].append(_accessor(g, bufs, at[key])[:, :2] if key in at else np.full((len(p), 2), np.nan))
            F.append(t + nv)
            fmat.append(np.full(len(t), pr.get("material", -1)))
            finst.append(np.full(len(t), inst))
            nv += len(p)
        inst += 1
    if not F:
        raise Unreadable("%s has no triangles" % path)
    return {"P": np.concatenate(P), "N": np.concatenate(N), "UV": {k: np.concatenate(v) for k, v in UV.items()},
            "F": np.concatenate(F), "fmat": np.concatenate(fmat), "finst": np.concatenate(finst),
            "materials": [m.get("name") or "material %d" % i for i, m in enumerate(g.get("materials") or [])],
            "maps": _material_maps(g, bufs, base), "loose": loose}


def blend_to_glb(path, out):
    """Export a .blend to GLB with Blender (modifiers applied, custom normals kept)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from blender_plate import blender_bin
    b = blender_bin()
    if not b:
        raise Unreadable("a .blend needs Blender (set TTV_BLENDER) — or export a GLB and check that")
    expr = ("import bpy; bpy.ops.export_scene.gltf(filepath=%r, export_format='GLB', export_apply=True, "
            "use_visible=True)" % out)
    r = subprocess.run([b, "-b", path, "--python-expr", expr], capture_output=True, text=True, timeout=600)
    if not os.path.isfile(out):
        raise Unreadable("Blender could not export %s: %s" % (path, (r.stderr or r.stdout)[-400:]))


# ---- measuring -------------------------------------------------------------------------------------------------

def _components(n, a, b):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    g = coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n))
    return connected_components(g, directed=False)[1]


def parse_size(s):
    """'0.42 x 0.30 x 0.28 m' -> metres (3,)."""
    parts = s.lower().replace("×", "x").split()
    unit = parts.pop() if parts and parts[-1] in _UNITS else None
    vals = [float(v) for v in " ".join(parts).replace("x", " ").split()]
    if len(vals) != 3 or unit is None:
        raise ValueError("--size wants 'W x H x D <m|cm|mm>', got %r" % s)
    return np.array(vals) * _UNITS[unit]


def measure(model, size=None, screen_px=PX_DEFAULT):
    """Every measurement as numbers, and the FINDING lines they give."""
    P, N, F, fmat, finst = model["P"], model["N"], model["F"], model["fmat"], model["finst"]
    used = np.unique(F)
    lo, hi = P[used].min(0), P[used].max(0)
    dims = hi - lo
    big = float(dims.max())
    assert big > 0, "a model with no extent"
    ppu = screen_px / big                                 # screen pixels per model unit at --screen-px
    r, find = {"triangles": len(F), "bbox": dims.tolist(), "screen_px": screen_px}, []

    # weld split vertices (exporters duplicate them exactly at seams and hard edges), within one mesh instance
    q = np.round((P - lo) / (big * 1e-6)).astype(np.int64)
    vinst = np.zeros(len(P), np.int64)
    vinst[F.ravel()] = np.repeat(finst, 3)
    _, W = np.unique(np.column_stack([vinst, q]), axis=0, return_inverse=True)
    W = W.ravel()
    v0, v1, v2 = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    cr = np.cross(v1 - v0, v2 - v0)
    area2 = np.linalg.norm(cr, axis=1)
    degen = area2 <= 1e-12 * big * big
    fn = cr / np.maximum(area2, 1e-30)[:, None]
    area = area2 / 2
    total = float(area.sum())

    ok = np.flatnonzero(~degen)
    a = np.concatenate([W[F[ok, k]] for k in range(3)])
    b = np.concatenate([W[F[ok, (k + 1) % 3]] for k in range(3)])
    ia = np.concatenate([F[ok, k] for k in range(3)])
    ib = np.concatenate([F[ok, (k + 1) % 3] for k in range(3)])
    hf = np.tile(ok, 3)
    keep = a != b
    a, b, ia, ib, hf = a[keep], b[keep], ia[keep], ib[keep], hf[keep]
    key = np.minimum(a, b) * (W.max() + 1) + np.maximum(a, b)
    order = np.argsort(key, kind="stable")
    _, start, count = np.unique(key[order], return_index=True, return_counts=True)
    m2 = count == 2
    h1, h2 = order[start[m2]], order[start[m2] + 1]
    f1, f2 = hf[h1], hf[h2]
    consistent = a[h1] == b[h2]
    n2 = fn[f2] * np.where(consistent, 1, -1)[:, None]
    dih = np.degrees(np.arccos(np.clip((fn[f1] * n2).sum(1), -1, 1)))
    L = np.linalg.norm(P[ia[h1]] - P[ib[h1]], axis=1)
    same_a = a[h2] == a[h1]                                # f2's corner at f1's start vertex
    ca2, cb2 = np.where(same_a, ia[h2], ib[h2]), np.where(same_a, ib[h2], ia[h2])
    cs = math.cos(math.radians(SPLIT_DEG))
    with np.errstate(invalid="ignore"):
        smooth = ((N[ia[h1]] * N[ca2]).sum(1) > cs) & ((N[ib[h1]] * N[cb2]).sum(1) > cs)   # NaN (no normals): split
    hard = dih > HARD_DEG
    boundary = hard | ~smooth

    # regions: surfaces bounded by hard or split edges; width = 2 * area / perimeter (a strip of width w gives w)
    reg = _components(len(F), f1[~boundary], f2[~boundary])
    rarea = np.bincount(reg, area, minlength=reg.max() + 1)
    per = np.bincount(reg[f1[boundary]], L[boundary], minlength=len(rarea)) + \
        np.bincount(reg[f2[boundary]], L[boundary], minlength=len(rarea))
    hs = order[np.repeat(count != 2, count)]               # open and non-manifold edges bound their regions too
    per += np.bincount(reg[hf[hs]], np.linalg.norm(P[ia[hs]] - P[ib[hs]], axis=1), minlength=len(rarea))
    rwidth = np.where(per > 0, 2 * rarea / np.maximum(per, 1e-30), np.inf)

    sharp_split = hard & ~smooth
    w1, w2 = rwidth[reg[f1]], rwidth[reg[f2]]
    narrow = NARROW * big
    bevel = (w1 < narrow) | (w2 < narrow)
    sub_px = bevel & (np.minimum(w1, w2) * ppu < 1.0)
    razor = sharp_split & ~bevel
    hard_len = float(L[hard].sum())
    r["hard_edge_len"] = hard_len
    r["razor_share"] = float(L[razor].sum() / hard_len) if hard_len else 0.0
    r["subpx_bevel_share"] = float(L[sharp_split & sub_px].sum() / hard_len) if hard_len else 0.0
    if r["razor_share"] + r["subpx_bevel_share"] > RAZOR_SHARE:
        find.append("razor edges: %.0f %% of hard-edge length reads razor at %d px (%.0f %% with no bevel and split "
                    "normals, %.0f %% bevelled under 1 px) — real edges are rounded and catch a highlight (bevel them, "
                    "wider at this size, or weighted normals)" % (100 * (r["razor_share"] + r["subpx_bevel_share"]),
                                                                  screen_px, 100 * r["razor_share"],
                                                                  100 * r["subpx_bevel_share"]))

    # faceting: across a smooth-shaded edge turning theta, faces of width c (their height over the edge) make an
    # outline that departs from the arc through them by c/2 * tan(theta/4)
    curved = smooth & (dih > 0.5)
    chord = 2 * np.minimum(area[f1], area[f2]) / np.maximum(L, 1e-30)
    sag_px = chord * ppu * np.tan(np.radians(dih) / 4) / 2
    clen = float(L[curved].sum())
    r["curved_edge_len"] = clen
    r["facet_share"] = float(L[curved & (sag_px > FACET_PX)].sum() / clen) if clen else 0.0
    r["facet_p95_deg"] = float(np.percentile(dih[curved], 95)) if curved.any() else 0.0
    if r["facet_share"] > FACET_SHARE:
        find.append("faceting: %.0f %% of curved-surface edge length shows its polygon (outline > %g px off the curve "
                    "at %d px; 95th-percentile turn %.1f deg between faces) — subdivide or add segments"
                    % (100 * r["facet_share"], FACET_PX, screen_px, r["facet_p95_deg"]))

    # materials: per material area share, texture maps, and how many separate parts (islands) it covers
    isl = _components(len(F), f1, f2)
    r["parts"] = int(isl.max() + 1)
    mats = []
    for mi in np.unique(fmat):
        sel = fmat == mi
        maps = model["maps"][mi][0] if mi >= 0 else []
        mats.append({"name": model["materials"][mi] if mi >= 0 else "(none)", "area_share": float(area[sel].sum() / total),
                     "parts": int(len(np.unique(isl[sel]))), "maps": maps})
    r["materials"] = mats
    none = sum(m["area_share"] for m in mats if m["name"] == "(none)")
    if none > 0:
        find.append("materials: %.0f %% of the surface has no material (renders default grey)" % (100 * none))
    if not any(m["maps"] for m in mats):
        find.append("materials: no texture map on any material — every surface is one flat colour and one roughness, "
                    "no print, grain or wear (reads as clay)")
    flat = [m for m in mats if not m["maps"] and m["name"] != "(none)" and m["area_share"] > FLAT_SHARE
            and m["parts"] >= 3]
    for m in flat:
        find.append("materials: one flat material %r covers %.0f %% of the surface over %d parts"
                    % (m["name"], 100 * m["area_share"], m["parts"]))

    # texture density: texels per screen pixel at --screen-px, area-weighted over the textured faces
    dens, wts = [], []
    for mi in np.unique(fmat[fmat >= 0]):
        main = model["maps"][mi][1]
        if not main:
            continue
        w, h, tc, sc = main
        sel = (fmat == mi) & ~degen
        uv = model["UV"].get(tc)
        if uv is None:
            continue
        t0, t1, t2 = uv[F[sel, 0]], uv[F[sel, 1]], uv[F[sel, 2]]
        uva = np.abs((t1 - t0)[:, 0] * (t2 - t0)[:, 1] - (t1 - t0)[:, 1] * (t2 - t0)[:, 0]) / 2 * w * h * sc
        good = np.isfinite(uva) & (uva > 0)
        dens.append(np.sqrt(uva[good] / area[sel][good]) / ppu)
        wts.append(area[sel][good])
    if dens and np.concatenate(dens).size:
        d, wt = np.concatenate(dens), np.concatenate(wts)
        o = np.argsort(d)
        cw = np.cumsum(wt[o]) / wt.sum()
        r["texel_per_px_median"] = float(d[o][np.searchsorted(cw, 0.5)])
        r["texel_per_px_p10"] = float(d[o][np.searchsorted(cw, 0.1)])
        if r["texel_per_px_median"] < TEXEL_PER_PX:
            find.append("texture: %.2f texels per screen pixel (median) at %d px — drawn past its own pixels, it reads "
                        "soft; use a larger texture or keep the model smaller on screen" % (r["texel_per_px_median"], screen_px))

    # topology
    r["open_edges"] = int((count == 1).sum())
    r["nonmanifold_edges"] = int((count > 2).sum())
    r["winding_inconsistent_edges"] = int((~consistent).sum())
    with np.errstate(invalid="ignore"):
        vn = N[F[ok, 0]] + N[F[ok, 1]] + N[F[ok, 2]]
        flipped = ok[(fn[ok] * vn).sum(1) < 0]
    r["flipped_faces"] = len(flipped)
    r["flipped_visible"] = int((area[flipped] * ppu * ppu >= 1).sum())
    r["degenerate_faces"] = int(degen.sum())
    r.update(model["loose"])
    # A flipped face of a pixel or more shows (lit from the wrong side, or culled to a hole). Non-manifold edges,
    # open edges, degenerate faces and loose vertices break the next bevel or subdivide but do not show in a render
    # (a scan has hundreds and reads real): printed, not findings.
    if r["flipped_visible"]:
        find.append("topology: %d flipped faces of 1 px or more at %d px (winding against their normals: lit from "
                    "the wrong side, or a hole where back faces are culled)" % (r["flipped_visible"], screen_px))

    if size is not None:
        ms, ds = np.sort(dims), np.sort(size)
        k = float(np.exp(np.mean(np.log(ms / ds))))
        r["scale"] = k
        prop = ms / k / ds - 1
        r["proportion_err"] = prop.tolist()
        if abs(k - 1) > SCALE_TOL:
            unit = [u for f, u in _UNIT_SLIPS if abs(math.log(k / f)) < math.log(1 + SCALE_TOL)]
            find.append("scale: the model is %.3g x its declared size%s"
                        % (k, " — a unit slip (%s)" % unit[0] if unit else ""))
        if np.abs(prop).max() > SCALE_TOL:
            find.append("scale: proportions off the declared size by %s" % ", ".join("%+.0f %%" % (100 * p) for p in prop))
    r["findings"] = find
    return r


def report(path, r):
    d = r["bbox"]
    print("model_check %s" % path)
    print("  %d triangles, %d parts; box %.3g x %.3g x %.3g (x, y, z)%s"
          % (r["triangles"], r["parts"], d[0], d[1], d[2],
             "; %.3g x the declared size, proportions %s" % (r["scale"], ", ".join(
                 "%+.0f%%" % (100 * p) for p in r["proportion_err"])) if "scale" in r else ""))
    print("  edges: razor %.0f %% of hard-edge length, bevel under 1 px %.0f %% (at %d px)"
          % (100 * r["razor_share"], 100 * r["subpx_bevel_share"], r["screen_px"]))
    print("  faceting: %.0f %% of curved-edge length > %g px off the curve; 95th-pct turn %.1f deg"
          % (100 * r["facet_share"], FACET_PX, r["facet_p95_deg"]))
    for m in sorted(r["materials"], key=lambda m: -m["area_share"]):
        print("  material %-24s %3.0f %% of surface, %d parts, maps: %s"
              % (m["name"][:24], 100 * m["area_share"], m["parts"], ", ".join(m["maps"]) or "none"))
    if "texel_per_px_median" in r:
        print("  texture: %.2f texels per screen px (median), %.2f (10th pct)" % (r["texel_per_px_median"],
                                                                                  r["texel_per_px_p10"]))
    print("  topology: %d open, %d non-manifold, %d winding-inconsistent edges; %d flipped faces (%d of 1 px or more), "
          "%d degenerate; %d loose vertices, %d points/lines" % (
              r["open_edges"], r["nonmanifold_edges"], r["winding_inconsistent_edges"], r["flipped_faces"],
              r["flipped_visible"], r["degenerate_faces"], r["unreferenced"], r["points_lines"]))
    for f in r["findings"]:
        print("FINDING " + f)
    print("%d finding(s)" % len(r["findings"]))


def main(argv):
    ap = argparse.ArgumentParser(prog="model_check.py")
    ap.add_argument("model")
    ap.add_argument("--size")
    ap.add_argument("--screen-px", type=int, default=PX_DEFAULT)
    a = ap.parse_args(argv)
    try:
        size = parse_size(a.size) if a.size else None
        if a.model.lower().endswith(".blend"):
            tmp = tempfile.mkdtemp()
            try:
                blend_to_glb(a.model, os.path.join(tmp, "model.glb"))
                model = read_model(os.path.join(tmp, "model.glb"))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        else:
            model = read_model(a.model)
    except (Unreadable, OSError, ValueError, KeyError, IndexError) as e:
        print("model_check: cannot read %s: %s" % (a.model, e), file=sys.stderr)
        return 2
    report(a.model, measure(model, size, a.screen_px))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
