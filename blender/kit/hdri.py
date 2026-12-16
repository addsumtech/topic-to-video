"""The HDRI library: vetted CC0 Poly Haven HDRIs, each addressed by one id from both 3D engines, with metadata measured
from the file (library.json beside this module). Plain Python (numpy only): Blender imports it through studio.world()
and the host through scripts/hdri.py.

    from blender.kit import hdri
    hdri.path("studio_small_08")              # the cached .hdr, fetched (with its licence record) if missing
    hdri.rotation("studio_small_08", 135, "blender")   # the world rotation that puts its key at azimuth 135
    studio.world(hdri="studio_small_08", rotation=hdri.rotation("studio_small_08", 135, "blender"))

FILES live outside the skill, in CACHE/<id>/<id>_<res>.hdr (~/.topic-to-video/assets/polyhaven/), fetched through
scripts/asset_fetch.py, so each has its `.json` licence record beside it and film_deliver credits it.

ONE AZIMUTH. A world azimuth A (degrees) is the ground-plane direction (cos A, sin A, 0) in Blender (Z up: 0 = +X,
90 = +Y) and the same direction (cos A, 0, -sin A) in three.js (Y up; the glTF hand-off maps Blender +Y to three -Z).
An HDRI's own azimuth is its file's column, u_deg = 360 * x / width (0 = the left edge). Measured by rendering a
known sun (a synthetic equirect) on a diffuse ball seen from above in each engine (2026-12-15: Cycles exact to 0.1
degree, Stage3D within 5 degrees, its PMREM's blur), with R the engine's rotation in degrees:
    Blender  (studio.world(rotation=R), a Mapping node's Z):  A = 180 - u_deg - R
    three.js (Stage3D hdri(url, {rotation: R})):               A = 180 - u_deg + R
Both read the file the same way (R = 0 puts u_deg at A = 180 - u_deg in both); only the sense of the rotation
differs, so one R turns the two worlds opposite ways. rotation(id, A, engine) solves for R (radians), so one A lands
the key at the same world direction in Cycles and on the page.

MEASURED, per entry (measure() on the cached file; luminance Y = Rec.709 weights on the file's linear values, every
integral over solid angle):
  key          the light source carrying the most flux: each of the 24 brightest 1.4-degree blocks seeds a region
               (every pixel connected to it at >= half its brightest pixel; a region holding a pixel over twice its
               seed is the skirt of a brighter source, a sun's aureole, and is dropped), the region of most flux wins;
               `azimuth_u`, `elevation` its Y-weighted centroid (degrees), `solid_angle_sr` its size (the sun ~6.8e-5)
  key_to_ambient  on a surface facing the key, the irradiance from the key / from everything else (a clear sun ~3,
               a single studio lamp in a dark room ~5, an overcast sky or a lamp-lit room well under 1)
  key_flux_share  the key's share of all the light arriving from the sphere
  mean_luminance  the file's mean Y over the sphere (relative units: Poly Haven files are not absolutely calibrated)
  key_cct_K, ambient_cct_K, key_xy, ambient_xy   white balance of the key and of the rest (McCamy's CCT from CIE xy)
  key_peak_plateau_px, key_clips   pixels within 1/256 of the image's peak; the key clips when 9 or more do and all
               sit in the key (a flat-topped sun or lamp; an unclipped one peaks in a pixel or two)
"""
import hashlib
import json
import math
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(os.path.dirname(HERE))
LIBRARY = os.path.join(HERE, "hdri", "library.json")
CACHE = os.path.join(os.path.expanduser("~"), ".topic-to-video", "assets", "polyhaven")
ENGINES = ("blender", "three")
SEEDS = 24          # the brightest 1.4-degree blocks tried as the key's seed


def library():
    """The manifest's entries by id."""
    with open(LIBRARY, encoding="utf-8") as fh:
        return {e["id"]: e for e in json.load(fh)["hdris"]}


def entry(hid):
    lib = library()
    if hid not in lib:
        raise KeyError("no HDRI %r in the library (%s)" % (hid, ", ".join(sorted(lib))))
    return lib[hid]


def _fetch(hid, res):
    """asset_fetch's Poly Haven path into the cache's parent (it adds assets/polyhaven/<id>/)."""
    sys.path.insert(0, os.path.join(SKILL_ROOT, "scripts"))
    import asset_fetch
    return asset_fetch.fetch(os.path.dirname(os.path.dirname(CACHE)), "polyhaven", [hid], res=res)


def path(hid):
    """The cached file of library HDRI `hid`, fetched with its licence record when it is missing. Raises RuntimeError
    when it is missing and cannot be fetched (offline), or when what arrived is not the file the library measured."""
    e = entry(hid)
    shipped = os.path.join(HERE, "hdri", e["file"])     # the kit's own studio ships beside the library, not cached
    if os.path.isfile(shipped):
        return shipped
    p = os.path.join(CACHE, hid, e["file"])
    if os.path.isfile(p):
        return p
    try:
        _fetch(hid, e["resolution"])
    except Exception as err:  # the network, the service or a refusal: all mean "no HDRI", said loudly
        raise RuntimeError("HDRI %s is not cached at %s and could not be fetched (offline?): %s" % (hid, p, err))
    if not os.path.isfile(p) or sha256(p) != e["sha256"]:
        raise RuntimeError("HDRI %s: the file fetched to %s is not the one the library measured (sha256 %s): Poly Haven "
                           "may have re-issued it — re-measure the entry" % (hid, p, e["sha256"]))
    return p


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rotation(hid, azimuth, engine):
    """The engine's rotation (radians, about up) that puts library HDRI `hid`'s measured key at world azimuth
    `azimuth` (degrees, the convention in the module docstring)."""
    return rotation_for(entry(hid)["measured"]["key"]["azimuth_u"], azimuth, engine)


def rotation_for(azimuth_u, azimuth, engine):
    """The engine's rotation (radians, in [-pi, pi)) that puts file azimuth `azimuth_u` at world azimuth `azimuth`."""
    r = {"blender": 180.0 - azimuth_u - azimuth, "three": azimuth - 180.0 + azimuth_u}[_engine(engine)]
    return math.radians((r + 180.0) % 360.0 - 180.0)


def world_azimuth(azimuth_u, rot, engine):
    """Where file azimuth `azimuth_u` lands (world azimuth, degrees in [0, 360)) under the engine's rotation `rot`
    (radians): the measured mapping itself."""
    sign = {"blender": -1.0, "three": 1.0}[_engine(engine)]
    return (180.0 - azimuth_u + sign * math.degrees(rot)) % 360.0


def _engine(engine):
    if engine not in ENGINES:
        raise ValueError("engine is one of %s, not %r" % (ENGINES, engine))
    return engine


def read_hdr(p):
    """A Radiance .hdr (RGBE, flat or new-style RLE, -Y H +X W) as a float32 H x W x 3 array."""
    with open(p, "rb") as fh:
        data = fh.read()
    head_end = data.index(b"\n\n") + 2
    if not data.startswith((b"#?RADIANCE", b"#?RGBE")) or b"FORMAT=32-bit_rle_rgbe" not in data[:head_end]:
        raise ValueError("%s is not a Radiance RGBE file" % p)
    eol = data.index(b"\n", head_end)
    dims = data[head_end:eol].split()
    if dims[0] != b"-Y" or dims[2] != b"+X":
        raise ValueError("%s: unsupported orientation %r" % (p, data[head_end:eol]))
    h, w = int(dims[1]), int(dims[3])
    buf, pos = memoryview(data), eol + 1
    out = np.empty((h, w, 4), np.uint8)
    for y in range(h):
        if 8 <= w < 32768 and data[pos] == 2 and data[pos + 1] == 2 and (data[pos + 2] << 8 | data[pos + 3]) == w:
            pos += 4
            for c in range(4):
                x = 0
                while x < w:
                    n = data[pos]
                    if n > 128:
                        out[y, x:x + n - 128, c] = data[pos + 1]
                        x, pos = x + n - 128, pos + 2
                    else:
                        out[y, x:x + n, c] = np.frombuffer(buf[pos + 1:pos + 1 + n], np.uint8)
                        x, pos = x + n, pos + 1 + n
        else:                                    # a flat scanline
            out[y] = np.frombuffer(buf[pos:pos + 4 * w], np.uint8).reshape(w, 4)
            pos += 4 * w
    e = out[..., 3].astype(np.int32)
    scale = np.where(e > 0, np.ldexp(1.0, e - 136), 0.0).astype(np.float32)
    return out[..., :3].astype(np.float32) * scale[..., None]


def _cct(rgb):
    """CIE xy and McCamy's CCT (K) of a linear sRGB/Rec.709 colour."""
    r, g, b = rgb
    X = 0.4124 * r + 0.3576 * g + 0.1805 * b
    Y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    Z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    s = X + Y + Z
    assert s > 0, "no light to take a white balance of (the key is the whole sphere, or black)"
    x, y = X / s, Y / s
    n = (x - 0.3320) / (0.1858 - y)
    return (round(float(x), 4), round(float(y), 4)), int(round(449 * n ** 3 + 3525 * n ** 2 + 6823.3 * n + 5520.33, -1))


def _region(mask, seed, ndimage):
    """The connected part of `mask` holding `seed` (8-connected; the left and right edges of an equirect meet)."""
    lab, _n = ndimage.label(mask, structure=np.ones((3, 3)))
    keep, grew = {lab[seed]}, True
    left, right = lab[:, 0], lab[:, -1]
    while grew:
        grew = False
        for i in range(len(left)):
            for k in (i - 1, i, i + 1):
                if 0 <= k < len(right) and left[i] and right[k] and (left[i] in keep) != (right[k] in keep):
                    keep |= {left[i], right[k]}
                    grew = True
    return np.isin(lab, list(keep))


def measure(img):
    """The key, its strength against the rest, the mean luminance and the white balance of an equirect `img`
    (H x W x 3 linear, H = W / 2), as the module docstring defines them."""
    from scipy import ndimage
    h, w, _ = img.shape
    assert w == 2 * h, "an equirect is twice as wide as it is tall (%d x %d)" % (w, h)
    el = (0.5 - (np.arange(h) + 0.5) / h) * math.pi
    az = (np.arange(w) + 0.5) / w * 2 * math.pi
    dw = np.cos(el)[:, None] * (math.pi / h) * (2 * math.pi / w) * np.ones((1, w))
    Y = img @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    E = Y * dw
    total = float(E.sum())
    b = max(1, w // 256)
    blocks = E[:h // b * b, :w // b * b].reshape(h // b, b, w // b, b).sum(axis=(1, 3))
    region, key_e = None, -1.0
    gi, gj = np.unravel_index(np.argmax(Y), Y.shape)          # the peak's block can never be a skirt: always tried
    seeds = list(np.argsort(blocks, axis=None)[::-1][:SEEDS]) + [np.ravel_multi_index((gi // b, gj // b), blocks.shape)]
    for flat in seeds:                                         # the brightest blocks' sources: keep the one of most flux
        bi, bj = np.unravel_index(flat, blocks.shape)
        if region is not None and region[bi * b:(bi + 1) * b, bj * b:(bj + 1) * b].any():
            continue
        sub = Y[bi * b:(bi + 1) * b, bj * b:(bj + 1) * b]
        si, sj = np.unravel_index(np.argmax(sub), sub.shape)
        r = _region(Y >= 0.5 * sub[si, sj], (bi * b + si, bj * b + sj), ndimage)
        if Y[r].max() > 2 * sub[si, sj]:          # the skirt of a brighter source (a sun's aureole): not a source
            continue
        e = float(E[r].sum())
        if e > key_e:
            region, key_e = r, e
    dirs = np.stack([np.cos(el)[:, None] * np.cos(az)[None], np.cos(el)[:, None] * np.sin(az)[None],
                     np.sin(el)[:, None] * np.ones((1, w))], -1)
    v = (dirs * (E * region)[..., None]).sum(axis=(0, 1))
    n = v / np.linalg.norm(v)
    facing = E * np.clip(dirs @ n, 0, None)       # irradiance on a surface facing the key, pixel by pixel
    e_key, e_rest = float(facing[region].sum()), float(facing[~region].sum())
    rgb_key = (img * (dw * region)[..., None]).sum(axis=(0, 1))
    rgb_amb = (img * (dw * ~region)[..., None]).sum(axis=(0, 1))
    xy_k, cct_k = _cct(rgb_key)
    xy_a, cct_a = _cct(rgb_amb)
    peak = img.max(axis=2)
    top = peak.max()
    plateau = int((peak >= top * (1 - 1 / 256.0)).sum())
    return {
        "key": {"azimuth_u": round(math.degrees(math.atan2(v[1], v[0])) % 360.0, 1),
                "elevation": round(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))), 1),
                "solid_angle_sr": float("%.3g" % float((dw * region).sum()))},
        "key_to_ambient": float("%.3g" % (e_key / max(e_rest, 1e-12))),
        "key_flux_share": float("%.3g" % (key_e / total)),
        "mean_luminance": float("%.4g" % (total / (4 * math.pi))),
        "key_cct_K": cct_k, "ambient_cct_K": cct_a, "key_xy": list(xy_k), "ambient_xy": list(xy_a),
        "key_peak_plateau_px": plateau,
        "key_clips": bool(plateau >= 9 and region[peak >= top * (1 - 1 / 256.0)].all()),
    }


def get(hid, film_dir):
    """Copy library HDRI `hid` and its licence record into <film_dir>/assets/polyhaven/<id>/ (asset_fetch's layout,
    beside the film page, where film_deliver finds the credit). Returns the copied .hdr's path."""
    src = path(hid)
    if not os.path.isfile(src + ".json"):
        raise RuntimeError("HDRI %s has no licence record at %s.json: delete %s and fetch it again" % (hid, src, src))
    dest = os.path.join(film_dir, "assets", "polyhaven", hid)
    os.makedirs(dest, exist_ok=True)
    for s in (src, src + ".json"):
        shutil.copy2(s, os.path.join(dest, os.path.basename(s)))
    return os.path.join(dest, os.path.basename(src))
