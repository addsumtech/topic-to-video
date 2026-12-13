"""Any GeoTIFF DEM -> a terrain mesh (references/3d-engines.md, "Rocks, scatter, terrain").

1. `open_tiff(url_or_path)` + `window(info, x, y, half)`: a windowed read by HTTP range requests of a classic or
   BigTIFF, strips or tiles, uncompressed / LZW / Deflate, predictor 1-3, overview levels -- LOLA's raw strips,
   USGS 3DEP 1 m and Copernicus 30 m COGs alike. Only the header and the blocks under the window are fetched.
2. `Terrain(z, x0, y0, d)`: heights anywhere. Catmull-Rom bicubic on the data (C1: no grid creases); outside the
   window a smoothed continuation plus coarse fBm, blended over `pad` pixels, so no window edge ever shows; below the
   data spacing a fractal relief whose Hurst exponent and amplitude are MEASURED on the DEM (`roughness`: the
   structure function at lags 1-8 px) -- `fine_cell`/`fine_extent` say where; `layers` take extra rasters (craters).
3. `crater_sites` + `crater_layer`: craters with real morphology for airless bodies (bowl, raised rim, ejecta only
   on fresh ones, fresh/degraded states, power-law N(>D) ~ D^-2, overlapping, big first).
4. `fan(T, cam, r_max)` + `build(...)`: a camera-adaptive polar grid (columns ~px pixels apart across the frame,
   rows spaced for the grazing view, dr = px r^2 / (f h)), flat or projected onto a sphere (`to_sphere`).
Everything but `build` is numpy only (no scipy): it runs in Blender's Python and in tests."""
import concurrent.futures
import math
import struct
import urllib.request
import zlib

import numpy as np

_FMT = {1: "B", 2: "s", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d", 16: "Q", 17: "q"}


def _http(url):
    def rng(a, b):
        req = urllib.request.Request(url, headers={"User-Agent": "topic-to-video-kit/1.0", "Range": "bytes=%d-%d" % (a, b - 1)})
        with urllib.request.urlopen(req, timeout=120) as r:
            if r.status != 206:
                raise ValueError("%s ignored the range request (HTTP %d): not downloading the whole file" % (url, r.status))
            return r.read()
    return rng


def _file(path):
    def rng(a, b):
        with open(path, "rb") as fh:
            fh.seek(a)
            return fh.read(b - a)
    return rng


def _lzw(data):
    """TIFF LZW (MSB-first codes, early change)."""
    d, n = bytes(data) + b"\0\0\0", len(data) * 8
    out, tab, prev, p, bits = bytearray(), None, None, 0, 9
    while p + bits <= n:
        i = p >> 3
        code = ((d[i] << 16 | d[i + 1] << 8 | d[i + 2]) >> (24 - (p & 7) - bits)) & ((1 << bits) - 1)
        p += bits
        if code == 256:
            tab, prev, bits = [bytes((k,)) for k in range(256)] + [b"", b""], None, 9
            continue
        if code == 257:
            break
        if prev is None:
            s = tab[code]
        else:
            s = tab[code] if code < len(tab) else prev + prev[:1]
            tab.append(prev + s[:1])
        out += s
        prev = s
        if len(tab) >= (1 << bits) - 1 and bits < 12:
            bits += 1
    return bytes(out)


def open_tiff(src, rng=None):
    """The directory of a GeoTIFF at a URL or path: levels (full first, then overviews), geo (x of the left edge, y
    of the top edge, pixel sizes) and nodata. Reads the first 64 KiB (a COG keeps its header there) and little else."""
    raw = rng or (_http(src) if str(src).startswith(("http://", "https://")) else _file(src))
    buf = raw(0, 65536)

    def get(a, b):
        return buf[a:b] if b <= len(buf) else raw(a, b)
    e = "<" if buf[:2] == b"II" else ">"
    magic = struct.unpack(e + "H", buf[2:4])[0]
    assert buf[:2] in (b"II", b"MM") and magic in (42, 43), "%s is not a TIFF" % src
    big = magic == 43
    off = "Q" if big else "I"
    ifd = struct.unpack(e + off, buf[8:16] if big else buf[4:8])[0]
    levels, top = [], {}
    while ifd:
        n = struct.unpack(e + ("Q" if big else "H"), get(ifd, ifd + (8 if big else 2)))[0]
        es, base = (20, ifd + 8) if big else (12, ifd + 2)
        ents = get(base, base + es * n)
        tags = {}
        for i in range(n):
            ent = ents[es * i:es * (i + 1)]
            tag, typ = struct.unpack(e + "HH", ent[:4])
            cnt = struct.unpack(e + off, ent[4:12] if big else ent[4:8])[0]
            val = ent[12:20] if big else ent[8:12]
            ch = _FMT.get(typ)
            if ch is None:
                continue
            size = struct.calcsize(e + ch) * cnt
            data = val[:size] if size <= len(val) else get(*(lambda o: (o, o + size))(struct.unpack(e + off, val)[0]))
            tags[tag] = data.split(b"\0")[0].decode("latin-1") if ch == "s" else list(struct.unpack(e + ch * cnt, data))
        ifd = struct.unpack(e + off, get(base + es * n, base + es * n + (8 if big else 4)))[0]
        if not top:
            top = tags
        if tags.get(254, [0])[0] & 4:
            continue                                     # a transparency mask, not heights
        tiled = 322 in tags
        levels.append(dict(W=tags[256][0], H=tags[257][0], bps=tags[258][0], fmt=tags.get(339, [1])[0],
                           comp=tags.get(259, [1])[0], pred=tags.get(317, [1])[0], spp=tags.get(277, [1])[0],
                           bw=tags[322][0] if tiled else tags[256][0],
                           bh=tags[323][0] if tiled else tags.get(278, [tags[257][0]])[0],
                           offs=tags[324 if tiled else 273], cnts=tags.get(325 if tiled else 279)))
    assert levels and levels[0]["spp"] == 1, "need a single-band raster"
    geo = None
    if 33550 in top and 33922 in top:
        sx, sy = top[33550][0], top[33550][1]
        i, j, _, X, Y, _ = top[33922][:6]
        geo = (X - i * sx, Y + j * sy, sx, sy)
    nd = top.get(42113)
    return dict(e=e, rng=raw, levels=levels, geo=geo,
                nodata=float(nd) if nd not in (None, "") else None)


def _decode(L, e, blob, rows, cols):
    comp = L["comp"]
    if comp == 5:
        blob = _lzw(blob)
    elif comp in (8, 32946):
        blob = zlib.decompress(blob)
    elif comp != 1:
        raise ValueError("TIFF compression %d is not supported (uncompressed, LZW, Deflate)" % comp)
    nb = L["bps"] // 8
    dt = np.dtype(e + {1: "u", 2: "i", 3: "f"}[L["fmt"]] + str(nb))
    a = np.frombuffer(blob, np.uint8)[:rows * cols * nb].reshape(rows, cols * nb)
    if L["pred"] == 3:                                    # floating-point predictor: byte planes, MSB first
        a = np.cumsum(a, axis=1, dtype=np.uint8).reshape(rows, nb, cols).transpose(0, 2, 1)
        return np.ascontiguousarray(a).view(">" + dt.str[1:]).reshape(rows, cols).astype(np.float64)
    a = a.view(dt).reshape(rows, cols)
    if L["pred"] == 2:
        a = np.cumsum(a, axis=1, dtype=dt)
    return a.astype(np.float64)


def read_window(info, r0, c0, r1, c1, level=0):
    """Rows r0..r1-1, columns c0..c1-1 of a level, float64 with nodata as NaN; fetches only the blocks under it."""
    L, e = info["levels"][level], info["e"]
    assert 0 <= r0 < r1 <= L["H"] and 0 <= c0 < c1 <= L["W"], "window outside the %dx%d raster" % (L["W"], L["H"])
    bw, bh = L["bw"], L["bh"]
    across = -(-L["W"] // bw)
    blocks = [(bi, bj) for bi in range(r0 // bh, (r1 - 1) // bh + 1) for bj in range(c0 // bw, (c1 - 1) // bw + 1)]
    nb = L["bps"] // 8

    def one(b):
        k = b[0] * across + b[1]
        o = L["offs"][k]
        n = L["cnts"][k] if L["cnts"] else bw * bh * nb
        rows = bh if bw != L["W"] else min(bh, L["H"] - b[0] * bh)
        return b, _decode(L, e, info["rng"](o, o + n), rows, bw)
    out = np.full((r1 - r0, c1 - c0), np.nan)
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        for (bi, bj), a in ex.map(one, blocks):
            ra, ca = bi * bh, bj * bw
            i0, i1 = max(r0, ra), min(r1, ra + a.shape[0])
            j0, j1 = max(c0, ca), min(c1, ca + a.shape[1])
            out[i0 - r0:i1 - r0, j0 - c0:j1 - c0] = a[i0 - ra:i1 - ra, j0 - ca:j1 - ca]
    if info["nodata"] is not None:
        out[out == info["nodata"]] = np.nan
    out[np.abs(out) > 1e20] = np.nan
    return out


def window(info, x, y, half, level=0):
    """The square window of +-half map units around (x, y): (z, x0, y0, d) with (x0, y0) the centre of z[0, 0];
    rows run south (y0 - i d). Clipped to the raster."""
    L = info["levels"][level]
    X0, Y0, sx, sy = info["geo"]
    k = info["levels"][0]["W"] / L["W"]
    sx, sy = sx * k, sy * k
    assert abs(sx - sy) < 1e-6 * sx, "non-square pixels"
    c0, c1 = max(0, int((x - half - X0) / sx)), min(L["W"], int(math.ceil((x + half - X0) / sx)))
    r0, r1 = max(0, int((Y0 - y - half) / sy)), min(L["H"], int(math.ceil((Y0 - y + half) / sy)))
    z = read_window(info, r0, c0, r1, c1, level)
    return z, X0 + (c0 + 0.5) * sx, Y0 - (r0 + 0.5) * sy, sx


# ------------------------------------------------------------------ heights
def _robust(a):
    a = a[np.isfinite(a)]
    return float(1.4826 * np.median(np.abs(a - np.median(a))))


def roughness(z, d):
    """The DEM's structure function: robust RMS of height differences at lags 1, 2, 4, 8 px, fitted as
    sigma(l) = s (l / d)^H. Returns dict(H, s) (s in height units at one pixel's lag)."""
    lags, sig = [1, 2, 4, 8], []
    for g in lags:
        sig.append(_robust(np.concatenate([(z[:, g:] - z[:, :-g]).ravel(), (z[g:] - z[:-g]).ravel()])))
    H, ls = np.polyfit(np.log(lags), np.log(np.maximum(sig, 1e-9)), 1)
    return dict(H=float(np.clip(H, 0.1, 0.95)), s=float(math.exp(ls)), sig=sig)


def calibrated(n, cell, H, s, d, lo, hi, seed):
    """A periodic n x n fBm (spacing cell) of Hurst H whose full band has the measured sigma s at lag d (the DEM's
    pixel), returned for wavelengths [lo, hi] only. Below the data: lo = 2 cell, hi = 2 d."""
    rng = np.random.default_rng(seed)
    k = np.hypot(*np.meshgrid(np.fft.rfftfreq(n, cell), np.fft.fftfreq(n, cell)))
    amp = np.where(k >= 1 / (n * cell), np.maximum(k, 1e-12) ** -(H + 1), 0.0)
    ph = np.exp(2j * np.pi * rng.random(k.shape))
    full = np.fft.irfft2(amp * ph, s=(n, n))
    g = max(1, int(round(d / cell)))
    kc = s * (g * cell / d) ** H / max(_robust(np.concatenate([(full[:, g:] - full[:, :-g]).ravel(),
                                                               (full[g:] - full[:-g]).ravel()])), 1e-12)
    band = (k >= 1 / hi) & (k <= 1 / lo)
    return (np.fft.irfft2(amp * ph * band, s=(n, n)) * kc).astype(np.float32)


def cubic(z, r, c, wrap=False):
    """Catmull-Rom bicubic of grid z at fractional (row, col); clamped at the edges (or periodic with wrap)."""
    H, W = z.shape
    r, c = np.asarray(r, float), np.asarray(c, float)
    if not wrap:
        r, c = np.clip(r, 0, H - 1), np.clip(c, 0, W - 1)
    r0, c0 = np.floor(r).astype(np.int64), np.floor(c).astype(np.int64)
    tr, tc = r - r0, c - c0

    def w(t):
        t2, t3 = t * t, t * t * t
        return ((-t3 + 2 * t2 - t) / 2, (3 * t3 - 5 * t2 + 2) / 2, (-3 * t3 + 4 * t2 + t) / 2, (t3 - t2) / 2)
    ix = (lambda i, m: i % m) if wrap else (lambda i, m: np.clip(i, 0, m - 1))
    wr, wc = w(tr), w(tc)
    out = 0.0
    for i in range(4):
        ri = ix(r0 + i - 1, H)
        out = out + wr[i] * sum(wc[j] * z[ri, ix(c0 + j - 1, W)] for j in range(4))
    return out


def _blur(z, k):
    for ax in (0, 1):
        for _ in range(3):
            p = np.pad(z, [(k, k) if a == ax else (0, 0) for a in (0, 1)], mode="edge")
            cs = np.cumsum(np.insert(p, 0, 0, axis=ax), axis=ax)
            z = (np.take(cs, range(2 * k + 1, cs.shape[ax]), axis=ax) - np.take(cs, range(0, cs.shape[ax] - 2 * k - 1), axis=ax)) / (2 * k + 1)
    return z


def _fill(z):
    bad = ~np.isfinite(z)
    assert bad.mean() < 0.05, "%.0f%% of the window is nodata: pick another window" % (100 * bad.mean())
    while bad.any():
        p = np.pad(np.where(bad, 0, z), 1)
        q = np.pad((~bad).astype(float), 1)
        s = sum(np.roll(np.roll(p, a, 0), b, 1)[1:-1, 1:-1] for a in (-1, 0, 1) for b in (-1, 0, 1))
        m = sum(np.roll(np.roll(q, a, 0), b, 1)[1:-1, 1:-1] for a in (-1, 0, 1) for b in (-1, 0, 1))
        grow = bad & (m > 0)
        z = np.where(grow, s / np.maximum(m, 1), z)
        bad = bad & ~grow
    return z


class Terrain:
    """Heights from a DEM window z (rows south from y0; (x0, y0) the centre of z[0, 0]; spacing d)."""

    def __init__(self, z, x0, y0, d, seed=0, pad=48, fine_cell=None, fine_extent=None, fine_center=None):
        self.z, self.x0, self.y0, self.d, self.pad = _fill(np.asarray(z, float)), x0, y0, d, pad
        self.rough = R = roughness(self.z, d)
        self.zs = _blur(self.z, max(2, pad // 3))
        H, W = self.z.shape
        self.cx, self.cy = x0 + (W - 1) * d / 2, y0 - (H - 1) * d / 2
        self.cc = 4 * max(H, W) * d / 1024                  # coarse continuation: 4 windows wide, no repeat in it
        self.coarse = calibrated(1024, self.cc, R["H"], R["s"], d, 2 * self.cc, 1024 * self.cc, seed + 1)
        self.fine = None
        if fine_cell:
            n = 1 << int(math.ceil(math.log2(fine_extent / fine_cell)))
            assert n <= 4096, "fine relief over %.0f m at %.3f m needs %d^2 cells: shrink one" % (fine_extent, fine_cell, n)
            self.fine = calibrated(n, fine_cell, R["H"], R["s"], d, 2 * fine_cell, 2 * d, seed + 2)
            self.fc, self.fext = fine_cell, fine_extent
            self.fx, self.fy = fine_center if fine_center is not None else (self.cx, self.cy)
        self.layers = []                                    # (raster, ox, oy, spacing): rows run NORTH (oy + i d)

    def __call__(self, x, y, cell=0.0):
        x, y = np.asarray(x, float), np.asarray(y, float)
        H, W = self.z.shape
        r, c = (self.y0 - y) / self.d, (x - self.x0) / self.d
        t = np.clip(np.minimum.reduce([r, H - 1 - r, c, W - 1 - c]) / self.pad, 0, 1)
        wd = t * t * (3 - 2 * t)
        far = cubic(self.zs, r, c) + cubic(self.coarse, (y - self.cy) / self.cc, (x - self.cx) / self.cc, wrap=True)
        out = wd * cubic(self.z, r, c) + (1 - wd) * far
        if self.fine is not None:
            dist = np.maximum(np.abs(x - self.fx), np.abs(y - self.fy))
            wf = np.clip((self.d - np.asarray(cell)) / (0.5 * self.d), 0, 1) * np.clip((self.fext / 2 - dist) / (0.1 * self.fext), 0, 1)
            out = out + wf * cubic(self.fine, (y - self.fy) / self.fc, (x - self.fx) / self.fc, wrap=True)
        for R_, ox, oy, dd in self.layers:
            rr, cc = (y - oy) / dd, (x - ox) / dd
            inside = (rr >= 0) & (rr <= R_.shape[0] - 1) & (cc >= 0) & (cc <= R_.shape[1] - 1)
            out = out + np.where(inside, cubic(R_, rr, cc), 0.0)
        return out


# ------------------------------------------------------------------ craters (airless bodies)
def crater_sites(bbox, dmin, dmax, rng, density=0.08):
    """Craters over bbox (x0, y0, x1, y1), metres: cumulative N(>D) = density * D_km^-2 per km^2 (lunar equilibrium
    ~0.08), i.e. density / D^2 per m^2. Returns (D, cx, cy, f) with f the freshness 0..1 (most are old)."""
    from .rocks import power_law
    x0, y0, x1, y1 = bbox
    n = rng.poisson(density * (x1 - x0) * (y1 - y0) * (dmin ** -2 - dmax ** -2))
    D = power_law(n, dmin, dmax, 2.0, rng)
    o = np.argsort(-D)
    return D[o], rng.uniform(x0, x1, n)[o], rng.uniform(y0, y1, n)[o], rng.beta(1.0, 4.0, n)[o]


def crater_layer(bbox, d, sites, rng):
    """A height raster (rows north) of the sites stamped big first: depth/D 0.04-0.19, rim 0.4-4 % of D, flatter
    floors and softer rims when old, ejecta only on fresh ones, up to 12 % elliptic, irregular rims."""
    x0, y0, x1, y1 = bbox
    R = np.zeros((int((y1 - y0) / d) + 1, int((x1 - x0) / d) + 1))
    H, W = R.shape
    D, cx, cy, f = sites
    m = len(D)
    ell, th, ph = 1 + rng.uniform(0, 0.12, m), rng.uniform(0, math.pi, m), rng.uniform(0, 2 * math.pi, (m, 3))
    for i in range(m):
        r, fi = D[i] / 2, f[i]
        xe = 3.0 if fi > 0.5 else 1.6
        ext = xe * r * ell[i]
        i0, i1 = max(int((cy[i] - ext - y0) / d), 0), min(int((cy[i] + ext - y0) / d) + 2, H)
        j0, j1 = max(int((cx[i] - ext - x0) / d), 0), min(int((cx[i] + ext - x0) / d) + 2, W)
        if i0 >= i1 or j0 >= j1:
            continue
        dy = (y0 + np.arange(i0, i1) * d - cy[i])[:, None]
        dx = (x0 + np.arange(j0, j1) * d - cx[i])[None, :]
        c, s = math.cos(th[i]), math.sin(th[i])
        uu, vv = dx * c + dy * s, (-dx * s + dy * c) * ell[i]
        a = np.arctan2(vv, uu)
        x = np.hypot(uu, vv) / r * (1 + 0.05 * np.sin(3 * a + ph[i, 0]) + 0.03 * np.sin(5 * a + ph[i, 1]) + 0.02 * np.sin(8 * a + ph[i, 2]))
        depth, rim = D[i] * (0.04 + 0.15 * fi), D[i] * (0.004 + 0.036 * fi)
        z = -depth * (1 - np.clip(x, 0, 1) ** (2.0 + 2.5 * (1 - fi)))
        z = z + rim * np.exp(-((x - 1) / (0.10 + 0.35 * (1 - fi))) ** 2)
        rays = 1 + 0.6 * np.sin(11 * a + ph[i, 0]) * np.sin(7 * a + ph[i, 1])
        z = z + rim * 0.5 * fi * np.clip(x, 1, None) ** -3 * rays * np.clip((x - 1) / 0.3, 0, 1)
        R[i0:i1, j0:j1] += z * np.clip((xe - x) / (0.3 * xe), 0, 1)
    return R, x0, y0, d


# ------------------------------------------------------------------ the mesh
def to_sphere(x, y, z, radius):
    """Local plane coordinates (x, y from the tangent point, z height) onto a sphere of `radius`, origin kept at the
    tangent point: the ground drops d^2 / 2R away from it, as a real horizon does."""
    d = np.hypot(x, y)
    a = d / radius
    k = np.where(d > 0, np.sin(a) / np.maximum(d, 1e-12), 1.0 / radius)
    return (radius + z) * k * x, (radius + z) * k * y, (radius + z) * np.cos(a) - radius


def fan(T, cam, r_max, px=2.0, cell_min=0.03, cell_max=None, margin_deg=6.0):
    """A polar grid around the camera's ground point covering what the frame sees (plus margin): columns every px
    pixels, rows dr = px r^2 / (f h) clamped to [cell_min, cell_max]. Returns X, Y (rows, cols), cell per row."""
    cell_max = cell_max or 2 * T.d
    h = max(cam.pos[2] - float(T(cam.pos[0], cam.pos[1])), 0.3)
    fwd = -cam.R[:, 2]
    yaw = math.atan2(fwd[1], fwd[0])
    hw, hh = cam.w / 2 / cam.f, cam.h / 2 / cam.f
    rays = np.array([[sx * hw, sy * hh, -1.0] for sx in (-1, 0, 1) for sy in (-1, 0, 1)]) @ cam.R.T
    plan = np.arctan2(rays[:, 1], rays[:, 0]) - yaw
    half = min(math.radians(89), np.abs((plan + np.pi) % (2 * np.pi) - np.pi).max() + math.radians(margin_deg))
    below = -math.asin(np.clip(rays[:, 2] / np.linalg.norm(rays, axis=1), -1, 1).min())   # steepest ray down
    r = max(0.3, 0.6 * h / math.tan(below)) if below > 0.01 else 0.3
    rows = [r]
    while r < r_max:
        r += min(max(px * r * r / (cam.f * h), cell_min), cell_max)
        rows.append(r)
    rows = np.array(rows)
    cols = yaw + np.linspace(-half, half, int(2 * half / (px / cam.f)) + 1)
    X = cam.pos[0] + rows[:, None] * np.cos(cols)[None]
    Y = cam.pos[1] + rows[:, None] * np.sin(cols)[None]
    return X, Y, np.r_[np.diff(rows), np.diff(rows)[-1:]]


def grid_faces(nr, nc):
    i = (np.arange(nr - 1)[:, None] * nc + np.arange(nc - 1)[None]).ravel()
    return np.concatenate([np.stack([i, i + nc + 1, i + 1], 1), np.stack([i, i + nc, i + nc + 1], 1)]).astype(np.int32)


def build(name, T, cam, r_max, radius=None, origin=None, **kw):
    """The terrain object for a camera (needs bpy). radius projects onto a sphere about origin (x, y)."""
    import bpy
    X, Y, cells = fan(T, cam, r_max, **kw)
    Z = T(X, Y, cells[:, None])
    if radius:
        ox, oy = origin if origin is not None else (T.cx, T.cy)
        X, Y, Z = to_sphere(X - ox, Y - oy, Z, radius)
        X, Y = X + ox, Y + oy
    v = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1).astype(np.float32)
    f = grid_faces(*X.shape)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(0, f.size, 3, dtype=np.int32))
    me.update()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob
