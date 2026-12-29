#!/usr/bin/env python3
"""render_queue — a film's Blender shots: rough ones for the cut, one final-quality frame of each, the hours after the user has
seen them.

    python3 scripts/render_queue.py <film_dir>                         # where every shot stands, and the hours left
    python3 scripts/render_queue.py <film_dir> drafts [s10 | all]      # 0. every shot small, for the rough cut -> design/drafts_*.jpg
    python3 scripts/render_queue.py <film_dir> stills [s10 s11 | all]  # 1. a final frame of each -> design/final_stills_*.jpg
    python3 scripts/render_queue.py <film_dir> run s10 s11 | all       # 2. approved: draw these shots whole (hours; background)
    python3 scripts/render_queue.py <film_dir> same s10 | all          # code they share was edited: is their picture the same?

Each shot is one file, <film_dir>/renders/<id>.json (its frames go to <film_dir>/clips/<id>/rgba/). A scene in the plate API
(references/blender-plates.md):
    {"scene": "scenes/s10.py", "seconds": 4.3, "engine": "cycles", "samples": 24, "env": true, "params": {}, "look": 52}
or the film's own Blender script; the command is Blender itself, {out} the folder and {frames} the numbers it must draw, {width}
(or {height}) and {samples} what it draws them with, so that it can be drawn small and with fewer samples:
    {"command": "blender -b -P work/room.py -- shot=s10 res={width} spp={samples} dir={out} frames=[{frames}]", "samples": 24,
     "frames": [0, 128], "ext": "jpg"}
Optional: "fps" and "size" (else the film's rate, 1920x1080), "look" (the frame to show; else the middle one), and for an
own script "cwd" and "code" (globs of what it is drawn with; else the .py files beside the script).

`drafts` draws every third frame (--every N) at half the width and 6 samples into clips/<id>/draft/probe/, for the page to place, and
judges the film's real captions on them at their real size. Only a draft whose code changed is drawn again; one that fails is
gone and named, so that no older picture stands for it.
`stills` draws one frame per shot at the clip's own size and samples (and the frame after it, which times it), names what
surface_qa finds (SOFT, CLAY), and says how long each whole shot takes. SHOW THE SHEETS TO THE USER; `run` is their yes. A shot of
TRIAL_FRAMES or more is tried with fewer samples and keeps the fewest that draw the same picture (fewer_samples).
A shot's still, frames and yes belong to the code it is drawn with (its "code": by default the .py files beside its script; a
texture or model you replace under the same name is seen only when "code" names it); in a script that shots share, what is named after another shot is not
part of it (blender_clip.code_of).
`run` draws one shot at a time, gives the GPU to any look between two frames (scripts/gpu_turn.py), goes on where it was
stopped, checks each clip against a second Blender process (blender_clip.py) and tries a failed shot twice. It reads
renders/ again before each shot and a second `run` only adds its shots to the one that is going, so a shot is rendered as
soon as it is right while others are still being built. A shot edited after its still was seen is not drawn: new still first.
`same` keeps the hours: frames drawn by an earlier version of the code are compared with six drawn by the present one, and
stay when they are alike. Only those six are looked at; an edit to a shot's own movement needs `stills` and `run`.

WHY (the heartbeat film, 2026-12-22/23, 23.5 h). The user had approved a low-resolution animatic and saw final quality only
when all 2,241 frames were done, 7 h later: five shots were soft, and drawing them again took 5.8 h more, where one frame
of each would have shown it in ten minutes. The finals also waited until the last shot was built, while the GPU stood idle
between the builders' looks; and the queue that did all this was written by hand, twice.

Exit 0 done · 1 a shot failed (its log is named) · 2 usage error, or an unreadable shot file · 3 shots wait for a (new) still.
"""
import contextlib
import glob
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import blender_clip as bc  # noqa: E402
import gpu_turn  # noqa: E402

SHEET_ROWS = 6
SAME = 2.0           # 0-255: the worst 1/12 x 1/12 tile's mean difference under which two frames are one picture (the same
#                      frame from two processes, saved as JPEG: 0.96; a slightly simpler texture: 3.1)
SAME_FRAMES = 6
TRIES = 2
TRIAL_FRAMES = 48    # from two seconds on, fewer samples are worth a try before the hours
MIN_SAMPLES = 6
DETAIL, BOIL = 0.90, 1.5      # see loses()
DRAFT_EVERY = 3
DRAFT_ROWS = 7


class Own(bc.Clip):
    """A shot drawn by the film's own Blender script."""

    def __init__(self, film, name, d, fps, w, h, blender, scripts=None):
        self.film, self.name, self.fps, self.w, self.h = os.path.abspath(film), name, fps, w, h
        self.out = os.path.join(self.film, "clips", name)
        first, last = d["frames"]
        self.nums, self.ext = list(range(int(first), int(last) + 1)), d.get("ext", "png")
        self.cwd = os.path.join(self.film, d.get("cwd", ""))
        self.words = shlex.split(d["command"])
        if "{frames}" not in d["command"] or "{out}" not in d["command"]:
            raise ValueError('"command" needs {frames} and {out}')
        self.samples = d.get("samples")
        if "{samples}" in d["command"] and not isinstance(self.samples, int):
            raise ValueError('"command" asks for {samples}: give "samples"')
        self.path_traced = "{samples}" in d["command"]
        self.small = "{width}" in d["command"] or "{height}" in d["command"]
        if self.words[0] == "blender":
            self.words[0] = blender
        self.say = "own script"
        script = script_of(self.film, d)
        globs = d.get("code") or ([os.path.join(os.path.dirname(script), "*.py")] if script else [])
        files = sorted({p for g in globs for p in glob.glob(os.path.join(self.film, g))})
        if not files:
            raise ValueError('no code found: name what it is drawn with in "code"')
        import hashlib
        parts = bc.code_of(files, self.film, name, scripts)
        self.key = hashlib.sha256(json.dumps([d["command"], w, h, parts] + ([self.samples] if self.samples else [])).encode()).hexdigest()

    def cmd(self, kind, frames):
        w, h, n = self.quality(kind)
        fill = {"{frames}": ",".join(map(str, frames)), "{out}": os.path.dirname(self.frame(0, kind)),
                "{width}": str(w), "{height}": str(h), "{samples}": str(n)}
        out = []
        for x in self.words:
            for a, b in fill.items():
                x = x.replace(a, b)
            out.append(x)
        return out


def script_of(film, d):
    """The script a shot file's frames are drawn by: its scene, or what its command gives Blender (else its first .py)."""
    if d.get("scene"):
        return os.path.join(film, d["scene"])
    words = shlex.split(d.get("command") or "")
    p = next((words[i + 1] for i, x in enumerate(words[:-1]) if x in ("-P", "--python")), None) or \
        next((x for x in words if x.endswith(".py")), None)
    return os.path.join(film, d.get("cwd", ""), p) if p else None


def size_of(d):
    return tuple(int(v) for v in d.get("size", "1920x1080").lower().split("x"))


def load(film, name, blender, scripts=None):
    """The shot renders/<name>.json as a clip; `scripts`: {id: script} of all the film's shots."""
    from _common import plan_fps
    d = json.load(open(os.path.join(film, "renders", name + ".json"), encoding="utf-8"))
    fps = d.get("fps") or plan_fps(film)
    fps = int(fps) if float(fps) == int(fps) else fps
    w, h = size_of(d)
    if "command" in d:
        c = Own(film, name, d, fps, w, h, blender, scripts)
    else:
        p = lambda k: os.path.join(film, d[k]) if d.get(k) else None      # noqa: E731
        if not os.path.isfile(p("scene") or ""):
            raise ValueError("no scene script at %s" % p("scene"))
        c = bc.Clip(film, name, p("scene"), max(1, round(d["seconds"] * fps)), fps, w, h, d.get("engine", "cycles"),
                    d.get("samples", 64), bool(d.get("env")), json.dumps(d.get("params", {})), p("screen"), blender, scripts)
    c.look = d.get("look", c.nums[len(c.nums) // 2])
    if c.look not in c.nums:
        raise ValueError('"look" %s is not one of the frames %d-%d' % (c.look, c.nums[0], c.nums[-1]))
    return c


def shots(film, names=None):
    """{id: clip} of the shot files, or of the named ones; an unreadable one is a ValueError that names it."""
    import blender_plate
    blender = blender_plate.blender_bin() or "blender"
    there = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(film, "renders", "*.json")))
    if not there:
        raise ValueError("no shots: write one file per Blender shot, %s (see render_queue.py's docstring)"
                         % os.path.join(film, "renders", "<id>.json"))
    lost = [n for n in names or [] if n not in there]
    if lost:
        raise ValueError("no %s in %s" % (", ".join(n + ".json" for n in lost), os.path.join(film, "renders")))
    out, scripts = {}, {}
    for n in there:                                         # one that cannot be read is named below, if it is asked for
        with contextlib.suppress(OSError, ValueError, AttributeError):
            scripts[n] = script_of(film, json.load(open(os.path.join(film, "renders", n + ".json"), encoding="utf-8")))
    for n in names or there:
        try:
            out[n] = load(film, n, blender, scripts)
        except (KeyError, TypeError, ValueError, OSError) as e:
            raise ValueError("renders/%s.json: %s" % (n, "it needs %s" % e if isinstance(e, KeyError) else e)) from None
    return out


def state(c):
    """(word, frames there): done · earlier (its frames are by earlier code) · approved · seen? (its still is current) · none."""
    n, rec, look = len(c.have()), c.rec(), c.rec("look.json")
    if n == len(c.nums) and rec.get("stands") and rec.get("key") == c.key:
        return "done", n
    if look.get("key") != c.key:
        return ("earlier", n) if n and rec.get("key") not in (None, c.key) else ("none", n)
    return ("approved" if look.get("ok") else "seen?"), n if rec.get("key") == c.key else 0


def left(c):
    """Seconds this shot still takes, at its own measured pace (None: not measured)."""
    s = c.rec().get("s") or c.rec("look.json").get("s")
    word, n = state(c)
    return 0.0 if word == "done" else None if s is None else (len(c.nums) - n + 4) * s


def span(s):
    return "%.1f h" % (s / 3600) if s >= 5400 else "%.0f min" % max(1, s / 60)


class Awake:
    """Asks this computer not to doze off while frames are drawn (no setting is changed; it ends with this process), and
    says how long it slept all the same: a shut lid or an empty battery sleeps a laptop whatever is asked."""

    def __init__(self):
        self.t, self.told = (time.time(), time.monotonic()), 60
        if sys.platform == "darwin" and shutil.which("caffeinate"):
            subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())])

    def say(self):
        s = (time.time() - self.t[0]) - (time.monotonic() - self.t[1])          # the second clock stands still in a sleep
        if s > self.told + 60:
            self.told = s
            print("[render_queue] this computer was asleep for %s since the start, and drew nothing then: keep its lid open "
                  "and its charger in" % span(s), flush=True)


SAY = {"done": "done", "earlier": "drawn before its code was edited: `same %s`", "approved": "approved, to be drawn",
       "seen?": "still to show the user: then `run %s`", "none": "no still of what it is now: `stills %s`"}


def status(film, cs):
    total, dark = 0.0, 0
    for c in cs.values():
        word, n = state(c)
        t = left(c)
        total, dark = total + (t or 0), dark + (t is None)
        s = c.rec().get("s") or c.rec("look.json").get("s")
        print("%-8s %4d/%-4d  %-9s %-9s %s" % (c.name, n, len(c.nums), "%.1f s/f" % s if s else "", span(t) if t else "",
                                              SAY[word] % c.name if "%s" in SAY[word] else SAY[word]))
    print("%d shots, %d frames; left to draw: %s%s" % (len(cs), sum(len(c.nums) for c in cs.values()), span(total) if total else "0",
                                                       ", and %d shot(s) not timed yet" % dark if dark else ""))


def closest(im, side):
    """The side x side crop at 100 % where the picture has the most to judge (a coarse texture, no caption)."""
    import numpy as np
    from scipy.ndimage import gaussian_filter as blur, uniform_filter
    L = np.asarray(im.convert("L"), dtype="float32")
    e = uniform_filter(np.abs(blur(L, 4) - blur(L, 8)), side, mode="constant")
    h, w = L.shape
    r = side // 2
    e = e[r:max(r + 1, int(h * .8) - r), r:max(r + 1, w - r)]
    y, x = np.unravel_index(int(e.argmax()), e.shape)
    return im.crop((x, y, x + side, y + side))


def sheets(film, cs):
    """design/final_stills_N.jpg: per shot its whole frame and a crop at 100 %, with what surface_qa finds."""
    import surface_qa
    from PIL import Image, ImageDraw, ImageFont
    rows = []
    for c in cs:
        look = c.rec("look.json")
        im = Image.open(c.frame(look["frame"], "look"))
        if im.mode == "RGBA":
            im = Image.alpha_composite(Image.new("RGBA", im.size, (24, 24, 26, 255)), im)
        im = im.convert("RGB")
        m = surface_qa.stills([c.frame(look["frame"], "look")])[0][1]
        soft = m["sharp"] is not None and m["sharp"] < surface_qa.SOFT
        flags = (["SOFT %.2f" % m["sharp"]] if soft else []) + (["CLAY"] if m["clay"] >= surface_qa.CLAY_SHARE else [])
        side = min(540 if im.width >= im.height else 800, im.width, im.height)
        whole = im.resize((round(im.width * side / im.height), side), Image.LANCZOS)
        for x0, y0, x1, y1 in m["at"] if soft else []:       # where it is soft: a glow and a missing texture score alike
            ImageDraw.Draw(whole).rectangle((x0 * whole.width, y0 * side, x1 * whole.width - 2, y1 * side - 2), outline=(255, 40, 40))
        rows.append((whole, closest(im, side),
                     "%s   frame %d   %.1f s a frame x %d = %s   %s" % (c.name, look["frame"], look["s"], len(c.nums),
                                                                      span(look["s"] * len(c.nums)), "  ".join(flags)), flags))
        for f in flags:
            print("[render_queue] %s %s%s: open %s at 100 %%" % (c.name, f, " (%s, outlined)" % surface_qa.soft_where(m)
                                                                 if f.startswith("SOFT") else "", c.frame(look["frame"], "look")))
    d = os.path.join(film, "design")
    os.makedirs(d, exist_ok=True)
    for p in glob.glob(os.path.join(d, "final_stills_*.jpg")):
        os.remove(p)
    out, font = [], ImageFont.load_default(24)
    for p in range(0, len(rows), SHEET_ROWS):
        part = rows[p:p + SHEET_ROWS]
        sheet = Image.new("RGB", (max(a.width + b.width + 8 for a, b, *_ in part), sum(a.height + 44 for a, *_ in part)), "white")
        dr, y = ImageDraw.Draw(sheet), 0
        for a, b, label, flags in part:
            dr.text((8, y + 6), label, fill="#b00020" if flags else "black", font=font)
            sheet.paste(a, (0, y + 40))
            sheet.paste(b, (a.width + 8, y + 40))
            y += a.height + 44
        out.append(os.path.join(d, "final_stills_%d.jpg" % (p // SHEET_ROWS + 1)))
        sheet.save(out[-1], quality=92)
    return out


def pace(c, kind, ask):
    """Seconds a frame of the last draw() took: from its first frame to the next (the whole draw when it was one frame, or
    when the computer slept in between)."""
    t = [os.path.getmtime(c.frame(f, kind)) for f in ask[:2]]
    return min(abs(t[-1] - t[0]), c.last) if len(t) > 1 else c.last


def still_seen(c):
    """True when the still the user said yes to is what the changed code still draws: one frame tells, at that still's own
    samples, and the yes stays. WHY: an edit to code that shots share asks for every still again, not for every yes."""
    from PIL import Image
    old = c.rec("look.json")
    if not old.get("ok") or old.get("frame") != c.look or not os.path.isfile(c.frame(c.look, "look")):
        return False
    c.trial = old.get("samples")
    shutil.rmtree(os.path.join(c.out, "trial"), ignore_errors=True)
    alike = bc.draw(c, "trial", [c.look]) and tiles(*(Image.open(c.frame(c.look, k)) for k in ("look", "trial"))) <= SAME
    shutil.rmtree(os.path.join(c.out, "trial"), ignore_errors=True)
    if alike:
        bc.ledger(c, 1, "still of %s (%s)" % (c.name, c.say))
        c.rec("look.json", key=c.key)
        print("[render_queue] %s: the new code draws the picture the user said yes to: it stays approved" % c.name)
    return alike


def loses(full, less):
    """What fewer samples cost, in words, or None: full and less are the same frames, the first two of them neighbours.
    Two things only, the ones seen at 100 % on nine shots of two films drawn at 24, 12, 8, 6 and 4 samples (2026-12-28): fine
    texture that the denoiser wipes flat (a concrete floor's grain: 80 % of it left at 12, 55 % at 4), and a plain wall that
    boils from frame to frame. The mean difference of the pictures says neither."""
    import numpy as np
    from scipy.ndimage import gaussian_filter as blur
    a, b = ([np.asarray(im.convert("L"), dtype="float32") for im in x] for x in (full, less))
    n = max(16, min(a[0].shape) // 12)

    def tile(x, f=np.std):
        h, w = x.shape[0] // n, x.shape[1] // n
        return f(x[:h * n, :w * n].reshape(h, n, w, n), axis=(1, 3))
    grain = [tile(blur(x, 1) - blur(x, 4)) for x in a]
    kept = [(tile(y - blur(y, 1)) / np.maximum(tile(x - blur(x, 1)), 0.05))[g > 1.0] for x, y, g in zip(a, b, grain)]
    left_ = min([float(np.percentile(k, 5)) for k in kept if k.size], default=1.0)
    if left_ < DETAIL:
        return "keeps %.0f %% of the finest texture" % (100 * left_)
    plain = (grain[0] < 0.6) & (tile(a[0], np.mean) > 8) & (tile(a[0], np.mean) < 245)
    boil = tile(blur((b[1] - b[0]) - (a[1] - a[0]), 2))[plain] if len(a) > 1 else plain[:0]
    if boil.size and np.percentile(boil, 95) > BOIL:
        return "plain ground boils"
    return None


def fewer_samples(c, ask, s):
    """(samples, seconds a frame) the shot is to be drawn with: half of what its shot file asks for, or a quarter, when they
    draw the same picture. The still is then the one of those samples: the user sees what they get. What a frame takes does not
    decide (timed on one frame while the machine was busy, 12 samples looked no faster than 24): fewer are never slower."""
    from PIL import Image
    full = [Image.open(c.frame(f, "look")).copy() for f in ask]
    n, s0, why, d = c.samples, s, "", os.path.join(c.out, "trial")
    for fewer in (c.samples // 2, c.samples // 4):
        if fewer < MIN_SAMPLES:
            break
        c.trial = fewer
        shutil.rmtree(d, ignore_errors=True)
        if not bc.draw(c, "trial", ask):
            break
        bc.ledger(c, len(ask), "trial of %s (%d samples)" % (c.name, fewer))
        t, lost = pace(c, "trial", ask), loses(full, [Image.open(c.frame(f, "trial")) for f in ask])
        if lost:
            why = "%d %s" % (fewer, lost)
            break
        n, s = fewer, min(s, t)
        for f in ask:
            os.replace(c.frame(f, "trial"), c.frame(f, "look"))
    shutil.rmtree(d, ignore_errors=True)
    if n != c.samples:
        print("[render_queue] %s: %d samples draw the same picture as %d%s: about %.1f s a frame instead of %.1f, %s less in all"
              % (c.name, n, c.samples, " (%s)" % why if why else "", s, s0, span((s0 - s) * len(c.nums))))
    elif why:
        print("[render_queue] %s: stays at %d samples (%s)" % (c.name, n, why))
    return n, s


def drafts(film, cs, every):
    """Every shot small and rough, each `every`th frame, for the rough cut; its captions judged where they will stand."""
    lost, blocked, rows, big = [], [], [], []
    cues, spans = spoken(film)
    awake = Awake()
    for c in cs.values():
        awake.say()
        want = sorted({*c.nums[::every], c.nums[-1]})
        rec, d = c.rec("draft.json"), os.path.join(c.out, "draft")
        if (rec.get("key"), rec.get("every")) != (c.key, every) or not all(os.path.isfile(c.frame(f, "draft")) for f in want):
            shutil.rmtree(d, ignore_errors=True)            # an older picture never stands for this one
            print("[render_queue] %s: %d draft frames" % (c.name, len(want)), flush=True)
            if not bc.draw(c, "draft", want):
                shutil.rmtree(d, ignore_errors=True)
                lost.append(c.name)
                continue
            bc.ledger(c, len(want), "draft of %s (%s)" % (c.name, c.say))
            c.rec("draft.json", key=c.key, every=every)
            if not c.small:
                big.append(c.name)
        rows.append((c, want))
    awake.say()
    for c, want in rows:
        blocked += [(c.name, *x) for x in under_captions(c, want, cues, spans.get(c.name))]
    for p in draft_sheets(film, rows, cues, spans):
        print("[render_queue] look at %s (first, middle and last draft of each shot, its captions at the film's home)" % p)
    if rows:
        print("[render_queue] the page places them from %s" % os.path.relpath(os.path.dirname(rows[0][0].frame(0, "draft")), film)
              .replace(rows[0][0].name, "<id>", 1))
    if big:
        print("[render_queue] drawn at full size and slow, their command names no {width}: %s" % ", ".join(big))
    loose = [c.name for c, _w in rows if not timed(c, spans.get(c.name))]
    if cues and loose:
        print("[render_queue] captions not judged on %s: the page moves or holds these pictures, or shot_plan.json does not name them; "
              "animatic.py --page judges them" % ", ".join(loose))
    for name, f, text, why in blocked:
        print("CAPTION HOME  %s frame %d: %s (\"%s\"): move the camera, the light or the thing, never the caption" % (name, f, why, text))
    if lost:
        print("[render_queue] NOT DRAWN: %s (their older drafts are gone; logs in clips/<id>/draft.log)" % ", ".join(lost))
    return 1 if lost or blocked else 0


def spoken(film):
    """([(t0, t1, caption)], {shot id: (start, end)}) from timeline.json and shot_plan.json, as far as they exist."""
    import animatic

    def read(n):
        p = os.path.join(film, n)
        return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}
    spans = {s["id"]: (float(s["start"]), float(s["end"])) for s in read("shot_plan.json").get("shots") or [] if "start" in s and "end" in s}
    return animatic.caption_chunks(read("timeline.json").get("lines") or []), spans


def timed(c, span):
    """True when a frame's number is its moment in the shot (its last frame is held to the shot's end). Not so for a picture
    larger than the film's frame, which the page travels over, and for a few numbered pictures, which it cuts between."""
    n, sizes = c.nums[-1] - c.nums[0] + 1, []
    for p in glob.glob(os.path.join(c.film, "renders", "*.json")):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            sizes.append(size_of(json.load(open(p, encoding="utf-8"))))
    return bool(span) and c.w * c.h == min(w * h for w, h in sizes) and (n == 1 or n / c.fps > (span[1] - span[0]) / 4)


def on_screen(c, want, cues, span):
    """[(caption, the drafted frames it stands on)]; the clip starts with its shot."""
    out = []
    for t0, t1, text in cues if timed(c, span) else []:
        a, b = max(t0, span[0]) - span[0], min(t1, span[1]) - span[0]
        if b - a > 0.1:                                      # less is a cue's own rounding
            at = [f for f in want if a <= (f - c.nums[0]) / c.fps < b]
            out.append((text, at or [max([f for f in want if (f - c.nums[0]) / c.fps <= a] or want[:1])]))
    return out


def under_captions(c, want, cues, span):
    """[(frame, caption, what is wrong)] where a caption's home is not quiet ground on the shot's drafts."""
    import animatic
    import caption_spots
    import numpy as np
    from PIL import Image
    out = []
    for text, at in on_screen(c, want, cues, span):
        x0, y0, x1, y1 = animatic.caption_box(text, c.w, c.h)[2]
        tones = []
        for f in at:
            im = Image.open(c.frame(f, "draft"))
            if "A" in im.getbands() and np.asarray(im.getchannel("A")).min() < 250:
                break                                        # the page draws the ground behind it: animatic.py judges that
            a = np.asarray(im.convert("RGB").resize((c.w, c.h), Image.LANCZOS))
            tones.append(caption_spots.ground([a[max(0, y0):y1, max(0, x0):x1]]))
            if not tones[-1]:
                out.append((f, text, "its caption does not stand on quiet ground"))
                break
        else:
            if len(set(tones)) > 1:
                out.append((at[0], text, "the ground of its caption turns from %s to %s" % (tones[0], next(x for x in tones if x != tones[0]))))
    return out


def draft_sheets(film, rows, cues, spans):
    """design/drafts_N.jpg: first, middle and last draft of each shot, with the caption of that moment at its home."""
    import animatic
    from PIL import Image, ImageDraw, ImageFont
    d, out, font = os.path.join(film, "design"), [], ImageFont.load_default(20)
    os.makedirs(d, exist_ok=True)
    for p in glob.glob(os.path.join(d, "drafts_*.jpg")):
        os.remove(p)
    for p in range(0, len(rows), DRAFT_ROWS):
        part = rows[p:p + DRAFT_ROWS]
        size = [(640, round(640 * c.h / c.w)) if c.w >= c.h else (360, round(360 * c.h / c.w)) for c, _w in part]
        three = [sorted({w[0], w[len(w) // 2], w[-1]}) for _c, w in part]
        sheet = Image.new("RGB", (max(w * len(t) + 8 for (w, _h), t in zip(size, three)), sum(h + 32 for _w, h in size)), (24, 24, 26))
        g, y = ImageDraw.Draw(sheet), 0
        for (c, want), (w, h), shown in zip(part, size, three):
            words = on_screen(c, want, cues, spans.get(c.name))
            for k, f in enumerate(shown):
                im = Image.open(c.frame(f, "draft"))
                if "A" in im.getbands():
                    im = Image.alpha_composite(Image.new("RGBA", im.size, (24, 24, 26, 255)), im.convert("RGBA"))
                im = im.convert("RGB").resize((w, h), Image.LANCZOS)
                text = next((t for t, at in words if f in at), None)
                if text:
                    animatic.draw_caption(im, text)
                sheet.paste(im, (k * (w + 4), y + 28))
                g.text((k * (w + 4) + 6, y + 3), "%s   frame %d" % (c.name, f), fill="white", font=font)
            y += h + 32
        out.append(os.path.join(d, "drafts_%d.jpg" % (p // DRAFT_ROWS + 1)))
        sheet.save(out[-1], quality=90)
    return out


def tiles(a, b):
    """The mean difference (0-255) of the worst 1/12 x 1/12 tile of two pictures."""
    import numpy as np
    A, B = (np.asarray(im.convert("RGBA"), dtype="float32") for im in (a, b))
    if A.shape != B.shape:
        return 255.0
    d = np.abs(A - B).max(axis=2)
    h, w = d.shape[0] // 12, d.shape[1] // 12
    return float(d[:h * 12, :w * 12].reshape(12, h, 12, w).mean(axis=(1, 3)).max())


def stills(film, cs, asked_all):
    """Draw the still of every shot that has none of what it is now, and the sheets of all that have one."""
    from PIL import Image
    failed, awake = [], Awake()
    for c in cs.values():
        awake.say()
        if state(c)[0] not in (("none",) if asked_all else ("none", "earlier")):
            continue
        if still_seen(c):
            continue
        i = c.nums.index(c.look)
        ask = c.nums[i:i + 2] if i + 1 < len(c.nums) else [c.look] + c.nums[max(0, i - 1):i]
        long = c.path_traced and len(c.nums) >= TRIAL_FRAMES
        if long:
            ask.append(max((c.nums[0], c.nums[-1]), key=lambda f: abs(f - c.look)))
        print("[render_queue] %s: frame %d at final quality" % (c.name, c.look), flush=True)
        if not bc.draw(c, "look", ask):
            failed.append(c.name)
            continue
        size = Image.open(c.frame(c.look, "look")).size
        if size != (c.w, c.h):
            print("render_queue: %s draws %dx%d, its shot file says %dx%d" % (c.name, *size, c.w, c.h), file=sys.stderr)
            failed.append(c.name)
            continue
        bc.ledger(c, len(ask), "still of %s (%s)" % (c.name, c.say))
        n, s = c.samples, pace(c, "look", ask)
        if long:
            n, s = fewer_samples(c, ask, s)
        c.rec("look.json", key=c.key, frame=c.look, s=round(s, 2), ok=False, samples=n)
    awake.say()
    have = [c for c in shots(film).values() if c.rec("look.json").get("key") == c.key]
    if have:
        for p in sheets(film, have):
            print("[render_queue] SHOW THE USER %s (each shot whole, and its richest part at 100 %%)" % p)
        t = [left(c) for c in have]
        print("[render_queue] these %d shots take about %s to draw whole, as fast as this machine drew just now. After the user's "
              "yes: render_queue.py %s run <ids>|all. A laptop keeps its lid open and its charger in for all of that: shut, it "
              "sleeps and draws nothing" % (len(have), span(sum(x or 0 for x in t)), film))
    if failed:
        print("render_queue: no still of %s" % ", ".join(failed), file=sys.stderr)
    return 1 if failed else 0


@contextlib.contextmanager
def alone(film):
    """True for the one `run` of this film, False while another is going."""
    if gpu_turn.fcntl is None:
        yield True
        return
    with open(os.path.join(film, "renders", ".run"), "a+") as fh:
        try:
            gpu_turn.fcntl.flock(fh, gpu_turn.fcntl.LOCK_EX | gpu_turn.fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def run(film, cs):
    waits = []
    for c in cs.values():
        word, _n = state(c)
        if word == "seen?":
            c.rec("look.json", ok=True)
        elif word in ("none", "earlier"):
            waits.append(c.name)
    with alone(film) as mine:
        if not mine:
            print("[render_queue] a run of this film is going on: it takes the approved shots next")
            return 3 if waits else 0
        tries, t0, drawn, awake = {}, time.time(), 0, Awake()
        while True:
            now = shots(film)                                   # read again: shots are added while this runs
            todo = [c for c in now.values() if state(c)[0] == "approved" and tries.get(c.name, 0) < TRIES]
            if not todo:
                break
            c = todo[0]
            total = sum(left(x) or 0 for x in todo)
            print("[render_queue] %s %s: %d frames; approved and left: %d shot(s), %s (about %s)" % (
                time.strftime("%H:%M"), c.name, len(c.nums) - state(c)[1], len(todo), span(total),
                time.strftime("%H:%M", time.localtime(time.time() + total))), flush=True)
            n = c.quality("clip")[2]
            if (c.rec().get("key"), c.rec().get("samples", n)) != (c.key, n):
                for f in c.have():
                    os.remove(c.frame(f))
            c.rec(key=c.key, stands=False, s=None, samples=n)
            ok, new = bc.draw_clip(c)
            drawn += new
            awake.say()
            if new:
                bc.ledger(c, new, "clip %s (%s)" % (c.name, c.say))
            if ok:
                c.rec(stands=True)
                bc.preview(c)
            else:
                tries[c.name] = tries.get(c.name, 0) + 1
                print("[render_queue] %s FAILED (logs in %s)%s" % (c.name, c.out,
                                                         ": once more" if tries[c.name] < TRIES else ": left out"), flush=True)
    bad = [n for n, k in tries.items() if k >= TRIES]
    print("[render_queue] %d frames in %s%s" % (drawn, span(time.time() - t0), "; FAILED: " + ", ".join(bad) if bad else ""))
    if waits:
        print("[render_queue] not drawn, no still of what they are now was seen: %s" % ", ".join(waits))
    return 1 if bad else 3 if waits else 0


def same(film, cs):
    """Do frames drawn by earlier code still show what the present code draws? Alike: they get the present key."""
    from PIL import Image
    changed = []
    for c in cs.values():
        have = c.have()
        if c.rec().get("key") in (None, c.key) or not have:
            continue
        ask = sorted({have[round(i * (len(have) - 1) / (SAME_FRAMES - 1))] for i in range(SAME_FRAMES)})
        if not bc.draw(c, "probe", ask):
            return 1
        far = {f: tiles(*(Image.open(c.frame(f, k)) for k in ("clip", "probe"))) for f in ask}
        bc.ledger(c, len(ask), "same? %s (%s)" % (c.name, c.say))
        worst = max(far, key=far.get)
        if far[worst] <= SAME:
            look = c.rec("look.json")
            if look.get("key") == c.rec().get("key"):
                c.rec("look.json", key=c.key)
            c.rec(key=c.key)
            print("[render_queue] %s: the same picture (frames %s; worst tile %.1f of 255), its %d frames stay"
                  % (c.name, ", ".join(map(str, ask)), far[worst], len(have)))
        else:
            changed.append(c.name)
            print("[render_queue] %s: ANOTHER picture (frame %d differs by %.1f of 255): `stills %s`, then `run %s`"
                  % (c.name, worst, far[worst], c.name, c.name))
    return 3 if changed else 0


def main(argv):
    every = DRAFT_EVERY
    if "--every" in argv[:-1] and argv[argv.index("--every") + 1].isdigit():
        i = argv.index("--every")
        every, argv = max(1, int(argv[i + 1])), argv[:i] + argv[i + 2:]
    if not argv or not os.path.isdir(argv[0]) or argv[1:2] and argv[1] not in ("drafts", "stills", "run", "same") \
            or argv[1:] == ["run"] or any(a.startswith("-") for a in argv[1:]):
        print("usage: render_queue.py <film_dir> [drafts [ids|all] [--every %d] | stills [ids|all] | run <ids>|all | same <ids>|all]"
              % DRAFT_EVERY, file=sys.stderr)
        return 2
    film, verb, names = os.path.abspath(argv[0]), (argv[1:2] or ["status"])[0], argv[2:]
    whole_film = not names or names == ["all"]
    gpu_turn.end_with_me()
    try:
        cs = shots(film, None if whole_film else names)
        if verb == "status":
            status(film, cs)
            return 0
        if verb == "drafts":
            return drafts(film, cs, every)
        return stills(film, cs, whole_film) if verb == "stills" else {"run": run, "same": same}[verb](film, cs)
    except ValueError as e:
        print("render_queue: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
