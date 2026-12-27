#!/usr/bin/env python3
"""photo_print — a real photograph in a film stays the photograph: fill the frame with its own ground, bring a built
world to its print, and catch a person cut out of one picture and pasted on another.

    python3 scripts/photo_print.py ground <photo> <out.jpg> --scale S --at X,Y [--size 1920x1080] [--crop x,y,w,h]
    python3 scripts/photo_print.py tone <photo> [--scale S] [--world <in.png|folder> --out <out.png|folder>]
    python3 scripts/photo_print.py check <film_dir> [--page film.html]
    python3 scripts/photo_print.py check <photo> --with <frame.png> --without <frame.png>

ground   the WHOLE photograph (or its --crop, in its own pixels) at --scale with its top left corner at --at, on a frame
         of --size, its own ground carried on past its edges: the broad tone of the edge continues and the paper's own
         grain is made new from it (no mirrored tile). REFUSED at a scale over 1 (past its own pixels), and where an
         edge that shows is not plain (a street, a crowd): fill the frame with the photograph, or show it as an object.
tone     for a world built around a single-tone photograph (a sepia or grey print): `<photo>.print.svg`, a filter that
         gives any part of a page the print's tones (`style="filter:url(img/x.print.svg#print)"` on the world, not on
         the photograph), and `<photo>.grain.png`, its grain at --scale, laid over the world with
         `mix-blend-mode:overlay`. --world does the same to a picture or a folder of rendered frames. REFUSED for a
         colour photograph: its tones do not say what a world's colours should be.
check    does a person cut out of a photograph belong to the frame around them? With a film folder: every cut-out (a
         picture with transparency whose record leads to a sourced photograph) on every shot of the page, drawn with
         and without. With two frames: any engine (hide the photograph and render again). Exit 1 on:
         - PASTED: the photograph is single-tone and the world around it has other colours at the same brightness;
         - RECOLOURED: the photograph was given colours it does not have (tinted skin, a coloured dress);
         - a colour photograph's cut-out in a built scene (nothing measured can vouch for that join);
         - a cut-out whose shot does not say it is a reconstruction. One print makes the join invisible, so the frame
           reads as a genuine document: images_ok.json {"<cut-out>": {"from": ..., "label": "<the words on screen>"}}.
         A cut-out that is a THING in the scene (a paper figure, a print on a desk, lit by it) says so:
         {"from": ..., "object": "<what it is>"}, and is not judged.

WHY (2026-12-27). A trial film on Nellie Bly led with the two women's real photographs, cut out, hand-tinted and set
on a modelled sea, deck and platform. Every idea was right and every frame read as pasted; the user: "确实会有一种拼接感"
(there really is a pasted look). Its designer had written the cure down (one print, one grain) and then coloured the
photographs to match the world. The same moment on the whole, untouched photograph was better in minutes.
MEASURED. The colour difference (CIELAB a*b*) between the person and the rest at the same lightness, weighted by how
much of both there is: 11 real single-tone photographs, split by depth, 0.0-3.8; the three composites 9.1, 11.5 and
14.4; the same three given one print 0.6-1.0. PASTED = 6. In COLOUR photographs the same number runs from 2 to 29, and
grain and sharpness overlap in both kinds, so they are not judged.
BLIND SPOTS: the light's direction, the scale, the perspective and the cut edge itself: look at the frame at 100 %.
A photograph drawn into a 2D canvas is not found on a page: use --with / --without.
Exit 0 clean / written, 1 refused or a problem, 2 usage error.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = ("usage: photo_print.py ground <photo> <out.jpg> --scale S --at X,Y [--size WxH] [--crop x,y,w,h] | "
          "tone <photo> [--scale S] [--world in --out out] | check <film_dir> [--page film.html] | "
          "check <photo> --with a.png --without b.png")
PASTED = 6.0              # CIELAB a*b* at equal lightness (measured above)
SINGLE = 6.0              # a print's own spread around its tone curve, 90th percentile, under this = one tone
PLAIN = 9.0               # L* an edge may wander from its broad tone and still be ground
MIN_AREA = 0.01           # of the frame: a smaller cut-out is a detail
PICS = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")


class Refused(Exception):
    pass


def _rgb(path):
    import numpy as np
    from PIL import Image, ImageOps
    return np.asarray(ImageOps.exif_transpose(Image.open(path)).convert("RGB"), np.float32)


def luma(a):
    import numpy as np
    return a @ np.array([.299, .587, .114], np.float32)


def lab(rgb):
    import numpy as np
    a = np.asarray(rgb, np.float32) / 255
    lin = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    m = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]], np.float32)
    x = lin @ m.T / np.array([.9505, 1, 1.089], np.float32)
    f = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def tones(L, mask, n=20):
    """(mean a*b* per lightness bin, pixels per bin, 90th percentile distance from those means) of the masked pixels."""
    import numpy as np
    px = L[mask]
    b = np.clip((px[:, 0] / 100 * n).astype(int), 0, n - 1)
    c = np.bincount(b, minlength=n).astype(np.float64)
    ab = np.stack([np.bincount(b, px[:, k], n) / np.maximum(c, 1) for k in (1, 2)], -1)
    return ab, c, float(np.percentile(np.hypot(*(px[:, 1:] - ab[b]).T), 90))


def gap(L, a, b):
    """How far two regions' colours are apart at the same lightness, weighted by what they share."""
    import numpy as np
    A, ca, _ = tones(L, a)
    B, cb, _ = tones(L, b)
    w = np.minimum(ca / max(ca.sum(), 1), cb / max(cb.sum(), 1))
    return float((w * np.hypot(*(A - B).T)).sum() / max(w.sum(), 1e-6))


def is_single_tone(rgb):
    import numpy as np
    s = max(1, int(min(rgb.shape[:2]) // 500))
    L = lab(rgb[::s, ::s])
    return tones(L, np.ones(L.shape[:2], bool))[2] <= SINGLE


# ── the whole photograph, its ground carried on ───────────────────────────────────────────────────────────────

def _blur(a, sigma):
    """A wide gaussian of an H x W x 3 picture, done small: the eye cannot tell, and a frame takes a second, not ten."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage as nd
    k = max(1, int(sigma / 4))
    h, w = a.shape[:2]
    out = []
    for i in range(3):
        c = Image.fromarray(a[..., i].astype(np.float32))
        c = np.asarray(c.resize((max(1, w // k), max(1, h // k)), Image.BOX))
        out.append(np.asarray(Image.fromarray(nd.gaussian_filter(c, sigma / k, mode="nearest")).resize((w, h), Image.BICUBIC)))
    return np.stack(out, -1)


def _spot_noise(patch, h, w, rng):
    """A new texture h x w with the patch's own grain (random-phase: white noise convolved with the patch)."""
    import numpy as np
    p = patch - patch.mean((0, 1))
    H, W = max(h, p.shape[0]), max(w, p.shape[1])
    n = np.fft.rfft2(rng.standard_normal((H, W)))
    out = np.stack([np.fft.irfft2(n * np.fft.rfft2(p[..., k], (H, W)), (H, W)) for k in range(3)], -1)
    return (out / np.sqrt(p.shape[0] * p.shape[1]))[:h, :w].astype(np.float32)


def carry_ground(photo, scale, at, size, crop=None):
    """The photograph (float RGB array) at `scale`, top left at `at`, its ground carried on over a W x H frame."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage as nd
    if scale > 1:
        raise Refused("a scale of %.2f shows the photograph past its own pixels (1.0 at most)" % scale)
    if crop:
        x, y, w, h = crop
        photo = photo[y:y + h, x:x + w]
    im = Image.fromarray(photo.astype(np.uint8))
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    a = np.asarray(im, np.float32)
    h, w = a.shape[:2]
    (W, H), (x, y) = size, at
    if x >= W or y >= H or x + w <= 0 or y + h <= 0:
        raise Refused("the photograph is outside the frame")
    feather = max(8, int(.12 * min(w, h)))
    m = max(2, feather // 12)                               # the outermost pixels are the print's worn edge
    vis = (slice(max(0, -y), min(h, H - y)), slice(max(0, -x), min(w, W - x)))
    broad = _blur(a, max(6, feather / 3))
    Lp = lab(np.stack([nd.gaussian_filter(a[..., k], 2) for k in range(3)], -1))[..., 0]
    bands = {"left": (x > 0, (vis[0], slice(m, feather))), "right": (x + w < W, (vis[0], slice(w - feather, w - m))),
             "top": (y > 0, (slice(m, feather), vis[1])), "bottom": (y + h < H, (slice(h - feather, h - m), vis[1]))}
    shown = [k for k, (s, _b) in bands.items() if s]
    for k in shown:
        b = Lp[bands[k][1]]
        off = float(np.percentile(np.abs(b - nd.gaussian_filter(b, feather / 2, mode="nearest")), 97))
        if off > PLAIN:
            raise Refused("its %s edge is not plain ground (%.0f L* of picture in it): nothing true can be carried on "
                          "there. Fill the frame with the photograph, crop to a plain edge, or show it as an object" % (k, off))
    if not shown:
        return a[-y:H - y, -x:W - x]
    yy = np.clip(np.arange(H) - y, m, h - 1 - m)
    xx = np.clip(np.arange(W) - x, m, w - 1 - m)
    base = broad[yy][:, xx]
    gx, gy = np.arange(W) - x, np.arange(H) - y
    ramp = np.ones((H, W), np.float32)
    for k, d in (("left", gx[None, :]), ("right", (w - 1 - gx)[None, :]), ("top", gy[:, None]), ("bottom", (h - 1 - gy)[:, None])):
        if k in shown:
            ramp = ramp * np.clip((d - m) / float(feather - m), 0, 1)
    out_of = 1 - ramp * ramp * (3 - 2 * ramp)               # 1 outside the print, 0 well inside it
    smooth = _blur(base, feather / 2)
    band = a[bands[shown[0]][1]]                            # the paper's grain only: a wider tone in it would streak
    patch = band - np.stack([nd.gaussian_filter(band[..., k], 6, mode="nearest") for k in range(3)], -1)
    if patch.shape[0] < patch.shape[1]:
        patch = patch.transpose(1, 0, 2)
    n = patch.shape[1]                                      # its quietest stretch: no hair or hem in the grain
    patch = min((patch[i:i + n] for i in range(0, max(1, patch.shape[0] - n), max(1, n // 2))), key=lambda q: float(q.std()))
    ground = smooth + _spot_noise(patch, H, W, np.random.default_rng(7))
    full = np.zeros((H, W, 3), np.float32)
    ys, xs = max(0, y), max(0, x)
    full[ys:min(H, y + h), xs:min(W, x + w)] = a[vis]
    return np.clip(full * (1 - out_of[..., None]) + ground * out_of[..., None], 0, 255)


# ── a world in the photograph's print ─────────────────────────────────────────────────────────────────────────

def print_of(rgb, scale=1.0):
    """{lut: 256 x RGB by a world's brightness, ink, paper, grain} of a single-tone photograph as shown at `scale`."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage as nd
    if not is_single_tone(rgb):
        raise Refused("a colour photograph: its tones do not say what a world's colours should be. Show it whole "
                      "(ground), or as an object in the scene")
    if scale < 1:
        im = Image.fromarray(rgb.astype(np.uint8))
        rgb = np.asarray(im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS), np.float32)
    Y = luma(rgb)
    ink, paper = np.percentile(Y, [.5, 99.5])
    b = np.clip(np.round(Y).astype(int), 0, 255).ravel()
    c = np.bincount(b, minlength=256).astype(np.float64)
    k = nd.gaussian_filter1d(c, 5) + 1e-9
    curve = np.stack([nd.gaussian_filter1d(np.bincount(b, rgb[..., i].ravel(), 256), 5) / k for i in range(3)], -1)
    y = ink + np.arange(256) / 255 * (paper - ink)          # a world's black is the print's ink, its white the paper
    lut = np.stack([np.interp(y, np.arange(256), curve[:, i]) for i in range(3)], -1)
    r = Y - nd.gaussian_filter(Y, 1.2)
    s = nd.gaussian_filter(Y, 2.5)
    g = np.hypot(nd.sobel(s, 0), nd.sobel(s, 1))
    flat = (g <= np.percentile(g, 30)) & (Y > ink + 8) & (Y < paper - 4)       # clipped paper carries no grain
    grain = float(1.4826 * np.median(np.abs(r[flat]))) if flat.sum() > 500 else 0.0
    return {"lut": lut, "ink": float(ink), "paper": float(paper), "grain": grain}


def _grain(shape, std, seed=11):
    """Zero-mean film grain about a pixel and a half across, `std` levels."""
    import numpy as np
    from scipy import ndimage as nd
    n = nd.gaussian_filter(np.random.default_rng(seed).standard_normal(shape), .7, mode="wrap")
    r = n - nd.gaussian_filter(n, 1.2, mode="wrap")
    return (n * std / (1.4826 * np.median(np.abs(r)))).astype(np.float32)


def to_print(rgb, pr):
    """A world (float RGB) in the print `pr`."""
    import numpy as np
    out = np.stack([np.interp(luma(rgb), np.arange(256), pr["lut"][:, i]) for i in range(3)], -1)
    return np.clip(out + _grain(rgb.shape[:2], pr["grain"])[..., None], 0, 255)


def write_tone(photo, pr):
    """<photo>.print.svg and <photo>.grain.png beside the photograph."""
    import numpy as np
    from PIL import Image
    stem = os.path.splitext(photo)[0]
    t = [" ".join("%.4f" % (v / 255) for v in pr["lut"][np.linspace(0, 255, 33).astype(int), i]) for i in range(3)]
    row = ".299 .587 .114 0 0 "
    with open(stem + ".print.svg", "w", encoding="utf-8") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg"><filter id="print" color-interpolation-filters="sRGB" x="0" y="0" '
                'width="1" height="1"><feColorMatrix values="%s0 0 0 1 0"/><feComponentTransfer>%s</feComponentTransfer>'
                '</filter></svg>\n' % (row * 3, "".join('<feFunc%s type="table" tableValues="%s"/>' % (c, v) for c, v in zip("RGB", t))))
    g = np.clip(127.5 + _grain((1080, 1920), pr["grain"]), 0, 255).astype(np.uint8)
    Image.fromarray(g).save(stem + ".grain.png")
    return stem + ".print.svg", stem + ".grain.png"


# ── does the person belong to the frame? ──────────────────────────────────────────────────────────────────────

def judge(photo, with_, without):
    """[problem] for one cut-out: `photo` the source photograph, the frame drawn with and without it (float RGB)."""
    import numpy as np
    from scipy import ndimage as nd
    if with_.shape != without.shape:
        raise ValueError("the two frames differ in size")
    m = np.abs(with_ - without).max(-1) > 10
    m = nd.binary_opening(nd.binary_closing(m, iterations=3), iterations=2)
    if m.mean() < MIN_AREA:
        return []
    if not is_single_tone(photo):
        return ["a colour photograph's cut-out in a built scene: nothing measured can vouch for that join. Show the "
                "photograph whole, or as an object in the scene"]
    world = ~nd.binary_dilation(m, iterations=4)
    L = lab(with_)
    out = []
    P = lab(photo[::2, ::2]).reshape(-1, 1, 3)
    person = L[nd.binary_erosion(m, iterations=2)].reshape(-1, 1, 3)
    both = np.concatenate([P, person])
    k = np.zeros(both.shape[:2], bool)
    k[:len(P)] = True
    g = gap(both, k, ~k)
    if g > PASTED:
        out.append("RECOLOURED: the photograph's colours in the frame are %.1f from its own (%.0f at most). Leave it as it "
                   "is; the world comes to the photograph" % (g, PASTED))
    if world.mean() > .05:
        g = gap(L, m, world)
        if g > PASTED:
            out.append("PASTED: at the same brightness the world is %.1f from the person's colours (%.0f at most; a real "
                       "print is under 4). Give the world the photograph's print (photo_print.py tone), or show the "
                       "photograph whole" % (g, PASTED))
    return out


def cut_outs(film_dir):
    """{film-relative picture: (its source photograph, its images_ok entry)} for every cut-out the film page names: a
    picture with real transparency whose record leads to a sourced photograph."""
    import imagefetch
    import numpy as np
    from PIL import Image
    decl, out = imagefetch._declared(film_dir), {}
    for rel in imagefetch.film_pictures(film_dir):
        path = os.path.join(film_dir, rel)
        if not os.path.isfile(path) or imagefetch.provenance(film_dir, rel, decl)[0] not in ("sourced", "derived"):
            continue
        im = Image.open(path)
        if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
            continue
        if (np.asarray(im.convert("RGBA"))[..., 3] < 128).mean() < .05:
            continue
        src, seen = rel, set()
        while isinstance(decl.get(src), dict) and decl[src].get("from") and src not in seen:
            seen.add(src)
            src = os.path.normpath(decl[src]["from"])
        out[rel] = (src, decl.get(rel) if isinstance(decl.get(rel), dict) else {})
    return out


HIDE = r"""((name) => { const is = (u) => { try { return u && decodeURIComponent(new URL(u, location.href).pathname).endsWith('/' + name); } catch (e) { return false; } };
  let n = 0;
  for (const e of document.querySelectorAll('img')) if (is(e.currentSrc || e.src)) { e.style.setProperty('visibility', 'hidden', 'important'); n++; }
  for (const e of document.querySelectorAll('body *')) { const m = getComputedStyle(e).backgroundImage.match(/url\(["']?([^"')]+)/);
    if (m && is(m[1])) { e.style.setProperty('background-image', 'none', 'important'); n++; } }
  for (const st of ((window.Stage3D && window.Stage3D.stages) || [])) st.scene.traverse((o) => { const im = o.material && o.material.map && o.material.map.image;
    if (im && is(im.currentSrc || im.src)) { o.material.visible = false; n++; } });
  return n; })(%s)"""
SAYS = r"""((w) => { const f = (s) => s.replace(/\s+/g, ' ').trim().toLowerCase();
  for (const e of document.querySelectorAll('body *')) { if (!f(e.textContent).includes(f(w)) || [...e.children].some((c) => f(c.textContent).includes(f(w)))) continue;
    let a = 1; for (let p = e; p && p.nodeType === 1; p = p.parentElement) { const s = getComputedStyle(p); a *= s.visibility === 'hidden' || s.display === 'none' ? 0 : parseFloat(s.opacity); }
    if (a >= 0.5) return true; } return false; })(%s)"""


def check_page(film_dir, page="film.html", at=.85):
    """[(shot id, picture, problem)] for every cut-out on every shot of the page, at its settled moment."""
    import tempfile
    cuts = cut_outs(film_dir)
    cuts = {k: v for k, v in cuts.items() if not v[1].get("object")}
    if not cuts:
        return []
    import _filmpage as fp
    import register_qa
    shots = json.load(open(os.path.join(film_dir, "shot_plan.json"), encoding="utf-8"))["shots"]
    port, srv = fp.serve(film_dir)
    out = []
    try:
        p = fp.FilmPage(port, page)
        try:
            with tempfile.TemporaryDirectory() as td:
                for s in shots:
                    t = float(s["start"]) + (float(s["end"]) - float(s["start"])) * at
                    p.seek(t)
                    seen = {register_qa.rel_path(u) for u in (p.ev(register_qa.PROBE) or {})}
                    for rel in sorted(seen & set(cuts)):
                        src, decl = cuts[rel]
                        a, b = os.path.join(td, "a.png"), os.path.join(td, "b.png")
                        p.seek(t)
                        p.shot(a, "png")
                        if not decl.get("label"):
                            out.append((s["id"], rel, "a cut-out person in a made scene, and no words on the shot say it is a "
                                                      "reconstruction (images_ok.json \"label\")"))
                        elif not p.ev(SAYS % json.dumps(decl["label"])):
                            out.append((s["id"], rel, "its label %r is not on the shot" % decl["label"]))
                        p.ev(HIDE % json.dumps(rel.replace(os.sep, "/")))
                        if p.ev("!!(window.Stage3D && window.Stage3D.stages && window.Stage3D.stages.length)"):
                            p.seek(t)
                            p.ev(HIDE % json.dumps(rel.replace(os.sep, "/")))
                        p.shot(b, "png")
                        out += [(s["id"], rel, x) for x in judge(_rgb(os.path.join(film_dir, src)), _rgb(a), _rgb(b))]
                        p.close()
                        p = fp.FilmPage(port, page)          # what was hidden is back on a fresh page only
        finally:
            p.close()
    finally:
        srv.shutdown()
    return out


def _nums(s, n, what, cast=int):
    try:
        v = tuple(cast(x) for x in s.replace("x", ",").split(","))
        assert len(v) == n
        return v
    except (ValueError, AssertionError, AttributeError):
        raise ValueError("%s wants %d numbers, got %r" % (what, n, s))


def main(argv):
    valued = ("scale", "at", "size", "crop", "world", "out", "page", "with", "without")
    _c.refuse_unknown(argv, valued=valued, usage=_USAGE)
    opt = {k: _c.argflag(argv, k) for k in valued}
    args = [a for a in argv if not a.startswith("--") and a not in [v for v in opt.values() if v]]
    if len(args) < 2 or args[0] not in ("ground", "tone", "check") or not os.path.exists(args[1]):
        print(_USAGE if len(args) < 2 or args[0] not in ("ground", "tone", "check") else "[photo_print] no such file: %s" % args[1])
        return 2
    import numpy as np
    from PIL import Image
    try:
        if args[0] == "ground":
            if len(args) != 3 or not (opt["scale"] and opt["at"]):
                print(_USAGE)
                return 2
            a = carry_ground(_rgb(args[1]), float(opt["scale"]), _nums(opt["at"], 2, "--at"),
                             _nums(opt["size"] or "1920x1080", 2, "--size"), opt["crop"] and _nums(opt["crop"], 4, "--crop"))
            Image.fromarray(a.astype(np.uint8)).save(args[2], quality=95)
            print("[photo_print] %s: the whole photograph on its own ground. Declare it in images_ok.json {\"from\": <the photograph>}" % args[2])
            return 0
        if args[0] == "tone":
            pr = print_of(_rgb(args[1]), float(opt["scale"] or 1))
            print("[photo_print] ink %.0f, paper %.0f, grain %.1f levels" % (pr["ink"], pr["paper"], pr["grain"]))
            if bool(opt["world"]) != bool(opt["out"]):
                print(_USAGE)
                return 2
            if not opt["world"]:
                print("[photo_print] wrote %s and %s" % write_tone(args[1], pr))
                return 0
            src = [opt["world"]]
            if os.path.isdir(opt["world"]):
                src = [os.path.join(opt["world"], f) for f in sorted(os.listdir(opt["world"])) if f.lower().endswith(PICS)]
                os.makedirs(opt["out"], exist_ok=True)
            for s in src:
                o = os.path.join(opt["out"], os.path.basename(s)) if os.path.isdir(opt["world"]) else opt["out"]
                Image.fromarray(to_print(_rgb(s), pr).astype(np.uint8)).save(o)
            print("[photo_print] %d picture(s) in the photograph's print" % len(src))
            return 0
        if os.path.isdir(args[1]):
            bad = check_page(args[1], opt["page"] or "film.html")
        else:
            if not (opt["with"] and opt["without"]):
                print(_USAGE)
                return 2
            bad = [("frame", args[1], x) for x in judge(_rgb(args[1]), _rgb(opt["with"]), _rgb(opt["without"]))]
    except Refused as e:
        print("[photo_print] refused: %s" % e)
        return 1
    except (ValueError, OSError) as e:
        print("[photo_print] %s" % e)
        return 2
    for sid, rel, x in bad:
        print("  RED %s %s: %s" % (sid, rel, x))
    print("[photo_print] %s" % ("%d problem(s)" % len(bad) if bad else "OK: no cut-out reads as pasted"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
