#!/usr/bin/env python3
"""Capture the SOURCE TEXT behind every claim, so a brief can be checked against what was
actually read rather than trusted.

The hole this closes: when the comprehension brief is built from web research or from a
document that is never persisted, `brief.json` becomes the only record of what the material
said. Nothing downstream can verify it. A content critic reviewing a real deck put it exactly:

    "no raw source documents exist in the workdir, so I audited brief.json as an ARTIFACT …
     but could not independently re-verify its web-sourced figures."

That is the one place in the pipeline where a wrong INPUT yields a fully-green output: the
gates check the brief's internal consistency, the plans inherit it, and 40 beats carry the
error with every check passing. Persisting the extracts turns `source_ref` from a free-text
string nobody reads into a pointer a critic (or a human, months later) can follow.

Each source also carries a **`tier`** — how hard the evidence is:

    primary    the thing itself: official docs, the paper, the repo, the filing, the spec
    secondary  reporting ABOUT it: news, analyst notes, vendor blogs
    community  experience reports: forum posts, tutorials, comments, "I tested it and got X"
    self       material the user handed over directly

Tier is not a quality score — a community post can be right and a vendor page can be stale. It
records WHERE a claim's support comes from, so "this number rests only on tutorials" becomes
visible to a critic instead of living in the researcher's head. Paired with `as_of` (the date a
time-sensitive fact was true, distinct from `fetched`, when the text was pulled), it lets
`brief_qa` flag the two failure modes that actually bite: a figure backed by no primary source,
and a figure with no date on a page that may itself be stale.

Layout — `<out_dir>/sources/`:
    sources/index.json          {sid → {origin, kind, tier, fetched, as_of, title, chars}}
    sources/<sid>.txt           the extract, verbatim, as it was read

`sid` is a short stable slug. An evidence item then carries `source_ref: "<sid>#<anchor>"`,
where `<anchor>` is a literal substring of that extract — so `brief_qa` can confirm the
claim's support EXISTS in the captured text, not merely that a citation was typed.

Usage
  python scripts/sources.py fetch <out_dir> --sid neon-blog --url https://… --tier primary --as-of 2026-11-18
  python scripts/sources.py add <out_dir> --sid tencent-overview \\
        --origin https://… --kind web --title "WorkBuddy 简介" --text-file extract.txt
  python scripts/sources.py add <out_dir> --sid paper --origin ./paper.pdf --kind pdf \\
        --title "…" --pages 3-9 --text-file extract.txt
  python scripts/sources.py list <out_dir>
  python scripts/sources.py verify <out_dir> --ref "tencent-overview#交付可验收的结果"

API: `add(out_dir, sid, text, origin, kind, title, extra, fetched, tier, as_of)` ·
     `load(out_dir)` · `resolve(out_dir, ref)` -> (ok, detail) · `meta_of(out_dir, ref)
"""
import argparse, json, os, re, sys

SOURCES_DIR = "sources"
INDEX = "index.json"


def film_root(out_dir):
    """The film folder a sources call means: given the sources folder itself (`film/sources`), its parent. Taken as
    given, `add film/sources` wrote film/sources/sources/index.json, a second index no check reads (LLM bench,
    2026-12-18)."""
    norm = os.path.normpath(out_dir)
    return os.path.dirname(norm) or "." if os.path.basename(norm) == SOURCES_DIR else out_dir


def _dir(out_dir):
    return os.path.join(film_root(out_dir), SOURCES_DIR)


def _index_path(out_dir):
    return os.path.join(_dir(out_dir), INDEX)


def load(out_dir):
    """→ {sid: meta}; {} when nothing has been captured. An index that will not parse is an error: read as "nothing
    captured", the next `add` wrote a new one over every source it still held (2026-12-31)."""
    try:
        with open(_index_path(out_dir), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise ValueError(f"{_index_path(out_dir)} is damaged ({e}); capture the sources again, or mend it by hand")


def text_of(out_dir, sid):
    try:
        with open(os.path.join(_dir(out_dir), sid + ".txt"), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


# reference = a reference work (encyclopedia, textbook, handbook) stating SETTLED knowledge: a physical constant, a
# law, a textbook mechanism. For such a claim it is the authority a viewer would check, as good as primary (no one
# publishes 2.417 as "the thing itself"); for a claim with a shelf life (a price, a version, a current count) it is not.
TIERS = ("primary", "reference", "secondary", "community", "self")


def add(out_dir, sid, text, origin, kind="web", title="", extra=None, fetched=None,
        tier="secondary", as_of=None):
    """Persist one extract verbatim. `fetched`/`as_of` must be supplied by the caller (the
    pipeline knows today's date); they are recorded, never invented here.

    `tier` defaults to "secondary" deliberately: an unlabelled source is NOT assumed to be the
    thing itself. Claiming primary status has to be a decision someone made."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", sid or ""):
        raise ValueError("sid must be a short lowercase slug (a-z 0-9 . _ -)")
    if not (text or "").strip():
        raise ValueError("refusing to record an empty extract — capture what you actually read")
    if tier not in TIERS:
        raise ValueError(f"tier must be one of {TIERS} — it records WHERE the support comes from")
    os.makedirs(_dir(out_dir), exist_ok=True)
    with open(os.path.join(_dir(out_dir), sid + ".txt"), "w", encoding="utf-8") as fh:
        fh.write(text)
    meta = {"origin": origin, "kind": kind, "tier": tier, "title": title, "chars": len(text)}
    if as_of:
        meta["as_of"] = as_of
    if fetched:
        meta["fetched"] = fetched
    if extra:
        meta.update(extra)
    # one writer at a time, and the new index put in place whole: twelve pages fetched side by side each read the index,
    # added their own line and wrote it back, and it lost most of them and ended as no JSON at all (2026-12-31)
    import fcntl
    with open(os.path.join(_dir(out_dir), ".index.lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        idx = load(out_dir)
        idx[sid] = meta
        tmp = _index_path(out_dir) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(idx, fh, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, _index_path(out_dir))
    return meta


# A web page is captured by FETCHING it, never by writing down what it said. The Gemini 4 explainer (2026-12-11)
# stored ~600-character notes per Google page ("Carbon and Argon are the frontier models for deep reasoning; Hydrogen
# is the fast execution model" — the researcher's paraphrase, not Google's sentence); every source_ref then resolved
# against the notes, and a framing the pages never state ("what changes is how deep they think") shipped. A summary
# tool's answer (WebFetch) is a summary too. `fetch` stores the page's own text, marked "captured": "fetched".
_BLOCK = re.compile(r"(?i)</?(?:p|div|br|li|ul|ol|h[1-6]|tr|td|th|table|section|article|header|footer|pre|blockquote"
                    r"|dt|dd|figcaption)\b[^>]*>")
_MIN_PAGE_CHARS = 1500      # below this a fetched page is a script shell (a JS-rendered docs site): render it instead


def page_text(html):
    """The readable text of an HTML page: scripts, styles and tags dropped, one line per block, entities decoded."""
    import html as _html
    s = re.sub(r"(?is)<(script|style|noscript|svg|template)\b[^>]*>.*?</\1\s*>", " ", html or "")
    s = re.sub(r"(?s)<!--.*?-->", " ", s)
    s = _BLOCK.sub("\n", s)
    s = _html.unescape(re.sub(r"<[^>]+>", " ", s))
    lines = (re.sub(r"[ \t ]+", " ", l).strip() for l in s.splitlines())
    return "\n".join(l for l in lines if l)


_UA = "topic-to-video-skill/1.0 (github.com/addsumtech/topic-to-video; sources)"   # what it is, never a browser


class PdfText(str):
    """A fetched PDF's extracted text (what _get returns for a PDF instead of a page's HTML)."""


def _get(url, timeout=30):
    """The page's HTML, or for a PDF its extracted text as a PdfText."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body, ctype = r.read(), (r.headers.get_content_type() or "")
        if body[:5] == b"%PDF-" or ctype == "application/pdf":
            return PdfText(pdf_text(body))
        return body.decode(r.headers.get_content_charset() or "utf-8", "replace")


def pdf_text(data):
    """The text of a PDF (pdftotext, else pypdf). Raises RuntimeError when neither can read it: a PDF's raw bytes
    were once stored as its "text" (`%PDF-1.5` and binary in a .txt, LLM bench 2026-12-18), which no anchor can match."""
    import shutil, subprocess
    text = ""
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-enc", "UTF-8", "-", "-"], input=data, capture_output=True, timeout=120)
        text = r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    if not text.strip():
        try:
            import io
            import pypdf
            text = "\n".join(pg.extract_text() or "" for pg in pypdf.PdfReader(io.BytesIO(data)).pages)
        except ImportError:
            pass
        except Exception as e:      # noqa: BLE001 — a damaged PDF is named, never stored as bytes
            raise RuntimeError("the PDF could not be read (%s)" % e)
    if not text.strip():
        raise RuntimeError("a PDF with no extractable text, or no reader for it: install poppler (pdftotext) or "
                           "`pip install pypdf`, or capture the passages by hand with `sources.py add --kind pdf`")
    return text


def _rendered(url, timeout=90):
    """The DOM after the page's scripts ran (headless Chrome --dump-dom), or '' when Chrome is missing or fails."""
    import subprocess, tempfile, shutil
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import _common
    chrome = _common.find_chrome()
    if not chrome:
        return ""
    prof = tempfile.mkdtemp(prefix="ttv-fetch-")
    try:
        r = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--virtual-time-budget=10000",
                            "--user-data-dir=" + prof, "--dump-dom", url], capture_output=True, text=True,
                           timeout=timeout)
        return r.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return ""
    finally:
        shutil.rmtree(prof, ignore_errors=True)


def fetch(out_dir, sid, url, title="", fetched=None, tier="secondary", as_of=None, kind="web"):
    """Fetch `url` and capture its full readable text verbatim (a JS-rendered page through headless Chrome). Raises
    RuntimeError, naming why, when no readable page came back: then capture it by hand from the page itself
    (browser get_page_text, copy-paste) and say so — never from a summary."""
    import urllib.error
    text, how = "", ""
    try:
        raw = _get(url)
        text, how = (str(raw), "pdf text") if isinstance(raw, PdfText) else (page_text(raw), "http")
        if isinstance(raw, PdfText):
            kind = "pdf"
    except RuntimeError:
        raise                   # a PDF that cannot be read as text: said, never stored as bytes
    except urllib.error.HTTPError as e:      # the site answered: "forbidden" or "not found" is a page too, and was once
        # drawn by the browser and stored as the source's own words (audit, 2026-12-29)
        raise RuntimeError("%s answered %d %s: this is not the source. Find where it lives now, use another source, or "
                           "open it yourself and capture its text by hand" % (url, e.code, e.reason))
    except Exception as e:      # noqa: BLE001 — any network failure falls through to the browser, then is named
        how = "http failed: %s" % e
    if len(text) < _MIN_PAGE_CHARS and kind != "pdf":
        dom = page_text(_rendered(url))
        if len(dom) > len(text):
            text, how = dom, "headless chrome"
    if len(text) < 200:
        raise RuntimeError("no readable page at %s (%s; %d chars) — capture it by hand from the page itself"
                           % (url, how, len(text)))
    if not title:
        m = re.search(r"^(.{5,120})$", text, re.M)
        title = m.group(1) if m else url
    return add(out_dir, sid, text, url, kind, title, {"captured": "fetched", "via": how}, fetched, tier, as_of)


# Separators BETWEEN DIGITS carry the number: '3.5' is not '35', '2-3' is not '23'. They used to be stripped with all
# other punctuation, so a cited '3.5' supported '售价35元' and '2-3' supported '23天' — the anti-fabrication gate
# passing an invented figure (audit 2026-11-15, step 8). A decimal point, a range dash and any comma that is not a
# thousands comma are kept (a range dash canonical); a thousands comma ('28,800') is dropped, as an author may.
_DIGIT_SEP = re.compile(r"(?<=\d)\s*([.,\-–—])\s*(?=\d)")
_HOLD = {".": "\x01", ",": "\x02", "-": "\x03"}       # a kept separator, out of reach of the strip below
_BACK = {v: k for k, v in _HOLD.items()}
_GAP = "\x04"                                             # where two separate numbers stood apart


def _norm(s):
    # match on visible characters: whitespace and the CJK/ASCII punctuation that varies between
    # a page's rendering and a hand-typed citation must not decide whether support exists.
    def sep(m):
        c, rest = m.group(1), m.string[m.end():]
        if c == "," and re.match(r"\d{3}(?!\d)", rest):
            return ""                                    # a thousands comma
        return _HOLD[{"–": "-", "—": "-"}.get(c, c)]
    s = _DIGIT_SEP.sub(sep, s or "")
    # two numbers the strip would FUSE ('Version 1 (21' -> '121') keep a boundary between them
    s = re.sub(r"(?<=\d)[\s，,。.、；;：:！!？?（）()「」『』\"'’“”\-–—]+(?=\d)", _GAP, s)
    s = re.sub(r"[\s，,。.、；;：:！!？?（）()「」『』\"'’“”\-–—]+", "", s)
    return "".join(_BACK.get(ch, ch) for ch in s)


def _contains(hay, needle):
    """`needle` inside `hay` (both _norm'ed) on DIGIT BOUNDARIES: '35' is not inside '1350'."""
    if not needle:
        return True
    pat = ("(?<!\\d)" if needle[0].isdigit() else "") + re.escape(needle) + ("(?!\\d)" if needle[-1].isdigit() else "")
    return re.search(pat, hay) is not None


# A NAME that carries digits is not a figure: GPT-4o, o200k_base, Qwen2.5-0.5B, H100, COVID-19, v3.2 — a token that
# starts with a Latin letter and holds a digit. The LLM bench (2026-12-18) got a blocking ERROR for "GPT-4o" because
# its "4" was in no anchor. A figure with a unit after it (0.5B, 200k, 80GB, 3x) starts with its digit and stays one.
_NAME_WITH_DIGITS = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9_]*(?:[.\-][A-Za-z0-9_]+)*")


def _without_names(text):
    return _NAME_WITH_DIGITS.sub(lambda m: " " if re.search(r"\d", m.group(0)) else m.group(0), text or "")


def number_groups(text):
    """The numbers a claim states, normalised as _norm keeps them ('3.5', '2-3', '28800'); digits inside a name
    (GPT-4o, o200k_base) are part of the name, not a figure."""
    return re.findall(r"\d+(?:[.,\-]\d+)*", _norm(_without_names(text)))


# A source spells small numbers out ("more than one billion reviews") where a claim writes digits ("1 billion"): the
# Airbnb brief's claim was refused until it was reworded to match (2026-11-25). Only a SOURCE is spelled to digits
# (spell_digits before _norm): a claim's "one of the best" is not a number it states.
_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen " \
         "eighteen nineteen".split()
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_WORDS = dict({w: i for i, w in enumerate(_UNITS)}, **_TENS)
_SPELLED = re.compile(r"\b(%s)(?:[-\s](%s))?\b" % ("|".join(_WORDS), "|".join(_UNITS[1:10])), re.I)


def spell_digits(text):
    """'one billion' -> '1 billion', 'twenty-one' -> '21' (zero to ninety-nine)."""
    def num(m):
        a, b = m.group(1).lower(), (m.group(2) or "").lower()
        if b and a in _TENS:
            return str(_TENS[a] + _WORDS[b])
        return str(_WORDS[a]) + (m.group(0)[len(m.group(1)):-len(b)] + str(_WORDS[b]) if b else "")
    return _SPELLED.sub(num, text or "")


def supports_number(passage_norm, group):
    """Does a (_norm'ed) passage give this number? A range '1-2' is given by '1-2' or by both its ends ('1 or 2')."""
    if _contains(passage_norm, group):
        return True
    ends = group.split("-")
    return len(ends) == 2 and all(e and _contains(passage_norm, e) for e in ends)


# A figure crosses units with its language: a filing "in millions" prints 297,247, and a Chinese line says 2972.47亿.
# The Costco brief (2026-12-26) was refused for an honest figure, and its author had to write "297,247 百万" to pass.
# The unit after a claim's number, a unit after the passage's number, and the scale the document declares for its tables
# are read; the two amounts must agree to the claim's last digit, and within 1 %.
_UNIT = {"万亿": 1e12, "千亿": 1e11, "百亿": 1e10, "十亿": 1e9, "亿": 1e8, "千万": 1e7, "百万": 1e6, "十万": 1e5, "万": 1e4,
         "億": 1e8, "萬": 1e4, "兆": 1e12, "thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12, "bn": 1e9, "tn": 1e12}
_UNIT_RE = "|".join(sorted(_UNIT, key=len, reverse=True))
_WITH_UNIT = re.compile(r"(\d+(?:[.,\-]\d+)*)(%s)?" % _UNIT_RE, re.I)
_SCALE = re.compile(r"\b(?:in|\$)\s*(thousands|millions|billions)\b", re.I)


def amounts(text, scales=()):
    """[(the number as _norm keeps it, [the values it may stand for])] of a text; an unmarked number also stands for
    itself times each scale its document declares."""
    out = []
    for g, u in _WITH_UNIT.findall(_norm(_without_names(text))):
        ends = [float(e) for e in g.split("-") if re.fullmatch(r"\d+(?:\.\d+)?", e)]    # a version gives no amount
        out.append((g, [e * k for e in ends for k in ([_UNIT[u.lower()]] if u else [1, *scales])]))
    return out


def unsupported_numbers(claim, passages, documents=()):
    """The numbers `claim` states that none of the `passages` gives, in its own digits or as the same amount in another
    unit. `documents` are the whole sources, read only for the scale they declare ("in millions")."""
    scales = {_UNIT[m.lower()[:-1]] for d in documents for m in _SCALE.findall(d or "")}
    texts = [spell_digits(p) for p in passages]
    normed, given = [_norm(t) for t in texts], [v for t in texts for _g, vs in amounts(t, scales) for v in vs]
    missing = []
    for g, u in _WITH_UNIT.findall(_norm(_without_names(claim))):
        if any(supports_number(p, g) for p in normed):
            continue
        ends = g.split("-")
        k = _UNIT[u.lower()] if u else 0
        if k and all(any(abs(float(e) * k - v) <= min(k * 10.0 ** -len(e.partition(".")[2]) / 2 + 1e-6 * k, .01 * v) for v in given)
                     for e in ends if re.fullmatch(r"\d+(?:\.\d+)?", e)) and all(re.fullmatch(r"\d+(?:\.\d+)?", e) for e in ends):
            continue
        missing.append(g)
    return missing


def resolve(out_dir, ref):
    """(ok, detail) for one `source_ref`.

    A ref is `<sid>` or `<sid>#<anchor>`. With an anchor, the anchor must appear in the captured
    extract — that is what makes the citation checkable rather than decorative.
    """
    if not (ref or "").strip():
        return False, "empty source_ref"
    idx = load(out_dir)
    if not idx:
        return True, "no sources/ captured — nothing to check against (advisory)"
    sid, _, anchor = str(ref).partition("#")
    sid = sid.strip()
    if sid not in idx:
        return False, f"unknown source id '{sid}' (sources/index.json has: {', '.join(sorted(idx)[:6])}…)"
    if not anchor.strip():
        return True, f"'{sid}' exists (no anchor given — the claim is not pinned to a passage)"
    body = text_of(out_dir, sid)
    if body is None:
        return False, f"sources/{sid}.txt is missing though the index lists it"
    # NOTE the boundary: a substring match proves the passage EXISTS in what was read; it does not
    # prove the source ASSERTS it. An anchor quoted out of a negated sentence ("并非交付可验收的结果")
    # still matches. That is deliberate — the mechanical gate exists to stop a FABRICATED figure, and
    # judging whether the source actually claims the thing stays with critic-content, which reads the
    # extract. Widening this into semantic judgement would trade a reliable check for an unreliable one.
    if _contains(_norm(body), _norm(anchor)):
        return True, f"anchor found in '{sid}'"
    return False, (f"anchor not found in '{sid}' — the captured text does not contain "
                   f"\"{anchor[:40]}\"; quote the source, or fix the claim")


def meta_of(out_dir, ref):
    """The index entry a `source_ref` points at, or None. Accepts `<sid>` or `<sid>#<anchor>`."""
    sid = str(ref or "").partition("#")[0].strip()
    return load(out_dir).get(sid)


# A claim is TIME-SENSITIVE when its truth has a shelf life: a price, a version, a count, a date,
# or an explicit "currently". Those are the ones that go stale silently — the pricing page in one
# real run still said "effective July 1" three weeks after July 1, and only a human noticed.
# A VERSION is a name marked as one (v3.2, version 4, 3.2.1, 版本); a bare decimal is a measurement — a constant
# (2.417, 24.4°) has no shelf life: `\d+\.\d+` read every physical constant of the diamond film as a version (2026-12-18).
# A year is a year next to Chinese too (2025年: `\b` does not separate a digit from 年).
_TIME_SENSITIVE = re.compile(
    r"(?:[¥$€£]\s*\d|\d+\s*(?:元|美元|块)|/\s*(?:月|年|mo|month|yr|year)|每月|每年"
    r"|\bv\d+(?:\.\d+)*\b|\b(?:version|release)\s*\d|(?<![\d.])\d+\.\d+\.\d+(?![\d.])|版本"
    r"|(?<!\d)20\d\d(?!\d)|\d+\s*(?:万|亿|million|billion|k\b)"
    r"|目前|现在|最新|当前|如今|latest|currently|as of|至今|截至)", re.I)


def is_time_sensitive(text):
    return bool(_TIME_SENSITIVE.search(str(text or "")))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="capture one extract")
    a.add_argument("out_dir"); a.add_argument("--sid", required=True)
    a.add_argument("--origin", required=True, help="URL or file path the text came from")
    a.add_argument("--kind", default="web", choices=["web", "pdf", "doc", "code", "notes", "transcript", "image"])
    a.add_argument("--title", default=""); a.add_argument("--fetched", default="")
    a.add_argument("--tier", default="secondary", choices=list(TIERS),
                   help="primary = the thing itself (the maker's page, the paper, the standard's own text) · "
                        "reference = an encyclopedia/textbook/handbook entry for settled knowledge (a constant, a law) · "
                        "secondary = reporting about it · community = experience reports · self = user-supplied")
    a.add_argument("--as-of", dest="as_of", default="",
                   help="date a TIME-SENSITIVE fact was true (a page fetched today can itself be stale)")
    a.add_argument("--pages", default="", help="page range, for a pdf/doc extract")
    src = a.add_mutually_exclusive_group(required=True)
    src.add_argument("--text-file"); src.add_argument("--text")
    f = sub.add_parser("fetch", help="fetch a web page and capture its full text verbatim (the way to capture a page)")
    f.add_argument("out_dir"); f.add_argument("--sid", required=True); f.add_argument("--url", required=True)
    f.add_argument("--title", default=""); f.add_argument("--fetched", default="")
    f.add_argument("--tier", default="secondary", choices=list(TIERS)); f.add_argument("--as-of", dest="as_of", default="")
    l = sub.add_parser("list", help="what has been captured"); l.add_argument("out_dir")
    v = sub.add_parser("verify", help="resolve one source_ref"); v.add_argument("out_dir"); v.add_argument("--ref", required=True)
    args = ap.parse_args()
    if film_root(args.out_dir) != args.out_dir:
        print(f"[sources] {args.out_dir} is the sources folder itself: using its film folder {film_root(args.out_dir)}",
              file=sys.stderr)

    if args.cmd == "add":
        text = args.text if args.text else open(args.text_file, encoding="utf-8").read()
        extra = {"pages": args.pages} if args.pages else None
        m = add(args.out_dir, args.sid, text, args.origin, args.kind, args.title, extra,
                args.fetched or None, args.tier, args.as_of or None)
        print(f"[sources] captured '{args.sid}' [{m['tier']}] ({m['chars']} chars) from {args.origin}")
        if args.kind == "web" and args.origin.startswith("http"):
            print("[sources] WARN a web page added by hand: it must be the page's own words, copied, never notes or "
                  "a summary tool's answer — `sources.py fetch` captures it whole", file=sys.stderr)
    elif args.cmd == "fetch":
        try:
            m = fetch(args.out_dir, args.sid, args.url, args.title, args.fetched or None, args.tier, args.as_of or None)
        except RuntimeError as e:
            print(f"[sources] {e}", file=sys.stderr); return 1
        print(f"[sources] fetched '{args.sid}' [{m['tier']}] ({m['chars']} chars, {m['via']}) from {args.url}")
    elif args.cmd == "list":
        idx = load(args.out_dir)
        if not idx:
            print("[sources] nothing captured"); return 0
        for sid, m in sorted(idx.items()):
            print(f"  {sid:<26} {m.get('tier','?'):<10} {m.get('kind',''):<8} "
                  f"{m.get('chars',0):>6} chars  {m.get('as_of','') or m.get('fetched',''):<12} {m.get('origin','')[:48]}")
        tiers = {}
        for m in idx.values():
            tiers[m.get("tier", "?")] = tiers.get(m.get("tier", "?"), 0) + 1
        print("  " + " · ".join(f"{k}: {v}" for k, v in sorted(tiers.items())))
    else:
        ok, detail = resolve(args.out_dir, args.ref)
        print(("  OK   " if ok else "  FAIL ") + detail)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
