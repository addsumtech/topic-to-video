#!/usr/bin/env python3
"""film_copy_qa — every word a director-path film SHOWS must come from its sources, or be declared as illustration.

    python3 scripts/film_copy_qa.py <film_dir> [--page film.html] [--every 0.5] [--frames A-B] [--json]

Loads film.html (scripts/_filmpage.py), records every string the page draws on a canvas (fillText / strokeText,
from the first script on), and steps window.seek(t) through the film collecting the VISIBLE text of the page. Each
string is checked against the film's corpus: the docs (`input/sources/`, `sources/`), `script.json` and `brief.json`.
A string is SOURCED when, normalised (case, quotes, dashes, arrows, spacing, end punctuation), it occurs in that
corpus. Anything else is UNSOURCED, unless `<film_dir>/copy_ok.json` lists it with a reason:
    {"Pipeline → drafts": "the film's own label for the handoff (illustration of the docs' example task)"}
— a ledger the user can read, not a silencer: an entry with no reason fails.

WHY. brief_qa checks the SPOKEN claims; nothing checked the words drawn on screen. A Grok Bot film showed "To: 5 account
contacts", "1 of 5" and invented terminal commands on its product UI; every gate was green (2026-11-18).
CANVAS TEXT AS TEXTURE. Glyphs drawn into a canvas that is a texture, not copy (a type case's atlas of every token
of a vocabulary, the LLM film's 151,665 sorts, 2026-12-18), are declared on that canvas before drawing:
`canvas.dataset.copy = "texture"` (an OffscreenCanvas: `canvas.copyTexture = true`); they are counted, not judged.
Words a viewer is meant to read (a label, a readout, a caption) are never declared texture.
Strings of fewer than two letters (a "$" prompt, a digit) are not judged; a letter in its own inline element (a query
typed a <span> per letter, the Airbnb film 2026-11-25) is judged as the line it belongs to.
The page's own strings (not a captured app screen's) are written to `<film_dir>/_copy_seen.json` (by page) on a whole-film
run, so `fact_qa.py` can hold every label to the fact check: sourced is not the same as true.
Exit 0 every shown string sourced or declared, 1 unsourced strings, 2 usage error or the page failed to load.
"""
import glob
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

_USAGE = "usage: film_copy_qa.py <film_dir> [--page film.html] [--every 0.5] [--frames A-B] [--json]"

CANVAS_HOOK = r"""
(() => { const seen = window.__canvasText = new Set(), tex = window.__canvasTexture = new Set();
  const texture = (c) => !!c && (c.copyTexture === true || (c.dataset && c.dataset.copy === 'texture'));
  for (const C of [window.CanvasRenderingContext2D, window.OffscreenCanvasRenderingContext2D]) { if (!C) continue;
    for (const m of ['fillText', 'strokeText']) { const f = C.prototype[m];
      C.prototype[m] = function (txt) { try { (texture(this.canvas) ? tex : seen).add(String(txt)); } catch (e) {}
        return f.apply(this, arguments); }; } } })();
"""

_DOM_TEXT = r"""
(() => { const out = [], lines = new Set();
  const vis = (el) => { for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) return false; } return true; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const s = n.textContent.trim(); if (!s) continue;
    const el = n.parentElement; if (!el || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(el.tagName) || !vis(el)) continue;
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) continue;
    if ((s.match(/\p{L}/gu) || []).length < 2) {        // typed a letter per element: judge the line it belongs to
      let b = el; while (b.parentElement && getComputedStyle(b).display === 'inline') b = b.parentElement;
      if (b !== el && !lines.has(b)) { lines.add(b); const t = b.innerText.replace(/\u00a0/g, ' ').trim(); if (t) out.push(t); }
      continue; }
    out.push(el.innerText && el.childNodes.length === 1 ? el.innerText.trim() : s); }
  return out; })()
"""


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[‘’ʼ`]", "'", s)
    s = re.sub(r"[“”«»]", '"', s)
    s = re.sub(r"[‐-―−]", "-", s)
    s = re.sub(r"(?<=\d)(?:\s*-\s*|\s+to\s+)(?=[$€£¥]?\d)", "-", s)      # "220,000 to 240,000" on screen is the source's "220,000-240,000"
    s = re.sub(r"[←-⇿⟶➔]|->", " ", s)        # arrows read as a separator
    s = re.sub(r"[*_#>|]", " ", s)                                # markdown/table marks in the docs
    s = re.sub(r"\s+", " ", s).strip()
    return s.strip(" .,:;!?…\"'()[]")


def corpus(d):
    parts = []
    for root in ("input/sources", "sources"):
        for p in glob.glob(os.path.join(d, root, "**", "*"), recursive=True):
            if os.path.isfile(p) and p.rsplit(".", 1)[-1].lower() in ("txt", "md", "json", "html", "csv"):
                parts.append(open(p, encoding="utf-8", errors="replace").read())
    for name in ("script.json", "brief.json"):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            parts.append(open(p, encoding="utf-8").read())
            try:  # the JSON's own strings, unescaped
                def walk(o):
                    if isinstance(o, str):
                        parts.append(o)
                    elif isinstance(o, dict):
                        for v in o.values():
                            walk(v)
                    elif isinstance(o, list):
                        for v in o:
                            walk(v)
                walk(json.load(open(p, encoding="utf-8")))
            except ValueError:
                pass
    return " \n ".join(norm(x) for x in parts)


_WORD = re.compile(r"[^\W_][\w'-]*")


def sentence_index(sentences):
    """{word: [the sentences' token lists that hold it]}: excerpt() looks only at sentences holding its first word (a
    scan of every sentence per string took 34 minutes on a page drawing 151,665 strings, LLM bench 2026-12-18)."""
    idx = {}
    for sent in sentences:
        toks = _WORD.findall(sent)
        for w in set(toks):
            idx.setdefault(w, []).append(toks)
    return idx


def excerpt(n, sentences):
    """True when n's words occur IN ORDER inside one corpus sentence, with at most 12 words left out: a quote shortened
    with an ellipsis ("Owns ... review-ready outreach"), not a paraphrase. `sentences`: a list, or sentence_index()."""
    words = _WORD.findall(n)
    if len(words) < 2:
        return False
    cands = sentences.get(words[0], []) if isinstance(sentences, dict) else \
        [_WORD.findall(x) for x in sentences if words[0] in x]
    for toks in cands:
        for start in (i for i, w in enumerate(toks) if w == words[0]):
            j, skipped = start + 1, 0
            for w in words[1:]:
                while j < len(toks) and toks[j] != w:
                    j += 1
                    skipped += 1
                if j >= len(toks) or skipped > 12:
                    break
                j += 1
            else:
                return True
    return False


def judge(strings, corp, ok):
    """strings: {text: (where, first_t)}. Returns (unsourced [(text, where, t)], bad_ok [text])."""
    # a reason is "text" or {"reason": "text"} (fact_qa reads both)
    why = {k: (v if isinstance(v, str) else v.get("reason", "") if isinstance(v, dict) else "") for k, v in ok.items()}
    okn = {norm(k): v for k, v in why.items()}
    bad_ok = [k for k, v in why.items() if not (isinstance(v, str) and v.strip())]
    import bisect
    sentences = sentence_index([x for x in re.split(r"[.!?\n]+", corp) if x.strip()])
    norms = sorted({norm(k) for k in strings})
    grams = {corp[i:i + 3] for i in range(len(corp) - 2)}     # a string with a trigram the corpus lacks is not in it
    out = []
    for s, (where, t) in sorted(strings.items(), key=lambda kv: (kv[1][1] if kv[1][1] is not None else -1, kv[0])):
        n = norm(s)
        if len(re.findall(r"[^\W\d_]", n)) < 2:
            continue
        i = bisect.bisect_right(norms, n)        # the strings sorted after n: one that starts with n is longer
        if i < len(norms) and norms[i].startswith(n):   # a typing animation's partial text: judged as the whole
            continue
        if (all(n[i:i + 3] in grams for i in range(len(n) - 2)) and n in corp) or excerpt(n, sentences):
            continue
        if n in okn and isinstance(okn[n], str) and okn[n].strip():
            continue
        out.append((s, where, t))
    return out, bad_ok


def main(argv):
    _c.refuse_unknown(argv, valued=("page", "every", "frames"), switches=("json",), usage=_USAGE)
    span = _c.frame_span(argv)
    vals = {k: _c.argflag(argv, k, None) for k in ("page", "every", "frames")}
    args = [a for a in argv if not a.startswith("--") and a not in vals.values()]
    if len(args) != 1 or not os.path.isdir(args[0]):
        print(_USAGE, file=sys.stderr)
        return 2
    d = os.path.abspath(args[0])
    page = vals["page"] or "film.html"
    if not os.path.isfile(os.path.join(d, page)):
        print("film_copy_qa: no page at %s" % os.path.join(d, page), file=sys.stderr)
        return 2
    every = float(vals["every"] or 0.5)
    fps = _c.plan_fps(d)
    n = _fp.film_frames_count(d, fps)
    if not n:
        print("film_copy_qa: no _plan.json \"frames\" or timeline.json \"duration\"", file=sys.stderr)
        return 2
    okp = os.path.join(d, "copy_ok.json")
    ok = json.load(open(okp, encoding="utf-8")) if os.path.isfile(okp) else {}
    corp = corpus(d)
    port, srv = _fp.serve(d)
    strings = {}
    try:
        p = _fp.FilmPage(port, page, init_script=CANVAS_HOOK)
        try:
            t, t_end = (span[0] / fps, min(n, span[1]) / fps) if span else (0.0, n / fps)
            while t < t_end:
                p.seek(t)
                for s in p.ev(_DOM_TEXT) or []:
                    strings.setdefault(s, ("page", round(t, 2)))
                # app screens laid out as HTML (Stage3D.screen) and shown right now: their words, as the viewer reads them
                for r in p.ev("(window.Stage3D && Stage3D.screenTexts) ? Stage3D.screenTexts() : []", True) or []:
                    for s in r["texts"]:
                        strings.setdefault(s, ("screen " + r["screen"], round(t, 2)))
                t += every
            for s in p.ev("[...(window.__canvasText || [])]") or []:
                if s.strip():
                    strings.setdefault(s.strip(), ("canvas", None))
            texture = p.ev("(window.__canvasTexture || new Set()).size") or 0
        finally:
            p.close()
    except _fp.PageError as e:
        print("film_copy_qa: %s" % e, file=sys.stderr)
        return 2
    finally:
        srv.shutdown()
    bad, bad_ok = judge(strings, corp, ok)
    if not span:   # the whole page's own words, for fact_qa: a sourced label is still a claim the fact check must pass
        seen_p = os.path.join(d, "_copy_seen.json")
        try:
            seen = json.load(open(seen_p, encoding="utf-8"))
        except (OSError, ValueError):
            seen = {}
        seen[page] = sorted(k for k, (w, _) in strings.items() if not w.startswith("screen "))
        json.dump(seen, open(seen_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if "--json" in argv:
        print(json.dumps({"unsourced": [{"text": s, "where": w, "t": t} for s, w, t in bad], "ok_without_reason": bad_ok},
                         ensure_ascii=False))
    else:
        for s, w, t in bad:
            print("UNSOURCED  %-6s %s  %r" % (w, "t=%.1fs" % t if t is not None else "      ", s))
        for k in bad_ok:
            print("NO REASON  copy_ok.json lists %r without a reason" % k)
        print("[film_copy_qa] %s  %d shown string(s), %d unsourced%s%s" % (
            "OK" if not bad and not bad_ok else "RED", len(strings), len(bad),
            "; %d string(s) drawn into canvases declared texture, not judged" % texture if texture else "",
            "" if not bad else " (source them, or declare them in copy_ok.json with a reason — `demo` for a screen's demo world; never replace them with grey bars)"))
    return 1 if bad or bad_ok else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
