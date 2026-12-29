"""shot_plan_qa — is a film's craft plan sound BEFORE it is built? Reads <film_dir>/shot_plan.json.

    python3 scripts/shot_plan_qa.py <film_dir> [--json]
    python3 scripts/shot_plan_qa.py <film_dir> --realism   # each photoreal shot's realism loop ended (film_qc --page)
    python3 scripts/shot_plan_qa.py <film_dir> --page      # and film.html's window.filmShots draws these shots (film_qc)

The plan is the director's commitment to HOW each moment is made (references/promo-shotcraft.md §2, "the method"):
{
  "kind": "product" | "explainer",
  "look_kit": {"id": "cinematic_product", "presets": ["low_key"]},   # optional: the film's finish Look (assets/looks/,
                                                                     # look.py list), set up by look.py install; no Look:
                                                                     # null, or {"id": null, "why": "<one line>"}
  "motion_voice": {"preset": "trusted|refined|bold|playful|calm|friendly|<own>", "main_frames": 21,
                   "easing": "cubic-bezier(0,0,0.2,1)", "overshoot": 1.0},
  "type": {"display": "Bodoni Moda", "text": "Libre Caslon Text", "why": "the World's own front page, 1889"},
  "signature": {"idea": "the one visual idea only this subject could have", "shot": "s05"},
  "moments": [{"thing": "the #research tag", "from": "typed text", "to": "a pill in the post's tag slot",
               "why": "a tag IS what a typed word becomes", "shot": "s03"}, ...],   # 3-5 clever moments
  "features": ["One-sentence tasks", "Plans the steps", ...],          # product films: every feature to show
  "shots": [{"id": "s01", "start": 0.0, "end": 3.6, "job": "open|line|show|demo|camera|data|emphasis|rhythm|close",
             "technique": "spotlight-hero", "hero": true, "features": ["One-sentence tasks"],
             "hold": 1.0, "seam_out": "travel|flash|whip|occlusion|light|line-carry|push|match|beat-cut|state|fade|cut|end",
             "sequence": "intro", "framing": "wide|medium|close|macro",                  # both optional
             "look": "photoreal", "cine": {...}}],   # a shot meant to read as filmed (references/3d-engines.md,
  "fps": 30                                          # "Photoreal shots"); fps (default 30) places cine.budget.stills
}
cine: {"reference": [{"path": "<file under the film dir>", "purpose"}, ...2+], "scale", "camera": {"sensor",
       "focal_mm", "aperture", "focus_m", "shutter_deg", "move"}, "light", "detail": {"near", "mid", "far"}, "wear",
       "variation", "optics", "budget": {"stills": [2-3 frame numbers inside the shot], ...}}
("state": a UI state change inside one window, a hard change by design; "match": a match cut; "cut": a straight cut
between two framings of ONE sequence (both shots name the same `sequence`: coverage, references/shot-language.md), or from
one named sequence to the next: a clean cut to another world is a choice (film-designer.md section 5), except in a product
film, whose scenes are carried (references/promo-shotcraft.md, "No bare cuts between scenes").
scripts/seam_qa.py then checks the film keeps these promises: a seam planned as hidden must not measure as a bare swap.)

ERRORS (the plan breaks the method):
  - a product film's feature that no shot shows (a core feature with no shot is a hole);
  - one technique the hero of two shots (each technique is the star once);
  - the opening shorter than 3 s (one hero needs a complete arc; a sequenced opening counts its whole first sequence), or the closing hold under 1 s (the brand holds);
  - a shot boundary with no seam named, or a "cut" where a shot names no `sequence`, or between the sequences of a
    product film ("beat-cut" is the deliberate percussion exception, "cut" inside one `sequence` is coverage);
  - a `framing` that is not one of wide / medium / close / macro;
  - no motion voice, or shots that overlap / leave gaps in time;
  - no signature idea, or one placed in a shot the plan does not have (SKILL.md "You are the film's designer").
  - fewer than 3 clever moments, or one missing its thing / from / to / why, or placed in a shot the plan does not
    have (SKILL.md "Clever moments": ONE thing keeping its identity while it changes what it means).
  - a `"look": "photoreal"` shot whose `cine` spec misses a field or leaves it empty, names fewer than 2 reference
    files that exist under the film dir (each with a purpose), or judges stills outside 2-3 frames inside the shot.
  - a `look_kit` that is not a Look in assets/looks/, or names a preset that Look does not have.
  --page: film.html sets no window.filmShots, or a shot in it starts or ends more than one frame off the plan, or
    is only in one of them (the page draws its own times: the MRI page ran b07 0.3 s past the plan, 2026-12-18).
  --realism: a photoreal shot without design/realism/<shot>.json holding 1+ judged round and a result of "pass", or
    "accepted-loss" with its why (the realism loop ran before the clip was rendered).
WARNINGS: no `type` (the faces of the film's own words, and why: a default nobody chose); two adjacent shots with the same job and technique (sameness; not when their framings differ); a straight
"cut" between two shots of the same framing (a jump cut); more than 3 "beat-cut"/whole-frame hits.
Exit 0 clean (warnings allowed), 1 on any error, 2 on a usage error or a missing / unreadable plan.
"""
import json
import os
import sys

import _common as _c

JOBS = {"open", "line", "show", "demo", "camera", "data", "emphasis", "rhythm", "close"}
SEAMS = {"travel", "flash", "whip", "occlusion", "light", "line-carry", "push", "match", "beat-cut", "state", "fade", "end"}
FRAMINGS = {"wide", "medium", "close", "macro"}
CINE = ("reference", "scale", "camera", "light", "detail", "wear", "variation", "optics", "budget")
CINE_PARTS = {"camera": ("sensor", "focal_mm", "aperture", "focus_m", "shutter_deg", "move"),
              "detail": ("near", "mid", "far")}
_PHOTOREAL = 'references/3d-engines.md, "Photoreal shots"'
LOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "looks")
_USAGE = "usage: shot_plan_qa.py <film_dir> [--json] [--realism | --page]"


def _empty(v):
    return v is None or v == "" or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v)


def _cine_errors(s, fps, film_dir):
    sid, c = s.get("id"), s.get("cine")
    if not isinstance(c, dict) or not c:
        return ["%s: look photoreal but no `cine` spec: write it from real reference photos before anything is modelled "
                "(%s)" % (sid, _PHOTOREAL)]
    err = ["%s: cine.%s is missing or empty (%s)" % (sid, k, _PHOTOREAL) for k in CINE if _empty(c.get(k))]
    for part, keys in CINE_PARTS.items():
        sub = c.get(part)
        if _empty(sub):
            continue
        if not isinstance(sub, dict):
            err.append("%s: cine.%s must be an object with %s" % (sid, part, ", ".join(keys)))
            continue
        err += ["%s: cine.%s.%s is missing or empty" % (sid, part, k) for k in keys if _empty(sub.get(k))]
    refs = c.get("reference")
    if not _empty(refs):
        if not isinstance(refs, list) or len(refs) < 2:
            err.append("%s: cine.reference needs 2+ real photos of this kind of scene, each {path, purpose}" % sid)
        root = os.path.realpath(film_dir)
        for i, r in enumerate(refs if isinstance(refs, list) else []):
            r = r if isinstance(r, dict) else {}
            path = str(r.get("path") or "").strip()
            full = os.path.realpath(os.path.join(root, path))
            if not path or not full.startswith(root + os.sep) or not os.path.isfile(full):
                err.append("%s: cine.reference[%d] path %r is not a file under the film folder" % (sid, i, path))
            if _empty(r.get("purpose")):
                err.append("%s: cine.reference[%d] has no purpose (material, light, composition)" % (sid, i))
    budget = c.get("budget")
    if isinstance(budget, dict) and not _empty(budget.get("stills")):
        a, b = int(round(float(s.get("start", 0)) * fps)), int(round(float(s.get("end", 0)) * fps))
        st = budget["stills"]
        if not (isinstance(st, list) and 2 <= len(st) <= 3
                and all(isinstance(f, int) and not isinstance(f, bool) and a <= f < b for f in st)):
            err.append("%s: cine.budget.stills %r must be 2-3 frame numbers inside the shot (frames %d-%d)"
                       % (sid, st, a, b - 1))
    elif not _empty(budget) and not isinstance(budget, dict):
        err.append("%s: cine.budget must be an object with its stills" % sid)
    elif isinstance(budget, dict) and budget:
        err.append("%s: cine.budget.stills is missing or empty: name the 2-3 frames to judge" % sid)
    return err


def _look_kit_errors(kit):
    """The film's Look, when it names one: a Look that exists, with presets that Look has (look.py install's input).
    None is a choice the designer may state ("a code Look, or none", film-designer.md): null or {"id": null|"none", "why"}."""
    if kit is None or (isinstance(kit, dict) and "id" in kit and not kit.get("presets")
                       and (kit["id"] is None or str(kit["id"]).strip().lower() == "none")):
        return []
    if not (isinstance(kit, dict) and isinstance(kit.get("id"), str) and kit["id"].strip()
            and isinstance(kit.get("presets", []), list)):
        return ['look_kit %r must be {"id": "<a Look>", "presets": [...]} (scripts/look.py list)' % (kit,)]
    try:
        presets = json.load(open(os.path.join(LOOKS, kit["id"], "look.json"), encoding="utf-8")).get("presets", {})
    except (OSError, ValueError):
        return ["look_kit %r is not a Look in assets/looks/ (scripts/look.py list)" % kit["id"]]
    bad = [p for p in kit.get("presets", []) if p not in presets]
    return ["look_kit %s has no preset %s (it has: %s)" % (kit["id"], ", ".join(map(repr, bad)), ", ".join(presets) or "none")
            ] if bad else []


def realism(plan, film_dir):
    """Each photoreal shot's realism loop ended: a judged round and a pass, or an accepted loss with its why."""
    err = []
    for s in plan.get("shots") or []:
        if s.get("look") != "photoreal":
            continue
        sid = s.get("id")
        try:
            r = json.load(open(os.path.join(film_dir, "design", "realism", "%s.json" % sid), encoding="utf-8"))
        except (OSError, ValueError):
            r = None
        ok = (isinstance(r, dict) and isinstance(r.get("rounds"), list) and r["rounds"]
              and (r.get("result") == "pass" or (r.get("result") == "accepted-loss" and not _empty(r.get("why")))))
        if not ok:
            err.append("%s: photoreal, but design/realism/%s.json records no judged round ending in pass (or "
                       "accepted-loss with its why): judge 2-3 stills with agents/realism-judge.md, fix its named flaws, "
                       "record each round, at most 3 (%s)" % (sid, sid, _PHOTOREAL))
    return err


def page_errors(plan, page_shots):
    """The page draws the plan's shots: its window.filmShots (`page_shots`, None when it sets none) matches the plan
    shot for shot, each start and end within one frame."""
    if page_shots is None:
        return ["film.html sets no window.filmShots, so nothing shows it draws the plan's shots: add "
                "`window.filmShots = [{id, start, end}, ...]` built from the table its seek reads "
                "(references/director-toolbox.md, the page rules)"]
    frame = 1.0 / float(plan.get("fps", 30))
    page, err = {}, []
    for p in page_shots:
        if p["id"] in page:
            err.append("%s: twice in the page's window.filmShots" % p["id"])
        page[p["id"]] = p
    for s in plan.get("shots") or []:
        p = page.pop(s.get("id"), None)
        a, b = float(s.get("start", -1)), float(s.get("end", -1))
        if p is None:
            err.append("%s: in the plan (%.2f-%.2f s), not on the page (window.filmShots)" % (s.get("id"), a, b))
        elif abs(p["start"] - a) > frame + 1e-6 or abs(p["end"] - b) > frame + 1e-6:
            err.append("%s: plan %.2f-%.2f s, page %.2f-%.2f s (more than a frame apart): the page draws its own times; "
                       "make them one" % (s.get("id"), a, b, p["start"], p["end"]))
    err += ["%s: on the page (%.2f-%.2f s), not in the plan" % (i, p["start"], p["end"]) for i, p in page.items()]
    return err


def _page_shots(film_dir):
    """The page's window.filmShots, read in headless Chrome (scripts/_filmpage.py)."""
    import _filmpage as _fp
    port, srv = _fp.serve(film_dir)
    try:
        p = _fp.FilmPage(port)
        try:
            return p.film_shots()
        finally:
            p.close()
    finally:
        srv.shutdown()


def evaluate(plan, film_dir=None):
    err, warn = [], []
    mv = plan.get("motion_voice") or {}
    if not (mv.get("preset") and mv.get("main_frames") and mv.get("easing")):
        err.append("no motion voice (preset, main_frames, easing): one voice must govern every entrance and transition")
    shots = plan.get("shots") or []
    if not shots:
        return err + ["no shots"], warn
    sig = plan.get("signature") or {}
    if not str(sig.get("idea", "")).strip():
        err.append("no signature idea: name the one visual idea only this subject could have, and the shot it owns")
    elif sig.get("shot") not in {s.get("id") for s in shots}:
        err.append("the signature idea is placed in shot %r, which the plan does not have" % sig.get("shot"))
    ty = plan.get("type") if isinstance(plan.get("type"), dict) else {}
    if not (str(ty.get("display", "")).strip() and str(ty.get("why", "")).strip()):
        warn.append("no `type` (display, text, why): the film's own words are in a face nobody chose "
                    "(references/type-faces.md)")
    ids = {s.get("id") for s in shots}
    moments = plan.get("moments") or []
    if len(moments) < 3:
        err.append("%d clever moment(s): name 3-5 (`moments`: thing, from, to, why, shot), each ONE thing keeping its "
                   "identity while it changes what it means" % len(moments))
    for i, m in enumerate(moments):
        missing = [k for k in ("thing", "from", "to", "why") if not str(m.get(k, "")).strip()]
        if missing:
            err.append("moment %d: no %s" % (i + 1, ", ".join(missing)))
        if m.get("shot") not in ids:
            err.append("moment %d is placed in shot %r, which the plan does not have" % (i + 1, m.get("shot")))
    for s in shots:
        if s.get("job") not in JOBS:
            err.append("%s: job %r is not one of %s" % (s.get("id"), s.get("job"), sorted(JOBS)))
        if not s.get("technique"):
            err.append("%s: no technique named" % s.get("id"))
        if "framing" in s and s["framing"] not in FRAMINGS:
            err.append("%s: framing %r is not one of %s" % (s.get("id"), s["framing"], sorted(FRAMINGS)))
    t = 0.0
    for s in shots:
        a, b = float(s.get("start", -1)), float(s.get("end", -1))
        if abs(a - t) > 0.05 or b <= a:
            err.append("%s: runs %.2f-%.2f s, but the film is at %.2f s there (shots must tile the film with no gap or "
                       "overlap)" % (s.get("id"), a, b, t))
        t = b
    first, last = shots[0], shots[-1]
    opening = [first]
    for s in shots[1:]:
        if not (first.get("sequence") and s.get("sequence") == first["sequence"]):
            break
        opening.append(s)
    if float(opening[-1]["end"]) - float(first["start"]) < 3.0:
        err.append("%s: the opening runs %.1f s; one hero needs a complete arc of at least 3 s"
                   % (first.get("id"), float(opening[-1]["end"]) - float(first["start"])))
    if float(last.get("hold", 0)) < 1.0:
        err.append("%s: the closing hold is %.1f s; the brand / final line holds still at least 1 s"
                   % (last.get("id"), float(last.get("hold", 0))))
    heroes = {}
    for s in shots:
        if s.get("hero"):
            heroes.setdefault(s.get("technique"), []).append(s.get("id"))
    for tech, ids in heroes.items():
        if len(ids) > 1:
            err.append("technique %r is the hero of %s: each technique is the star once (make one a quieter variant)"
                       % (tech, ", ".join(ids)))
    for s, nxt in zip(shots, shots[1:]):
        seam = s.get("seam_out")
        if seam == "cut" and s.get("sequence") and nxt.get("sequence") and (
                s["sequence"] == nxt["sequence"] or plan.get("kind") != "product"):
            if s["sequence"] == nxt["sequence"] and s.get("framing") and s.get("framing") == nxt.get("framing"):
                warn.append("%s -> %s: a straight cut at one framing (%s) reads as a jump cut; change the size (wide to "
                            "close, close to macro) unless the jump is the point" % (s["id"], nxt.get("id"), s["framing"]))
        elif seam == "cut" or seam is None:
            err.append("%s: the cut out of it is bare (seam_out %r); hide it (flash, whip, occlusion, light), travel into "
                       "the next scene, carry a line, push, match, mark it a deliberate beat-cut, or name each shot's "
                       "`sequence` (one id for two framings of one world)" % (s.get("id"), seam))
        elif seam not in SEAMS:
            err.append("%s: seam_out %r is not one of %s" % (s.get("id"), seam, sorted(SEAMS)))
    if plan.get("kind") == "product":
        shown = {f for s in shots for f in (s.get("features") or [])}
        for f in plan.get("features") or []:
            if f not in shown:
                err.append("feature %r has no shot: a core feature with no shot is a hole" % f)
        if not plan.get("features"):
            err.append("a product film lists no features: list them and map each to a shot")
    for x, y in zip(shots, shots[1:]):
        if (x.get("job") == y.get("job") and x.get("technique") == y.get("technique")
                and not (x.get("framing") and y.get("framing") and x["framing"] != y["framing"])):
            warn.append("%s and %s: same job and technique back to back (reads as one shot twice)" % (x["id"], y["id"]))
    for s in shots:
        if s.get("look") == "photoreal":
            assert film_dir is not None, "a photoreal shot's reference paths are checked against the film folder"
            err += _cine_errors(s, float(plan.get("fps", 30)), film_dir)
    if "look_kit" in plan:
        err += _look_kit_errors(plan["look_kit"])
    hits = sum(1 for s in shots if s.get("seam_out") == "beat-cut")
    if hits > 3:
        warn.append("%d beat-cuts: whole-frame hits read as shaking beyond about 3 per film" % hits)
    return err, warn


def main(argv):
    _c.refuse_unknown(argv, valued=(), switches=("json", "realism", "page"), usage=_USAGE)
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(_USAGE, file=sys.stderr)
        return 2
    path = os.path.join(args[0], "shot_plan.json")
    try:
        plan = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("shot_plan_qa: cannot read %s (%s)" % (path, e), file=sys.stderr)
        return 2
    err, warn = (realism(plan, args[0]), []) if "--realism" in argv else evaluate(plan, args[0])
    if "--page" in argv and "--realism" not in argv:
        import _filmpage as _fp
        try:
            err += page_errors(plan, _page_shots(args[0]))
        except _fp.PageError as e:
            print("shot_plan_qa: cannot read the page's shots (%s)" % e, file=sys.stderr)
            return 2
    if "--json" in argv:
        print(json.dumps({"errors": err, "warnings": warn}, ensure_ascii=False))
    else:
        for e in err:
            print("ERROR  " + e)
        for w in warn:
            print("WARN   " + w)
        print("[shot_plan_qa] %s  %d error(s), %d warning(s)" % ("OK" if not err else "RED", len(err), len(warn)))
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
