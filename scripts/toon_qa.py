#!/usr/bin/env python3
"""toon_qa — do the drawn people of a toon film (assets/html/toon) stand, reach and show their faces? Read from the page.

    python3 scripts/toon_qa.py <film_dir> [--page film.html] [--frames A-B] [--pages 4] [--json]

The kit knows where everyone is, so nothing is guessed from pixels: `Toon.dry = true` makes window.seek(t) work out
every pose and draw nothing, and this reads `Toon.frame()` at EVERY frame of the film (a minute of film in seconds),
then draws a frame a second for what lies behind the figures.

RED, what a viewer cannot forgive:
  SLIDE    a planted foot travels over the floor (more than SLIDE_M in one stance): a figure moved without steps. Move
           people with Toon.go / Toon.goBeast; somebody carried says so: person(..., {on: 'boat'}).
  JUMP     a person is somewhere else on the next frame, inside a shot (over JUMP_M): two scores that do not meet.
  FLOATS   feet in the air for FLOAT_S with nothing under them: `y` lifted and no {on: 'what they stand on'}.
  WATER    somebody stands on the water, or past the edge of a ground that ends (z1), without {on: ...}.
  SNAP     a body is in another pose on the next frame (the head over SNAP_H of a height away): two poses with no way between.
  SHAKE    a head or a hand goes back and forth faster than SHAKE_HZ: at 30 frames a second it reads as a broken picture,
           not as fear or effort. Fear is a pose (wide eyes, leaning away), or Toon.A.shiver, which is slow enough.
  STROBE   a figure crosses the picture in steps over STROBE_PX: the eye sees a row of outlines. Give the film 60 frames a
           second (voice_assemble.py --fps 60), let the camera go with them, or slow them.
  LABEL    a word on the picture lies over a face, a bubble or another word, and stays there.
  FLIP     a label goes from ink to paper, or back, inside a shot: the ground under it passed the middle, and the word flashed.
           Say the ground's colour: X.text(..., {on: '#8a7a5c'}).
  CUT      a face is cut by the frame's edge and stays there.
  HIDDEN   a face is covered by a nearer person, an animal or a bubble, and stays covered.
  CAPTION  a caption's words lie over a bubble, a card or a face, or something drawn over the picture (an arrow, a letter in
           flight, a word) touches them, or the edge of a thing (a post, half a sign, a rocket's side) runs behind them.
  CLASH    two things on one wall, or as near as each other, of which one covers PART of the other: a sign over the edge of a
           window, a bookcase before half a picture, a jar half off its table; two bubbles or cards that overlap. Move one;
           what is really fixed to the other says so: {on: 'the house'}.
  SIGN     writing in the picture (a sign, a board) is partly behind somebody or something, or partly out of frame.
  JOINT    a body does what no body can (Toon.anatomy): an elbow or a knee bent the wrong way, an arm held out like a wing with
           the forearm hanging, a hand or a foot under the floor, a leg too far behind the hip.
  LETTER   a letter of the captions or the labels is in none of the film's faces: Chinese in Baloo, a rare name in a subset.
  REACH    a hand is asked for a point the arm cannot reach (`hlA`, `hrA`): it stops in the air short of the thing.
LOOK, a place to look, never red: FROZEN (somebody in view does not move at all for FROZEN_S: Toon.A.alive), TINY (the
largest face of a shot is under FACE_PX, so no expression can be read), BUSY (a face over a ground as contrasty as the
drawing, with no paper halo), HAND (a shield hangs on somebody's own right arm: T.arms(weapon, shield) puts them right),
LATE (a hat, a dress, an object or a piece of furniture is younger than the shot's year: Toon.film({year: 208, where: 'cn'}),
or a shot's own `year`; no year, no check; the kit's dates are rough: look it up), VANISH (somebody is gone from the middle of the frame inside a shot), CAPTION (part of what
lies behind a caption is of another tone: an edge, a sign, a window; its home is quiet ground, so move the thing), EDGE (a thing of the
library is cut by the side of the frame), BEHIND (something far away ends right behind a head, as if it grew there, or a post, a
pole or a trunk runs up out of it), NOTHING (somebody is said to stand on a thing, `on: 'the cliff'`, and no thing is drawn under
their feet).
Crowds are judged for nothing but SLIDE and WATER. A film without the kit prints that and passes.

WHY. A figure this simple has only its body to act with, so the faults are those of a puppet: it glides, floats, points
at nothing, hides its face. They are invisible to every pixel check (nothing flashes, nothing is blurred) and plain to
any viewer. The first toon film (2026-12-30) also turned rewind_qa red for a man shaking his head: `boxes()` gives that
check the places where somebody is acting, so it judges the picture round them.
CLASH and SIGN (2026-12-31): the user saw a name plate lying half over a window; every check read people, none read things.
SHAKE, STROBE and SNAP (2026-12-30): the user saw jitter in a war film every check had passed: soldiers trembling nine times
a second, elephants 35 px further on every frame, thrown men lying down between two frames.
Exit 0 clean, 1 a RED, 2 usage error or a page that cannot be read.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = "usage: toon_qa.py <film_dir> [--page film.html] [--frames A-B] [--pages 4] [--json]"
PLANTED = 0.012          # a foot's lift (body heights) under which it is on the ground
SLIDE_M = 0.16           # metres one foot may creep in one stance (a weight shift, a turn)
JUMP_M = 0.45            # metres the body may move between two frames of 1/30 s (a sprint is 0.3)
SNAP_H = 0.35            # body heights the head may travel in one frame (a man tossed by an elephant: 0.2)
SHAKE_HZ, SHAKE_PX = 5.2, 0.5      # a laugh is 4.3 a second; the size (at 1920) under which nobody sees it
STROBE_PX, STROBE_S = 24, 0.3      # at 1920 across, 30 frames a second: a sprint seen whole is 15-20
FLOAT_S = 0.9            # longer than a jump
HOLD_S = 0.5             # a fault shorter than this is a passage
REACH = 0.030            # body heights a hand may stop short (a fist's own size)
FROZEN_S = 2.5
FACE_PX = 15             # the radius of a head at a 1080 short side under which eyes and mouth are specks
JOINT_S = 0.25           # a joint is judged when it stays wrong this long: on the way from one pose to the next an arm passes odd angles
CAP_DARK, CAP_LIGHT = 70, 185      # of 255: a ground on which dark, or light, letters are read by their outline only
CAP_OTHER = 0.04         # share of a caption's ground that may be of another tone (three films: 0-0.01 on clean ground, 0.04-0.41 across an edge)
_SMOOTHER = "the eye sees a row of outlines (60 frames a second: voice_assemble.py --fps 60; or the camera goes along; or slower)"
TOUCH_S = 0.1            # a caption touched this long is seen
HARD = ("CLASH", "SIGN", "CAPTION")      # red when it stays; the rest is to look at
BUSY = 0.26              # spread of luma behind a figure (0-1): as strong as ink on paper

_DRY = r"""(async (T) => { if (typeof window.seek !== 'function') return {error: 'no window.seek'};
  if (!window.Toon || !Toon.frame) return {none: true};
  const out = []; Toon.dry = %DRY%; try { for (const t of T) { Toon.stage = null; await window.seek(t); const s = Toon.stage; if (s && !Toon.dry && !s.report) { s.report = 1; await window.seek(t); } const f = Toon.frame(); if (f) { f.t = t; f.caption = Toon.caption ? Toon.caption(!Toon.dry) : null; if (!Toon.dry && s.solids) f.solids = s.solids(); } out.push(f); } } finally { Toon.dry = false; } return {frames: out}; })(%T%)"""


def _part(port, page, times, dry, step):
    """what one page answers: ([frame or None at each time], (shots, cuts)); (None, ...) when it does not use the kit"""
    import _filmpage as fp
    pg, out = fp.FilmPage(port, page), []
    try:
        for i in range(0, len(times), step):
            val = pg.ev(_DRY.replace("%DRY%", "true" if dry else "false").replace("%T%", json.dumps(times[i:i + step])), True) or {}
            if val.get("error"):
                raise fp.PageError(val["error"] + ": the page must expose window.seek(t)")
            if val.get("none"):
                return None, (None, None)
            out += val["frames"]
        return out, (pg.film_shots(), pg.film_cuts())
    finally:
        pg.close()


def read(page_dir, page, times, dry=True, step=150, pages=1):
    """([Toon.frame() or None at each time], (the page's shots, its extra cuts)); (None, ...) when the page does not use
    the kit. PageError when it cannot be read. pages: how many read it side by side (each a stretch of the times)."""
    from concurrent.futures import ThreadPoolExecutor
    import _filmpage as fp
    port, srv = fp.serve(page_dir)
    size = max(1, -(-len(times) // max(1, pages)))
    try:
        with ThreadPoolExecutor(max(1, pages)) as pool:
            got = list(pool.map(lambda q: _part(port, page, q, dry, step), [times[i:i + size] for i in range(0, len(times), size)] or [[]]))
    finally:
        srv.shutdown()
    return (None if got[0][0] is None else [f for g in got for f in g[0]]), got[0][1]


def boxes(frames):
    """[[x0, y0, x1, y1], ...] in shares of the frame, of everybody acting (people outside a crowd, animals), per frame:
    what rewind_qa leaves to the acting."""
    out = []
    for f in frames:
        if not f:
            out.append([])
            continue
        W, H = f["W"], f["H"]
        bs = [p["box"] for p in f["people"] if not p["crowd"]] + [b["box"] for b in f["beasts"]]
        out.append([[round(b[0] / W, 3), round(b[1] / H, 3), round(b[2] / W, 3), round(b[3] / H, 3)] for b in bs
                    if b[2] > 0 and b[3] > 0 and b[0] < W and b[1] < H])
    return out


def _runs(flags, least):
    """[(first, last)] of the runs of True at least `least` long"""
    out, a = [], None
    for i, v in enumerate(list(flags) + [False]):
        if v and a is None:
            a = i
        elif not v and a is not None:
            if i - a >= least:
                out.append((a, i - 1))
            a = None
    return out


def _cover(c, r, box):
    """share of a face (centre, radius) under a box: a 7x7 grid of its disc"""
    n = hit = 0
    for i in range(-3, 4):
        for j in range(-3, 4):
            if i * i + j * j > 9:
                continue
            x, y = c[0] + i * r / 3, c[1] + j * r / 3
            n += 1
            hit += box[0] <= x <= box[2] and box[1] <= y <= box[3]
    return hit / n


def _body(p):
    """what of a nearer person covers others: the head and the trunk, not the reach of the arms"""
    x, y, r = p["head"][0], p["head"][1], p["headR"]
    foot = max(p["feet"][0][1], p["feet"][1][1])
    return [[x - r, y - r, x + r, y + r], [x - r * .8, y + r, x + r * .8, y + (foot - y) * .72]]


def _match(now, before):
    """[(number, person)]: who of `now` is who of `before` among people drawn with one id. In order when nobody came or went;
    else the nearest, so a crowd the camera backs away from (more of them drawn each frame) is not read as people sliding."""
    far = lambda a, b: max(abs(a["x"] - b["x"]), abs(a["z"] - b["z"]) * .5)                        # noqa: E731
    if len(now) == len(before) and (len(now) == 1 or all(far(p, q) <= JUMP_M for p, (_, q) in zip(now, before))):
        return [(n, p) for p, (n, _) in zip(now, before)]
    cells, out, free = {}, [], []
    cell = lambda p: (int(p["x"] // JUMP_M), int(p["z"] // (2 * JUMP_M)))                          # noqa: E731
    for n, q in before:
        cells.setdefault(cell(q), []).append((n, q))
    for p in now:
        cx, cz = cell(p)
        near = [(far(p, q), n, c) for c in ((cx + i, cz + j) for i in (-1, 0, 1) for j in (-1, 0, 1)) for n, q in cells.get(c, []) if far(p, q) <= JUMP_M]
        if near:
            _, n, c = min(near)
            cells[c] = [x for x in cells[c] if x[0] != n]
            out.append((n, p))
        else:
            free.append(p)
    left = sorted(n for c in cells.values() for n, _ in c)
    new = max([n for n, _ in before], default=0)
    for i, p in enumerate(free):                       # as many as before: the one left over is the one who jumped
        out.append((left[i] if len(now) == len(before) and i < len(left) else new + 1 + i, p))
    return out


def _shaking(xs, fps, least):
    """(first, last) of the longest stretch where a path goes back and forth faster than SHAKE_HZ, or None: seven turns or
    more (a hammer that rebounds is not a tremble), each at least `least` from the last, closer together than half a swing at that rate."""
    turns, d0, at = [], 0, 0
    for i in range(1, len(xs)):
        d = xs[i] - xs[i - 1]
        if d * d0 < 0 and abs(xs[i - 1] - xs[at]) >= least:
            turns.append(i - 1)
            at = i - 1
        if d:
            d0 = d
    best = None
    for i in range(len(turns)):
        j = i
        while j + 1 < len(turns) and turns[j + 1] - turns[j] <= fps / SHAKE_HZ / 2 + 1 and (turns[j + 1] - turns[i]) / (j + 1 - i) < fps / SHAKE_HZ / 2:
            j += 1
        if j - i >= 6 and (not best or turns[j] - turns[i] > best[1] - best[0]):
            best = (turns[i], turns[j])
    return best


def _strides(frames, places, fps):
    """(first, last, px) of the longest run of steps over STROBE_PX: `places` = {frame: (x, y, half width)}"""
    big, most = [False] * len(frames), 0
    for i in range(1, len(frames)):
        if i in places and i - 1 in places:
            (x, y, w), (x0, y0, _w), W, H = places[i], places[i - 1], frames[i]["W"], frames[i]["H"]
            step = max(abs(x - x0), abs(y - y0)) * 1920.0 / max(W, H)
            if -w * .5 < x < W + w * .5 and 0 < y < H and step > STROBE_PX:
                big[i], most = True, max(most, step)
    runs = _runs(big, max(2, int(STROBE_S * fps)))
    return (runs[0][0], runs[0][1], most) if runs else None


def judge_shot(frames, fps, name="", first=0):
    """The faults of one shot's frames: [(kind, red?, first frame, last frame, words)]"""
    out, tracks = [], {}
    last = {}
    for i, f in enumerate(frames):
        same = {}
        for p in (f or {}).get("people", []):
            same.setdefault(p["key"], []).append(p)
        for k, ps in same.items():
            last[k] = _match(ps, last.get(k, []))
            for n, p in last[k]:
                tracks.setdefault((k, n), {})[i] = p
    who = lambda p: p["id"] or "somebody at x=%.1f z=%.1f" % (p["x"], p["z"])                       # noqa: E731
    hold = max(2, int(HOLD_S * fps))

    def add(kind, red, a, b, words):
        out.append((kind, red, first + a, first + b, words))
    slides = water = 0
    together = {"VANISH": [], "BUSY": []}
    for tr in tracks.values():
        at = sorted(tr)
        p0 = tr[at[0]]
        for foot in (0, 1):                              # each stance of each foot
            start, last = None, None
            for i in at:
                p = tr[i]
                down = p["lift"][foot] < PLANTED and p["y"] < .02 and not p["on"] and (len(p["pose"]) < 2 or p["pose"][1] < -.72)      # who falls or lies does not stand on their feet
                if down and start is not None and last == i - 1 and p["flip"] == tr[last]["flip"] and abs(p["step"][foot] - tr[last]["step"][foot]) < JUMP_M:      # turned round, or further in one frame (JUMP's): a new stance
                    if abs(p["step"][foot] - tr[start]["step"][foot]) > SLIDE_M:
                        slides += 1
                        if not p["crowd"] or slides < 3:
                            add("SLIDE", True, start, i, "%s slides over the floor: a planted foot moved %.2f m (walk them with Toon.go, or say "
                                "what carries them: {on: 'cart'})" % (who(p), abs(p["step"][foot] - tr[start]["step"][foot])))
                        start = None
                        break
                elif down:
                    start = i
                else:
                    start = None
                last = i
        wet = [i in tr and not tr[i]["on"] and tr[i]["y"] < .3 and _off_ground(frames[i], tr[i]) for i in range(len(frames))]
        for a, b in _runs(wet, hold)[:1]:
            water += 1
            if not p0["crowd"] or water < 3:
                add("WATER", True, a, b, "%s stands %s: bring them onto the ground, or say what they stand on ({on: 'raft'})" % (
                    who(p0), _off_ground(frames[a], tr[a])))
        if p0["crowd"]:
            continue
        for i, j in zip(at, at[1:]):
            d = max(abs(tr[j]["x"] - tr[i]["x"]), abs(tr[j]["z"] - tr[i]["z"]) * .5)
            if j == i + 1 and d > JUMP_M * max(1.0, 30.0 / fps):
                add("JUMP", True, i, j, "%s is %.1f m away on the next frame" % (who(p0), d))
                break
            h = abs(tr[i]["px"]) * tr[i]["tall"]
            if j == i + 1 and h and max(abs(u - v) for u, v in zip(tr[i]["head"], tr[j]["head"])) > SNAP_H * h:
                add("SNAP", True, i, j, "%s is in another pose on the next frame: give the change its time ([second, pose, .2])" % who(p0))
                break
        for a, z in [(at[0], at[-1])] if at[-1] - at[0] == len(at) - 1 else []:
            k = max(frames[a]["W"], frames[a]["H"]) / 1920.0
            for what, get in (("head", lambda p: p["head"]), ("hand", lambda p: p["hands"][0]), ("hand", lambda p: p["hands"][1])):
                hit = next((h for ax in (0, 1) for h in [_shaking([get(tr[i])[ax] for i in at], fps, SHAKE_PX * k)] if h), None)
                if hit:
                    add("SHAKE", True, a + hit[0], a + hit[1], "%s's %s trembles faster than %g times a second: it looks like a fault of the picture (or they walk at an impossible pace: more seconds, a longer gait)" % (who(p0), what, SHAKE_HZ))
                    break
        fast = _strides(frames, {i: (tr[i]["head"][0], tr[i]["head"][1], tr[i]["headR"]) for i in at}, fps)
        if fast:
            add("STROBE", True, fast[0], fast[1], "%s moves %.0f px a frame: %s" % (who(p0), fast[2], _SMOOTHER))
        odd = {}
        for i in at:
            for what in tr[i].get("joints") or []:
                odd.setdefault(what, [False] * len(frames))[i] = True
        for what, flags in odd.items():
            for a, b in _runs(flags, max(2, int(JOINT_S * fps)))[:1]:
                add("JOINT", True, a, b, "%s: %s. Take a pose of the kit (Toon.POSES) or move the hand; a child's steps: Toon.go({who})" % (who(p0), what))
        air = [i in tr and tr[i]["y"] > .05 and not tr[i]["on"] for i in range(len(frames))]
        for a, b in _runs(air, int(FLOAT_S * fps))[:1]:
            add("FLOATS", True, a, b, "%s hangs %.2f m above the ground: say what they stand on ({on: 'steps'}) or put them down" % (who(p0), tr[a]["y"]))
        cut = []
        for i in range(len(frames)):
            f, p = frames[i], tr.get(i)
            if not p:
                cut.append(False)
                continue
            (x, y), r = p["head"], p["headR"]
            inside = -r < x < f["W"] + r and -r < y < f["H"] + r
            cut.append(inside and (x - r * .9 < 0 or x + r * .9 > f["W"] or y - r * .9 < 0 or y + r * .9 > f["H"]))
        for a, b in _runs(cut, hold)[:1]:
            if abs(tr[a]["head"][0] - tr[b]["head"][0]) < 2 * tr[a]["headR"]:       # not somebody walking in or out
                add("CUT", True, a, b, "%s's face is cut by the frame's edge" % who(p0))
        hid, by = [], ""
        for i in range(len(frames)):
            p, f = tr.get(i), frames[i]
            h = False
            if p and 0 < p["head"][0] < f["W"]:
                for q in f["people"]:
                    if q["z"] < p["z"] - .02 and not q["crowd"] and any(_cover(p["head"], p["headR"], b) > .4 for b in _body(q)):
                        h, by = True, q["id"] or "a nearer person"
                for q in f["notes"]:
                    if _cover(p["head"], p["headR"], q["box"]) > .4:
                        h, by = True, "a " + q["kind"]
            hid.append(h)
        for a, b in _runs(hid, hold)[:1]:
            add("HIDDEN", True, a, b, "%s's face is covered by %s" % (who(p0), by))
        far = [i in tr and tr[i]["over"] > REACH for i in range(len(frames))]
        for a, b in _runs(far, hold)[:1]:
            m = max(tr[i]["over"] * tr[i]["tall"] for i in range(a, b + 1))
            add("REACH", True, a, b, "%s's hand stops %.2f m short of the point it is asked to touch: bring them nearer" % (who(p0), m))
        in_view = [i for i in at if 0 < tr[i]["head"][0] < frames[i]["W"] and 0 < tr[i]["head"][1] < frames[i]["H"]]
        n = int(FROZEN_S * fps)
        still = [False] * len(frames)
        for i, j in zip(in_view, in_view[1:]):
            a, b = tr[i], tr[j]
            still[j] = j == i + 1 and a["face"] == b["face"] and max(abs(u - v) for u, v in zip(a["pose"], b["pose"])) * a["px"] < .04
        for a, b in _runs(still, n)[:1]:
            add("FROZEN", False, a, b, "%s does not move at all for %.1f s: a breath and a blink (Toon.A.alive)" % (who(p0), (b - a) / fps))
        if at[-1] < len(frames) - 2 and frames[-1]:
            x, W = tr[at[-1]]["head"][0], frames[-1]["W"]
            if W * .08 < x < W * .92:
                together["VANISH"].append((who(p0), at[-1], at[-1]))
        busy = [i for i in at if tr[i].get("bg") and tr[i]["bg"][1] > BUSY and not tr[i]["halo"]]
        if busy:
            together["BUSY"].append((who(p0), busy[0], busy[-1]))
    for kind, says in (("VANISH", "gone from the middle of the frame"), ("BUSY", "before a ground as contrasty as the drawing: quieten it there, or give a halo")):
        if together[kind]:                              # one line a shot, however many people
            add(kind, False, min(a for _, a, _ in together[kind]), max(b for *_, b in together[kind]), "%s: %s" % (", ".join(w for w, *_ in together[kind]), says))
    herd = {}
    for i, f in enumerate(frames):
        for k, b in enumerate((f or {}).get("beasts", [])):
            x0, y0, x1, y1 = b["box"]
            herd.setdefault((b["kind"], k), {})[i] = ((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0)
    fast = sorted(((q[2], n, q) for (n, _k), v in herd.items() for q in [_strides(frames, v, fps)] if q), key=lambda q: -q[0])
    if fast:
        add("STROBE", True, fast[0][2][0], fast[0][2][1], "the %s moves %.0f px a frame: %s" % (fast[0][1], fast[0][0], _SMOOTHER))
    arm = {}
    for i, f in enumerate(frames):
        for p in (f or {}).get("people", []):
            if p.get("shieldRight") is not None:
                arm.setdefault(p["key"], []).append((i, p["shieldRight"], p["id"] or "somebody"))
    wrong = {k: v for k, v in arm.items() if sum(x[1] for x in v) > len(v) / 2 and len({x[0] for x in v}) >= hold}      # most of the shot: a turn is not a fault
    if wrong:
        names = sorted({x[2] for v in wrong.values() for x in v})
        at = [x[0] for v in wrong.values() for x in v]
        add("HAND", False, min(at), max(at), "the shield hangs on the right arm of %s: {props: T.arms(weapon, shield, {flip})}" % ", ".join(names[:4]))
    young = {}
    for i, f in enumerate(frames):
        for what, y in (f or {}).get("late") or []:
            young.setdefault(what, (i, y, f["year"]))
    for what, (i, y, year) in sorted(young.items()):
        add("LATE", False, i, i, "%s was first seen about %s, and the shot is in %s: look it up, or take another" % (what, _year(y), _year(year)))
    tone = {}
    for i, f in enumerate(frames):
        for q in (f or {}).get("drawn") or []:
            if q.get("tone") is not None:
                tone.setdefault(q["s"], {}).setdefault(q["tone"], i)
    for word, q in tone.items():
        if len(q) > 1:
            add("FLIP", True, min(q.values()), max(q.values()), "the label %r goes from %s: say its ground, X.text(..., {on: '#...'})" % (word, "ink to paper" if q[0] < q[1] else "paper to ink"))
    over = {}
    for i, f in enumerate(frames):
        L = (f or {}).get("labels") or []
        for j, q in enumerate(L):
            a = q["box"]
            what = [("a " + n["kind"], n["box"]) for n in f["notes"]] + [("the word %r" % m["s"], m["box"]) for m in L[:j] if m["s"] != q["s"]]
            what += [("%s's face" % (p["id"] or "somebody"), [p["head"][0] - p["headR"] * .7, p["head"][1] - p["headR"] * .7, p["head"][0] + p["headR"] * .7, p["head"][1] + p["headR"] * .7])
                     for p in f["people"] if not p["crowd"]]
            for name, b in what:
                if min(a[2], b[2]) - max(a[0], b[0]) > 6 and min(a[3], b[3]) - max(a[1], b[1]) > 6:
                    over.setdefault((q["s"], name), []).append(i)
    for (word, name), at in sorted(over.items(), key=lambda v: v[1][0]):
        if len(at) >= hold:
            add("LABEL", True, at[0], at[-1], "the word %r lies over %s" % (word, name))
    under = []
    for f in frames:
        c, hit = (f or {}).get("caption"), ""
        if c:
            x0, y0, x1, y1 = c["box"]
            for q in f["notes"]:
                if min(x1, q["box"][2]) - max(x0, q["box"][0]) > 6 and min(y1, q["box"][3]) - max(y0, q["box"][1]) > 6:
                    hit = "a " + q["kind"]
            for p in f["people"]:
                if not p["crowd"] and _cover(p["head"], p["headR"], c["box"]) > .1:
                    hit = "%s's face" % who(p)
        under.append(hit)
    for a, b in _runs(under, int(.2 * fps))[:1]:
        add("CAPTION", True, a, b, "the caption lies over %s: move that away from the caption's home" % under[a])
    for a, b in _runs([_crossed(f) for f in frames], TOUCH_S * fps)[:2]:
        add("CAPTION", True, a, b, "%s touches the caption's words: lead it past them" % _crossed(frames[a]))
    looks = [(i, f["solids"]) for i, f in enumerate(frames) if f and f.get("solids")]
    seen_at = {}
    for i, q in looks:
        for c in q["clash"]:
            seen_at.setdefault(("CLASH", "%s and %s: one lies over part of the other" % (c["a"], c["b"])), {})[i] = \
                " (%.2f x %.2f m): move one of them, or say what it is fixed to (on: '...')" % (c["dx"], c["dy"])
        for name in q["edge"]:
            seen_at.setdefault(("EDGE", "the %s is cut by the side of the frame" % name), {})[i] = ""
        for c in q["behind"]:
            seen_at.setdefault(("BEHIND", "the %s ends right behind %s's head, as if it grew there" % (c["a"], c["who"])), {})[i] = ""
        for c in q.get("stem") or []:            # a film keeps the kit it was made with: an older one does not say
            seen_at.setdefault(("BEHIND", "%s stands right behind %s's head, as if it grew out of it: a step to the side" % (c["a"], c["who"])), {})[i] = ""
        for c in q.get("bare") or []:
            seen_at.setdefault(("NOTHING", "%s is said to stand on '%s', and nothing is drawn under their feet" % (c["who"], c["on"])), {})[i] = ""
        for c in q["under"]:
            seen_at.setdefault(("CAPTION", "the words lie over the edge of %s, or against it" % c["a"]), {})[i] = " (%.0f %% of a line): move it, or the picture" % (100 * c["part"])
        for c in q["words"]:
            seen_at.setdefault(("SIGN", "the words '%s' are partly %s" % (c["s"], "out of the frame" if "frame" in c["by"] else "behind " + c["by"])), {})[i] = \
                " (%.0f %%)" % (100 * c["part"])
    for (kind, words), at in seen_at.items():
        i = sorted(at)
        if len(i) > 1 or len(looks) < 3 or kind in HARD:
            add(kind, kind in HARD and (len(i) > 1 or len(looks) < 3), i[0], i[-1], words + at[i[0]])
    pairs = [_two_notes(f) for f in frames]
    for a, b in _runs(pairs, hold)[:1]:
        add("CLASH", True, a, b, pairs[a])
    seen = set()
    for i, f in enumerate(frames):
        c = (f or {}).get("caption")
        if c and c.get("on") and (c["lit"] < CAP_DARK if c["on"] == "ink" else c["lit"] > CAP_LIGHT) and c["s"] not in seen:
            seen.add(c["s"])
            add("CAPTION", True, i, i, "'%s' is %s letters on %s ground: leave the shot's `caption` out and it is chosen, or give '%s'" % (
                (" ".join(c["s"].split()),) + (("dark", "dark", "paper") if c["on"] == "ink" else ("light", "light", "ink"))))
        if c and c.get("other", 0) > CAP_OTHER and not under[i] and c["s"] not in seen:
            seen.add(c["s"])
            add("CAPTION", False, i, i, "'%s' crosses something of another tone (%.0f %% of its ground)" % (" ".join(c["s"].split()), 100 * c["other"]))
    faces = [p["headR"] / (min(f["W"], f["H"]) / 1080.0) for f in frames if f for p in f["people"] if not p["crowd"]]
    if faces and max(faces) < FACE_PX:
        add("TINY", False, 0, len(frames) - 1, "no face in the shot is larger than %.0f px: an expression cannot be read (a wide shot needs no "
            "acting; one that acts comes closer)" % (2 * max(faces)))
    return out


def _over(a, b, by=6):
    return min(a[2], b[2]) - max(a[0], b[0]) > by and min(a[3], b[3]) - max(a[1], b[1]) > by


def _crossed(f):
    """what is drawn over the picture and enters the caption's letters, or ''"""
    c = (f or {}).get("caption")
    if not c:
        return ""
    return next(("the word %r" % q["s"] for q in f["labels"] if _over(q["box"], c["box"], 0)), "something drawn over the picture" if c.get("touch") else "")


def _two_notes(f):
    """two bubbles or cards that lie partly over each other, or ''"""
    n = (f or {}).get("notes") or []
    for i, p in enumerate(n):
        for q in n[i + 1:]:
            a, b = p["box"], q["box"]
            inside = any(x[0] <= y[0] and x[1] <= y[1] and x[2] >= y[2] and x[3] >= y[3] for x, y in ((a, b), (b, a)))
            if _over(a, b) and not inside:
                return "a %s and a %s lie over each other" % (p["kind"], q["kind"])
    return ""


def _year(y):
    return "%d BC" % -y if y < 0 else str(y)


def _off_ground(f, p):
    """'on the water' / 'past the end of the ground' when nothing is under a person's feet, else ''"""
    for w in f["waters"]:
        if w["z0"] + .1 < p["z"] < w["z1"]:
            return "on the water"
    if f["floors"] and p["z"] > max(g["z1"] for g in f["floors"]) + .1:
        return "past the end of the ground"
    return ""


def missing_letters(d, page, faces, texts):
    """[(letter, a text it is in)] of the letters none of the film's faces has. faces: the css list Toon.film was given; a face the
    page has no @font-face for is one of the machine's, named on purpose: nothing to say then."""
    from PIL import ImageFont
    src = open(os.path.join(d, page), encoding="utf-8").read()
    files = {m[1].strip().strip("'\""): m[2] for m in re.finditer(r"@font-face\s*{[^}]*font-family:\s*([^;}]+)[^}]*?src:\s*url\(['\"]?([^'\")]+)", src)}
    want = [f.strip().strip("'\"") for f in faces.split(",") if f.strip() and f.strip() not in ("sans-serif", "serif", "monospace", "cursive")]
    if not want or any(f not in files or not os.path.isfile(os.path.join(d, files[f])) for f in want):
        return []
    fonts = [ImageFont.truetype(os.path.join(d, files[f]), 40) for f in want]
    none = [bytes(f.getmask("\U0010fffd")) for f in fonts]                       # what the face draws for a letter it does not have
    out = {}
    for t in texts:
        for c in t:
            if not c.isspace() and c not in out and all(bytes(f.getmask(c)) == n for f, n in zip(fonts, none)):
                out[c] = t
    return sorted(out.items())


def cuts_of(d, n, fps, shots=None, cuts=None):
    """[(name, first frame, end frame)] of the film's shots: the page's own (a cut plan on disk may be from before a line was
    voiced again), else the cut plan's, else the whole length"""
    try:
        import film_plan
        plan = film_plan.make(d, shots, cuts, fps) if shots else film_plan.load(d) or film_plan.make(d, shots, cuts, fps)
    except ValueError:
        plan = None
    segs = (plan or {}).get("segments") or []
    return [(s.get("id") or "", s["start"], min(n, s["end"])) for s in segs if s["start"] < n] or [("", 0, n)]


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "frames", "pages"), switches=("json",), usage=_USAGE)
    span, page = _c.frame_span(argv), _c.argflag(argv, "page", "film.html")
    args = [a for a in argv if not a.startswith("--") and a not in (page, _c.argflag(argv, "frames", None), _c.argflag(argv, "pages", None))]
    if len(args) != 1:
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    if not os.path.isfile(os.path.join(d, page)):
        print("toon_qa: no page at %s" % os.path.join(d, page), file=sys.stderr)
        return 2
    import _filmpage as fp
    fps = _c.plan_fps(d)
    n = fp.film_frames_count(d, fps)
    if not n:
        print("toon_qa: %s has no _plan.json or timeline.json: the film's length is unknown" % d, file=sys.stderr)
        return 2
    n = int(n)
    a, z = span or (0, n)
    try:
        n_pages = lambda k, each: max(1, min(int(_c.argflag(argv, "pages", None) or 4), k // each))       # noqa: E731   a page takes a second or two to open
        got, own = read(d, page, [f / fps for f in range(a, z)], pages=n_pages(z - a, 3000))
        if got is None:
            print("[toon_qa] OK  the page does not use the toon kit: nothing to judge")
            return 0
        shots = [(q[0], max(q[1], a), min(q[2], z)) for q in cuts_of(d, n, fps, *own)]
        look = sorted({min(z - 1, a + int((k + .5) * fps)) for k in range(int((z - a) / fps) + 1)}
                      | {s + int((e - s) * u) for _, s, e in shots for u in (.25, .55, .85) if e > s})
        for f, r in zip(look, read(d, page, [f / fps for f in look], dry=False, step=10, pages=n_pages(len(look), 12))[0] or []):
            for p, q in zip((got[f - a] or {}).get("people", []), (r or {}).get("people", [])):
                p["bg"] = q["bg"]
            if got[f - a] and r:
                got[f - a]["late"] = r.get("late")
                got[f - a]["drawn"] = r.get("labels")
                got[f - a]["solids"] = r.get("solids")
            if got[f - a] and (r or {}).get("caption"):
                got[f - a]["caption"] = r["caption"]
    except fp.PageError as e:
        print("toon_qa: %s" % e, file=sys.stderr)
        return 2
    found = []
    drawn = [f for f in got if f]
    tl = os.path.join(d, "timeline.json")
    said = [ln.get("text") or "" for ln in json.load(open(tl, encoding="utf-8")).get("lines") or []] if os.path.isfile(tl) else []
    gone = missing_letters(d, page, drawn[0].get("faces") or "", said + sorted({q["s"] for f in drawn for q in f["labels"]})) if drawn else []
    if gone:
        found.append(("", "LETTER", True, a, z, "the film's type (%s) has no %s ('%s'): a face of this machine draws %s, another shape on another machine. Add a "
                      "face that has %s: Toon.film({font: 'Baloo, Kai'}) with its @font-face, or name one of the machine's" % (
                          drawn[0]["faces"], " ".join(c for c, _ in gone[:12]), gone[0][1][:40], *(("it", "it") if len(gone) == 1 else ("them", "them")))))
    for name, s, e in shots:
        if e > s:
            found += [(name,) + x for x in judge_shot(got[s - a:e - a], fps, name, s)]
    red = [x for x in found if x[2]]
    if "--json" in argv:
        print(json.dumps([{"shot": x[0], "kind": x[1], "red": x[2], "start": x[3] / fps, "end": x[4] / fps, "msg": x[5]} for x in found]))
        return 1 if red else 0
    for name, kind, is_red, s, e, words in found:
        print("%-6s %-7s %6.2f-%.2fs %s %s" % ("RED" if is_red else "LOOK", kind, s / fps, e / fps, name, words))
    seen = sum(len(f["people"]) for f in got if f)
    print("[toon_qa] %s  %d red, %d to look at; %d frames read, %.1f figures a frame" % (
        "RED" if red else "OK", len(red), len(found) - len(red), len(got), seen / max(1, len(got))))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
