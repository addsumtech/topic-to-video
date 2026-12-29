#!/usr/bin/env python3
"""Deterministic PRE-plan BRIEF floor — no hollow comprehension brief reaches the content-planner.

Reads <out_dir>/brief.json (the structured comprehension brief written at step 3) and ERRORs on a
missing/empty required key, a non-singular `the_one_thing`, or a `source_health:contradictory` with no
resolved conflicts; WARNs on an evidence item with no `source_ref` or a verbless (topic-label) thesis; a thesis not in English is not
judged for a verb, and the result says so (`notes`).
The SEMANTIC depth check (is the mechanism actually understood, not paraphrased) stays with
critic-content C0 — this is only the structural floor that a brief can't be skipped or hollowed out.

Run at step 3.5 BEFORE dispatching the planner. Exits non-zero on any ERROR.
"""
import argparse, json, os, re, sys

_REQUIRED = ["thesis", "mechanism", "evidence", "why_it_matters", "the_one_thing", "source_health"]
# a small verb set — a thesis with none reads as a bare topic label ("about X") not a claim ("X cuts Y")
_VERBS = {"is", "are", "was", "cuts", "reduces", "increases", "improves", "enables", "causes", "makes",
          "lets", "turns", "shows", "proves", "beats", "raises", "lowers", "removes", "adds", "replaces",
          "predicts", "learns", "uses", "avoids", "prevents", "speeds", "slows", "drops", "grows",
          "shrinks", "outperforms", "yields", "converts", "maps", "links", "drives", "hides", "reveals",
          "means", "allows", "requires", "needs", "gives", "costs", "saves", "closes", "opens", "breaks"}
# The list above can never be complete, and a gate that fires on a GOOD thesis is worse than no gate —
# the author learns to scroll past it. A real thesis "X stops being Y the moment you Z" was flagged
# because none of stops/being/configuring made a hand-picked list of 48. So there is a second path:
# a clause needs a finite verb, and a finite verb in English almost always drags in an auxiliary/modal
# or a subordinator. A bare topic label ("Deep learning for medical imaging") has neither, which is
# exactly the thing this check exists to catch.
_AUX = {"is", "are", "was", "were", "be", "been", "being", "am",
        "can", "could", "will", "would", "shall", "should", "may", "might", "must",
        "do", "does", "did", "has", "have", "had", "stops", "starts", "keeps", "becomes"}
_CLAUSE = {"because", "therefore", "so", "when", "whenever", "if", "unless", "while", "whereas",
           "than", "once", "after", "before", "since", "until", "without", "instead"}


# English's own small words: a thesis with none of them (and no verb above) is not read as English. Chinese has no
# spaces to split on and a Dutch or Spanish claim has none of these verbs: judged, both read as topic labels (2026-12).
_ENGLISH = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "with", "by", "via", "about", "how", "why",
            "what", "it", "its", "not", "no", "your", "you", "we", "they", "this", "that", "from", "into", "at", "as"}


def _toks(thesis):
    return {t.lower().strip(".,;:!?()\"'`") for t in thesis.split()}


def _reads_as_a_claim(thesis):
    toks = _toks(thesis)
    return bool(toks & _VERBS) or bool(toks & _AUX) or bool(toks & _CLAUSE)


def _reads_as_english(thesis):
    """The verb test can only judge English: Latin letters, no CJK, and at least one English word it knows."""
    letters = [c for c in thesis if c.isalpha()]
    if not letters or sum(c.isascii() for c in letters) / len(letters) <= 0.6 or re.search(r"[　-ヿ㐀-鿿가-힣]", thesis):
        return False
    return bool(_toks(thesis) & (_ENGLISH | _VERBS | _AUX | _CLAUSE))


def _empty(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, dict, tuple, set)):
        return len(v) == 0
    return False


def evaluate(data, out_dir=None):
    errors, warnings, notes = [], [], []
    for k in _REQUIRED:
        if k not in data or _empty(data.get(k)):
            errors.append(f"brief.json missing/empty required key: `{k}`")

    # `mechanism` must carry a CAUSAL chain (the required because/therefore), not merely be present — a mechanism
    # is the HOW/WHY, not a restated summary. WARN (the semantic judge is critic-content C0).
    mech = str(data.get("mechanism") or "")
    if mech.strip() and not re.search(
            r"\b(because|therefore|thus|hence|so that|which\s+(?:means|lets|gives)|leads?\s+to)\b|因为|所以|因此|从而", mech, re.I):
        warnings.append("`mechanism` has no causal connective (because/therefore/thus/so that · 因为/所以/因此/从而) — "
                        "a mechanism is a ≥1 because→therefore chain (the load-bearing WHY), not a restated summary")

    ot = data.get("the_one_thing")
    if isinstance(ot, list):
        errors.append("`the_one_thing` is a list — it must be a SINGLE sentence the viewer leaves with")
    elif isinstance(ot, str) and ot.strip() and \
            len(re.findall(r"(?<!\d)[.!?](?!\d)|[。！？]",
                           re.sub(r"(?<=\w)\.(?=\w)", "",
                                  re.sub(r"\b(?:e\.g|i\.e|etc|vs|Dr|Mr|Mrs|Ms|Prof|No|Fig|approx)\.", " ",
                                         ot.strip())))) > 1:
        # count SENTENCE terminators only: mask the '.' inside a decimal/version ("3.5x", "v1.2"),
        # a FILENAME/token ("SKILL.md", "index.html" — letter.letter), and common abbreviations
        # ("e.g.", "vs.") — each wrongly tripped a blocking ERROR on a one-sentence takeaway.
        errors.append("`the_one_thing` has >1 sentence — collapse it to ONE takeaway")

    sh = data.get("source_health")
    status = sh.get("status") if isinstance(sh, dict) else sh
    if status == "contradictory":
        conflicts = sh.get("conflicts") if isinstance(sh, dict) else None
        if not conflicts:
            errors.append("source_health is 'contradictory' but no conflicts are recorded — name + resolve each "
                          "(primary source wins), or STOP and ask the user")
        else:
            for c in conflicts:
                if isinstance(c, dict) and _empty(c.get("resolution")):
                    errors.append("a source_health conflict has no `resolution` — resolve it (primary source wins) "
                                  "or flag it; never narrate over an unresolved contradiction")
                    break

    # A source_ref that points at nothing is a citation in name only. When `sources/` has been
    # captured (scripts/sources.py), resolve every ref against the text that was actually read —
    # this is the one place a WRONG INPUT would otherwise produce a fully-green output: the gates
    # check the brief's internal consistency, the plans inherit it, and every beat carries the error.
    try:
        import sources as _src
        _have_sources = bool(out_dir) and bool(_src.load(out_dir))
    except Exception:
        _src, _have_sources = None, False
    if _have_sources:
        for ev in (data.get("evidence") or []):
            if not isinstance(ev, dict):
                continue
            raw = ev.get("source_ref")
            if _empty(raw):
                continue
            refs = raw if isinstance(raw, list) else [raw]        # a claim may rest on several
            claim = str(ev.get("claim") or "")[:44]
            metas = []
            for ref in refs:
                ok, detail = _src.resolve(out_dir, ref)
                if not ok:
                    errors.append(f"evidence source_ref does not resolve: {detail}")
                    continue
                if "no anchor given" in detail:
                    warnings.append(f"evidence source_ref '{ref}' names a source but pins no passage — "
                                    f"add '#<a literal quote from the extract>' so the claim is checkable")
                m = _src.meta_of(out_dir, ref)
                if m:
                    metas.append((ref, m))
            # EVERY NUMBER THE CLAIM STATES is in a passage it cites: an anchor proves a passage exists, and a claim
            # of '售价35元' resting on an anchor that says '3.5' is a figure the source never gave (audit 2026-11-15,
            # step 8 — the matcher used to drop the decimal point and let it through)
            anchors = [str(r).partition("#")[2] for r in refs if "#" in str(r)]
            if anchors:
                docs = [_src.text_of(out_dir, str(r).partition("#")[0].strip()) for r in refs]
                missing = _src.unsupported_numbers(ev.get("claim") or "", anchors, docs)
                if missing:
                    errors.append(f"evidence '{claim}…' states {', '.join(missing)}, which no passage it cites "
                                  f"contains — quote the passage that gives the figure, or fix the claim")
            if not metas:
                continue

            tiers = [m.get("tier", "secondary") for _, m in metas]
            # a reference work is the authority for SETTLED knowledge (a constant, a law): it stands for a primary
            # source unless the claim has a shelf life (a price, a version, a current count), where it does not
            if "reference" in tiers and not _src.is_time_sensitive(ev.get("claim")):
                tiers = ["primary" if t == "reference" else t for t in tiers]
            # (a) NOTHING primary behind it. Not automatically wrong — but "this rests only on
            #     tutorials" must be visible to a critic rather than living in the researcher's head.
            #     The real case: every third-party guide said "5000 credits on signup"; the official
            #     page said 500/month. Both would have resolved; only the tier distinguishes them.
            if "primary" not in tiers and "self" not in tiers:
                warnings.append(f"claim rests on no PRIMARY source (tiers: {', '.join(sorted(set(tiers)))}) — "
                                f"«{claim}» — find the thing itself (official doc / paper / repo / the standard's own text; for "
                                f"settled knowledge such as a constant, a reference work: --tier reference), or "
                                f"state it as reported rather than as fact")
            # (b) a single NON-primary source = no corroboration
            elif len(metas) == 1 and tiers[0] not in ("primary", "self"):
                warnings.append(f"claim has a single {tiers[0]} source and no corroboration — "
                                f"«{claim}» — cross-check it against a second, independent source")
            # (c) a TIME-SENSITIVE figure whose source carries no as_of. A page fetched today can
            #     itself be stale: one run's pricing page still read "effective July 1" three weeks
            #     after July 1, and only a human caught it.
            if _src.is_time_sensitive(ev.get("claim")) and not any(m.get("as_of") for _, m in metas):
                warnings.append(f"time-sensitive claim with no `as_of` on any of its sources — "
                                f"«{claim}» — record the date the figure was true (distinct from when "
                                f"the page was fetched); a fetched page can itself be out of date")
    else:
        # No sources/ captured → every evidence source_ref resolves to NOTHING, so the figures behind the brief
        # are UNVERIFIABLE. This is the single point a wrong INPUT yields a fully-green output: a fabricated number
        # laundered into a ref like "web-verified#…" clears every gate. WARN (not ERROR — a material-PROVIDED brief
        # may legitimately not have captured the material as a source), but a loud, addressable one.
        _refd = [ev for ev in (data.get("evidence") or [])
                 if isinstance(ev, dict) and not _empty(ev.get("source_ref"))]
        if _refd:
            warnings.append(f"{len(_refd)} evidence item(s) cite a source_ref but NO sources/ were captured — the "
                            f"figures are UNVERIFIABLE (nothing to resolve against). If this brief was web-researched, "
                            f"capture the source text (scripts/sources.py) so each figure is checkable; otherwise "
                            f"every number rests only on memory (the one place a wrong input ships fully green).")

    for ev in (data.get("evidence") or []):
        if isinstance(ev, dict) and _empty(ev.get("source_ref")):
            warnings.append("an evidence item has no `source_ref` — tie each claim to the figure/number that proves it")
            break

    # COVERAGE — what was READ vs SAMPLED vs SKIPPED. `unknowns` records what could not be
    # determined; coverage records what was never looked at. The second is the more dangerous of
    # the two because it is invisible: nothing in the brief reveals that chapter 7 was skipped.
    cov = data.get("coverage")
    if cov is None:
        warnings.append("brief has no `coverage` — record what you read IN FULL, what you only "
                        "SAMPLED, and what you SKIPPED. `unknowns` covers what you could not "
                        "determine; it does not reveal what you never opened")
    elif not isinstance(cov, dict):
        warnings.append(f"`coverage` must be an object with read_in_full / sampled / skipped, not a "
                        f"{type(cov).__name__} — a free-form note is not machine-readable, so nothing "
                        f"downstream can tell what was left unopened")
    elif not any(cov.get(k) for k in ("read_in_full", "sampled", "skipped")):
        warnings.append("`coverage` is present but empty — name at least what was read in full")

    th = data.get("thesis")
    if isinstance(th, str) and th.strip():
        # the verb set is ENGLISH — only apply the heuristic to a thesis that reads as English, else every
        # Chinese/Japanese/Dutch/other-language brief gets a spurious "no verb" warning; say it was not judged.
        if not _reads_as_english(th):
            notes.append("thesis not judged as a claim: the verb test reads English only — check by eye that it "
                         "states a claim (X does Y), not a topic")
        elif not _reads_as_a_claim(th):
            warnings.append("thesis has no recognizable verb — it reads as a topic label, not a claim "
                            "('X cuts Y by Z via M', not 'about X')")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "notes": notes}


def check(out_dir, target_seconds=None):
    path = os.path.join(out_dir, "brief.json")
    if not os.path.exists(path):
        if target_seconds and float(target_seconds) > 60:
            return {"ok": False, "warnings": [],
                    "errors": ["brief.json missing — write the structured comprehension brief before planning "
                               "(required once the video is > 60s)"]}
        return {"ok": True, "errors": [], "warnings": [], "skipped": "no brief.json"}
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"ok": False, "errors": [f"brief.json unreadable: {e}"], "warnings": []}
    return evaluate(data, out_dir)


def main():
    ap = argparse.ArgumentParser(description="Comprehension-brief floor gate over brief.json")
    ap.add_argument("out_dir")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--target-seconds", type=float, default=None)
    a = ap.parse_args()
    if not os.path.isdir(a.out_dir):              # a mistyped folder is not a film with nothing to check
        print("brief_qa: no folder %s" % a.out_dir, file=sys.stderr)
        sys.exit(2)
    ts = a.target_seconds
    if ts is None:      # read from the storyboard meta so the missing-brief >60s gate actually fires on a normal run
        try:
            _sb = json.load(open(os.path.join(a.out_dir, "storyboard.json"), encoding="utf-8"))
            ts = (_sb.get("meta") or {}).get("target_seconds")
        except (OSError, ValueError):
            ts = None
    r = check(a.out_dir, target_seconds=ts)
    if a.json:
        print(json.dumps(r, indent=2))
    elif r.get("skipped"):
        print(f"[brief_qa] {r['skipped']} — nothing to check")
    else:
        for e in r["errors"]:
            print(f"  ERROR: {e}")
        for w in r["warnings"]:
            print(f"  warn:  {w}")
        for n in r.get("notes", []):
            print(f"  note:  {n}")
        print(f"[brief_qa] {'OK' if r['ok'] else 'FAIL'}  {len(r['errors'])} error(s), {len(r['warnings'])} warning(s)")
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    main()
