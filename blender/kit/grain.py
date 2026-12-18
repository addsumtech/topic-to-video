"""Grain measured from a real photo, never guessed (pure numpy, no Blender). Why: the runway v2 finish added a guessed
sensor noise ~2x the reference's, chroma-blotchy, and the viewer read the whole frame (rain included) as noise
(2026-12-18).

    ref = grain.measure(ref_rgb)                 # sRGB floats 0..1 (H, W, 3) at the OUTPUT size
    out = grain.match(render_rgb, ref, seed=f)   # add just enough luma + chroma noise to measure like the reference

`measure` reads the noise where a picture has none of its own: the flattest dark tiles (luma within `band`), as the
std of a 3x3 high-pass, in luma and in chroma (B-Y, R-Y). The same estimator is applied to the render, so its bias
cancels: `match` adds the difference in quadrature, corrected for what the high-pass sees of the added field.
Keep the reference at the delivery size (a 6000 px photo resized to 1920 averages its grain away)."""
import numpy as np

KR, KB = 0.2126, 0.0722                            # Rec.709 luma


def _ycc(rgb):
    rgb = np.asarray(rgb, np.float32)
    y = KR * rgb[..., 0] + (1 - KR - KB) * rgb[..., 1] + KB * rgb[..., 2]
    return y, rgb[..., 2] - y, rgb[..., 0] - y


def _box3(a):
    p = np.pad(a, 1, mode="edge")
    return sum(p[i:i + a.shape[0], j:j + a.shape[1]] for i in range(3) for j in range(3)) / 9.0


def _hp(a):
    return a - _box3(a)


def measure(rgb, band=(0.01, 0.25), tile=16, flattest=0.25):
    """{"luma", "chroma": noise std (0..1 sRGB units) in the flattest `flattest` share of the tiles whose mean luma
    is in `band`, "tiles": how many}. Refuses a picture with fewer than 8 such tiles."""
    y, cb, cr = _ycc(rgb)
    h, w = (y.shape[0] // tile) * tile, (y.shape[1] // tile) * tile
    t = lambda a: a[:h, :w].reshape(h // tile, tile, w // tile, tile)
    mean = t(y).mean(axis=(1, 3))
    structure = t(_box3(_box3(y))).std(axis=(1, 3))          # low-frequency content: edges, gradients
    hy, hc = t(_hp(y)).std(axis=(1, 3)), np.sqrt((t(_hp(cb)).std(axis=(1, 3)) ** 2 + t(_hp(cr)).std(axis=(1, 3)) ** 2) / 2)
    m = (mean >= band[0]) & (mean <= band[1])
    if m.sum() < 8:
        raise ValueError("grain.measure: %d tiles with mean luma in %s; need 8" % (m.sum(), band))
    s = structure[m]
    keep = s <= np.quantile(s, flattest)
    return {"luma": float(np.median(hy[m][keep])), "chroma": float(np.median(hc[m][keep])), "tiles": int(keep.sum())}


def _field(shape, rng, blur):
    n = rng.standard_normal(shape).astype(np.float32)
    if blur > 0:                                       # a debayered / resized sensor's grain is not single-pixel
        k = np.exp(-0.5 * (np.arange(-2, 3) / blur) ** 2)
        k /= k.sum()
        n = np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 1, n)
        n = np.apply_along_axis(lambda c: np.convolve(c, k, "same"), 0, n)
    return n / n.std()


def _seen(blur):
    """What the 3x3 high-pass reads of a unit-std field of this blur (measured, seed-fixed)."""
    f = _field((256, 256), np.random.default_rng(12345), blur)
    return float(_hp(f).std())


def add(rgb, luma, chroma, seed=0, blur=0.6):
    """rgb + a luma field of std `luma` and two chroma fields of std `chroma` (B-Y, R-Y), clipped to 0..1."""
    rgb = np.asarray(rgb, np.float32)
    rng = np.random.default_rng(seed)
    sh = rgb.shape[:2]
    dy = _field(sh, rng, blur) * luma
    db, dr = _field(sh, rng, blur) * chroma, _field(sh, rng, blur) * chroma
    r, b = dy + dr, dy + db
    g = (dy - KR * r - KB * b) / (1 - KR - KB)
    return np.clip(rgb + np.stack([r, g, b], -1), 0.0, 1.0)


def match(rgb, ref, seed=0, blur=0.6, band=(0.01, 0.25)):
    """Add grain so `measure(out)` reads like the reference's `ref` (a measure() dict): the missing std in
    quadrature in luma and chroma separately, scaled by what the high-pass sees of the field. A render already
    noisier than the reference gets nothing added (it says so in the returned dict's "short")."""
    have = measure(rgb, band)
    k = _seen(blur)
    need = {c: max(ref[c] ** 2 - have[c] ** 2, 0.0) ** 0.5 / k for c in ("luma", "chroma")}
    out = add(rgb, need["luma"], need["chroma"], seed, blur)
    return out, {"added": need, "before": have, "short": [c for c in ("luma", "chroma") if have[c] > ref[c]]}
