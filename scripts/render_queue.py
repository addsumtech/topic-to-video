#!/usr/bin/env python3
"""render_queue — a film's Blender shots: one final-quality frame of each first, the hours after the user has seen them.

    python3 scripts/render_queue.py <film_dir>                         # where every shot stands, and the hours left
    python3 scripts/render_queue.py <film_dir> stills [s10 s11 | all]  # 1. a final frame of each -> design/final_stills_*.jpg
    python3 scripts/render_queue.py <film_dir> run s10 s11 | all       # 2. approved: draw these shots whole (hours; background)
    python3 scripts/render_queue.py <film_dir> same s10 | all          # code they share was edited: is their picture the same?

Each shot is one file, <film_dir>/renders/<id>.json (its frames go to <film_dir>/clips/<id>/rgba/). A scene in the plate API
(references/blender-plates.md):
    {"scene": "scenes/s10.py", "seconds": 4.3, "engine": "cycles", "samples": 24, "env": true, "params": {}, "look": 52}
or the film's own Blender script; the command is Blender itself, {out} the folder and {frames} the numbers it must draw:
    {"command": "blender -b -P work/room.py -- shot=s10 res=1920 dir={out} frames=[{frames}]", "frames": [0, 128], "ext": "jpg"}
Optional: "fps" and "size" (else the film's rate, 1920x1080), "look" (the frame to show; else the middle one), and for an
own script "cwd" and "code" (globs of what it is drawn with; else the .py files beside the script).

`stills` draws one frame per shot at the clip's own size and samples (and the frame after it, which times it), names what
surface_qa finds (SOFT, CLAY), and says how long each whole shot takes. SHOW THE SHEETS TO THE USER; `run` is their yes.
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


class Own(bc.Clip):
    """A shot drawn by the film's own Blender script."""

    def __init__(self, film, name, d, fps, w, h, blender):
        self.film, self.name, self.fps, self.w, self.h = os.path.abspath(film), name, fps, w, h
        self.out = os.path.join(self.film, "clips", name)
        first, last = d["frames"]
        self.nums, self.ext = list(range(int(first), int(last) + 1)), d.get("ext", "png")
        self.cwd = os.path.join(self.film, d.get("cwd", ""))
        self.words = shlex.split(d["command"])
        if "{frames}" not in d["command"] or "{out}" not in d["command"]:
            raise ValueError('"command" needs {frames} and {out}')
        if self.words[0] == "blender":
            self.words[0] = blender
        self.say = "own script"
        script = next((self.words[i + 1] for i, x in enumerate(self.words[:-1]) if x in ("-P", "--python")), None)
        globs = d.get("code") or ([os.path.join(os.path.dirname(os.path.join(self.cwd, script)), "*.py")] if script else [])
        files = sorted({p for g in globs for p in glob.glob(os.path.join(self.film, g))})
        if not files:
            raise ValueError('no code found: name what it is drawn with in "code"')
        import blender_plate as bp
        import hashlib
        parts = [[os.path.relpath(p, self.film), bp._code_sha(p) if p.endswith(".py") else [os.path.getsize(p), os.path.getmtime(p)]]
                 for p in files]
        self.key = hashlib.sha256(json.dumps([d["command"], w, h, parts]).encode()).hexdigest()

    def cmd(self, kind, frames):
        fill = {"{frames}": ",".join(map(str, frames)), "{out}": os.path.dirname(self.frame(0, kind))}
        out = []
        for x in self.words:
            for a, b in fill.items():
                x = x.replace(a, b)
            out.append(x)
        return out


def load(film, name, blender):
    """The shot renders/<name>.json as a clip."""
    from _common import plan_fps
    d = json.load(open(os.path.join(film, "renders", name + ".json"), encoding="utf-8"))
    fps = d.get("fps") or plan_fps(film)
    fps = int(fps) if float(fps) == int(fps) else fps
    w, h = (int(v) for v in d.get("size", "1920x1080").lower().split("x"))
    if "command" in d:
        c = Own(film, name, d, fps, w, h, blender)
    else:
        p = lambda k: os.path.join(film, d[k]) if d.get(k) else None      # noqa: E731
        if not os.path.isfile(p("scene") or ""):
            raise ValueError("no scene script at %s" % p("scene"))
        c = bc.Clip(film, name, p("scene"), max(1, round(d["seconds"] * fps)), fps, w, h, d.get("engine", "cycles"),
                    d.get("samples", 64), bool(d.get("env")), json.dumps(d.get("params", {})), p("screen"), blender)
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
    out = {}
    for n in names or there:
        try:
            out[n] = load(film, n, blender)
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
        flags = (["SOFT %.2f" % m["sharp"]] if m["sharp"] is not None and m["sharp"] < surface_qa.SOFT else []) + \
                (["CLAY"] if m["clay"] >= surface_qa.CLAY_SHARE else [])
        side = min(540 if im.width >= im.height else 800, im.width, im.height)
        rows.append((im.resize((round(im.width * side / im.height), side), Image.LANCZOS), closest(im, side),
                     "%s   frame %d   %.1f s a frame x %d = %s   %s" % (c.name, look["frame"], look["s"], len(c.nums),
                                                                      span(look["s"] * len(c.nums)), "  ".join(flags)), flags))
        for f in flags:
            print("[render_queue] %s %s: open %s at 100 %%" % (c.name, f, c.frame(look["frame"], "look")))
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


def stills(film, cs, asked_all):
    """Draw the still of every shot that has none of what it is now, and the sheets of all that have one."""
    from PIL import Image
    failed = []
    for c in cs.values():
        if state(c)[0] not in (("none",) if asked_all else ("none", "earlier")):
            continue
        i = c.nums.index(c.look)
        two = c.nums[i:i + 2] if i + 1 < len(c.nums) else c.nums[max(0, i - 1):i + 1]
        print("[render_queue] %s: frame %d at final quality" % (c.name, c.look), flush=True)
        if not bc.draw(c, "look", two):
            failed.append(c.name)
            continue
        size = Image.open(c.frame(c.look, "look")).size
        if size != (c.w, c.h):
            print("render_queue: %s draws %dx%d, its shot file says %dx%d" % (c.name, *size, c.w, c.h), file=sys.stderr)
            failed.append(c.name)
            continue
        t = [os.path.getmtime(c.frame(f, "look")) for f in two]
        s = min(t[-1] - t[0], c.gpu) if len(two) > 1 else c.gpu       # more than the whole draw: the computer slept between them
        bc.ledger(c, len(two), "still of %s (%s)" % (c.name, c.say))
        c.rec("look.json", key=c.key, frame=c.look, s=round(s, 2), ok=False)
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
            if c.rec().get("key") != c.key:
                for f in c.have():
                    os.remove(c.frame(f))
            c.rec(key=c.key, stands=False, s=None)
            ok, n = bc.draw_clip(c)
            drawn += n
            awake.say()
            if n:
                bc.ledger(c, n, "clip %s (%s)" % (c.name, c.say))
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
    import numpy as np
    from PIL import Image

    def tiles(a, b):
        A, B = (np.asarray(Image.open(p).convert("RGBA"), dtype="float32") for p in (a, b))
        if A.shape != B.shape:
            return 255.0
        d = np.abs(A - B).max(axis=2)
        h, w = d.shape[0] // 12, d.shape[1] // 12
        return float(d[:h * 12, :w * 12].reshape(12, h, 12, w).mean(axis=(1, 3)).max())
    changed = []
    for c in cs.values():
        have = c.have()
        if c.rec().get("key") in (None, c.key) or not have:
            continue
        ask = sorted({have[round(i * (len(have) - 1) / (SAME_FRAMES - 1))] for i in range(SAME_FRAMES)})
        if not bc.draw(c, "probe", ask):
            return 1
        far = {f: tiles(c.frame(f), c.frame(f, "probe")) for f in ask}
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
    if not argv or not os.path.isdir(argv[0]) or argv[1:2] and argv[1] not in ("stills", "run", "same") \
            or argv[1:] == ["run"]:
        print("usage: render_queue.py <film_dir> [stills [ids|all] | run <ids>|all | same <ids>|all]", file=sys.stderr)
        return 2
    film, verb, names = os.path.abspath(argv[0]), (argv[1:2] or ["status"])[0], argv[2:]
    whole_film = not names or names == ["all"]
    gpu_turn.end_with_me()
    try:
        cs = shots(film, None if whole_film else names)
        if verb == "status":
            status(film, cs)
            return 0
        return stills(film, cs, whole_film) if verb == "stills" else {"run": run, "same": same}[verb](film, cs)
    except ValueError as e:
        print("render_queue: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
