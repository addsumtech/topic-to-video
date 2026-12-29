#!/usr/bin/env python3
"""film_plan — the film's cut plan, `<film_dir>/_plan.json`: written from the shots the page draws, and never believed
unread.

    python3 scripts/film_plan.py <film_dir> [--page film.html]      # write it now (film_frames.py does after a render)

  {"video": "final.mp4", "fps": 30, "frames": <total>, "cuts": [<frame of every cut>],
   "segments": [{"id": "s01", "start": <frame>, "end": <frame, exclusive>, "kind": "shot" | "loop"}, ...], "by": "film_plan"}

Every number is a FRAME. The cuts are the first frame at or after each shot's start: `window.filmShots` ([{id, start, end}]
in seconds, the table the page's seek reads), any cut inside a shot from `window.filmCuts` ([seconds]), else
shot_plan.json's shots; the length is the clock's (timeline.json `duration` x fps). A shot whose shot_plan.json entry
says `"kind": "loop"` (it ends on purpose where it began) is a loop segment: rewind_qa does not read it as going back.
A plan this wrote ("by") is rewritten when the page or the clock changes; one written by hand is kept, and `load`
refuses it when it cannot be true.

WHY (2026-12-29). The plan was written by hand for every film. Costco's `segments` were in SECONDS: the glide check said
"NOTHING TO JUDGE", repetition counted 26 of 27 shots as one, rewind passed, and the film's checks were green with a third
of them blind. Fifty other films had it right, so nobody looked.
Exit 0 written, 2 usage error or nothing to write it from.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

NAME = "_plan.json"
_USAGE = "usage: film_plan.py <film_dir> [--page film.html]"


class PlanError(ValueError):
    """_plan.json cannot be this film's cut plan, or a file the plan is read from is broken (said with what is wrong)."""


def _json(d, name):
    p = os.path.join(d, name)
    try:
        return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else None
    except ValueError as e:
        raise PlanError("%s is not readable JSON: %s" % (p, e)) from None


def _whole(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and float(x) == int(x)


def problems(plan, clock_frames=None):
    """What makes `plan` impossible as a cut plan in frames ([] when nothing does). `clock_frames`: the timeline's length."""
    if not isinstance(plan, dict):
        return ["it is not an object"]
    n, fps = plan.get("frames"), plan.get("fps", 30)
    if not (isinstance(fps, (int, float)) and fps > 0):
        return ["`fps` is %r" % (fps,)]
    if n is None:                                     # a stand-alone shot's plan may only name its video
        return []
    if not _whole(n) or n <= 0:
        return ["`frames` is %r: the film's length in whole frames" % (n,)]
    out, cuts, segs = [], plan.get("cuts") or [], plan.get("segments") or []
    bad = [c for c in cuts if not _whole(c) or not 0 < c < n]
    if bad:
        out.append("`cuts` %s: each is a whole frame number inside 0-%d" % (bad[:4], n))
    try:
        odd = [s for s in segs if not (_whole(s["start"]) and _whole(s["end"]) and 0 <= s["start"] < s["end"])]
    except (KeyError, TypeError):
        return out + ["every segment needs `start` and `end`"]
    if odd:
        out.append("`segments` %s: start and end are whole FRAME numbers" % [(s["start"], s["end"]) for s in odd[:3]])
    if segs and abs(segs[-1]["end"] - n) > 1:
        out.append("the last segment ends at %g and the film has %d frames%s" % (
            segs[-1]["end"], n, ": these are seconds, not frames" if abs(segs[-1]["end"] * fps - n) <= fps else ""))
    if clock_frames and abs(clock_frames - n) > 1:
        out.append("it is %d frames long and timeline.json %d: it was written for another cut" % (n, clock_frames))
    return out


def clock_frames(d, fps):
    tl = _json(d, "timeline.json")
    dur = tl.get("duration") if isinstance(tl, dict) else None
    return int(round(float(dur) * fps)) if dur else None


def load(d):
    """The film's `_plan.json`, or None when there is none. PlanError when it cannot be true."""
    plan = _json(d, NAME)
    if plan is None:
        return None
    bad = problems(plan, clock_frames(d, float(plan.get("fps") or 30)) if isinstance(plan, dict) else None)
    if bad:
        raise PlanError("%s cannot be this film's cut plan: %s. Delete it: film_plan.py %s writes it from the page's "
                        "window.filmShots" % (os.path.join(d, NAME), "; ".join(bad), d))
    return plan


def ours(d):
    """The plan that stands was written by this script, so it may be written again."""
    try:
        return (_json(d, NAME) or {}).get("by") == "film_plan"
    except (ValueError, AttributeError):
        return False


def make(d, shots=None, cuts=None, fps=None):
    """The cut plan from the page's shots ([{id, start, end}], seconds) and extra cuts, else shot_plan.json's shots; None
    when there are neither. `fps`: the film's rate (default: the plan's that stands, else the timeline's, else 30)."""
    sp = _json(d, "shot_plan.json") or {}
    planned = [s for s in sp.get("shots") or [] if "start" in s and "end" in s]
    shots = shots or planned
    if not shots:
        return None
    fps = float(fps or _c.plan_fps(d))
    n = clock_frames(d, fps) or int(round(max(float(s["end"]) for s in shots) * fps))
    first = lambda t: min(n, max(0, math.ceil(float(t) * fps - 1e-6)))       # noqa: E731   the page's rule: t >= start
    starts = {0: shots[0].get("id")}
    for t in cuts or []:
        starts.setdefault(first(t), None)
    for s in shots:
        starts[first(s["start"])] = s.get("id")
    loops = {s.get("id") for s in planned if s.get("kind") == "loop"}
    at, segs, sid = sorted(k for k in starts if k < n), [], None
    for a, b in zip(at, at[1:] + [n]):
        sid = starts[a] or sid                        # a cut inside a shot: the same shot goes on
        segs.append({"id": sid, "start": a, "end": b, "kind": "loop" if sid in loops else "shot"})
    return {"video": "final.mp4", "fps": int(fps) if fps == int(fps) else fps, "frames": n, "cuts": at[1:],
            "segments": segs, "by": "film_plan"}


def write(d, shots=None, cuts=None, fps=None):
    """Write `_plan.json` unless one written by hand stands there (kept, after `load` has checked it). Returns (the plan
    or None, "written" | "current" | "kept")."""
    mine = ours(d)
    old = _json(d, NAME) if mine else load(d)
    new = make(d, shots, cuts, fps)
    if new is None or (old and not mine):
        return old, "kept"
    if old == new:
        return old, "current"
    with open(os.path.join(d, NAME), "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=1)
    return new, "written"


def not_in_plan(plan, shots, fps):
    """The page's shot starts a plan written by hand does not cut at (within a frame): [(id, frame)]."""
    have = [0] + list(plan.get("cuts") or [])
    out = [(s["id"], math.ceil(s["start"] * fps - 1e-6)) for s in shots]
    return [(i, f) for i, f in out if all(abs(f - c) > 1 for c in have)]


def main(argv):
    _c.refuse_unknown(argv, valued=("page",), usage=_USAGE)
    page = _c.argflag(argv, "page", None)
    args = [a for a in argv if not a.startswith("--") and a != page]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    shots = cuts = None
    if os.path.isfile(os.path.join(d, page or "film.html")):
        import _filmpage as _fp
        port, srv = _fp.serve(d)
        try:
            p = _fp.FilmPage(port, page or "film.html")
            try:
                shots, cuts = p.film_shots(), p.film_cuts()
            finally:
                p.close()
        except _fp.PageError as e:
            print("film_plan: %s" % e, file=sys.stderr)
            return 2
        finally:
            srv.shutdown()
    try:
        plan, how = write(d, shots, cuts)
    except PlanError as e:
        print("film_plan: %s" % e, file=sys.stderr)
        return 2
    if plan is None:
        print("film_plan: nothing to write it from: the page sets no window.filmShots and there is no shot_plan.json with "
              "start/end in %s" % d, file=sys.stderr)
        return 2
    print("[film_plan] %s %s: %d frames, %d cut(s)" % (NAME, how, plan["frames"], len(plan["cuts"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
