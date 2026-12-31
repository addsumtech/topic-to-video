#!/usr/bin/env python3
"""fact_qa — nothing a film SAYS reaches the voice, the render or a post until a fact check passed it, word for word.

    python3 scripts/fact_qa.py <film_dir> [--texts FILE] [--json]

Reads `<film_dir>/fact_check.json`, written by `agents/fact-checker.md` (an independent, hostile expert read of every
spoken line, on-screen label and post text against the primary sources), and checks that it still covers what the
film says now:
  - every spoken line in `script.json`, character for character (whitespace aside): a line edited after the check is
    UNCHECKED, not passed;
  - every on-screen label in `copy_ok.json` except those declared demo/illustration (a demo value is checked by
    film_copy_qa's ledger, not here), and every other string the page itself shows (`_copy_seen.json`, written by
    film_copy_qa on a whole-film run; captions are their spoken line, a captured app screen's text is the app's);
  - with `--texts FILE`, every non-empty line of FILE (a post's title, description, pinned comment, reply drafts, a
    recompose's titles: anything else the viewer reads);
  - each checked item's verdict is "ok", and each of its claims is "supported" with a `source_ref` that resolves in
    the captured sources (`scripts/sources.py`): a claim the checker passed on a quote nobody captured is not passed;
  - every PICTURE the checker marked `fix` (`where: "picture"`): what a drawing or a clip shows is not in the page's text, so
    it cannot be matched and used to pass unseen. Fixed: the checker looks again and says ok, or the maker writes
    `"fixed": "<what changed, seen on which frame>"` in that item, and the gate says who looked.

WHY. The Gemini 4 explainer (2026-12-11) passed every gate and said "What changes is how deep they think" and "each
has a dial, from low to extra high". Neither is what Google says: the three are separate models of different strength
and price, and the thinking level is a per-request setting (Carbon's stops at high). Every number traced to a source;
the FRAMING did not, and nothing checked framing, generalisations or causes. A viewer who works with these models
called it "straight ai slop" in the comments. brief_qa proves a quoted passage EXISTS; only a reader judges whether
the source ASSERTS the claim, and this gate makes sure that reader ran on the words that ship.

Exit 0 every item checked and passed · 1 an item unchecked, stale or not passed · 2 usage error or nothing to judge.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sources as _src  # noqa: E402

_USAGE = "usage: fact_qa.py <film_dir> [--texts FILE] [--json]"
_DEMO = re.compile(r"^\s*(demo|illustration)\b", re.I)


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def spoken_lines(script):
    """[(id, text)] for every spoken line of a director-path script.json (sequences[].lines[] or a flat lines[])."""
    out = []
    seqs = script.get("sequences") if isinstance(script, dict) else None
    lines = [l for q in seqs or [] for l in q.get("lines") or []] if seqs else (script or {}).get("lines") or []
    for i, l in enumerate(lines):
        text = l.get("text") if isinstance(l, dict) else l
        if _norm(text):
            out.append((str(l.get("id") if isinstance(l, dict) and l.get("id") else "line %d" % (i + 1)), _norm(text)))
    return out


def screen_labels(copy_ok):
    """On-screen strings declared in copy_ok.json that state something (not demo/illustration)."""
    out = []
    for k, v in (copy_ok or {}).items():
        reason = v if isinstance(v, str) else (v or {}).get("reason", "") if isinstance(v, dict) else ""
        if not _DEMO.match(reason or ""):
            out.append(("screen", _norm(k)))
    return out


def _key(s):
    return re.sub(r"[\s\u2019'\u2018\u201c\u201d\"]+", " ", str(s or "").lower()).strip(" .,:;!?")


def shown_labels(film_dir, spoken, labels, copy_ok=None):
    """The page's own on-screen strings that film_copy_qa recorded (`_copy_seen.json`), less the captions (an excerpt
    of a spoken line: checked as that line), the copy_ok labels (checked as such; the ones declared demo are
    film_copy_qa's) and strings of fewer than two letters. A label that merely occurs in a source is still a claim: "Thinking harder costs time and money"."""
    seen = _load(os.path.join(film_dir, "_copy_seen.json")) or {}
    lines = [_key(t) for _, t in spoken]
    known = {_key(t) for _, t in labels} | {_key(k) for k in copy_ok or {}}
    out, done = [], set()
    for strings in seen.values():
        for s in strings:
            k = _key(s)
            if k in done or k in known or len(re.findall(r"[^\W\d_]", k)) < 2 or any(k in l for l in lines):
                continue
            done.add(k)
            out.append(("label", _norm(s)))
    return out


def evaluate(film_dir, texts=None):
    """(errors, notes): errors make the gate red."""
    script = _load(os.path.join(film_dir, "script.json"))
    copy_ok = _load(os.path.join(film_dir, "copy_ok.json"))
    spoken, labels = (spoken_lines(script) if script else []), screen_labels(copy_ok)
    want = spoken + labels + shown_labels(film_dir, spoken, labels, copy_ok)
    want += [("text", _norm(t)) for t in texts or [] if _norm(t)]
    if not want:
        return None, ["NOTHING TO JUDGE: no script.json lines, no copy_ok.json labels, no --texts"]
    fc = _load(os.path.join(film_dir, "fact_check.json"))
    if fc is None:
        return ["no fact_check.json: dispatch agents/fact-checker.md on the script (SKILL.md step 3) before voicing "
                "it; %d item(s) say something and none was checked" % len(want)], []
    items = {}
    for it in fc.get("items") or []:
        items.setdefault(_norm(it.get("text")), it)
    # the words a picture shows, checked with that picture: '[picture] "800,000" struck out over "220,000 to 240,000"'
    quoted = {_key(q): it for t, it in items.items() if t.lower().startswith("[picture") and it.get("verdict") == "ok"
              for q in re.findall(r'["\u201c]([^"\u201c\u201d]+)["\u201d]', t)}
    have_sources = bool(_src.load(film_dir))
    errors, notes = [], []
    for where, text in want:
        it = items.get(text) or (quoted.get(_key(text)) if where == "label" else None)
        if it is None:
            errors.append("%s UNCHECKED (changed or added after the fact check): \"%s\"" % (where, text[:90]))
            continue
        if it.get("verdict") != "ok":
            errors.append("%s verdict %r: \"%s\"%s" % (where, it.get("verdict"), text[:90],
                                                        " -> fix: " + _norm(it.get("fix"))[:120] if it.get("fix") else ""))
        for c in it.get("claims") or []:
            v, ref = c.get("verdict"), c.get("source_ref")
            if v != "supported":
                errors.append("%s claim %s: %s" % (where, v, _norm(c.get("claim"))[:110]))
                continue
            refs = ref if isinstance(ref, list) else [ref] if ref else []
            if not refs:
                errors.append("%s claim passed with no source_ref: %s" % (where, _norm(c.get("claim"))[:110]))
            elif not have_sources:
                errors.append("%s claim cites %s but no sources/ were captured: nothing to check it against"
                              % (where, refs[0]))
            else:
                for r in refs:
                    ok, detail = _src.resolve(film_dir, r)
                    if not ok:
                        errors.append("%s claim's source_ref does not resolve (%s): %s" % (where, detail, r[:80]))
    for it in fc.get("items") or []:
        text = _norm(it.get("text"))
        if (it.get("where") == "picture" or text.lower().startswith("[picture")) and it.get("verdict") != "ok":
            if _norm(it.get("fixed")):
                notes.append("picture fixed, seen by its maker and not by the checker again: %s (%s)" % (text[:80], _norm(it["fixed"])[:90]))
            else:
                errors.append("picture verdict %r: \"%s\"%s" % (it.get("verdict"), text[:90], " -> fix: " + _norm(it.get("fix"))[:120] if it.get("fix") else ""))
    notes.append("%d item(s) checked against fact_check.json (%s)" % (len(want), fc.get("checked", "undated")))
    return errors, notes


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    texts = None
    if "--texts" in argv:
        i = argv.index("--texts")
        if i + 1 >= len(argv):
            print(_USAGE, file=sys.stderr)
            return 2
        with open(argv[i + 1], encoding="utf-8") as fh:
            texts = fh.read().splitlines()
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 1 or argv[0].startswith("-") or not os.path.isdir(argv[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    errors, notes = evaluate(os.path.abspath(argv[0]), texts)
    if errors is None:
        print("[fact_qa] " + notes[0])
        return 2
    if as_json:
        print(json.dumps({"errors": errors, "notes": notes}, ensure_ascii=False, indent=1))
    else:
        for e in errors:
            print("[fact_qa] ERROR " + e)
        for n in notes:
            print("[fact_qa] " + n)
        print("[fact_qa] %s" % ("OK" if not errors else "RED — %d finding(s)" % len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
