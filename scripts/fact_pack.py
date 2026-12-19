#!/usr/bin/env python3
"""fact_pack — the fact-checker's inputs in one file: every item to check, and under each the source passages most
likely to assert or contradict it, each with a source_ref that resolves.

    python3 scripts/fact_pack.py <film_dir> [--per-line 3] [--chars 300]

Writes `<film_dir>/fact_pack.md`:
  1. per item (every spoken line of script.json, every stated copy_ok.json label, every string _copy_seen.json shows;
     the same list scripts/fact_qa.py gates): its candidate passages from sources/, ranked by the numbers and words
     they share with it (rarer terms weigh more), each as `sid:line`, its tier, and a `ref:` that
     `sources.py verify` resolves;
  2. the brief's own evidence: each claim with its source_ref and the source line around it (the chain the script
     rests on: what the checker tests first);
  3. a fact_check.json skeleton with every item's exact text (fact_qa matches character for character).
The pack is where the checker STARTS, never where it stops: a claim the candidates do not settle, an unspoken
claim, a passage in another language than the line (matched here only by its numbers) is searched in sources/ as
before. Nothing is judged here; the passages are leads.

WHY. The rail-film fact-checkers (2026-12-19) took 16 turns each, ending at ~88k context: the role file, then five
or six turns of grep and sed through 180k characters of captures (13-14k tokens of them carried to the end), then
five to seven turns shaping fact_check.json until its texts and anchors resolved. Every turn re-reads the context.

Exit 0 written · 2 usage error or nothing to check.
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fact_qa as _fq  # noqa: E402
import sources as _src  # noqa: E402

_USAGE = "usage: fact_pack.py <film_dir> [--per-line 3] [--chars 300]"
_STOP = set("""about above after again against also among another because been before being below between both
could does doing down during each every from further have having here into itself just like more most much must
only other over same should since some such than that their them then there these they this those through under
until very what when where which while will with would your yours this that thats it's its into onto""".split())
_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_WORD = re.compile(r"[A-Za-z][A-Za-z-]{3,}")
_CJK = re.compile(r"[㐀-鿿豈-﫿]+")


def terms(text):
    """{term: weight}: numbers weigh 3 (a number is the claim most often wrong), words of 4+ letters 1 (a 6-letter
    prefix, so expand/expands/expansion meet), CJK bigrams 1."""
    out = {}
    for n in _NUM.findall(text):
        out["#" + n.replace(",", ".")] = 3.0
    for w in _WORD.findall(text):
        w = w.lower()
        if w not in _STOP:
            out.setdefault(w[:6], 1.0)
    for run in _CJK.findall(text):
        for i in range(len(run) - 1):
            out.setdefault(run[i:i + 2], 1.0)
    return out


def _passages(film_dir):
    """[(sid, line_no, text, term set)] for every non-empty line of every captured source."""
    out = []
    for sid in sorted(_src.load(film_dir)):
        body = _src.text_of(film_dir, sid) or ""
        for i, ln in enumerate(body.splitlines(), 1):
            if ln.strip():
                out.append((sid, i, ln, set(terms(ln))))
    return out


def _excerpt(line, hit_terms, chars):
    """A verbatim stretch of `line` (at most `chars`) around its first hit, and the anchor inside it (no backticks)."""
    low = line.lower()
    pos = [low.find(t.lstrip("#").lower()) for t in hit_terms]
    pos = [p for p in pos if p >= 0]
    start = max(0, min(pos) - chars // 3) if pos and len(line) > chars else 0
    ex = line[start:start + chars].strip()
    p = min([q - start for q in pos if start <= q < start + len(ex)] or [0])
    anchor = max(ex[p:p + 48].split("`"), key=len).strip()   # short: the passage is printed above it
    return ex, anchor


def _items(film_dir):
    script = _fq._load(os.path.join(film_dir, "script.json"))
    copy_ok = _fq._load(os.path.join(film_dir, "copy_ok.json"))
    spoken = _fq.spoken_lines(script) if script else []
    labels = _fq.screen_labels(copy_ok)
    shown = _fq.shown_labels(film_dir, spoken, labels)
    return ([(i, "voice", t) for i, t in spoken]
            + [("s%02d" % (n + 1), "screen", t) for n, (_, t) in enumerate(labels + shown)])


def build(film_dir, per_line=3, chars=300):
    items = _items(film_dir)
    if not items:
        return None
    idx = _src.load(film_dir)
    ps = _passages(film_dir)
    df = {}
    for p in ps:
        for t in p[3]:
            df[t] = df.get(t, 0) + 1
    out = ["# Fact pack: %s" % os.path.basename(os.path.normpath(film_dir)), "",
           "Leads, not verdicts: every passage below must be read and judged; search sources/ for anything they do "
           "not settle (unspoken claims, other languages, conditions around a number).", ""]
    if not ps:
        out += ["**No sources captured** (sources/index.json is empty): every claim is searched for and captured "
                "first (agents/fact-checker.md, step 3).", ""]
    out += ["## Items and candidate passages", ""]
    printed = set()
    for iid, where, text in items:
        want = terms(text)
        scored = []
        for sid, no, ln, ts in ps:
            hit = [t for t in want if t in ts]
            if not hit or (len(hit) < 2 and not any(t.startswith("#") for t in hit)):
                continue
            s = sum(want[t] * math.log(1 + len(ps) / df[t]) for t in hit)
            scored.append((s, sid, no, ln, hit))
        scored.sort(key=lambda r: -r[0])
        out.append("### %s (%s): %s" % (iid, where, text))
        if not scored:
            out.append("- no passage shares its terms: search sources/ yourself.")
        for s, sid, no, ln, hit in scored[:per_line]:
            ex, anchor = _excerpt(ln, hit, chars)
            shown = (sid, no) in printed
            printed.add((sid, no))
            out.append("- `%s:%d` (%s) %s" % (sid, no, (idx.get(sid) or {}).get("tier", "?"),
                                             "(printed above)" if shown else ex))
            out.append("  ref: `%s#%s`" % (sid, anchor))
        out.append("")
    brief = _fq._load(os.path.join(film_dir, "brief.json")) or {}
    ev = [e for e in brief.get("evidence") or [] if isinstance(e, dict) and e.get("source_ref")]
    if ev:
        out += ["## The brief's evidence (the chain the script rests on)", ""]
        for e in ev:
            out.append("- %s" % e.get("claim", ""))
            refs = e["source_ref"] if isinstance(e["source_ref"], list) else [e["source_ref"]]
            for ref in refs:
                ok, detail = _src.resolve(film_dir, ref)
                sid, _, anchor = str(ref).partition("#")
                ctx = ""
                for ln in (_src.text_of(film_dir, sid.strip()) or "").splitlines():
                    if anchor and _src._contains(_src._norm(ln), _src._norm(anchor)):
                        ctx = _excerpt(ln, [anchor[:12]], chars)[0]
                        break
                out.append("  ref: `%s`%s%s" % (ref, "" if ok else "  **does not resolve: %s**" % detail,
                                                "\n  context: " + ctx if ctx and ctx != anchor else ""))
        out.append("")
    skeleton = {"checked": "", "mental_model": [], "model_vs_sources": "", "items": [
        {"id": iid, "where": where, "text": text, "claims": [], "expert_comment": "", "verdict": "", "fix": "",
         "fix_source_ref": ""} for iid, where, text in items]}
    out += ["## fact_check.json skeleton (texts exact; fill claims, verdicts, fixes)", "", "```json",
            json.dumps(skeleton, ensure_ascii=False, indent=1), "```", ""]
    return "\n".join(out)


def anchors(pack_text):
    """Every `ref:` the pack prints (for a test, or a checker that wants to verify them in one go)."""
    return re.findall(r"ref: `([^`]+)`", pack_text)


def main(argv):
    argv = list(argv)
    opts = {"--per-line": 3, "--chars": 300}
    for k in list(opts):
        if k in argv:
            i = argv.index(k)
            try:
                opts[k] = int(argv[i + 1])
            except (IndexError, ValueError):
                print(_USAGE, file=sys.stderr)
                return 2
            del argv[i:i + 2]
    if len(argv) != 1 or not os.path.isdir(argv[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    pack = build(argv[0], opts["--per-line"], opts["--chars"])
    if pack is None:
        print("fact_pack: nothing to check in %s (no script.json lines, no copy_ok.json labels)" % argv[0],
              file=sys.stderr)
        return 2
    path = os.path.join(argv[0], "fact_pack.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(pack)
    print("fact_pack: %s (%d chars, %d refs)" % (path, len(pack), len(anchors(pack))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
