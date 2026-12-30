"""film_qc — the director path's picture checks in one command, quiet unless something is wrong.

    python3 scripts/film_qc.py <film_dir> [--only glide,seams]     # reads <film_dir>/final.mp4 and <film_dir>/_plan.json
    python3 scripts/film_qc.py <film_dir> --frames A-B [--only ...] # one builder's shots, before the film is assembled
    python3 scripts/film_qc.py <film_dir> --page [--only ...]       # the page's own checks, before the full render

The checks run SIDE BY SIDE, each with one maths thread (a check's BLAS starting a thread per core while twelve others
did the same made a 2-minute film's checks take over an hour, 2026-11-18); a 2-minute film checks in a few minutes.
--only re-runs just the named checks (after a fix, the ones that were red); the rest are not re-judged. A name with a
space takes a hyphen: --only pan-speed,shot-plan.
--frames A-B judges film frames A..B-1 from work/frames (film_frames.py's output) BEFORE the film exists: they are
encoded as the film will be (film_deliver's encode, grain and all) into work/qc_A-B/ with the plan cut to that stretch,
and the page checks step through only those seconds. The film-wide checks (repetition, mix, shot plan) wait for the
whole film. WHY: the MRI film (2026-11-19) met film_qc only once all four builders were done; seven checks went red
across every builder's shots and the fix round (re-render, re-encode, re-check) cost an hour; each builder checking
its own frames first finds the same defects while the shot is still open. The whole film is still checked at the end.
Before the film is assembled there may be no _plan.json: --frames then cuts the plan from shot_plan.json (each shot's
start, the first frame at or after it) and timeline.json (duration, fps), and the stretch carries the voice
(audio/mix.wav, else audio/voice.wav) when there is one.

Runs, in order: flash_qa (a frame unlike both neighbours), rewind_qa (the picture going back after a cut, read
against the plan's cuts), picture_glide_qa (a picture stepping instead of gliding under a moving camera),
empty_frame_qa (a blank hold of a second or more), shake_qa (the whole frame vibrating instead of travelling),
cadence_qa (moving content stepped on a lower cadence than the film's fps: a 24 fps clip in a 30 fps film) and
caption_size_qa (burned captions too small to read on a phone); surface_qa --film (LOOK: a shot with no detail at its
finest size, i.e. soft); with a film.html, page_overlap_qa (words or
controls colliding on the page over time, a readable line cut by the frame's edge, or a label whose glyphs are under
the 32 px floor), film_copy_qa (every word shown
comes from the sources or is declared), fact_qa (every spoken line and stated label passed agents/fact-checker.md as
it reads now), picture_legibility_qa (a picture on screen that shows almost nothing), blur_qa (a real picture
held out of focus), placeholder_qa (a screen showing empty bars or blocks where its content should be) and imagefetch --check (every picture the page names says where it came from, under a licence a film may carry); with a shot_plan.json,
photo_print check (a person cut out of a real photograph belongs to the frame around them, and the shot says it is a reconstruction);
with a stage3d page, stage_contacts_qa (nothing passes through anything); with a toon page, toon_qa (its people stand on the
ground, reach what they touch and show their faces); pan_speed_qa (no camera whip that strobes);
repetition_qa (advisory: one staging repeated as the film's device); with a shot_plan.json or timeline.json, light_match_qa (advisory:
a straight cut inside one sequence that flips the light warm <-> cool); banding_qa (dark gradients stepping after the
encode; scripts/film_deliver.py --encode adds the grain finish that fixes it); mix (a film with music in audio/ ships
the mix scripts/mix.py made and measured, the music held under the voice); with a voiced timeline.json, voice_asr_qa (the voice heard
back by a recogniser: a dropped or doubled phrase, captions off the voice); with a shot_plan.json, also shot_plan_qa (the craft
plan is sound; with a film.html, the page's window.filmShots draws its shots, each within a frame),
seam_qa (every seam the plan says is hidden really is) and shot_plan_qa --realism (each photoreal shot's
realism loop ended in design/realism/<shot>.json: a judged round and a pass, or an accepted loss with its why).
Prints one line per check — OK, or the check's own findings — and exits 1 if any check is red, so "clean" is a
fact the caller can test, not a reading of the log.

_plan.json is written by film_frames.py from the shots the page draws (scripts/film_plan.py, its format there); one that
cannot be true (seconds for frames, another cut's length) is refused before any check reads it.
"""
import json
import os
import re
import subprocess
import sys

import _common as _c

HERE = os.path.dirname(os.path.abspath(__file__))


# judged on the whole film only: one staging repeated across the film, the music under the voice, the plan itself
# the checks that read the page and the plans, not the frames: run before the full render (`--page`), where a red
# costs an edit instead of a render (the Gemini 4 build, 2026-12-11: copy, images and captions found after the render
# cost a second full one; caption size is now the animatic's)
PAGE_CHECKS = ("overlaps", "copy", "facts", "pictures", "blur", "placeholders", "images", "contacts", "figures", "voice",
               "shot plan", "realism")
# A CRAFT finding is a place to look, not a defect: printed as LOOK, never red. WHY (2026-12-22): 23 of the 33
# last whole-film records (_qc.json) still held a red glide, and a keyword count of the films' notes finds a glide, shake
# or pan-speed red argued away about three times as often as fixed; slide-maker v3 lost pushes the user had approved to a glide red. What
# stays red is what a viewer cannot forgive: a wrong or unreadable word, a cut-off or blurred picture, a flash, a jump
# back in time, a dropped frame.
LOOK = ("glide", "shake", "pan speed", "soft")
FILM_WIDE = ("repetition", "light", "mix", "shot plan", "voice", "images", "facts", "realism", "photographs")


def _uses_toon(d):
    """True when the film's page draws people with the toon kit (assets/html/toon)."""
    try:
        return "toon/people.js" in open(os.path.join(d, "film.html"), encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return False


def _type_clock(d):
    """True when the film's clock is its on-screen type (scripts/type_clock.py: a short promo with no voice), so there
    is no voice to hear back."""
    try:
        return json.load(open(os.path.join(d, "timeline.json"), encoding="utf-8")).get("clock") == "type"
    except (OSError, ValueError):
        return False


def checks(d, video, plan, span=None, page_dir=None):
    """`span` (A, B): `d` is the stretch's own folder (its video and cut plan); the page checks run on `page_dir`, the
    film's folder, limited to those frames."""
    py = sys.executable
    page_dir = page_dir or d
    pspan = ["--frames", "%d-%d" % span] if span else []
    base = [
        ("flash", [py, os.path.join(HERE, "flash_qa.py"), video]),
        ("rewind", [py, os.path.join(HERE, "rewind_qa.py"), video, "--plan", plan]
         + (["--film", page_dir, "--from", str(span[0] if span else 0)] if _uses_toon(page_dir) else [])),
        ("glide", [py, os.path.join(HERE, "picture_glide_qa.py"), d, "--video=" + video, "--jobs=%d" % max(2, (os.cpu_count() or 4) // 4)]),
        ("empty", [py, os.path.join(HERE, "empty_frame_qa.py"), video]),
        ("shake", [py, os.path.join(HERE, "shake_qa.py"), video]),
        ("cadence", [py, os.path.join(HERE, "cadence_qa.py"), video]),
        ("captions", [py, os.path.join(HERE, "caption_size_qa.py"), video]
         + (["--page", os.path.join(page_dir, "film.html")] if os.path.isfile(os.path.join(page_dir, "film.html")) else [])),
        ("colour", [py, os.path.join(HERE, "check_av.py"), "--colour", video]),
        ("soft", [py, os.path.join(HERE, "surface_qa.py"), "--film", d]),
    ]
    page = os.path.isfile(os.path.join(page_dir, "film.html"))
    out = list(base)
    if page:
        out += [("overlaps", [py, os.path.join(HERE, "page_overlap_qa.py"), page_dir] + pspan),
                ("copy", [py, os.path.join(HERE, "film_copy_qa.py"), page_dir] + pspan),
                ("facts", [py, os.path.join(HERE, "fact_qa.py"), page_dir]),     # what it says passed a fact check
                ("pictures", [py, os.path.join(HERE, "picture_legibility_qa.py"), page_dir] + pspan),
                ("blur", [py, os.path.join(HERE, "blur_qa.py"), page_dir] + pspan),
                ("placeholders", [py, os.path.join(HERE, "placeholder_qa.py"), page_dir] + pspan),
                ("images", [py, os.path.join(HERE, "imagefetch.py"), "--check", page_dir])]
        if os.path.isfile(os.path.join(page_dir, "shot_plan.json")):
            out.append(("photographs", [py, os.path.join(HERE, "photo_print.py"), "check", page_dir]))
    if _uses_toon(page_dir):
        out.append(("figures", [py, os.path.join(HERE, "toon_qa.py"), page_dir] + pspan))
    if _uses_stage3d(page_dir):
        out.append(("contacts", [py, os.path.join(HERE, "stage_contacts_qa.py"), page_dir] + pspan))
    out.append(("pan speed", [py, os.path.join(HERE, "pan_speed_qa.py"), d]))
    out.append(("repetition", [py, os.path.join(HERE, "repetition_qa.py"), d, "--video=" + video]))   # advisory
    if any(os.path.isfile(os.path.join(d, f)) for f in ("shot_plan.json", "timeline.json")):
        out.append(("light", [py, os.path.join(HERE, "light_match_qa.py"), d, "--video=" + video]))   # advisory
    out.append(("banding", [py, os.path.join(HERE, "banding_qa.py"), d, "--video", video]))
    out.append(("mix", [py, os.path.join(HERE, "mix.py"), "--check", d, video]))
    if os.path.isfile(os.path.join(page_dir, "timeline.json")) and not _type_clock(page_dir):
        out.append(("voice", [py, os.path.join(HERE, "voice_asr_qa.py"), page_dir]))
    if os.path.isfile(os.path.join(d, "shot_plan.json")):
        out += [("shot plan", [py, os.path.join(HERE, "shot_plan_qa.py"), d] + (["--page"] if page else [])),
                ("seams", [py, os.path.join(HERE, "seam_qa.py"), d]),
                ("realism", [py, os.path.join(HERE, "shot_plan_qa.py"), d, "--realism"])]   # photoreal: loop ran
    return [c for c in out if not span or c[0] not in FILM_WIDE]


def plan_of(d):
    """The film's cut plan: its _plan.json (film_plan.PlanError when it cannot be true), else (a sequence checked before the
    film is assembled) one made from shot_plan.json's shots. None when the folder has neither."""
    import film_plan
    return film_plan.load(d) or (film_plan.make(d) if os.path.isfile(os.path.join(d, "timeline.json")) else None)


def stretch(d, span):
    """Frames A..B-1 of work/frames encoded as the film will be, in work/qc_A-B/ with _plan.json (and shot_plan.json)
    cut to that stretch and shifted to start at 0. Returns that folder; exits 2 naming missing frames."""
    import film_deliver
    a, b = span
    src = os.path.join(d, "work", "frames")
    missing = [n for n in range(a, b) if not os.path.isfile(os.path.join(src, "f_%05d.jpg" % n))]
    if missing:
        print("film_qc: --frames %d-%d: %d frame(s) not rendered in %s (first %d): render them with film_frames.py --from %d --to %d"
              % (a, b, len(missing), src, missing[0], a, b), file=sys.stderr)
        raise SystemExit(2)
    import made_from
    late = made_from.frames_state(d, fps=_c.plan_fps(d))
    old = [f for x, y in late["stale"] for f in range(max(a, x), min(b, y + 1))]
    if old:
        print("[film_qc] NOTE %d of these frames were drawn before %s last changed: what is found may be fixed on the page "
              "already" % (len(old), made_from._some(late["why"])))
    plan = plan_of(d)
    fps = float(plan.get("fps", 30))
    out = os.path.join(d, "work", "qc_%d-%d" % span)
    os.makedirs(out, exist_ok=True)
    sub = dict(plan, video="final.mp4", frames=b - a, cuts=[c - a for c in plan.get("cuts") or [] if a < c < b],
               segments=[dict(g, start=max(g["start"], a) - a, end=min(g["end"], b) - a)
                         for g in plan.get("segments") or [] if g["start"] < b and g["end"] > a])
    json.dump(sub, open(os.path.join(out, "_plan.json"), "w"), indent=1)
    sp = os.path.join(d, "shot_plan.json")
    if os.path.isfile(sp):
        shp = json.load(open(sp, encoding="utf-8"))
        t0, t1 = a / fps, b / fps
        shp["shots"] = [dict(x, start=max(float(x["start"]), t0) - t0, end=min(float(x["end"]), t1) - t0)
                        for x in shp.get("shots") or [] if float(x["start"]) < t1 and float(x["end"]) > t0]
        json.dump(shp, open(os.path.join(out, "shot_plan.json"), "w"), indent=1)
    elif os.path.isfile(os.path.join(out, "shot_plan.json")):
        os.remove(os.path.join(out, "shot_plan.json"))
    voice = next((p for p in (os.path.join(d, "audio", n) for n in ("mix.wav", "voice.wav")) if os.path.isfile(p)), None)
    film_deliver.encode(out, src, voice, os.path.join(out, "final.mp4"), 3, start=a, count=b - a)
    return out


_FINDING = re.compile(r"<-|\bERROR\b|\bFAIL\b|\bRED\b|^[A-Z][A-Z-]{3,}\s")


def _findings(out, cap=80):
    """What a red check found: every finding line (a marked beat, an ERROR, a named defect), then its last lines (the
    verdict). The last 25 lines alone hid a check's first findings: the MRI film's glide reds on beats 1, 5, 7 and 8
    were cut off, and only beat 13 was seen (2026-11-20)."""
    lines = [l for l in out.splitlines() if l.strip() and not re.search(r"Broken pipe|Last message repeated|Error (muxing|submitting)|Task finished|Terminating", l)]
    hits = [l for l in lines if _FINDING.search(l.strip())]
    tail = [l for l in lines[-3:] if l not in hits]
    shown = hits + tail
    if len(shown) > cap:
        shown = shown[:cap - 1] + ["… %d more finding line(s): run the check alone for all of them" % (len(shown) - cap + 1)]
    return shown


def record(d, video, results, whole):
    """<film_dir>/_qc.json: for every check, its last result and WHICH encode it judged (the video's SHA-1). `results`:
    {check: red?}; `whole`: every check ran. An --only run writes just its own checks: the others keep the encode they
    really judged, so a film re-encoded after its fixes is not called checked by a run of two checks (a fix can break what
    was green: scripts/made_from.py qc_state, which film_status reads)."""
    import made_from
    p = os.path.join(d, "_qc.json")
    old = made_from._json(p) or {}
    st = made_from.stamp(video, old.get("stamp"))
    checks_ = {} if whole else dict(old.get("checks") or {})
    checks_.update({n: {"red": bool(r), "video": st["sha1"]} for n, r in results.items()})
    rec = {"video": os.path.relpath(video, d), "stamp": st, "checks": checks_,
           "red": sorted(n for n, c in checks_.items() if c["red"]), "partial": not whole and (not old.get("checks") or bool(old.get("partial")))}
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)
    os.replace(p + ".tmp", p)


def _frame_count(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of",
                        "csv=p=0", video], capture_output=True, text=True).stdout.strip().strip(",")
    return int(r) if r.isdigit() else None


def _uses_stage3d(d):
    page = os.path.join(d, "film.html")
    return os.path.isfile(page) and "stage3d" in open(page, encoding="utf-8", errors="replace").read()


def main(argv):
    _c.refuse_unknown(argv, valued=("only", "frames"), switches=("page",), usage=__doc__.strip().splitlines()[2].strip())
    before = "--page" in argv
    argv = [a for a in argv if a != "--page"]
    span = _c.frame_span(argv)
    only = _c.argflag_list(argv, "only")
    if any(a.split("=", 1)[0] == "--only" for a in argv) and not only:
        print("[film_qc] --only needs check names, e.g. --only glide,seams", file=sys.stderr)
        return 2
    only = None if only is None else {o.replace("-", " ").replace("_", " ") for o in only}   # --only pan-speed
    flag = [i for i, a in enumerate(argv) if a.split("=", 1)[0] in ("--only", "--frames")]
    taken = set(flag) | {i + 1 for i in flag if "=" not in argv[i]}
    argv = [a for i, a in enumerate(argv) if i not in taken]
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    d = os.path.abspath(argv[0])
    plan = os.path.join(d, "_plan.json")
    import film_plan
    try:                                              # the checks read the plan's frames: one that cannot be true blinds them
        the_plan = plan_of(d)
    except film_plan.PlanError as e:
        print("film_qc: %s" % e, file=sys.stderr)
        return 2
    if before:
        if span or not os.path.isfile(os.path.join(d, "film.html")):
            print("film_qc: --page checks a film.html before its render, the whole page (no --frames)", file=sys.stderr)
            return 2
        todo = [(n, c) for n, c in checks(d, os.path.join(d, "final.mp4"), plan) if n in PAGE_CHECKS]
    elif span and the_plan is None:
        print("film_qc: --frames needs the film's cut plan: %s has no _plan.json, and no shot_plan.json (its shots' "
              "start/end) with a timeline.json (its duration, fps) to make one from" % d, file=sys.stderr)
        return 2
    elif not span and not os.path.isfile(plan):
        print("film_qc: %s has no _plan.json: film_plan.py %s writes it from the page's window.filmShots" % (d, d), file=sys.stderr)
        return 2
    if before:
        pass
    elif span:
        n = int(the_plan.get("frames") or 0)
        if n and span[1] > n:
            print("film_qc: --frames %d-%d runs past the film's %d frames" % (span[0], span[1], n), file=sys.stderr)
            return 2
        q = stretch(d, span)
        todo = checks(q, os.path.join(q, "final.mp4"), os.path.join(q, "_plan.json"), span, page_dir=d)
    else:
        video = os.path.join(d, the_plan.get("video", "final.mp4"))
        if not os.path.isfile(video):
            print("film_qc: no video at %s" % video, file=sys.stderr)
            return 2
        long = _frame_count(video)
        if the_plan.get("frames") and long and abs(long - the_plan["frames"]) > 2:
            print("film_qc: %s has %d frames and the film %d: encode it again (film_deliver.py %s --encode)"
                  % (os.path.basename(video), long, the_plan["frames"], d), file=sys.stderr)
            return 2
        todo = checks(d, video, plan)
    if only is not None:
        unknown = only - {n for n, _ in todo}
        if unknown:
            print("film_qc: no check named %s (checks: %s)" % (", ".join(sorted(unknown)), ", ".join(n for n, _ in todo)),
                  file=sys.stderr)
            return 2
        todo = [(n, c) for n, c in todo if n in only]
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
    from concurrent.futures import ThreadPoolExecutor
    run = lambda cmd: subprocess.run(cmd, capture_output=True, text=True, env=env)   # noqa: E731
    # `facts` judges the words `copy` has read off the page (_copy_seen.json): side by side it read last time's, or none, and
    # said OK. It waits for copy, and an --only facts reads the page first.
    names = [n for n, _ in todo]
    if "facts" in names and "copy" not in names:
        run([sys.executable, os.path.join(HERE, "film_copy_qa.py"), d])
    first, last = [x for x in todo if x[0] != "facts"], [x for x in todo if x[0] == "facts"]
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) // 2)) as ex:
        got = {n: r for part in (first, last) for n, r in ex.map(lambda nc: (nc[0], run(nc[1])), part)}
    results = [(n, got[n]) for n in names]
    red = []
    for name, r in results:
        out = (r.stdout + r.stderr).strip()
        warns = [l.strip() for l in out.splitlines() if l.lstrip("[").split("]")[-1].strip().startswith("WARN")
                 or " WARN " in l]
        if r.returncode == 2 and "NOTHING TO JUDGE" in out:   # a film of type only: no textured picture can step
            print("OK   %s (nothing to judge)" % name)
        elif r.returncode == 2 and "NOT MEASURED" in out:   # this machine cannot measure it: said, never passed off as OK
            print("WARN %s (not measured)\n%s" % (name, "\n".join("     " + l for l in out.splitlines()[-3:])))
        elif r.returncode == 0 and warns:      # an ADVISORY finding: shown, never hidden behind an OK
            print("WARN %s\n%s" % (name, "\n".join("     " + l for l in warns[:6])))
        elif r.returncode == 0:
            print("OK   %s" % name)
        elif r.returncode == 1 and name in LOOK:
            print("LOOK %s (craft: judge it on the frames; fix it only if a viewer would see it)\n%s"
                  % (name, "\n".join("     " + l for l in _findings(out, 12))))
        else:
            red.append(name)
            print("RED  %s (exit %d)\n%s" % (name, r.returncode, "\n".join("     " + l for l in _findings(out))))
    if not span and not before:
        record(d, video, {n: n in red for n, _ in todo}, only is None)
    if before:
        print("film_qc: page %s  (before the render: %s; the frames are checked once rendered)"
              % ("CLEAN" if not red else "RED — " + ", ".join(red), ", ".join(n for n, _ in todo)))
        return 1 if red else 0
    print("film_qc: %s%s%s" % ("CLEAN" if not red else "RED — " + ", ".join(red),
                               "" if only is None else "  (only: %s)" % ", ".join(n for n, _ in todo),
                               "" if not span else "  (frames %d-%d only; the whole film is checked once assembled)" % span))
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
