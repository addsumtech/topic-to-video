#!/usr/bin/env python3
"""caption_spots — where each caption can sit ON the picture's own ground, covering nothing.

    python3 scripts/caption_spots.py <film_dir> --caps caps.json [--frames work/frames] [--size 56]
        [--x X] [--y Y] [--out work/caption_spots.json]

WHY (2026-11-25). A Numbers tutorial put its captions on a black band under the picture; the user: "底下那个黑色块，
虽然我知道是用于subtitle，但你可以让subtitle很好的融入背景且不影响内容吗" (that black block — make the subtitle blend into
the background without affecting the content). A director-path film has no fixed caption zone: its picture fills
the frame and moves (a chart dragged across, a popover, a push), so a caption's place is MEASURED, not assumed.

ONE HOME, by default (2026-11-26). Every caption sits at the same spot, bottom centre (x = half the width, y = 1012
of 1080). A search that moved each caption to wherever ground was clear made them jump shot to shot. The user: "caption的
位置，我觉得忽上忽下不是很好" (captions bouncing up and down look bad). Re-framing every shot afterwards cost a
re-render of the whole film. So the home is fixed at design: every framing leaves it clear, and this script
VERIFIES it. A film whose picture cannot keep one band clear (a screen recording that fills the frame) may pass
explicit --x/--y candidate lists. Then the search below runs, and the choice gets one line in NOTES.md.

A FULL-SCREEN VERTICAL FILM (9:16) HAS ANOTHER HOME (2026-12-26). The feed lays its own description, buttons and tabs
over the picture; at the landscape home a caption sat at y = 1799 of 1920, under all of them. FEED_SAFE is what TikTok's
"In-Feed Standard LTR" ad template leaves free on 1080x1920: 240 px off the top, 660 off the bottom, 120 at the sides, 180
on the right from y = 840 (ManyPixels and Socialync each measured the template file, read 2026-11-11 and 2026-10-11).
TikTok publishes no figures for ordinary posts; the ad template includes the ad's button, so it errs on the safe side,
and the other vertical feeds are taken to be no worse. Text to be read and the caption home stay inside; the picture
fills the whole frame.

HOW. Render the film once with its captions hidden (the page's own switch), then run this. `caps.json` is
[[t0, t1, text], ...] in film seconds (a caption starting before 0 is checked from frame 0). For each caption, the
first candidate centre (the previous caption's spot first, so captions do not jump; then every --y row by every --x)
whose box — the text's width at --size plus a margin — is QUIET GROUND of one tone on every frame while the caption is
on screen (sampled every 2nd frame) wins. The ground's tone picks the ink: "light" ground → dark text, "dark" ground →
light text. The page then draws each caption at its spot.

QUIET GROUND IS NOT EMPTY GROUND (2026-12-22). It was one: 99.8 % of the box within 18 levels of its median, so sky,
water, a hillside, fog or a lit floor all failed, and the only picture that passed was a flat near-black or off-white
one. 16 of the skill's 23 films are over three-quarters such ground; a 5-minute 3D history film with a landscape behind
every caption, each one easy to read, passed at 5 % of its moments. Two cases now:
  a FLAT ground (a page, a sheet: most of the box is one colour to within FLAT levels): anything else in the box was
    drawn there on purpose, so it is content, and the box fails as before;
  SCENERY (a photograph, a 3D world, a gradient): the letters must read: at most MELT of the box is under 4.5:1 (WCAG)
    against the ink, and at most BUSY of it is detail as fine as the letters' own strokes.
Calibrated on 19 boxes just above that film's captions (13 pass; five of the six that fail have a sunset, people, city
lights or an object's foot in them, one is a faint wave on a flat sky) and on 11 boxes of screens, code, charts and streets
(9 fail; the two that pass hold part of a card on a soft gradient, which the page's own overlap check and the
animatic's sheet must catch). What the pixels cannot know stays with the designer: scenery behind a caption is never
the subject, a face, or anything the line names.
A caption with no clean spot is printed and the exit is 1: change the edit (a framing with empty ground under its
content, a pause in the voice while something sweeps the frame, an action timed after the caption) — never a
strip, a scrim or a smaller caption.

OUTPUT {"<index>": [cx, cy, "light"|"dark"]} (frame px, the caption's centre). Exit 0 all placed, 1 some not,
2 usage error.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = ("usage: caption_spots.py <film_dir> --caps caps.json [--frames work/frames] [--size 56] [--x X] "
          "[--y Y] [--out work/caption_spots.json]")
HOME = (0.5, 1012 / 1080)   # the caption's centre as a share of the frame's width and height
FEED = 1.6                  # a frame at least this tall for its width fills a phone's screen: a feed draws over it
FEED_SAFE = (120 / 1080, 240 / 1920, 900 / 1080, 1260 / 1920)   # left, top, right, bottom of what the feed leaves free
FEED_HOME = (0.5, 1215 / 1920)
MARGIN = 24          # px of empty ground kept around the text on each side
OFF = 18             # a pixel this far (any channel) from the ground's median is not ground
TOLERANCE = 0.002    # share of a box's pixels allowed off the ground (JPEG noise)
FLAT, FLAT_SHARE = 3, 0.6   # most of the box this close to its median: a designed flat ground, not scenery
MELT = 0.09          # scenery: share of the box whose contrast with the ink may be under 4.5:1
BUSY, STROKE = 0.13, 12     # scenery: share of the box with detail of STROKE levels at a letter stroke's scale
FONTS = ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _scenery_tone(a):
    """'light' / 'dark' when a caption reads on this textured ground (the ink that melts least), else None."""
    from scipy import ndimage
    c = a / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ np.array([0.2126, 0.7152, 0.0722])
    white, dark = ((1.05 / (c + 0.05)) < 4.5).mean(), (((c + 0.05) / 0.0565) < 4.5).mean()   # white; #101010-ish ink
    if min(white, dark) > MELT:
        return None
    g = a @ np.array([0.299, 0.587, 0.114])
    if (np.abs(g - ndimage.gaussian_filter(g, 4)) > STROKE).mean() > BUSY:
        return None
    return "dark" if white <= dark else "light"


def ground(regions):
    """'light' / 'dark' when every region (one per sampled frame) is quiet ground of one tone, else None."""
    tones = set()
    for a in regions:
        a = np.asarray(a, dtype=int)
        off = np.abs(a - np.median(a.reshape(-1, 3), 0)).max(2)
        if (off > OFF).mean() <= TOLERANCE:
            tones.add("light" if np.median(a) > 128 else "dark")
        elif (off <= FLAT).mean() >= FLAT_SHARE:
            return None                       # something drawn on a flat ground
        else:
            tone = _scenery_tone(a)
            if tone is None:
                return None
            tones.add(tone)
    return tones.pop() if len(tones) == 1 else None


def feed_safe(w, h):
    """(x0, y0, x1, y1) px a vertical feed's own words and buttons leave free on a full-screen w x h film; None when
    nothing is drawn over a film of this shape."""
    return tuple(round(s * v) for s, v in zip(FEED_SAFE, (w, h, w, h))) if h >= FEED * w else None


def home(w, h):
    """The caption's one home, (x, y) px of its centre, on a w x h frame."""
    x, y = FEED_HOME if feed_safe(w, h) else HOME
    return round(w * x), round(h * y)


def outside_feed(box, w, h):
    """True when a box of words (x0, y0, x1, y1) lies under a feed's tabs, buttons or description on a full-screen
    vertical film. The left margin is taste, not cover (nothing is drawn there), and 2 % of the height is let pass: the
    ad template errs that way, and a delivered film had its captions 1 px over it."""
    s, give = feed_safe(w, h), 0.02 * h
    return bool(s) and (box[1] < s[1] - give or box[2] > s[2] + give or box[3] > s[3] + give)


def box_of(cx, cy, width, size, frame_w, frame_h):
    x0, x1 = int(cx - width / 2 - MARGIN), int(cx + width / 2 + MARGIN)
    y0, y1 = int(cy - size * 0.8), int(cy + size * 0.8)
    if x0 < 16 or x1 > frame_w - 16 or y0 < 0 or y1 > frame_h - 4:
        return None
    return x0, y0, x1, y1


def place(caps, frame_at, widths, xs, ys, size, frame_w, frame_h, n_frames, fps=30.0):
    """caps [[t0, t1, text]], frame_at(i) -> HxWx3 array; returns ({index: [cx, cy, tone]}, [unplaced indices])."""
    spots, bad, prev = {}, [], None
    for k, (t0, t1, _text) in enumerate(caps):
        f0 = min(max(0, int(t0 * fps)), n_frames - 1)
        f1 = max(f0, min(int(t1 * fps), n_frames - 1))
        for c in ([prev] if prev else []) + [(x, y) for y in ys for x in xs]:
            b = box_of(c[0], c[1], widths[k], size, frame_w, frame_h)
            if b is None:
                continue
            tone = ground(frame_at(f)[b[1]:b[3], b[0]:b[2]] for f in range(f0, f1 + 1, 2))
            if tone:
                spots[str(k)] = [c[0], c[1], tone]
                prev = c
                break
        else:
            bad.append(k)
    return spots, bad


def main(argv):
    _c.refuse_unknown(argv, valued=("caps", "frames", "size", "x", "y", "out"), usage=_USAGE)
    args = [a for a in argv if not a.startswith("--") and a not in [_c.argflag(argv, v, None) for v in
                                                                     ("caps", "frames", "size", "x", "y", "out")]]
    if len(args) != 1 or not _c.argflag(argv, "caps", None):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    caps = json.load(open(os.path.join(d, _c.argflag(argv, "caps", None)), encoding="utf-8"))
    frames = os.path.join(d, _c.argflag(argv, "frames", None) or os.path.join("work", "frames"))
    names = sorted(n for n in os.listdir(frames) if n.startswith("f_") and n.endswith(".jpg"))
    if not names:
        print("caption_spots: no f_NNNNN.jpg frames in %s (render the film with its captions hidden first)" % frames,
              file=sys.stderr)
        return 2
    size = int(_c.argflag(argv, "size", None) or 56)
    font = next((ImageFont.truetype(p, size) for p in FONTS if os.path.exists(p)), None)
    widths = [font.getlength(c[2]) if font else 0.55 * size * len(c[2]) for c in caps]
    cache = {}

    def frame_at(i):
        if i not in cache:
            if len(cache) > 64:
                cache.clear()
            cache[i] = np.asarray(Image.open(os.path.join(frames, "f_%05d.jpg" % i)).convert("RGB"))
        return cache[i]
    h, w = frame_at(0).shape[:2]
    xs = [int(v) for v in (_c.argflag(argv, "x", None) or str(home(w, h)[0])).split(",")]
    ys = [int(v) for v in (_c.argflag(argv, "y", None) or str(home(w, h)[1])).split(",")]
    spots, bad = place(caps, frame_at, widths, xs, ys, size, w, h, len(names), _c.plan_fps(d))
    out = os.path.join(d, _c.argflag(argv, "out", None) or os.path.join("work", "caption_spots.json"))
    json.dump(spots, open(out, "w"), indent=0)
    for k, (t0, t1, text) in enumerate(caps):
        s = spots.get(str(k))
        print(("%2d %6.2f-%6.2f  %-26s %s" % (k, t0, t1, "(%d, %d) %s" % tuple(s) if s else "NO CLEAN SPOT", text)))
    print("[caption_spots] %s  %d of %d caption(s) placed on the picture's own ground -> %s" % (
        "OK" if not bad else "RED", len(spots), len(caps), out))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
