#!/usr/bin/env python3
"""render_ledger — every frame a director-path film renders, counted in one file: <film_dir>/_renders.jsonl.

Each renderer the director path ships appends one line per run: film_frames.py (page frames), animatic.py (page
captures, plus the composited animatic frames it only pastes together), blender_clip.py (a still or a clip) and
workshop.py clip. A line is {"time" (UTC), "tool", "frames", "size", "purpose", ...}: `frames` is what was RENDERED
(drawn by a browser page or a renderer), never a frame merely composited or copied. A run that passes its wall
`seconds` also gets `s_per_frame`; the table sums both per stage.

film_status.py reads it as a table by stage, against the film's own frames (_plan.json "frames", else the timeline):
  design    the runs before the first animatic.py run
  animatic  from the first animatic.py run to the last one (the cut the user approves is the last one)
  build     everything after the last animatic.py run (fix re-renders included: SKILL.md step 6's "in all")
and flags, without refusing anything: the build past BUILD_AIM x the film's frames, and any full-film page render
(>= FULL_SHARE of the film) before the last animatic run, i.e. before the cut was approved.

WHY. SKILL.md step 6 said "aim to render under ~1.5x the film's frames in all" and nothing counted, so the waste was
seen only once it was spent: the v4.0.0 bench WorkBuddy promo rendered 5,083 frames for a 900-frame film, two of them
whole-film blocking passes rendered before the animatic only to tile 28 stills (2026-12-01).
"""
import datetime
import json
import os
import sys

LEDGER = "_renders.jsonl"
BUILD_AIM = 1.5      # SKILL.md step 6: the build renders under ~1.5x the film's frames in all
FULL_SHARE = 0.9     # a page render covering this share of the film is a full-film pass
PAGE_TOOL = "film_frames.py"
ANIMATIC_TOOL = "animatic.py"
STAGES = ("design", "animatic", "build")


def log(film_dir, tool, frames, size, purpose, **extra):
    """Append one run to the film's ledger. A ledger that cannot be written is said on stderr; the render stands."""
    e = {"time": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "tool": tool,
         "frames": int(frames), "size": "%dx%d" % tuple(size) if isinstance(size, (tuple, list)) else str(size),
         "purpose": purpose}
    e.update(extra)
    if e.get("seconds") is not None and e["frames"] > 0:
        e["s_per_frame"] = round(float(e["seconds"]) / e["frames"], 3)
    try:
        with open(os.path.join(film_dir, LEDGER), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    except OSError as err:
        print("render_ledger: could not write %s: %s (this render is not counted)"
              % (os.path.join(film_dir, LEDGER), err), file=sys.stderr)


def read(film_dir):
    """The ledger's runs in the order they were written ([] when there is none). A line that is not JSON is said."""
    p = os.path.join(film_dir, LEDGER)
    if not os.path.isfile(p):
        return []
    out = []
    for k, ln in enumerate(open(p, encoding="utf-8"), 1):
        if ln.strip():
            try:
                out.append(json.loads(ln))
            except ValueError:
                print("render_ledger: %s line %d is not JSON (skipped)" % (p, k), file=sys.stderr)
    return out


def pace(entries, least=100):
    """seconds a page frame of THIS film takes, pages side by side, from the last run of `least` frames or more; None when there is none"""
    for e in reversed(entries):
        if e.get("tool") in (PAGE_TOOL, ANIMATIC_TOOL) and not e.get("composited") and int(e.get("frames") or 0) >= least and e.get("seconds"):
            return float(e["seconds"]) / int(e["frames"])
    return None


def summary(entries, film_frames):
    """{"rows": {stage: {...}}, "flags": [text], "animatic_runs": n, "film_frames": n} for the ledger's runs."""
    anim = [i for i, e in enumerate(entries) if e.get("tool") == ANIMATIC_TOOL]
    rows = {s: {"page": 0, "animatic": 0, "composited": 0, "other": 0, "full": [], "seconds": 0.0, "timed": 0}
            for s in STAGES}
    for i, e in enumerate(entries):
        st = "design" if not anim or i < anim[0] else ("animatic" if i <= anim[-1] else "build")
        r, n = rows[st], int(e.get("frames") or 0)
        if e.get("seconds") is not None:
            r["seconds"] += float(e["seconds"])
            r["timed"] += n
        if e.get("tool") == PAGE_TOOL:
            r["page"] += n
            if film_frames and n >= FULL_SHARE * film_frames:
                r["full"].append(e)
        elif e.get("tool") == ANIMATIC_TOOL:
            r["animatic"] += n
            r["composited"] += int(e.get("composited") or 0)
        else:
            r["other"] += n                       # Blender and workshop clips and stills
    for r in rows.values():
        r["x_film"] = round(r["page"] / film_frames, 2) if film_frames else None
    flags = []
    b = rows["build"]
    if anim and film_frames and b["page"] > BUILD_AIM * film_frames:
        flags.append("the build rendered {:,} page frames, {:.2f}x the film's {:,} (aim under ~{:.1f}x): re-render only "
                     "the frames a fix changed".format(b["page"], b["page"] / film_frames, film_frames, BUILD_AIM))
    early = rows["design"]["full"] + (rows["animatic"]["full"] if anim else [])
    if anim and early:
        flags.append("%d full-film render(s) before the animatic was approved (%s): judge the blocking on the "
                     "animatic's page captures, not a full render"
                     % (len(early), ", ".join("%s %s" % (e.get("time", "?")[11:16], e.get("purpose", "")) for e in early)))
    return {"rows": rows, "flags": flags, "animatic_runs": len(anim), "film_frames": film_frames}


def table(s):
    """The summary as text lines (film_status prints them)."""
    f = s["film_frames"]
    out = ["renders (%s; the film is %s frames%s):" % (LEDGER, "{:,}".format(f) if f else "?",
                                                       "" if s["animatic_runs"] else "; no animatic run yet, so every "
                                                       "run counts as design")]
    out.append("    %-9s %12s %7s %24s %13s %10s %9s %8s" % ("stage", "page frames", "x film", "animatic captures",
                                                              "other frames", "full-film", "wall s", "s/frame"))
    for st in STAGES:
        r = s["rows"][st]
        caps = "{:,}".format(r["animatic"]) + (" (+{:,} pasted)".format(r["composited"]) if r["composited"] else "")
        out.append("    %-9s %12s %7s %24s %13s %10d %9s %8s" % (st, "{:,}".format(r["page"]),
                                                               "%.2fx" % r["x_film"] if r["x_film"] is not None else "-",
                                                               caps, "{:,}".format(r["other"]), len(r["full"]),
                                                               "{:,.0f}".format(r["seconds"]) if r["timed"] else "-",
                                                               "%.2f" % (r["seconds"] / r["timed"]) if r["timed"] else "-"))
    out += ["  RENDERS  " + fl for fl in s["flags"]]
    return out
