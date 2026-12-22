#!/usr/bin/env python3
"""film_siblings — does this film look like the ones already made, and does its picture fill the frame?

    python3 scripts/film_siblings.py <film_dir> [--images design/keyframes] [--films ~/.topic-to-video/films] [--out design/siblings.jpg]

Writes ONE sheet: each keyframe on the left, beside the three delivered frames closest to it (from the six-frame strips
film_deliver keeps), and prints for each keyframe its `void` share and those neighbours. Look at the sheet; it is made
to be looked at, not passed. ADVISORY: exit 0 whatever it finds, 2 on a usage error.

WHY (2026-12-22). "Design away from the past films" was an instruction to open 26 strips and remember them, and films
kept coming out alike: in 16 of 23 more than three quarters of the picture was near-black or off-white, whatever the
subject (the planet's core, a phone, a price list). Nobody saw it because each film was judged alone.

WHAT IT MEASURES (above the caption band, on a small copy of the frame):
  void   the share that is flat near-black or flat off-white: ground that shows nothing. A night sky, a snowfield or a
         lone object may earn it, and then the treatment says why; a mechanism floating in navy has not.
  near   distance to a delivered frame by its palette (where its light, dark and colour sit, in proportion) and its
         layout (a coarse luminance map): 0 = the same picture. Under NEAR it is named.
Exit 0 written · 2 usage error or no images.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

FILMS = os.path.expanduser("~/.topic-to-video/films")
CAPTION_TOP = 0.80
DARK, PALE, FLAT = 45, 200, 3.0     # luminance under / over which ground is near-black / off-white; flat = local spread
NEAR = 0.35
_USAGE = "usage: film_siblings.py <film_dir> [--images DIR] [--films DIR] [--out PATH]"


def _top(im):
    im = im.convert("RGB")
    return im.crop((0, 0, im.width, max(1, int(im.height * CAPTION_TOP))))


def void(im):
    """Share of the picture (above the caption band) that is flat near-black or flat, colourless off-white."""
    from scipy import ndimage
    im = _top(im)
    a = np.asarray(im.resize((320, max(8, round(320 * im.height / im.width))), Image.BILINEAR), float)
    y = a @ np.array([0.299, 0.587, 0.114])
    sd = np.sqrt(np.maximum(ndimage.uniform_filter(y * y, 9) - ndimage.uniform_filter(y, 9) ** 2, 0))
    sat = a.max(2) - a.min(2)
    return float(((sd < FLAT) & ((y < DARK) | ((y > PALE) & (sat < 30)))).mean())


def signature(im):
    """(palette, layout): a 4x4x4 colour histogram, and a 16x9 luminance map."""
    im = _top(im)
    a = np.asarray(im.resize((64, 36), Image.BILINEAR), int)
    k = (a[..., 0] // 64) * 16 + (a[..., 1] // 64) * 4 + a[..., 2] // 64
    h = np.bincount(k.ravel(), minlength=64) / k.size
    return h, np.asarray(im.convert("L").resize((16, 9), Image.BILINEAR), float) / 255


def distance(p, q):
    return float(0.5 * (0.5 * np.abs(p[0] - q[0]).sum()) + 0.5 * min(1.0, 2.5 * np.abs(p[1] - q[1]).mean()))


def cells(strip):
    """The six frames of a delivered strip (3 x 2, as film_deliver tiles it)."""
    w, h = strip.width // 3, strip.height // 2
    return [strip.crop((c * w, r * h, (c + 1) * w, (r + 1) * h)) for r in range(2) for c in range(3)]


def main(argv):
    _c.refuse_unknown(argv, valued=("images", "films", "out"), usage=_USAGE)
    vals = [_c.argflag(argv, v, None) for v in ("images", "films", "out")]
    args = [a for a in argv if not a.startswith("--") and a not in vals]
    if len(args) != 1:
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    src = os.path.join(d, vals[0] or os.path.join("design", "keyframes"))
    mine = sorted(p for e in ("png", "jpg", "jpeg") for p in glob.glob(os.path.join(src, "*." + e)))
    if not mine:
        print("film_siblings: no images in %s" % src, file=sys.stderr)
        return 2
    lib = []
    for p in sorted(glob.glob(os.path.join(os.path.expanduser(vals[1] or FILMS), "*.jpg"))):
        name = os.path.splitext(os.path.basename(p))[0]
        if name != os.path.basename(d):
            lib += [(name, c, signature(c)) for c in cells(Image.open(p).convert("RGB"))]
    W, H, GAP = 480, 270, 34
    sheet = Image.new("RGB", (4 * W + 24, len(mine) * (H + GAP)), (16, 16, 18))
    pen, voids = ImageDraw.Draw(sheet), []
    for r, p in enumerate(mine):
        im = Image.open(p).convert("RGB")
        v, s = void(im), signature(im)
        voids.append(v)
        near, seen = [], set()
        for dist, name, c in sorted(((distance(s, x[2]), x[0], x[1]) for x in lib), key=lambda x: x[0]):
            if name not in seen:               # one frame per film: three different films, not one film three times
                seen.add(name)
                near.append((dist, name, c))
            if len(near) == 3:
                break
        for i, (label, pic) in enumerate([("%s   void %d%%" % (os.path.basename(p), round(100 * v)), im)]
                                         + [("%s   %.2f" % (n, dist), c) for dist, n, c in near]):
            t = pic.copy()
            t.thumbnail((W, H))
            x, y = i * W + (24 if i else 0), r * (H + GAP)
            sheet.paste(t, (x + (W - t.width) // 2, y + GAP - 8))
            pen.text((x + 6, y + 6), label, fill=(255, 214, 120))
        close = ["%s %.2f" % (n, dist) for dist, n, _ in near if dist < NEAR]
        print("%-28s void %3d%%   %s" % (os.path.basename(p), round(100 * v),
                                         "looks like " + ", ".join(close) if close else "unlike the delivered films"))
    out = os.path.join(d, vals[2] or os.path.join("design", "siblings.jpg"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.save(out, quality=88)
    print("[film_siblings] mean void %d%%, %d delivered frame(s) compared -> %s"
          % (round(100 * float(np.mean(voids))), len(lib), out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
