#!/usr/bin/env python3
"""film_status — where a director-path film stands, read from its folder: what is done, what is stale, what is next.

    python3 scripts/film_status.py <film_dir> [--json]

Reads only what the steps leave on disk (SKILL.md steps 2-8): brief.json, content_plan.json, script.json,
timeline.json, design/ (story, concepts, keyframes, treatment, animatic), shot_plan.json, film.html, work/frames,
audio/mix.wav, final.mp4 (+ .share.mp4, .srt, out.cover.png) and _qc.json, the record film_qc leaves of its last run. A
step whose output is no longer made of what is on disk is stale (scripts/made_from.py: by content, each tool recording what it
really read: the script says other words than the voice, a file the page loads changed after the frames were drawn, the
voice changed after the mix, frames drawn again after the encode, the film re-encoded after its check), and
the first missing or stale step is NEXT, with the command for the mechanical ones. The film's own clock (the earliest
and latest file it wrote) is said, and the measured cost of the mechanical steps left (frames ~0.03 s each with 4
pages, an encode ~2 min, film_qc ~5 min for a 2-minute film); the steps an agent does (research, design, building) are
never given a number nobody measured (and the frames cost what this film's own preview took a frame, once there is one). The frames rendered so far are shown by stage from <film_dir>/_renders.jsonl
(scripts/render_ledger.py, written by every director-path renderer), flagging a build past ~1.5x the film's frames and a
full-film render before the animatic was approved.

WHY. The MRI film's run (2026-11-19) stopped at a usage limit in the middle of its fix round: shots fixed, two Blender
clips re-rendered, the frames, encode and check not yet redone. Picking it up meant reading two transcripts to learn
what was done; a run that resumes must be able to read that off the folder in one command, and never start over.
Exit 0 (the report; a film with nothing left says DONE), 2 usage error / not a film folder.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402

_USAGE = "usage: film_status.py <film_dir> [--json]"
SKIPPABLE = ("5b animatic",)   # a sign-off a run may skip; the checks never are
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = "python3 %s/scripts/" % SKILL.replace(os.path.expanduser("~"), "~")


def _m(d, *rel):
    """Newest mtime among the paths (globs allowed) under d, or None."""
    ts = [os.path.getmtime(p) for r in rel for p in glob.glob(os.path.join(glob.escape(d), r)) if os.path.isfile(p)]
    return max(ts) if ts else None


def status(d):
    import film_plan
    import made_from
    bad_plan = None
    try:
        plan = film_plan.load(d) or {}
    except film_plan.PlanError as e:
        plan, bad_plan = {}, str(e)
    video = plan.get("video", "final.mp4")
    stem = os.path.splitext(video)[0]
    fps = _c.plan_fps(d)
    qc = made_from._json(os.path.join(d, "_qc.json")) or {}
    steps = []

    def step(name, done, stale=None, next_cmd=None, note=None):
        steps.append({"step": name, "state": "stale" if done and stale else ("done" if done else "todo"),
                      "why": stale, "next": next_cmd, "note": note})

    step("2 research", _m(d, "brief.json") is not None)
    step("2 content plan", _m(d, "content_plan.json") is not None)
    sj, tl = _m(d, "script.json"), _m(d, "timeline.json")
    step("3 script", sj is not None)
    import _filmpage
    try:
        n_plan = _filmpage.film_frames_count(d, fps) or 0
    except film_plan.PlanError:                        # said beside the frames
        n_plan = 0
    late = made_from.chain(d, video, n_plan or None, fps)          # the one answer film_deliver gives too
    step("4 voice + timeline", tl is not None, late["voice"])
    step("5 design", all(_m(d, "design/" + f) for f in ("concepts.md", "keyframes.jpg")) or _m(d, "design/keyframes/*") is not None,
         note=None if _m(d, "design/treatment.md") else "no design/treatment.md")
    from film_qc import _uses_toon                                 # acted by drawn figures: the page itself, moving, is the animatic
    toon = _uses_toon(d)
    cuts = [c for c in ("motion_preview.mp4", "animatic.mp4") if _m(d, "design/" + c)]
    e = made_from.entry(d, os.path.join("design", cuts[0])) if cuts else None
    recut = bool(e and made_from.changed(d, e["files"]))           # said, never sent back to: a line re-voiced after the yes
    step("5b animatic", bool(cuts), next_cmd=S + "animatic.py %s%s" % (d, " --motion" if toon else ""),
         note="cut on an earlier clock than timeline.json's" if recut else None)
    shots_left = 0.0
    if _m(d, "renders/*.json"):                              # the film's Blender shots (scripts/render_queue.py)
        import render_queue as rq
        try:
            cs = rq.shots(d)
            by = {}
            for c in cs.values():
                by.setdefault(rq.state(c)[0], []).append(c.name)
            shots_left = sum(rq.left(c) or 0 for c in cs.values())
            step("6 Blender shots", list(by) == ["done"], next_cmd=S + "render_queue.py %s" % d,
                 note="; ".join("%s: %s" % (rq.SAY[w].split(":")[0], " ".join(n)) for w, n in by.items() if w != "done")
                 + ("; about %s to draw" % rq.span(shots_left) if shots_left else ""))
        except ValueError as e:
            step("6 Blender shots", False, next_cmd=S + "render_queue.py %s" % d, note=str(e))
    built = _m(d, "film.html") is not None
    step("6 build (film page)", built)
    st = made_from.frames_state(d, total=n_plan or None, fps=fps)
    on_disk = made_from.frames_on_disk(d, os.path.join("work", "frames"))
    say = lambda k: sum(y - x + 1 for x, y in st[k])        # noqa: E731
    step("6 frames", bool(on_disk), late["frames"] and "%s: film_deliver.py --encode draws them again" % late["frames"]
         if st["stale"] and not st["missing"] else late["frames"], S + "film_frames.py %s --workers 4" % d,
         note="; ".join(x for x in (
             bad_plan, None if n_plan else "no length yet (timeline.json, or _plan.json's frames)",
             "%d with no record of what they were drawn from" % say("unknown") if st["unknown"] else None,
             "%d vouched for by a sample or a reason, not drawn from the page as it is" % st["sampled"] if st["sampled"] else None)
             if x) or None)
    mix = _m(d, "audio/mix.wav")
    step("7 sound (audio/mix.wav)", mix is not None, late["mix"])
    fv = _m(d, video)
    step("8 encode (%s)" % video, fv is not None, late["film"], S + "film_deliver.py %s --encode --no-copy" % d)
    qc_ok, qc_why = made_from.qc_state(d, video)
    step("8 film_qc", qc_ok and not qc.get("red"), None, S + "film_qc.py %s" % d,
         note="; ".join(x for x in ("red: %s (fix, or prove a red wrong in NOTES.md)" % ", ".join(qc["red"]) if qc.get("red") and fv else None,
                                    qc_why) if x) or None)
    sh = made_from.entry(d, stem + ".share.mp4")
    old_share = made_from.changed(d, sh["files"]) if sh else (
        fv and _m(d, stem + ".share.mp4") and fv > _m(d, stem + ".share.mp4") + 1)
    step("8 deliver (.share.mp4, .srt, cover)", all(_m(d, f) for f in (stem + ".share.mp4", stem + ".srt", "out.cover.png")),
         "the film was re-encoded after its share copy" if old_share else None,
         S + "film_deliver.py %s" % d)
    # a step left undone while later steps went ahead was skipped on purpose (a non-interactive run's animatic,
    # a design kept in NOTES.md): said, never sent back to
    for i, s in enumerate(steps):
        if s["step"] in SKIPPABLE and s["state"] == "todo" and any(
                x["state"] != "todo" for x in steps[i + 1:] if x["step"] != "6 build (film page)"):      # the animatic is cut FROM the page
            s["state"] = "skipped"
    nxt = next((s for s in steps if s["state"] not in ("done", "skipped")), None)
    import render_ledger
    led = render_ledger.read(d)
    pace = render_ledger.pace(led)                                 # what this film's own frames took, once some were drawn
    # what the mechanical steps left would cost, from their measured rates (never the agent's own steps)
    left = shots_left
    for s in steps[steps.index(nxt):] if nxt else []:
        if s["step"] == "6 frames":
            left += (pace or 0.03) * (n_plan or 3600)
        elif s["step"].startswith("8 encode"):
            left += 120
        elif s["step"] == "8 film_qc":
            left += 300
    # the film's own clock: from the first thing the run wrote to the newest file (material copied in keeps its own
    # old dates, so input/ and sources/ do not start it)
    first = [t for t in (_m(d, f) for f in ("NOTES.md", "brief.json", "content_plan.json", "script.json")) if t]
    files = [p for p in glob.glob(os.path.join(glob.escape(d), "**"), recursive=True)
             if os.path.isfile(p) and not os.path.relpath(p, d).startswith(("input" + os.sep, "sources" + os.sep))]
    clock = (min(first), max(map(os.path.getmtime, files))) if first and files else None
    prog = None
    if os.path.isfile(os.path.join(d, "_progress.json")):      # a long step under way (scripts/progress.py)
        import progress
        try:
            prog = progress.line(json.load(open(os.path.join(d, "_progress.json"), encoding="utf-8")))
        except (OSError, ValueError):
            prog = None
    # every frame the film's renderers drew, by stage (scripts/render_ledger.py): reported, never refused
    renders = render_ledger.summary(led, n_plan) if led else None
    return {"steps": steps, "next": nxt, "mechanical_left_s": round(left) if nxt else 0,
            "clock_h": round((clock[1] - clock[0]) / 3600, 2) if clock else None, "progress": prog, "renders": renders}


def main(argv):
    _c.refuse_unknown(argv, switches=("json",), usage=_USAGE)
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    if not any(os.path.exists(os.path.join(d, f)) for f in ("brief.json", "script.json", "timeline.json", "film.html", "NOTES.md")):
        print("film_status: %s is not a film folder (no brief, script, timeline, page or NOTES.md)" % d, file=sys.stderr)
        return 2
    r = status(d)
    if "--json" in argv:
        print(json.dumps(r, ensure_ascii=False))
        return 0
    mark = {"done": "✓", "stale": "~", "todo": "·", "skipped": "-"}
    for s in r["steps"]:
        print("  %s %-38s %s" % (mark[s["state"]], s["step"], "; ".join(x for x in (s["why"], s["note"]) if x)))
    if r["progress"]:
        print("  now: %s" % r["progress"])
    if r["renders"]:
        import render_ledger
        print("\n".join("  " + ln for ln in render_ledger.table(r["renders"])))
    if r["next"]:
        n = r["next"]
        print("NEXT: %s%s" % (n["step"], (" — " + n["next"]) if n["next"] and n["step"][0] in "568" else ""))
        if r["mechanical_left_s"]:
            print("      the mechanical steps from here (render, encode, check) take ~%d min; the film's own clock so far %.1f h"
                  % (round(r["mechanical_left_s"] / 60), r["clock_h"] or 0))
    else:
        print("DONE: checked and delivered (the film's own clock %.1f h)" % (r["clock_h"] or 0))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
