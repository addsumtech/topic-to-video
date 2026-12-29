#!/usr/bin/env python3
"""Deterministic PRE-render PEDAGOGY gate — the video-teaching complement to validate/rhythm_qa.

Walks the concept-dependency DAG in <out_dir>/content_plan.json and catches a concept USED BEFORE IT
IS INTRODUCED (a term in `builds_on` that no earlier beat `introduces` and that isn't in
meta.assumed_known) — the pure set-membership check an LLM critic (critic-content's prerequisite gate)
does unreliably. Also advises on cognitive load (an `introduces` that is a list) and scaffold shape
(no `ground` beat before the first `build`; a `build` with no `why`/`land` within one beat).

Mirrors validate.py: a pure evaluate(data) core + a check(out_dir) IO wrapper + main() that prints a
summary and exits non-zero on any ERROR. NO-OPs cleanly when content_plan.json is absent (a simple
deck may not persist one). Run at step 9 alongside validate.py / rhythm_qa.py.
"""
import argparse, json, os, re, sys


def _norm(c):
    # Normalize a concept name so 'the Fourier transform' == 'Fourier transform' and 'k-space' == 'k space'
    # — an exact string match wrongly ERRORed "used before introduced" on these harmless variants.
    if not isinstance(c, str):
        return ""
    s = c.strip().lower()
    s = re.sub(r"^(the|a|an)\s+", "", s)     # drop a leading article
    s = re.sub(r"[-\s]+", " ", s).strip()    # collapse hyphens/whitespace
    return s


def _near(dep, where):
    """A hint when an earlier `introduces` CONTAINS the missing name (or the reverse) — the usual cause is a plan that
    wrote `introduces` as a sentence ("Jev exists and is going viral for NOT talking") and `builds_on` as a label
    ("Jev exists"). It stays an ERROR: containment is not identity ("AI" sits inside "普通AI"), and the fix — name
    the concept identically in both places — takes a second once the two spellings are side by side."""
    for norm, (orig, tag) in where.items():
        if dep in norm or norm in dep:
            return (f" (an earlier beat, {tag}, introduces '{orig}', which contains it — if that is the same concept, "
                    f"name it identically in both places: `introduces` is a concept's name, not a sentence)")
    return ""


def evaluate(data):
    """Pure check over a content plan dict: {meta:{assumed_known:[]}, beats:[{introduces, builds_on, stage}]}."""
    errors, warnings = [], []
    meta = data.get("meta") or {}
    beats = data.get("beats") or data.get("slides") or []
    # assumed_known lives top-level in the content plan (meta.assumed_known also accepted)
    assumed = data.get("assumed_known") or meta.get("assumed_known") or []
    introduced = {_norm(c) for c in assumed if _norm(c)}
    where = {}                                    # normalised concept -> (as written, the beat that introduced it)
    seen_ground = False
    first_build = False
    for i, b in enumerate(beats):
        tag = f"beat {b.get('index', i + 1)}"
        stage = _norm(b.get("stage"))
        intro = b.get("introduces")
        builds = b.get("builds_on") or []
        # cognitive load — one NEW concept per beat: `introduces` is a single concept or null, not a list
        if isinstance(intro, list):
            warnings.append(f"{tag}: `introduces` is a list of {len(intro)} — a beat should teach ONE new concept; "
                            f"split into a build + a why beat")
            intro_items = [x for x in intro if _norm(x)]
        else:
            intro_items = [intro] if _norm(intro) else []
        # prerequisite gate — every dependency must already be known
        for dep in (builds if isinstance(builds, list) else [builds]):
            if _norm(dep) and _norm(dep) not in introduced:
                errors.append(f"{tag}: builds_on '{dep}' is used before it is introduced — introduce it in an "
                              f"earlier ground/build beat, or resequence" + _near(_norm(dep), where))
        # scaffold shape — ground before the first build
        if stage == "ground":
            seen_ground = True
        if stage == "build" and not first_build:
            first_build = True
            if not seen_ground:
                warnings.append(f"{tag}: the first `build` beat has no `ground` beat before it — anchor the topic "
                                f"in something the audience already knows before the first new idea")
        for x in intro_items:                             # only NOW is this beat's concept known to later beats
            introduced.add(_norm(x))
            where.setdefault(_norm(x), (x, tag))
    # build -> why adjacency: a new idea's consequence must land before the next new idea.
    # A beat can also land its OWN consequence — one page that reveals the idea and then its
    # implication is a legitimate (often better) structure than splitting them across two pages.
    # `stage` is a single label and cannot say that, so a beat says it directly: `lands_within`,
    # or a `points` list whose second entry IS the consequence. Reading only the stage label would
    # flag exactly the beats that scaffold best — the gate must measure the landing, not the tag.
    for i, b in enumerate(beats):
        if _norm(b.get("stage")) != "build":
            continue
        if b.get("lands_within") or len(b.get("points") or []) > 1:
            continue
        nxt = [_norm(beats[j].get("stage")) for j in (i + 1, i + 2) if j < len(beats)]
        if "why" not in nxt and "land" not in nxt:
            warnings.append(f"beat {b.get('index', i + 1)}: a `build` beat is not followed within one beat by a "
                            f"`why`/`land` — show the new idea's consequence before introducing the next one")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "beats": len(beats)}


LENGTH_TOLERANCE = 0.20     # the voiced film may run this share over or under the plan's length before it is said


def _script_text(data):
    """Every spoken line of a script.json ({sequences: [{lines: [{text}]}]} or {lines: [...]}), joined."""
    seqs = data.get("sequences") or [data]
    return " ".join(str(l.get("text") or "") for q in seqs for l in (q.get("lines") or []) if isinstance(l, dict))


def evaluate_script(plan, script, voiced=None):
    """The plan held to the script that ships: warnings when a concept the plan teaches (a beat's `introduces`) is
    never SAID — the later beats build on a word the viewer never heard, or the plan names it otherwise than the
    script does — and when the voiced length (timeline.json `duration`) is off the plan's length (`target_seconds`,
    else the beats' `est_seconds`) by more than LENGTH_TOLERANCE."""
    warnings = []
    said = _norm(_script_text(script))
    unsaid = []
    for b in plan.get("beats") or plan.get("slides") or []:
        intro = b.get("introduces")
        for c in (intro if isinstance(intro, list) else [intro]):
            if _norm(c) and _norm(c) not in said:
                unsaid.append(f"'{c}' (beat {b.get('index', b.get('id', '?'))})")
    if unsaid:
        warnings.append(f"the script never says {len(unsaid)} concept(s) the plan teaches: {', '.join(unsaid)} — say "
                        f"the term where the beat introduces it, or rename the concept in content_plan.json to the "
                        f"words the script uses (later beats build on it by that name)")
    target = plan.get("target_seconds") or (plan.get("meta") or {}).get("target_seconds") or \
        sum(float(b.get("est_seconds") or 0) for b in plan.get("beats") or [])
    if voiced and target and abs(float(voiced) - float(target)) > LENGTH_TOLERANCE * float(target):
        warnings.append(f"the voiced script runs {float(voiced):.0f} s against the plan's {float(target):.0f} s "
                        f"({(float(voiced) / float(target) - 1) * 100:+.0f} %) — cut or add lines to the plan's length, "
                        f"or re-plan the beats to the length the film is")
    return warnings


def check(out_dir):
    path = os.path.join(out_dir, "content_plan.json")
    if not os.path.exists(path):
        return {"ok": True, "errors": [], "warnings": [], "beats": 0, "skipped": "no content_plan.json"}
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"ok": False, "errors": [f"content_plan.json unreadable: {e}"], "warnings": [], "beats": 0}
    r = evaluate(data)
    sp, tp = os.path.join(out_dir, "script.json"), os.path.join(out_dir, "timeline.json")
    if os.path.isfile(sp):        # the script that ships, once it is written (and voiced)
        try:
            voiced = json.load(open(tp, encoding="utf-8")).get("duration") if os.path.isfile(tp) else None
            r["warnings"] += evaluate_script(data, json.load(open(sp, encoding="utf-8")), voiced)
        except (OSError, ValueError) as e:
            r["warnings"].append(f"script.json / timeline.json unreadable, the script not checked: {e}")
    return r


def main():
    ap = argparse.ArgumentParser(description="Pedagogy DAG gate over content_plan.json")
    ap.add_argument("out_dir")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(a.out_dir):              # a mistyped folder is not a film with nothing to check
        print("pedagogy_qa: no folder %s" % a.out_dir, file=sys.stderr)
        sys.exit(2)
    r = check(a.out_dir)
    if a.json:
        print(json.dumps(r, indent=2))
    elif r.get("skipped"):
        print(f"[pedagogy_qa] {r['skipped']} — nothing to check")
    else:
        for e in r["errors"]:
            print(f"  ERROR: {e}")
        for w in r["warnings"]:
            print(f"  warn:  {w}")
        print(f"[pedagogy_qa] {'OK' if r['ok'] else 'FAIL'}  {r['beats']} beat(s), "
              f"{len(r['errors'])} error(s), {len(r['warnings'])} warning(s)")
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    main()
