#!/usr/bin/env python3
"""app_guided — a desktop app's operating steps recorded BY THE USER (macOS's own recorder, Cmd+Shift+5), then turned
into exactly what app_record writes, so the rest of the pipeline (screenrec.js, screenrec_cues.py) cannot tell.

    python3 scripts/app_guided.py plan   <film_dir> <steps.json> [--name rec]
    python3 scripts/app_guided.py ingest <film_dir> <steps.json> <take.mov> [--name rec] [--crop x,y,w,h] [--max-gap 20]

WHY: app_record drives the real cursor, so it may only run while nobody is at the Mac (no UI driving on a live
desktop; Claude Code's command sandbox also hides every window from Accessibility). The user can record the same
steps themselves in a minute. `plan` writes the shot card they follow; `ingest` takes their .mov.

plan writes <film_dir>/clips/<name>/shot_card.md (and prints it): the prep (Do Not Disturb, desktop icons hidden, demo
data only, the window's size and the command that sets it), the recorder's settings (Record Selected Window, Show
Mouse Clicks, no microphone), then each step in order — what to click or type, where (window points and a plain
place), how long to hold after — and the ingest command. The steps file is app_record's (read its header); a "menu"
step is refused here (the menu bar is outside the window, so ingest could not find it: use the key shortcut or a
toolbar click instead).

ingest writes <film_dir>/clips/<name>/: rec.mp4 (the window at its own pixels, a constant 30 fps, the lead and tail
trimmed to the spec's "lead"/"tail"), frames/00001.jpg…, poster.png (the clip's first frame) and rec.json in
app_record's shape (actions [{i, kind, label, t, t_end, x, y, ...}] in clip seconds and px), plus per action "found"
(the evidence) and "source" (the .mov, its trim start and crop). Every time comes from the footage, never from the
plan:
  - the WINDOW: a take that is the steps' window at 1, 2 or 3 px per point is used whole (Record Selected Window);
    else the rectangle of the clearest long straight edges that is the window's size at 1, 2 or 3 px per point (a
    "Record Selected Portion" or whole-screen take; the whole-scale rule keeps a chart's frame from passing for the
    window). None: exit 2, pass --crop.
  - a CLICK at a place (click, click_text — the place read by OCR on the frame just before it, scripts/screen_text):
    the first frame where a pointer-sized change enters the place and then stays (the pointer arrived and rests),
    then the first frame after it that changes more than a pointer (the app's answer) = t; no answer within 1 s:
    t = the arrival + 0.15 s, found "arrival". A double-click adds 0.16 s per extra click (the second press). Right
    after typing, with no pointer seen arriving (macOS hides it while typing), the first change bigger than a
    pointer, found "answer, pointer hidden". A thin change that blinks in place (a text caret) is never a step.
  - a DRAG: the press is the pointer resting at its start; the release is the motion settling at its end. t = the
    press - 0.5 s and t_end the release, so screenrec_cues lands its press and release sounds where app_record's do.
  - TYPE / KEY / SCROLL: the first change after the previous step's own change has settled (t), and for type/scroll
    the end of that run of changes (t_end).
  Each step is searched for in order, after the one before, within --max-gap seconds (default 20); a step not found
  stops ingest with exit 2 and says which step and where it looked: a guessed time would put a ring and a click
  sound on the wrong frame. The "Show Mouse Clicks" ring is not looked for as such (no take with it was at hand):
  it is a change at the click, at worst passed over as pointer-sized.
Measured (2026-12-10) on the real Numbers tutorial take (app_record's clip, 16 actions: clicks, a shift-click, a drag,
a double-click, typing, Return) as three takes — the window alone, on a 2x desktop, on a 1x desktop: every window
found to the pixel, every step found, at most 0.20 s from app_record's log (median +0.02 to +0.05 s).

Exit 0 written; 2 a usage error, a refused step, or a step the footage does not show.
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import app_record as ar  # noqa: E402

FPS = 30
AW = 640                    # analysis width (px): a pointer stays ~10 px wide on a 1240-point window
PTR = (22.0, 30.0)          # a pointer's size in points (the arrow with its outline; the table cross is smaller)
_USAGE = ("usage: app_guided.py plan <film_dir> <steps.json> [--name rec]\n"
          "       app_guided.py ingest <film_dir> <steps.json> <take.mov> [--name rec] [--crop x,y,w,h] [--max-gap 20]")


class IngestError(Exception):
    pass


# ── plan ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _where(p, win):
    """A plain place for a point in the window: "upper left", "middle", "lower right"…"""
    if not win:
        return ""
    col = ("left", "centre", "right")[min(2, int(3 * p[0] / win[0]))]
    row = ("upper", "middle", "lower")[min(2, int(3 * p[1] / win[1]))]
    return "middle" if (row, col) == ("middle", "centre") else "%s %s" % (row, col)


def plan_card(spec, steps_path, film_dir, name="rec"):
    """The shot card's text. Raises IngestError on a steps file ingest could not locate."""
    errs = ar.check_steps(spec)
    if errs:
        raise IngestError("; ".join(errs))
    if any("menu" in s for s in spec["steps"]):
        raise IngestError("a \"menu\" step opens the menu bar, outside the window the take records, so ingest could not "
                          "find it: use its key shortcut ({\"key\": \"cmd+…\"}) or a toolbar click instead")
    app, win = spec["app"], spec.get("window")
    if any(k in s for s in spec["steps"] for k in ("click", "move", "drag")) and not win:
        raise IngestError("steps with window points need \"window\": [width, height], the size the take is recorded at")
    lead, tail = spec.get("lead", 1.0), spec.get("tail", 1.5)
    L = ["# Shot card: %s, take \"%s\"" % (app, name), "",
         "Steps file: %s. One take is the whole list below, start to finish, in one recording." % steps_path, "",
         "## Before you record", "",
         "1. Do Not Disturb on (Control Centre > Focus > Do Not Disturb): no notification may slide into the picture.",
         "2. Desktop icons hidden: System Settings > Desktop & Dock > Show Items, untick \"On Desktop\" (tick it again "
         "afterwards).",
         "3. Demo data only: open the document the steps expect, with its demo content, in its starting state. Close "
         "other windows and tabs; nothing private (names, emails, recent-file lists) may be on screen."]
    if win:
        L.append("4. %s in front, its window exactly %d x %d points. In Terminal (it may ask once for Accessibility):"
                 % (app, win[0], win[1]))
        L += ["", "       osascript -e 'tell application \"System Events\" to tell process \"%s\" to set size of front "
                  "window to {%d, %d}'" % (app, win[0], win[1]), "",
              "   Do not move or resize the window during the take."]
    else:
        L.append("4. %s in front, its window where it will stay for the whole take." % app)
    L += ["5. The recorder: press Cmd+Shift+5. Choose \"Record Selected Window\" and click the %s window (no such "
          "button on your macOS: \"Record Selected Portion\", dragged a little larger than the window). In Options: "
          "Microphone None, \"Show Mouse Pointer\" and \"Show Mouse Clicks\" ticked, Save to Desktop." % app, "",
          "## The take", "",
          "Click Record. Then:", "",
          "0. Rest the pointer inside the window, away from the first target, and hold still %.0f s." % max(2.0, lead)]
    n = 0
    steps = spec["steps"]
    for k, s in enumerate(steps):
        if "wait" in s:
            continue
        n += 1
        hold = sum(x["wait"] for x in steps[k + 1:next((j for j in range(k + 1, len(steps)) if "wait" not in steps[j]),
                                                         len(steps))])
        lab = (" (\"%s\")" % s["label"]) if s.get("label") else ""
        named = (" \"%s\"" % s["label"]) if s.get("label") else ""
        mods = (", holding %s" % s["mods"].replace("+", " and ")) if s.get("mods") else ""
        what = {2: "Double-click", 3: "Triple-click"}.get(s.get("clicks", 1), "Click")
        if "click" in s:
            p = s["click"]
            act = "%s%s at (%d, %d) pt from the window's top-left, %s%s" % (what, named, p[0], p[1], _where(p, win),
                                                                            mods)
        elif "click_text" in s:
            nth = (" (the %s one from the top)" % _ordinal(s["nth"])) if s.get("nth") else ""
            act = "%s the words \"%s\"%s%s%s" % (what, s["click_text"], nth, lab, mods)
        elif "move" in s:
            p = s["move"]
            act = "Move the pointer%s to (%d, %d) pt, %s, and rest it there" % (lab, p[0], p[1], _where(p, win))
        elif "drag" in s:
            (a, b), (c, d) = s["drag"]
            act = ("Drag%s: press at (%d, %d) pt (%s), hold a moment, move to (%d, %d) pt (%s), let go"
                   % (lab, a, b, _where((a, b), win), c, d, _where((c, d), win)))
        elif "type" in s:
            act = "Type \"%s\"%s at about %s characters a second, no corrections" % (s["type"], lab, s.get("cps", 9))
        elif "key" in s:
            act = "Press %s%s" % (s["key"], lab)
        else:
            act = "Scroll %d line(s) %s with the pointer where it is%s" % (abs(s["scroll"]), "up" if s["scroll"] > 0
                                                                          else "down", lab)
        L.append("%d. %s. Then hold %.1f s." % (n, act, max(0.8, hold)))
    L += ["%d. Hold still %.0f s, then stop: the stop button in the menu bar." % (n + 1, max(2.0, tail)), "",
          "Move the pointer at an easy pace straight to each target and let it rest there a moment before you click; "
          "keep it still while you type. A slip: stop, reset the document, and record the take again from the top.",
          "", "## After", "",
          "The recording lands on the Desktop as \"Screen Recording <date> at <time>.mov\". Give it to Claude, or run:",
          "", "    python3 %s ingest %s %s \"<the .mov>\" --name %s" % (os.path.abspath(__file__), film_dir, steps_path,
                                                                     name), ""]
    return "\n".join(L)


def _ordinal(n):
    return {1: "first", 2: "second", 3: "third"}.get(n, "%dth" % n)


# ── ingest: the window ──────────────────────────────────────────────────────────────────────────────────────────────
def whole_scale(px, pts):
    """The whole number of pixels per point (1, 2 or 3: macOS records a screen's backing pixels) that `px` pixels
    across `pts` points are, within 1.5 %; else None."""
    s = px / float(pts)
    r = int(round(s))
    return r if r in (1, 2, 3) and abs(s - r) <= 0.015 * r else None


def find_window(gray, win, thresh=10.0, cover=0.5):
    """[x, y, w, h] (px) of the rectangle whose four sides are the clearest long straight edges in `gray` (a still of
    the take, H x W), `win` (points) times a whole number of pixels per point (within 1.5 %); of those near as clear,
    the truest to `win`'s proportions, then the largest; or None. Corners are left out of each side (rounded
    windows). The scale rule is what keeps a chart's frame inside the window from passing for it."""
    import numpy as np
    aspect = win[0] / float(win[1])
    g = np.asarray(gray, np.float32)
    H, W = g.shape
    ex = np.abs(np.diff(g, axis=1)) > thresh            # (H, W-1): the edge between column c and c+1
    ey = np.abs(np.diff(g, axis=0)) > thresh            # (H-1, W)
    rows = np.nonzero(ey.sum(axis=1) >= 0.15 * W)[0] + 1   # a boundary: the first row below it
    cols = np.nonzero(ex.sum(axis=0) >= 0.15 * H)[0] + 1
    cy = np.concatenate([np.zeros((H - 1, 1), np.int32), np.cumsum(ey, axis=1, dtype=np.int32)], axis=1)
    cx = np.concatenate([np.zeros((1, W - 1), np.int32), np.cumsum(ex, axis=0, dtype=np.int32)], axis=0)

    def hcov(b, x0, x1):                                # coverage of the horizontal boundary b over [x0, x1)
        return (cy[b - 1, x1] - cy[b - 1, x0]) / float(max(1, x1 - x0))

    def vcov(b, y0, y1):
        return (cx[y1, b - 1] - cx[y0, b - 1]) / float(max(1, y1 - y0))
    found = []
    for i, top in enumerate(rows):
        for bot in rows[i + 1:]:
            h = bot - top
            if h < 0.2 * H:
                continue
            ew = h * aspect
            m_y = int(0.06 * h)
            for left in cols:
                if left + ew * 0.985 > W:
                    break
                near = cols[np.abs(cols - (left + ew)) <= max(3, 0.015 * ew)]
                for right in near:
                    w = right - left
                    if not whole_scale(w, win[0]):
                        continue
                    m_x = int(0.06 * w)
                    c = min(hcov(top, left + m_x, right - m_x), hcov(bot, left + m_x, right - m_x),
                            vcov(left, top + m_y, bot - m_y), vcov(right, top + m_y, bot - m_y))
                    if c >= cover:
                        found.append((c, w * h, [int(left), int(top), int(w), int(h)]))
    if not found:
        return None
    top_c = max(f[0] for f in found)        # the clearest sides win (a dock's edge half-covered a 1x window's bottom),
    near = [f for f in found if f[0] >= top_c - 0.1]   # then the truest proportions (a wallpaper line 4 px above)
    return min(near, key=lambda f: (round(abs(f[2][2] / float(win[0]) - f[2][3] / float(win[1])), 3), -f[1]))[2]


# ── ingest: the steps ───────────────────────────────────────────────────────────────────────────────────────────────
class Footage:
    """Per analysis frame (FPS, AW wide), the changed regions: [(x0, y0, x1, y1, pixels)], tiny ones (a caret's blink,
    compression noise) dropped. `k` is analysis px per window point; `cw`, `ch` a pointer's size in analysis px."""

    def __init__(self, comps, k, cursor=PTR):
        self.k = k
        self.cw, self.ch = cursor[0] * k, cursor[1] * k
        self.comps = [[c for c in cs if not self.blink(comps, f, c)] for f, cs in enumerate(comps)]

    def blink(self, comps, f, c):
        """A text caret blinking: a thin change that comes back at the same place 0.3-1.2 s before or after (the
        Numbers take's caret, left in a cell after typing, read as the Return's change)."""
        if c[2] - c[0] > 0.4 * self.cw:
            return False
        near = lambda d: all(abs(a - b) <= 1 for a, b in zip(c[:4], d[:4]))   # noqa: E731
        return any(near(d) for g in list(range(f - 36, f - 8)) + list(range(f + 9, f + 37))
                   if 0 <= g < len(comps) for d in comps[g])

    def small(self, c):
        return c[2] - c[0] <= 2.5 * self.cw and c[3] - c[1] <= 2.5 * self.ch

    def box(self, p, grow=1.0):
        x, y = p[0] * self.k, p[1] * self.k
        return (x - 1.2 * self.cw * grow, y - 1.0 * self.ch * grow, x + 1.8 * self.cw * grow, y + 1.6 * self.ch * grow)

    @staticmethod
    def meets(c, b):
        return c[0] <= b[2] and c[2] >= b[0] and c[1] <= b[3] and c[3] >= b[1]

    def arrival(self, p, k0, k1, still=6, small_only=True):
        """The first frame in [k0, k1) where a change (pointer-sized unless small_only is False) enters p's place,
        having come from around it (a pointer-sized change within ~8 pointers in the 0.5 s before), with nothing
        bigger there, and nothing pointer-like moving around it (outside the place) for `still` frames after. Without
        the approach, a sidebar sliding in over a step never done passed for its arrival."""
        b, zone = self.box(p), self.box(p, 8.0)
        for f in range(max(1, k0), min(k1, len(self.comps) - still)):
            if not any(self.meets(c, b) and (self.small(c) or not small_only) for c in self.comps[f]):
                continue
            if small_only and any(self.meets(c, b) and not self.small(c) for c in self.comps[f]):
                continue
            if not any(self.small(c) and self.meets(c, zone) and not self.meets(c, b)
                       for g in range(max(1, f - 15), f + 1) for c in self.comps[g]):
                continue
            if all(not (self.meets(c, zone) and not self.meets(c, b) and (self.small(c) or not small_only))
                   for g in range(f + 1, f + 1 + still) for c in self.comps[g]):
                return f
        return None

    def answer(self, p, k0, k1):
        """The first frame in [k0, k1) that changes more than the pointer resting at p: anything outside its place
        (a title's words appear far off, each pointer-sized), or a change bigger than a pointer — the app answering."""
        b = self.box(p)
        for f in range(max(1, k0), min(k1, len(self.comps))):
            if any(not self.small(c) or not self.meets(c, b) for c in self.comps[f]):
                return f
        return None

    def big(self, k0, k1):
        """The first frame in [k0, k1) with a change bigger than a pointer."""
        for f in range(max(1, k0), min(k1, len(self.comps))):
            if any(not self.small(c) for c in self.comps[f]):
                return f
        return None

    def settle(self, k0, quiet=3):
        """The first frame at or after k0 that starts `quiet` frames with no change at all."""
        f = max(1, k0)
        while f < len(self.comps):
            if all(not self.comps[g] for g in range(f, min(len(self.comps), f + quiet))):
                return f
            f += 1
        return len(self.comps)

    def onset(self, k0, k1):
        for f in range(max(1, k0), min(k1, len(self.comps))):
            if self.comps[f]:
                return f
        return None

    def run_end(self, k0, gap):
        """The last changing frame of the run from k0 that no pause of `gap` frames or more interrupts."""
        last, f = k0, k0 + 1
        while f < len(self.comps) and f - last <= gap:
            if self.comps[f]:
                last = f
            f += 1
        return last


def locate(spec, fo, text_at=None, max_gap=20.0):
    """app_record-style actions (seconds into the analysed footage, window points) for every non-wait step, each found
    after the one before. `text_at(frame, text, nth)` -> (x, y) window points of the words on that frame (OCR).
    Raises IngestError naming the step that the footage does not show."""
    acts, k, here = [], 1, None          # here: where the pointer rests (window points), once known
    hidden = False                       # typing since the pointer last moved: macOS may have hidden it
    gapf = int(max_gap * FPS)
    for i, s in enumerate(spec["steps"], 1):
        if "wait" in s:
            continue
        label = s.get("label", "")
        lim = k + gapf

        def miss(why):
            return IngestError("step %d (%s) is not in the footage between %.2f s and %.2f s: %s. Look at the take "
                               "there: a step done differently, missed or out of order needs a new take (or a steps "
                               "file that says what was done)" % (i, json.dumps({x: v for x, v in s.items()
                                                                                  if x != "label"}), k / FPS,
                                                                  min(lim, len(fo.comps)) / FPS, why))
        if "click" in s or "click_text" in s or "move" in s:
            if "click_text" in s:
                if text_at is None:
                    raise IngestError("step %d: a click_text step needs text recognition (macOS Vision or tesseract)" % i)
                p = text_at(k, s["click_text"], s.get("nth"))
            else:
                p = s.get("click") or s.get("move")
            first = fo.big(fo.settle(k), lim) if hidden and "move" not in s else None
            if first is not None and fo.arrival(p, k, first + 1) is None:
                # macOS hides the pointer while typing, and a synthetic move does not bring it back (app_record's
                # Numbers take: no pointer after the title was typed): with no pointer arriving, the first change
                # bigger than a pointer after the typing settled is this click's answer. A hand's move shows it.
                t = first / FPS + 0.16 * (s.get("clicks", 1) - 1)
                acts.append({"kind": "click", "label": label or s.get("click_text", ""), "t": t, "t_end": t,
                             "clicks": s.get("clicks", 1), **({"mods": s["mods"]} if s.get("mods") else {}),
                             "x": p[0], "y": p[1], "found": "answer, pointer hidden"})
                k, here = first + 1, p
                continue
            if here is not None and abs(here[0] - p[0]) < 2 and abs(here[1] - p[1]) < 2:
                a, found = k, "rest"                       # the pointer is already there: only the answer moves
            else:
                a = fo.arrival(p, k, lim)
                if a is None:
                    raise miss("no pointer arrives at (%d, %d) and rests there" % (p[0], p[1]))
                found, hidden = "arrival", False
            if "move" in s:
                acts.append({"kind": "move", "label": label, "t": a / FPS, "t_end": a / FPS, "x": p[0], "y": p[1],
                             "found": found})
                k, here = a + 1, p
                continue
            r = fo.answer(p, a + 1, a + 1 + FPS)
            t = (r if r is not None else a + 0.15 * FPS) / FPS + 0.16 * (s.get("clicks", 1) - 1)
            acts.append({"kind": "click", "label": label or s.get("click_text", ""), "t": t, "t_end": t,
                         "clicks": s.get("clicks", 1), **({"mods": s["mods"]} if s.get("mods") else {}),
                         "x": p[0], "y": p[1], "found": "answer" if r is not None else found})
            k, here = (r if r is not None else a) + 1, p
        elif "drag" in s:
            p, q = s["drag"]
            press = fo.arrival(p, k, lim, still=3)
            if press is None:
                raise miss("no pointer arrives at the drag's start (%d, %d)" % tuple(p))
            rel = fo.arrival(q, press + 3, press + 3 + gapf, still=6, small_only=False)
            if rel is None:
                raise miss("the drag never settles at its end (%d, %d)" % tuple(q))
            acts.append({"kind": "drag", "label": label, "t": press / FPS - 0.5, "t_end": rel / FPS, "x": q[0],
                         "y": q[1], "found": "press+settle"})
            k, here = rel + 1, q
        else:                              # type, key, scroll: the next change once the last one has settled
            on = fo.onset(fo.settle(k), lim)
            if on is None:
                raise miss("nothing changes")
            kind = "type" if "type" in s else "key" if "key" in s else "scroll"
            end = on
            if kind != "key":
                gap = int(FPS * max(0.35, 2.5 / s.get("cps", 9))) if kind == "type" else int(0.35 * FPS)
                end = fo.run_end(on, gap)
            a = {"kind": kind, "label": label or s.get("type", s.get("key", "")), "t": on / FPS, "t_end": end / FPS,
                 "x": None, "y": None, "found": "change"}
            if kind == "type":
                a["text"] = s["type"]
            if kind == "key":
                a["key"] = s["key"]
            acts.append(a)
            k, hidden = end + 1, kind != "scroll"
    return acts


# ── ingest: the machine ─────────────────────────────────────────────────────────────────────────────────────────────
def _probe(mov):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-show_entries", "format=duration", "-of", "json", mov], capture_output=True, text=True)
    if r.returncode != 0:
        raise IngestError("ffprobe cannot read %s: %s" % (mov, r.stderr.strip()[-200:]))
    j = json.loads(r.stdout)
    return int(j["streams"][0]["width"]), int(j["streams"][0]["height"]), float(j["format"]["duration"])


def _still(mov, dur, w, h):
    """The take's median of five frames across it: the pointer and anything passing are gone, the window stays."""
    import numpy as np
    out = []
    for f in (0.1, 0.3, 0.5, 0.7, 0.9):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % (dur * f), "-i", mov, "-frames:v", "1",
                              "-vf", "format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        out.append(np.frombuffer(raw, np.uint8).reshape(h, w))
    return np.median(np.stack(out), axis=0)


def changes(prev, g, thresh=18, min_px=6):
    """[(x0, y0, x1, y1, pixels)]: the regions that changed between two gray frames (int16), each counted in its own
    changed pixels (a region under `min_px` is noise or a caret's sliver) and boxed after a 1-px dilation (so a
    pointer's outline is one region)."""
    import numpy as np
    from scipy import ndimage
    m = np.abs(g - prev) > thresh
    lab, n = ndimage.label(ndimage.binary_dilation(m, iterations=1))
    if not n:
        return []
    counts = ndimage.sum(m, lab, range(1, n + 1))
    return [(sl[1].start, sl[0].start, sl[1].stop, sl[0].stop, int(counts[j]))
            for j, sl in enumerate(ndimage.find_objects(lab)) if counts[j] >= min_px]


def _components(mov, crop, aw, ah):
    """Per frame (30 fps over the whole take), the bounding boxes of what changed since the frame before."""
    import numpy as np
    vf = "crop=%d:%d:%d:%d,fps=%d,scale=%d:%d:flags=area" % (crop[2], crop[3], crop[0], crop[1], FPS, aw, ah)
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", mov, "-vf", vf + ",format=gray", "-f", "rawvideo", "-"],
                            stdout=subprocess.PIPE)
    out, prev, size = [], None, aw * ah
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        g = np.frombuffer(buf, np.uint8).reshape(ah, aw).astype(np.int16)
        out.append([] if prev is None else changes(prev, g))
        prev = g
    proc.wait()
    if proc.returncode != 0 or len(out) < 2:
        raise IngestError("ffmpeg could not decode %s" % mov)
    return out


def _text_at(mov, crop, win):
    import screen_text
    import tempfile

    def at(frame, text, nth):
        fd, png = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mov, "-vf", "crop=%d:%d:%d:%d,fps=%d,select=eq(n\\,%d)"
                            % (crop[2], crop[3], crop[0], crop[1], FPS, frame), "-frames:v", "1", png], check=True)
            try:
                hit = screen_text.find_text(screen_text.recognize(png), text, nth)
            except Exception as e:           # DeviceScriptError: not on screen, ambiguous, no OCR
                why = "; ".join(getattr(e, "errors", [str(e)]))
                raise IngestError("click_text %r at %.2f s: %s" % (text, frame / FPS, why))
        finally:
            os.remove(png)
        return [hit["x"] * win[0], hit["y"] * win[1]]
    return at


def ingest(film_dir, spec, mov, name="rec", crop=None, max_gap=20.0):
    errs = ar.check_steps(spec)
    if errs:
        raise IngestError("; ".join(errs))
    if any("menu" in s for s in spec["steps"]):
        raise IngestError("a \"menu\" step cannot be found in a window take (the menu bar is outside it)")
    win = spec.get("window")
    if not win:
        raise IngestError("steps.json needs \"window\": [width, height] (points), the size the take was recorded at")
    W, H, dur = _probe(mov)
    if crop is None:
        if whole_scale(W, win[0]) and whole_scale(W, win[0]) == whole_scale(H, win[1]):
            crop = [0, 0, W, H]                  # the take IS the window (Record Selected Window)
        else:
            crop = find_window(_still(mov, dur, W, H), win)
            if crop is None:
                raise IngestError("no %dx%d-point window found in the %dx%d take: pass --crop x,y,w,h (px), read off "
                                  "one of its frames" % (win[0], win[1], W, H))
    crop = [int(crop[0]), int(crop[1]), int(crop[2]) // 2 * 2, int(crop[3]) // 2 * 2]   # even, for yuv420p
    scale = crop[2] / float(win[0])
    if abs(crop[3] / scale - win[1]) > 0.03 * win[1]:
        raise IngestError("the window in the take is %dx%d px, not the steps' %dx%d points in proportion: the take was "
                          "recorded at another window size (set it with the shot card's command and record again)"
                          % (crop[2], crop[3], win[0], win[1]))
    aw = AW if crop[2] > AW else crop[2] // 2 * 2
    ah = int(round(crop[3] * aw / crop[2] / 2.0)) * 2
    fo = Footage(_components(mov, crop, aw, ah), aw / float(win[0]))
    acts = locate(spec, fo, _text_at(mov, crop, win), max_gap)
    start = max(0.0, acts[0]["t"] - spec.get("lead", 1.0) - 0.7)
    start = int(start * FPS) / float(FPS)                              # on the analysis frame grid
    end = min(len(fo.comps) / float(FPS), max(a["t_end"] for a in acts) + spec.get("tail", 1.5))
    for a in acts:
        a["t"] -= start
        a["t_end"] -= start
    out = os.path.join(film_dir, "clips", name)
    os.makedirs(out, exist_ok=True)
    mp4 = os.path.join(out, "rec.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.4f" % start, "-i", mov, "-t", "%.4f" % (end - start),
                    "-vf", "crop=%d:%d:%d:%d,fps=%d" % (crop[2], crop[3], crop[0], crop[1], FPS), "-c:v", "libx264",
                    "-crf", "12", "-pix_fmt", "yuv420p", "-an", mp4], check=True)
    frames = os.path.join(out, "frames")
    shutil.rmtree(frames, ignore_errors=True)
    os.makedirs(frames)
    subprocess.run(["ffmpeg", "-v", "error", "-i", mp4, "-q:v", "2", os.path.join(frames, "%05d.jpg")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-frames:v", "1", os.path.join(out, "poster.png")],
                   check=True)
    n = len(os.listdir(frames))
    strong = sum(a["found"] not in ("arrival", "rest") for a in acts) / float(len(acts))   # seen answering
    rec = ar.record_json(spec["app"], [0, 0, win[0], win[1]], scale, (crop[2], crop[3]), n, acts, 0.0, strong)
    for r, a in zip(rec["actions"], acts):
        r["found"] = a["found"]
    rec["source"] = {"mov": os.path.basename(mov), "start": round(start, 3), "crop": crop}
    with open(os.path.join(out, "rec.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    return rec


def main(argv):
    _c.refuse_unknown(argv, valued=("name", "crop", "max-gap"), usage=_USAGE)
    name = _c.argflag(argv, "name", "rec")
    crop = _c.argflag(argv, "crop", None)
    gap = _c.argflag(argv, "max-gap", None)
    vals = {name, crop, gap}
    args = [a for a in argv if not a.startswith("--") and a not in vals]
    if not args or args[0] not in ("plan", "ingest") or len(args) != (3 if args[0] == "plan" else 4):
        print(_USAGE, file=sys.stderr)
        return 2
    try:
        spec = json.load(open(args[2], encoding="utf-8"))
        if args[0] == "plan":
            card = plan_card(spec, os.path.abspath(args[2]), os.path.abspath(args[1]), name)
            out = os.path.join(args[1], "clips", name)
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, "shot_card.md"), "w", encoding="utf-8") as fh:
                fh.write(card)
            print(card)
            print("[app_guided] shot card -> %s" % os.path.join(out, "shot_card.md"))
            return 0
        box = [int(v) for v in crop.split(",")] if crop else None
        if box is not None and len(box) != 4:
            raise IngestError("--crop is x,y,w,h in the take's pixels")
        rec = ingest(args[1], spec, args[3], name, box, float(gap) if gap else 20.0)
    except (OSError, ValueError, IngestError, ar.RecordError) as e:
        print("app_guided: %s" % e, file=sys.stderr)
        return 2
    for a in rec["actions"]:
        print("  %2d %-6s %7.2f-%-7.2f %-14s %s" % (a["i"], a["kind"], a["t"], a["t_end"], a["found"], a["label"]))
    print("[app_guided] %s: %d actions, %d frames %dx%d, crop %s from %s"
          % (rec["app"], len(rec["actions"]), rec["n"], rec["width"], rec["height"], rec["source"]["crop"],
             rec["source"]["mov"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
