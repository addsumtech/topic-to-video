"""The DOCUMENTARY image tier — fetch REAL, license-clean images from Wikimedia Commons.

Distinct from `imagegen.py` (AI broll: generic, no facts, atmosphere only): these are REAL
photographs / maps / diagrams that depict the ACTUAL named subject, with license + attribution
captured, so they can be used as FAITHFUL evidence (a real rail map, a real crowded station, a real
cityscape). The design-director picks this treatment per beat for CONCRETE topics where seeing the
real thing lands the point harder than abstract atmosphere.

Source: Wikimedia Commons (huge, real, CC / Public-Domain, attributable, no API key). We accept only
free/attributable licenses and record the attribution alongside each file, so the deck stays faithful
AND license-clean. Optional `duotone()` maps an image to the deck's ink→paper palette so a real photo
blends with a styled deck ("treated to match").
"""
import os, re, sys, glob, json, time, socket, hashlib, http.client, email.utils
import urllib.error, urllib.request, urllib.parse

_API = "https://commons.wikimedia.org/w/api.php"
# a descriptive UA is required by the Wikimedia API etiquette
# THE WIDTH ASKED FOR. Commons serves only standard widths (..., 960, 1280, 1920, 3840) and rounds a request up: at
# 1600 a 4861 px Golden Gate original arrived as 1920 x 1200 — the frame's own width, no room for any push (a 1.2x
# push magnifies it past the 1.08 the resolution gate allows). At 3840 it arrives 3840 x 2400 (2026-11-25); a smaller
# original arrives whole, never enlarged.
DEFAULT_WIDTH = 3840
_UA = "topic-to-video-skill/1.0 (github.com/addsumtech/topic-to-video; documentary image tier)"
# licenses we accept: public-domain or FREE/attributable Creative-Commons. Reject non-free / fair-use
# AND the non-free CC variants: NonCommercial (-nc) and NoDerivatives (-nd) — a deck reuses + often
# DUOTONE-treats (derives) the image commercially-ish, so BY-NC / BY-ND are not safe. _BAD is checked
# FIRST (wins), so "cc by-nc-sa 4.0" matches "-nc" and is rejected even though it contains "cc by".
_OK_LICENSE = ("public domain", "pdm", "cc0", "cc by", "cc-by", "no restrictions", "attribution")
# "-nc"/"-nd" are safe hyphenated substrings — they occur only in the NC/ND CC variants, never in a free
# short-name (CC0 / CC BY / CC BY-SA / Public domain). A leading-space form would risk matching words.
_BAD_LICENSE = ("non-free", "fair use", "fair-use", "copyright", "all rights",
                "noncommercial", "non-commercial", "-nc", "noderiv", "-nd")


# A FAILED REQUEST IS NOT AN EMPTY RESULT. Commons rate-limits a burst of searches with HTTP 429, and
# `fetch()` used to swallow that (and every 5xx, timeout and dropped connection) and return None, which its
# callers read as "nothing license-clean exists" — so a documentary beat was degraded to atmosphere because
# the network was busy for a few seconds. A transient failure is now retried with backoff, honouring the
# server's Retry-After; one that persists raises FetchError, which says what failed and that it is not a
# search result. None keeps exactly one meaning: Commons answered and nothing usable was in the answer.
_RETRIES = 3                  # after the first try — four attempts in all
_BACKOFF_S = 1.5              # the first wait; it doubles on each retry (1.5, 3, 6 seconds)
_RETRY_AFTER_CAP_S = 30.0     # a server's Retry-After is honoured up to this many seconds per wait
_TRANSIENT_HTTP = (429, 500, 502, 503, 504)
_sleep = time.sleep           # a module attribute so a test can record the waits instead of sleeping them


class FetchError(RuntimeError):
    """A Commons request that failed — rate-limited, a server error, the network — rather than answered.

    `kind` is 'rate-limit', 'server', 'network' (`retryable`: waiting can change the answer) or 'error' (the
    request itself was refused: running it again gives the same answer). It is never a finding about the images
    that exist: the message says so, and says which of the two to do (`_advice`)."""

    def __init__(self, message, kind="error"):
        super().__init__(message)
        self.kind = kind

    @property
    def retryable(self):
        return self.kind != "error"


def _advice(kind):
    """What a failed request's message tells the author to do: wait for a transient one, fix a refused one."""
    return ("wait a minute and run it again." if kind != "error" else
            "running it again will give the same answer: fix the request (its query or parameters).")


def _transient(err):
    """True for a failure worth waiting out: HTTP 429/5xx, a timeout, a dropped or refused connection."""
    if isinstance(err, urllib.error.HTTPError):          # an HTTPError is also a URLError — decide it first
        return err.code in _TRANSIENT_HTTP
    return isinstance(err, (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError,
                            http.client.IncompleteRead, http.client.RemoteDisconnected))


def _kind(err):
    if isinstance(err, urllib.error.HTTPError):
        return "rate-limit" if err.code == 429 else "server" if err.code >= 500 else "error"
    return "network" if _transient(err) else "error"


def _describe(err):
    if isinstance(err, urllib.error.HTTPError):
        return "HTTP %d %s" % (err.code, err.reason or "")
    return "%s: %s" % (type(err).__name__, getattr(err, "reason", None) or err)


def _wait_for(err, attempt):
    """Seconds to wait before retry `attempt` (0-based): the server's Retry-After when it sent one — as
    delta-seconds or an HTTP date — capped at _RETRY_AFTER_CAP_S, else exponential backoff."""
    after = None
    headers = getattr(err, "headers", None)
    raw = headers.get("Retry-After") if headers is not None else None
    if raw:
        raw = str(raw).strip()
        if raw.isdigit():
            after = float(raw)
        else:
            try:
                when = email.utils.parsedate_to_datetime(raw)
                after = when.timestamp() - time.time()
            except (TypeError, ValueError, IndexError, OverflowError):
                after = None
    if after is not None:
        return max(0.0, min(_RETRY_AFTER_CAP_S, after))
    return _BACKOFF_S * (2 ** attempt)


def _failure(what, err, tries=1):
    kind = _kind(err)
    reason = {"rate-limit": "Wikimedia is rate-limiting these requests",
              "server": "the Wikimedia server answered with an error",
              "network": "the network request did not complete",
              "error": "the request was refused or its answer could not be read"}[kind]
    return FetchError("%s failed after %d attempt%s: %s — %s. This is a failed request, NOT a finding that "
                      "no license-clean image exists; %s"
                      % (what, tries, "" if tries == 1 else "s", _describe(err), reason, _advice(kind)), kind)


# A service that says "too many requests" says it to this whole address, not to one program: two designers fetching at
# once each kept knocking through the other's wait, and a run that slept two minutes in silence looked hung and was
# killed (2026-12-26). The wait is written down per host for every process on this machine, and said aloud.
_COOL_DIR = os.path.join(os.path.expanduser("~"), ".topic-to-video", "cooldown")


def _cool_file(url):
    return os.path.join(_COOL_DIR, re.sub(r"[^\w.-]", "_", urllib.parse.urlparse(url).netloc or "host"))


def _heed(url):
    """Wait out a rate limit another process on this machine has met on the same host."""
    try:
        left = float(open(_cool_file(url), encoding="utf-8").read()) - time.time()
    except (OSError, ValueError):
        return
    if 0 < left <= _RETRY_AFTER_CAP_S + 1:
        print("[imagefetch] %s is rate-limiting this machine: waiting %.0f s" % (os.path.basename(_cool_file(url)), left),
              file=sys.stderr, flush=True)
        _sleep(left)


def _wait_aloud(url, err, attempt):
    s = _wait_for(err, attempt)
    if _kind(err) == "rate-limit":
        try:
            os.makedirs(_COOL_DIR, exist_ok=True)
            with open(_cool_file(url), "w", encoding="utf-8") as f:
                f.write("%.1f" % (time.time() + s))
        except OSError:
            pass                                     # the note is a courtesy to other processes; the wait still happens
    print("[imagefetch] %s: %s; waiting %.0f s, then try %d of %d" % (
        urllib.parse.urlparse(url).netloc, _describe(err), s, attempt + 2, _RETRIES + 1), file=sys.stderr, flush=True)
    _sleep(s)


def _get(url, timeout, what):
    """GET `url` and return its bytes, retrying a transient failure (see the note above). A transient
    failure that outlasts the retries raises FetchError; any other error propagates as it is, so a caller can
    tell "this one file is gone" (a 404) from "the service is unreachable"."""
    last = None
    _heed(url)
    for attempt in range(_RETRIES + 1):
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:                       # noqa: BLE001 — sorted into transient or not just below
            if not _transient(e):
                raise
            last = e
            if attempt < _RETRIES:
                _wait_aloud(url, e, attempt)
    raise _failure(what, last, _RETRIES + 1)


def _strip_html(s):
    import html as _html
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def _artist(s):
    """The author's name off a Commons Artist field. The field often carries a template box after the name (a
    "valid SVG" badge, an "own work" table): its text is not the author, and attribution_line printed it on screen
    ("Fred the Oyster iThe source code of this SVG is valid..."). The name comes before the first block element."""
    return _strip_html(re.split(r"(?i)<(?:div|table)\b", s or "", maxsplit=1)[0])


def _em(em, key, every=False):
    """One extmetadata field as text. Asked with multilang, a translated field arrives as {lang: text} (plus a
    `_type` marker): `every` joins all languages (for matching); otherwise English, else the first one."""
    v = (em.get(key) or {}).get("value", "")
    if isinstance(v, dict):
        langs = {k: t for k, t in v.items() if not k.startswith("_") and isinstance(t, str)}
        if every:
            return " | ".join(langs.values())
        return langs.get("en") or next(iter(langs.values()), "")
    return v if isinstance(v, str) else str(v)


def _real_size(ii, mime, axis):
    """The pixels a candidate can really deliver on `axis`: its thumb's, capped by the original's on a raster, and by
    the width the thumb URL itself names. Commons answers thumbwidth = the REQUESTED width while the URL it hands
    back can be a smaller standard size: a 1255 px tiff asked for at 1600 came back as `lossy-page1-960px-...jpg`
    with thumbwidth 1600. The URL is the file that will be downloaded."""
    thumb, orig = ii.get("thumb" + axis), ii.get(axis)
    m = re.search(r"/(?:lossy-|lossless-)?(?:page\d+-)?(\d+)px-[^/]*$", (ii.get("thumburl") or "").split("?")[0])
    if m and thumb:
        url_w, tw = int(m.group(1)), ii.get("thumbwidth") or 0
        if tw and url_w < tw:
            thumb = round(thumb * url_w / tw)        # both axes shrink by the URL's own ratio
    if "svg" in (mime or "") or not orig:
        return thumb or orig
    return min(thumb, orig) if thumb else orig


# ── relevance: does the file's own record name the subject? ────────────────────────────────────────────────
# A Commons text search matches the WHOLE file page, so a candidate can rank for a query while depicting something
# else. Measured (2026-10-30 validation): "lever escapement" returned 'Britannica Pianoforte Erard Double Escapement
# Action' — a piano — whose title says "escapement" and whose description prose says "...pressing the hinged lever
# upwards". Two defects stacked: search() walked the answer in PAGE-ID order (the API's `pages` is a dict keyed by
# id; the rank is the separate `index`), so the oldest upload went first and Commons' own 8th-ranked hit became
# ours 1st; and nothing asked whether the picture's record names the subject at all.
#
# The rule. Every KEY TERM of the query must be ATTESTED by the file's record. The title, object name and categories
# are statements about the picture, and a term found there is attested. The description is prose that mentions
# other things ("a hinged lever"), so it attests only when it contains the WHOLE required phrase, in order — then it
# names the subject. A candidate missing a term is rejected and the rejection says which term and where it looked.
# Words that name a FORMAT rather than a subject ("diagram", "photo", "close-up", "map") are not required — the subject
# is — but a candidate whose record carries them ranks first, since the author asked for that kind of picture.
# This judges words, not pixels: an ambiguous term ("jaguar") passes for every sense it has, so name the sense in the
# query ("jaguar cat") — and when nothing attests every term, fetch() returns None and says so rather than handing
# back the nearest wrong picture.
_STOPWORDS = frozenset(
    "a an the of in on at for with and or to from by as is its his her their this that these those "
    "de la le les des du un une et en der die das den dem und von vom zu im am ein eine el los las y del "
    "il lo gli di da e".split())
_FORMAT_WORDS = frozenset(
    "diagram diagrams photo photos photograph photographs photography picture pictures image images "
    "illustration illustrations drawing drawings sketch close closeup up detail details view views schematic "
    "scheme svg png jpg jpeg macro shot map maps chart charts infographic".split())
_CJK = r"぀-ヿ㐀-䶿一-鿿가-힯豈-﫿"
_TOKEN = re.compile(r"[%s]+|[^\W_]+" % _CJK)


def _fold(s):
    """Lowercase, strip accents (Glashütte ~ glashutte), unescape HTML — the form every comparison is made in."""
    import unicodedata
    s = unicodedata.normalize("NFKD", _strip_html(s or "").casefold())     # casefold: ß -> ss
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _is_cjk(tok):
    return bool(re.match(r"[%s]" % _CJK, tok))


def key_terms(query):
    """(required, format) terms of `query`. Raises ValueError when nothing in it names a subject — a query of only
    stopwords and format words cannot be checked for relevance, and fetching for it would return anything."""
    req, fmt = [], []
    for t in _TOKEN.findall(_fold(query)):
        if t in _STOPWORDS or (len(t) == 1 and not _is_cjk(t)):
            continue                                  # a lone letter ("E" of E-Type) cannot be attested
        (fmt if t in _FORMAT_WORDS else req).append(t)
    if not req:
        raise ValueError("query %r names no subject (only stopwords / format words %r): relevance cannot be "
                         "checked, so nothing would be refused" % (query, fmt))
    return req, fmt


def _same_word(term, word):
    """A term matches a word when they are equal; when the longer is the shorter plus a plural (fox~foxes,
    bee~bees); or when one is the other plus a short inflection on a stem of at least 4 letters (escapement~
    escapements, rail~railway, spiral~spirale). A CJK term is a run of glyphs and matches where that run occurs
    inside the word (CJK is not space-delimited)."""
    if _is_cjk(term):
        return term in word
    if term == word:
        return True
    short, long_ = (term, word) if len(term) <= len(word) else (word, term)
    if len(short) >= 3 and long_ in (short + "s", short + "es"):
        return True
    return len(short) >= 4 and long_.startswith(short) and len(long_) - len(short) <= 3


def _attested(term, text):
    """True when a word of `text` — or two adjacent words written as one (hair spring ~ hairspring) — is `term`."""
    words = _TOKEN.findall(text)
    if any(_same_word(term, w) for w in words):
        return True
    return not _is_cjk(term) and any(_same_word(term, a + b) for a, b in zip(words, words[1:]))


def _phrase_in(terms, text):
    """True when `text` contains `terms` as consecutive words, each matched by _same_word."""
    words = _TOKEN.findall(text)
    n = len(terms)
    return any(all(_same_word(terms[j], words[i + j]) for j in range(n)) for i in range(len(words) - n + 1))


def _record_fields(cand):
    title = _fold(re.sub(r"(?i)^file:|\.[a-z0-9]{2,4}$", "", cand.get("title") or ""))
    return (("title", title), ("object name", _fold(cand.get("object_name"))),
            ("categories", _fold((cand.get("categories") or "").replace("|", " | "))))


def relevance(cand, required, fmt=()):
    """Judge one candidate. Returns {ok, tier, where: {term: field}, missing: [term], format_hits, why}.

    tier 0: every term attested by the RECORD (title, object name, categories — statements about the picture);
    tier 1: attested only because the description contains the whole phrase. Within a tier the order is Commons'
    own rank, which weighs far more than this does; the tier only says how direct the evidence is.
    `format_hits` counts the query's format words ("diagram", "map") the record or description carries.
    `why` is one line a reader can act on."""
    fields = _record_fields(cand)
    desc = _fold(cand.get("description"))
    where, missing = {}, []
    for t in required:
        hit = next((name for name, text in fields if _attested(t, text)), None)
        if hit:
            where[t] = hit
        else:
            missing.append(t)
    everything = " ".join(text for _n, text in fields) + " " + desc
    fh = sum(1 for f in fmt if _attested(f, everything))
    if not missing:
        return {"ok": True, "tier": 0, "where": where, "missing": [], "format_hits": fh,
                "why": "its %s name%s %s" % (", ".join(sorted(set(where.values()))),
                                              "s" if len(set(where.values())) == 1 else "", " + ".join(required))}
    if desc and _phrase_in(required, desc):
        where.update({t: "description" for t in missing})
        return {"ok": True, "tier": 1, "where": where, "missing": [], "format_hits": fh,
                "why": "its description names %r" % " ".join(required)}
    loose = [t for t in missing if desc and _attested(t, desc)]
    why = "%s not in its title, object name or categories" % ", ".join(repr(t) for t in missing)
    if loose:
        why += " (%s only in its description prose, not as the phrase %r)" % (
            ", ".join(repr(t) for t in loose), " ".join(required))
    return {"ok": False, "tier": None, "where": where, "missing": missing, "format_hits": fh, "why": why}


def _license_ok(lic):
    l = (lic or "").lower()
    if any(b in l for b in _BAD_LICENSE):
        return False
    return any(h in l for h in _OK_LICENSE)


# A provider's own licence a film may carry besides the free ones, accepted only on that provider's record: the Mixkit
# Stock Video Free License (mixkit.co/license/#videoFree, read 2026-12-10) lets a film use, modify and broadcast a
# clip, attribution optional. It is not a CC licence, so a search here never accepts it from a Commons record
# (`_license_ok` above is unchanged); Mixkit's Restricted License (personal projects only) is never accepted.
_PROVIDER_LICENSES = {("Mixkit", "Mixkit Stock Video Free License")}


def _film_license_ok(meta):
    return _license_ok(meta.get("license")) or (meta.get("provider"), meta.get("license")) in _PROVIDER_LICENSES


# The API also refuses with HTTP 200 and an `error` object — "Search is currently too busy" (cirrussearch-too-busy-error,
# measured 2026-12-18 on "MRI head coil" in one of every two searches): read as an answer it has no pages, so a busy
# search looked like no picture existing. A busy code is waited out like a 429; any API error raises, never returns.
# Busy is a coin toss, not a queue: the same search answered on the next try 1-2 s later (2026-12-27: 6 of 20 refused, a
# refused one mostly answered at once), and four tries lost a search in six. So more tries, and short ones.
_BUSY_CODES = ("cirrussearch-too-busy-error", "maxlag", "ratelimited")
_BUSY_RETRIES = 7


def _http_json(params, timeout=30, api=None):
    url = (api or _API) + "?" + urllib.parse.urlencode(params)
    for attempt in range(_BUSY_RETRIES + 1):
        raw = _get(url, timeout, "the Commons API request")
        try:
            d = json.loads(raw)
        except ValueError:                                  # an error page at HTTP 200: the server, not the request
            err = {"code": "not-json", "info": "the answer was not JSON (%r...)" % raw[:60]}
        else:
            err = d.get("error") if isinstance(d, dict) else None
            if not err:
                return d
            if not isinstance(err, dict):
                err = {"code": "error", "info": str(err)}
        retry = err.get("code") in _BUSY_CODES + ("not-json",)
        if not retry or attempt == (_BUSY_RETRIES if err.get("code") in _BUSY_CODES else _RETRIES):
            break
        _sleep(min(4.0, _BACKOFF_S * (2 ** attempt)))
    kind = "server" if retry else "error"
    raise FetchError("the API request failed after %d attempt%s: %s (%s). This is a failed request, NOT a finding that "
                     "no license-clean image exists; %s"
                     % (attempt + 1, "" if attempt == 0 else "s", err.get("info"), err.get("code"), _advice(kind)), kind)


def resolve_concept(term, timeout=12):
    """The Wikidata entity a term names — {qid, label, description} — or None.

    WHY. A plain Commons text search matches the FILE PAGE's words, so an abstract term lands on whatever
    document happens to use it. Measured: `imagefetch.py "trust"` returned a 1911 political cartoon,
    '"GOOD TRUST" "BAD TRUST" in Tariff Alley', from The Masses — licence-clean, high resolution, and about
    a different sense of the word.

    ADVISORY ONLY — DO NOT AUTO-APPLY. Resolution is unreliable and was measured to be: the top entity for
    "trust" is Q1641993, a FRENCH ROCK BAND, so wiring this into fetch() would have replaced one wrong
    picture with a worse one; and multi-word phrases ("bicycle workshop", "office worker computer") resolve
    to nothing at all. Even with a hand-verified QID the depicts filter is not clearly better: on
    "magnetic resonance imaging" (Q161238) the plain text search returned an angiogram and an MRI slice while
    the filtered search returned a Bruker scanner and two menstrual-cup studies. So this returns the
    candidate WITH its description for a caller to JUDGE, and `search(depicts=...)` takes a QID a caller has
    already decided on. Automatic relevance for an abstract term is not solved here, and pretending it is
    would put a confidently wrong photograph on a frame.
    """
    try:
        d = _http_json({"action": "wbsearchentities", "format": "json", "language": "en",
                        "uselang": "en", "type": "item", "limit": 1, "search": term},
                       api="https://www.wikidata.org/w/api.php", timeout=timeout)
    except Exception:                                            # noqa: BLE001 — offline is not a failure here
        return None
    hits = d.get("search") or []
    if not hits:
        return None
    h = hits[0]
    return {"qid": h.get("id"), "label": h.get("label"), "description": h.get("description")}


def search(query, limit=10, width=None, depicts=None):
    """Search Commons files (namespace 6) for `query`; return candidate dicts with a renderable URL
    (SVG is auto-rendered to a PNG thumb by Commons), mime, license and attribution.

    `depicts` is a Wikidata QID. When given, the search is restricted to files that DECLARE they depict it
    (`haswbstatement:P180=<qid>`), which is a statement about the picture rather than about the words on its
    file page — the difference between a photograph of the subject and a document that mentions it.
    """
    term = ("haswbstatement:P180=%s " % depicts + query) if depicts else query
    return _files({"generator": "search", "gsrnamespace": 6, "gsrsearch": term, "gsrlimit": limit}, width)


# A file asked for by its own name, `File:Costco entrance 2014.jpg` or its page's address. WHY: a search finds pictures
# and a sheet or a source names the one wanted; with no way to say that name, two designers each wrote a downloader of
# their own (2026-12-27), which kept no licence record beside the picture.
_EXACT = re.compile(r"(?i)^(https?://commons\.wikimedia\.org/wiki/)?(file:.+)$")


def exact_title(query):
    m = _EXACT.match(query.strip())
    if not m:
        return None
    name = urllib.parse.unquote(re.split(r"[?#]", m.group(2))[0]) if m.group(1) else m.group(2)
    return "File:" + name[5:].replace("_", " ").strip()


def _files(which, width=None):
    """The Commons files `which` selects (a search, or titles), as candidate dicts."""
    d = _http_json(dict({
        "action": "query", "format": "json", "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime|size", "iiurlwidth": width or DEFAULT_WIDTH,
        # every language of the description, so a German or Chinese query can be attested by its own words
        "iiextmetadatamultilang": 1}, **which))
    out = []
    # `pages` is a dict keyed by PAGE ID — the order of upload, not of relevance. The search rank is `index`.
    # Walking .values() put Commons' 8th hit for "lever escapement" (a piano action) first.
    pages = ((d.get("query") or {}).get("pages") or {}).values()
    for p in sorted(pages, key=lambda p: p.get("index", 1 << 30)):
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii:
            continue
        mime = ii.get("mime", "")
        # raster + svg + tiff: Commons serves a rendered PNG thumb for an svg and a JPEG thumb for a tiff (archival
        # scans and many diagrams are tiff — the best "Unruh Spirale" hit was one). Skip pdf/djvu/video.
        if not (mime.startswith("image/") and any(k in mime for k in ("jpeg", "png", "svg", "tiff"))):
            continue
        if "tiff" in mime and not ii.get("thumburl"):
            continue                                   # no rendered thumb: the original tiff is not a web image
        em = ii.get("extmetadata") or {}
        out.append({
            "title": p.get("title"),
            "url": ii.get("thumburl") or ii.get("url"),
            "mime": mime,
            "license": _strip_html(_em(em, "LicenseShortName")),
            # what a credit needs besides the name (CC best practice: title, author, source, licence WITH its link)
            # and what the licence does not clear (personality rights, trademarks): kept, not dropped
            "license_url": _strip_html(_em(em, "LicenseUrl")),
            "attribution_required": _strip_html(_em(em, "AttributionRequired")),
            "restrictions": _strip_html(_em(em, "Restrictions")),
            "artist": _artist(_em(em, "Artist")),
            "credit": _strip_html(_em(em, "Credit")),
            "object_name": _strip_html(_em(em, "ObjectName", every=True)),
            "description": _strip_html(_em(em, "ImageDescription", every=True)),
            "categories": _strip_html(_em(em, "Categories")),
            "date": _strip_html(_em(em, "DateTimeOriginal"))[:24],
            "rank": p.get("index"),
            "source": ii.get("descriptionurl"),
            # a raster's thumb is never larger than its original: Commons reports thumbwidth = the REQUESTED
            # width even so (a 417 px file came back as 2400 and passed min_width=800). A vector renders at any size.
            "width": _real_size(ii, mime, "width"),
            "height": _real_size(ii, mime, "height"),
        })
    return out


_NASA = "https://images-api.nasa.gov/search"


def search_nasa(query, limit=10):
    """NASA Image and Video Library candidates in search()'s shape. NASA's own media are generally not under copyright
    (NASA asks for a credit); the asset's size is known only from its file, so `width` is None until it is fetched."""
    d = json.loads(_get(_NASA + "?" + urllib.parse.urlencode({"q": query, "media_type": "image"}), 30, "the NASA search"))
    out = []
    for k, it in enumerate(((d.get("collection") or {}).get("items") or [])[:limit]):
        meta = (it.get("data") or [{}])[0]
        prev = next((l.get("href") for l in it.get("links") or [] if l.get("rel") == "preview"), None)
        if not prev:
            continue
        # NASA's library holds third-party pictures too, marked with their owner's name, and those are NOT public
        # domain (nasa.gov media guidelines): a description crediting someone other than NASA is not cleared here
        third = _third_party_credit(meta.get("description", "") + "\n" + meta.get("secondary_creator", ""))
        out.append({"title": meta.get("title", ""), "url": prev, "collection": it.get("href"), "mime": "image/jpeg",
                    "license": ("Not NASA's: credited to %s (needs its owner's permission)" % third) if third
                    else "Public domain (NASA)",
                    "artist": third or ("NASA" + ("/" + meta["center"] if meta.get("center") else "")),
                    "credit": third or "NASA", "object_name": meta.get("title", ""), "description": meta.get("description", ""),
                    "categories": " | ".join(meta.get("keywords") or []), "rank": k,
                    "source": "https://images.nasa.gov/details/" + meta.get("nasa_id", ""), "width": None, "height": None,
                    "provider": "NASA Image and Video Library"})
    return out


def _third_party_credit(text):
    """The rights holder a NASA description credits when it is not NASA ("Image credit: ESO/M. Kornmesser"), else
    None. A joint credit that names NASA ("NASA, ESA, CSA, STScI") stays NASA's."""
    m = re.search(r"(?i)\b(?:image|photo|photograph)?\s*credits?\s*:\s*([^\n]{2,120})", text or "")
    if not m:
        return None
    who = m.group(1).strip().rstrip(".")
    return None if re.search(r"(?i)\bnasa\b", who) else who


def _nasa_asset(collection):
    """The largest still of a NASA item that is a web image (its ~orig, else ~large)."""
    files = [u for u in json.loads(_get(collection, 30, "the NASA asset list")) if re.search(r"\.(jpe?g|png)$", u, re.I)]
    if not files:
        raise ValueError("no web image among the NASA assets")
    return next((u for u in files if "~orig" in u), None) or next((u for u in files if "~large" in u), files[0])


def _download(url, out_path, timeout=60):
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    data = _get(url, timeout, "downloading %s" % url)
    if len(data) < 1024:
        raise ValueError("download too small")
    with open(out_path, "wb") as f:
        f.write(data)


def _pixel_width(path):
    """The downloaded file's own width, or None when PIL cannot read it. The API's numbers are a claim about the
    file; this is the file."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size[0]
    except Exception:                                   # noqa: BLE001 — unreadable is reported by the caller
        return None


def ranked(query, width=None, prefer=None, min_width=800, require_license=True, require=None, source="commons"):
    """(required terms, [(candidate, relevance)] in the order fetch() tries them, [(candidate, why refused)], near
    misses) — the licence, width and relevance filters shared by fetch() and the candidate list."""
    title = exact_title(query)
    q_req, fmt = ([title], ()) if title else key_terms(query)
    req = [t for t in _TOKEN.findall(_fold(" ".join(require))) if t not in _STOPWORDS] if require else q_req
    if not req:
        raise ValueError("require=%r names no term" % (require,))
    try:
        cands = (_files({"titles": title}, width) if title else search_nasa(query, limit=12) if source == "nasa"
                 else search(query, limit=12, width=width))
    except FetchError:
        raise
    except Exception as e:                           # noqa: BLE001 — a refusal or an unreadable answer
        raise _failure("the %s search for %r" % ("NASA" if source == "nasa" else "Commons", query), e) from e
    refused, keep, near = [], [], []
    for c in cands:
        if require_license and not _license_ok(c["license"]):
            refused.append((c, "licence %r is not free/attributable" % c["license"]))
            continue
        # a NASA asset's size is known only from its file: judged after the download, like every file
        if c.get("width") is not None and c["width"] < min_width:
            refused.append((c, "%s px wide at most, under min_width %d" % (c.get("width"), min_width)))
            continue
        r = ({"ok": True, "tier": 0, "where": {title: "its name"}, "missing": [], "format_hits": 0, "why": "asked for by name"}
             if title else relevance(c, req, fmt))
        if not r["ok"]:
            refused.append((c, "off-subject: " + r["why"]))
            near.append((len(r["missing"]), c.get("rank") or 0, r))
            continue
        keep.append((c, r))
    pref = (prefer or "").lower()
    keep.sort(key=lambda cr: (0 if pref and pref in (cr[0]["title"] or "").lower() else 1, cr[1]["tier"],
                              -cr[1]["format_hits"],
                              cr[0].get("rank") if cr[0].get("rank") is not None else 1 << 30))
    return req, keep, refused, near


def fetch(query, out_path, width=None, prefer=None, min_width=800, require_license=True, require=None,
          why=None, source="commons", pick=None):
    """Search + download the best license-clean image OF `query`'s subject → out_path, and write a sidecar
    `out_path + '.json'` with {title, license, artist, source, query, relevance} (the ATTRIBUTION — a documentary
    image must carry it — and which field named each term).

    Relevance (see the note above `key_terms`): a candidate is taken only when its own record attests every key
    term of the query — or of `require`, a list of terms that must be attested when the query carries qualifiers
    the record need not repeat. Among relevant candidates the order is `prefer` (a title substring, e.g. 'map'),
    then how strongly the record names the subject, then Commons' own rank.

    Returns the attribution dict, or None when Commons ANSWERED and nothing in the answer was relevant,
    license-clean, wide enough and downloadable. Then each refused candidate and the reason is printed to stderr
    and appended to `why` (a list) when one is passed — a refusal says which term was missing where, so the next
    query can be better than a guess. Raises FetchError when Commons could not be asked (a rate limit, a server
    error, the network), which is never the same thing as "nothing exists"."""
    req, keep, refused, near = ranked(query, width, prefer, min_width, require_license, require, source)
    if pick is not None:
        if not 0 <= pick < len(keep):
            raise ValueError("--pick %d: %d relevant candidate(s) for %r (list them with --candidates)" % (pick, len(keep), query))
        keep = [keep[pick]]
    for c, r in keep:
        if not c.get("url"):
            continue
        try:
            _download(_nasa_asset(c["collection"]) if c.get("collection") else c["url"], out_path)
        except FetchError:
            raise          # the service, not this file — every other candidate would wait out the same failure
        except Exception as e:  # noqa: BLE001 — this one file is unusable (gone, too small): try the next one
            refused.append((c, "download failed: %s" % e))
            continue
        px = _pixel_width(out_path)
        if px is None:
            # not a picture PIL can open (an error page, a truncated file): never hand it on as an image
            refused.append((c, "the downloaded file is not a readable image"))
            os.remove(out_path)
            continue
        if px < min_width:
            # the API overstated it (Commons once reported a requested width for a smaller original)
            refused.append((c, "the downloaded file is %d px wide, under min_width %d" % (px, min_width)))
            os.remove(out_path)
            continue
        meta = {"title": c["title"], "license": c["license"], "artist": c["artist"],
                "credit": c["credit"], "source": c["source"], "query": query,
                "license_url": c.get("license_url") or "", "attribution_required": c.get("attribution_required") or "",
                "restrictions": c.get("restrictions") or "",
                "provider": c.get("provider", "Wikimedia Commons"),
                "relevance": {"terms": req, "where": r["where"], "tier": r["tier"]},
                "pixel_width": px}
        with open(out_path + ".json", "w") as f:
            json.dump(meta, f, indent=2)
        return meta
    lines = ["%s — %s" % (c.get("title"), reason) for c, reason in refused]
    hints = []
    if near:
        _n, _rk, best = min(near, key=lambda x: (x[0], x[1]))
        named = [t for t in req if t not in best["missing"]]
        if named:
            hints.append("closest records name %s but not %s — if %s only qualif%s the subject, re-run with "
                         "--require %s (require=[...]); if it IS the subject, rephrase the query instead"
                         % (" + ".join(named), " + ".join(best["missing"]), " + ".join(best["missing"]),
                            "ies" if len(best["missing"]) == 1 else "y", " ".join(named)))
    if any(_is_cjk(t) for t in req):
        hints.append("Commons file records are mostly in English (or the subject's Latin/local name); a CJK term is "
                     "attested only where a record carries those glyphs — try the subject's English name")
    lines += ["hint: " + h for h in hints]
    if why is not None:
        why.extend(lines)
    print("[imagefetch] nothing returned for %r (required terms: %s). %d candidate%s refused:%s"
          % (query, " + ".join(req), len(refused), "" if len(refused) == 1 else "s",
             "".join("\n  - " + ln for ln in lines) or " (Commons found no files)"), file=sys.stderr)
    return None


def attribution_line(meta):
    """A compact on-screen/credits attribution string from a fetch() meta dict (or its .json path)."""
    if isinstance(meta, str):
        meta = json.load(open(meta))
    prov = meta.get("provider") or "Wikimedia Commons"
    who = meta.get("artist") or meta.get("credit") or prov
    lic = meta.get("license") or ""
    who = re.sub(r"\s+", " ", who)[:80]
    return f"{who} · {lic} · {prov}".strip(" ·")


def duotone(in_path, out_path, shadow=(22, 20, 18), highlight=(245, 242, 234), mid=None):
    """Map an image to a two-tone ramp (shadows→`shadow`, highlights→`highlight`) so a real photo/map
    blends with a styled deck — the 'treated to match' look. Defaults map to a dark-ink→warm-paper
    ramp (cartographic/editorial). Pass a `mid` accent tone for a tri-tone warm map. Needs PIL."""
    from PIL import Image
    g = Image.open(in_path).convert("L")

    def ramp(ch):
        if mid is None:
            return [round(shadow[ch] + (highlight[ch] - shadow[ch]) * (i / 255)) for i in range(256)]
        # shadow -> mid (0..0.5) -> highlight (0.5..1) for a warmer, less flat map
        out = []
        for i in range(256):
            t = i / 255
            if t < 0.5:
                v = shadow[ch] + (mid[ch] - shadow[ch]) * (t / 0.5)
            else:
                v = mid[ch] + (highlight[ch] - mid[ch]) * ((t - 0.5) / 0.5)
            out.append(round(v))
        return out

    img = Image.merge("RGB", [g.point(ramp(ch)) for ch in range(3)])
    img.save(out_path)
    return out_path


def _hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _px(c):
    return "%sx%s" % (c["width"], c["height"]) if c.get("width") else "?"


def candidate_sheet(keep, path):
    """The relevant candidates numbered on one sheet, each with its licence, provider and size, to LOOK at before
    picking (`--pick K`): for a real person, place or event the first hit is not always the right picture."""
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    tw, th, cols = 320, 220, 4
    rows = max(1, (len(keep) + cols - 1) // cols)
    im = Image.new("RGB", (cols * tw, rows * (th + 44)), "white")
    dr = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
    except OSError:
        f = ImageFont.load_default()
    # Commons is asked for previews of the sheet's own size. The candidates' urls are the pictures as they would be
    # fetched, up to 3840 px: twelve of those a look had this address refused by the third look (2026-12-27).
    names = [c["title"] for c, _r in keep if not c.get("collection") and c.get("title")]
    try:
        small = {c["title"]: c["url"] for c in _files({"titles": "|".join(names)}, 330)} if names else {}
    except (FetchError, OSError, ValueError):
        small = {}
    limited = False                                  # one refusal that outlasted the retries: the rest are not asked for
    for k, (c, _r) in enumerate(keep):
        x, y = (k % cols) * tw, (k // cols) * (th + 44)
        try:
            if limited:
                raise ValueError("rate-limited")
            url = c["url"] if c.get("collection") else small.get(c["title"])
            if not url:
                raise ValueError("no preview address")
            t = Image.open(BytesIO(_get(url, 20, "a preview"))).convert("RGB")
            t.thumbnail((tw - 8, th - 8))
            im.paste(t, (x + (tw - t.width) // 2, y + (th - t.height) // 2))
        except FetchError as e:
            limited = e.kind == "rate-limit"
            dr.text((x + 10, y + th // 2), "(no preview: run it again)", fill="grey", font=f)
        except Exception:                           # noqa: BLE001 — a preview that will not load is said, not fatal
            dr.text((x + 10, y + th // 2), "(no preview)", fill="grey", font=f)
        size = "%sx%s" % (c["width"], c["height"]) if c.get("width") else "size on fetch"
        dr.text((x + 6, y + th + 2), "%d  %s  %s" % (k, (c.get("license") or "")[:22], size), fill="black", font=f)
        dr.text((x + 6, y + th + 22), (c.get("provider") or "Wikimedia Commons")[:40], fill="grey", font=f)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    im.save(path, quality=85)


# ── a film's pictures on record ───────────────────────────────────────────────────────────────────────────────
# Every picture a film page names must say where it came from: its own sidecar (written by fetch()), or an entry in
# <film_dir>/images_ok.json — {"<file>": {"from": "<a file with a sidecar>"}} for a crop or treatment of a sourced
# picture (its credit carries over), {"own": "<why>"} for a picture the film made (a render, a computed image),
# {"generated": "<why>"} for generated atmosphere (never a real subject). A cut-out of a real photograph also says how it
# is shown, "object" or "label" (photo_print.py). A key ending in "/" speaks for every picture in
# that folder (a film's own rendered frames: {"final/": {"own": "..."}}). The user's material (input/) and the film's
# own renders (clips/, work/, design/) need nothing.
# WHY: the MRI film showed a chest X-ray, knee and spine scans and a brain slice cropped from licensed originals in
# design/refs/; the crops in img/ carried no record, so the film's credits could not be written and nothing could say
# whether each picture was free to use (2026-11-20).
_OWN_DIRS = ("input/", "clips/", "work/", "design/")
_PIC_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".tif", ".tiff")
# any name a file can have between quotes or in a css url(): a picture named in Chinese, or with a space, was no picture to a pattern
# of ASCII letters, so its licence was never asked for (2026-12-29)
_PIC_REF = re.compile(r"""(?:['"`]|\burl\(\s*)([^'"`<>()\r\n|*?$={}]+\.(?:png|jpe?g|webp|gif|avif|tiff?))(?=['"`)\s])""", re.I)
# a folder of sourced pictures the code builds names in ('geo/years/' + y + '.png'): every picture in it counts (the
# Shenzhen film showed six Landsat years this way and its credits named one). Only a folder holding at least one
# picture's record: a film's own rendered frame sequences (media/<shot>/0001.jpg ...) are not sourced pictures.
# A template literal names it too (`broll/city/${pad(n)}.jpg`): the folder ends where the `${` starts.
_DIR_REF = re.compile(r"""['"`]([^'"`<>()\r\n|*?$={}/:][^'"`<>()\r\n|*?$={}:]*/)(?:['"`]|\$\{)""")
_CODE_REF = re.compile(r"""(?:\b(?:src|href)\s*=\s*|\bfrom\s*|\bimport\s*\(?\s*|\bfetch\s*\(\s*|@import\s+)["']([^"':]+\.(?:m?js|css|json))["']""")


def _page_sources(film_dir):
    """Every file the page's code lives in: film.html and, from there on, each local script, module, style and json that one
    of them loads, wherever it is (three films keep all their code in film/film.js, one in film.js beside the page: a list
    of folders missed them in turn); with every .js / .css at the film's top, and shots/ and lib/."""
    todo = [os.path.join(film_dir, f) for f in os.listdir(film_dir) if f == "film.html" or f.endswith((".js", ".css"))]
    for top in ("shots", "lib"):
        todo += [os.path.join(r, f) for r, _d, fs in os.walk(os.path.join(film_dir, top)) for f in fs]
    seen = set()
    while todo:
        f = os.path.normpath(todo.pop())
        if f in seen or not os.path.isfile(f) or not (f + os.sep).startswith(os.path.normpath(film_dir) + os.sep):
            continue
        seen.add(f)
        if f.endswith((".html", ".js", ".mjs", ".css")) and "node_modules" not in f:
            for ref in _CODE_REF.findall(open(f, encoding="utf-8", errors="replace").read()):
                # a module names its imports from its own folder, a fetch from the page's: whichever is there
                todo += [os.path.join(base, ref.lstrip("/")) for base in (os.path.dirname(f), film_dir)]
    return sorted(seen)


def _loaded_pictures(film_dir):
    """The pictures the page really asked for when its frames were drawn (made_from: film_frames.py's record), without a
    clip's frames (media/s07/0001.jpg, 0002.jpg ...): the code names their folder, and a sourced one counts by its record."""
    import made_from
    sets = [s for rec in (made_from.read(film_dir).get("frames") or {}).values() for s in rec.get("sets", {}).values()]
    pics = {os.path.normpath(r) for s in sets for r, st in s["files"].items() if st and r.lower().endswith(_PIC_EXT)}
    row = lambda r: re.sub(r"\d{3,}(?=\.\w+$)", "#", r)                       # noqa: E731
    many = {}
    for r in pics:
        many[row(r)] = many.get(row(r), 0) + 1
    return {r for r in pics if row(r) == r or many[row(r)] < 6}


def _scene_pictures(film_dir):
    """The pictures the film's 3D scenes load, read in the code its renders/<id>.json are drawn with. Scene code joins a
    folder, a name and '.jpg', so a picture counts when the code quotes its folder and its name (with or without the
    extension). The Costco film's two photographs were prints in a Blender scene: no page named them, the check was
    green, and the credits left them out."""
    code = set()
    for p in glob.glob(os.path.join(film_dir, "renders", "*.json")):
        try:
            d = json.load(open(p, encoding="utf-8"))
        except ValueError:
            continue                                  # render_queue names a renders file it cannot read
        script = re.search(r"(?:-P|--python)\s+(\S+)", d.get("command") or "")
        globs = d.get("code") or ([os.path.join(d.get("cwd", ""), os.path.dirname(script.group(1)), "*.py")] if script else [])
        code.update(q for g in globs for q in glob.glob(os.path.join(film_dir, g)) if q.endswith(".py"))
    quoted = {q.strip("/") for f in code for q in re.findall(r"""['"]([\w./-]+)['"]""", open(f, encoding="utf-8", errors="replace").read())}
    folders = {q for w in quoted for q in (w, os.path.dirname(w)) if q.strip(".") and ".." not in q and os.path.isdir(os.path.join(film_dir, q))}
    names = {os.path.basename(q) for q in quoted}
    return {os.path.normpath(os.path.join(q, n)) for q in folders for n in os.listdir(os.path.join(film_dir, q))
            if n.lower().endswith(_PIC_EXT) and (n in names or os.path.splitext(n)[0] in names)}


def film_pictures(film_dir):
    """The picture files a film page names by path (in the code _page_sources finds) and its 3D scenes load, as paths
    relative to the film; a folder of sourced pictures the page names ('geo/years/') counts with every picture in it —
    sourced meaning one of them has a record or an images_ok.json entry (a clip's frames, each declared {"from": <clip>}
    by broll.py conform)."""
    found, decl = _scene_pictures(film_dir), _declared(film_dir)
    found |= {r for r in _loaded_pictures(film_dir) if os.path.isfile(os.path.join(film_dir, r))}
    for f in _page_sources(film_dir):
        if not f.endswith((".html", ".js", ".mjs", ".css", ".json")) or os.path.basename(f) in ("stage3d.js", "geo.js"):
            continue
        text = open(f, encoding="utf-8", errors="replace").read()
        for m in _PIC_REF.finditer(text):
            rel = os.path.normpath(m.group(1).lstrip("./"))
            if os.path.isfile(os.path.join(film_dir, rel)):
                found.add(rel)
        for m in _DIR_REF.finditer(text):
            rel = os.path.normpath(m.group(1).lstrip("./"))
            folder = os.path.join(film_dir, rel)
            if rel == "." or rel.startswith("..") or not os.path.isdir(folder):
                continue
            pics = [n for n in os.listdir(folder) if n.lower().endswith(_PIC_EXT) and os.path.isfile(os.path.join(folder, n))]
            if any(os.path.isfile(os.path.join(folder, n + ".json")) or os.path.join(rel, n).replace(os.sep, "/") in decl
                   for n in pics):
                found.update(os.path.join(rel, n) for n in pics)
    return sorted(found)


def provenance(film_dir, rel, decl=None, seen=None):
    """(kind, sidecar meta or None, problem or None) for one picture: sourced / derived / own / generated / input / mark."""
    decl = decl if decl is not None else _declared(film_dir)
    seen = seen or set()
    if rel in seen:
        return "derived", None, "%s: its 'from' chain loops" % rel
    seen.add(rel)
    side = os.path.join(film_dir, rel + ".json")
    if os.path.isfile(side):
        try:
            meta = json.load(open(side, encoding="utf-8"))
        except ValueError:
            return "sourced", None, "%s: its record %s.json is not readable JSON" % (rel, rel)
        if isinstance(meta.get("identity"), dict) and not meta.get("license"):
            # a brand mark brand_mark.py has read (its sidecar holds what the mark spells, no licence): the product's
            # own logo shown because the film is about it, which brand_mark's own check governs. The Airbnb film's
            # official logo went red here "under None" and was hidden in input/ to pass (2026-11-25).
            return "mark", None, None
        if not _film_license_ok(meta):
            return "sourced", meta, ("%s is under %r, which a film may not carry (public domain, CC0, CC BY, CC BY-SA; the "
                                     "Mixkit Stock Video Free License on a Mixkit record)" % (rel, meta.get("license")))
        if not (meta.get("source") or meta.get("credit")):
            return "sourced", meta, "%s: its record has no source link for the credit" % rel
        return "sourced", meta, None
    d = decl.get(rel) or next((v for k, v in decl.items() if k.endswith("/") and rel.replace(os.sep, "/").startswith(k)), None)
    if isinstance(d, dict) and d.get("from"):
        src = os.path.normpath(d["from"])
        if not os.path.isfile(os.path.join(film_dir, src)):
            return "derived", None, "%s is declared from %s, which is not there" % (rel, src)
        kind, meta, prob = provenance(film_dir, src, decl, seen)
        if kind in ("own", "generated") and not prob:
            return kind, None, None
        return "derived", meta, prob and ("%s (from %s): %s" % (rel, src, prob))
    if isinstance(d, dict) and (d.get("own") or d.get("generated")):
        return ("own" if d.get("own") else "generated"), None, None
    if rel.replace(os.sep, "/").startswith(_OWN_DIRS):
        return "input" if rel.startswith("input") else "own", None, None
    return None, None, ("%s has no record: fetch it with imagefetch.py (a sidecar is written), or declare it in "
                        "images_ok.json ({\"from\": <sourced file>} | {\"own\": why} | {\"generated\": why})" % rel)


def _declared(film_dir):
    p = os.path.join(film_dir, "images_ok.json")
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}


def check_film(film_dir):
    """[problem] for every picture the film page names or a 3D scene loads."""
    decl = _declared(film_dir)
    return [prob for rel in film_pictures(film_dir) for _k, _m, prob in [provenance(film_dir, rel, decl)] if prob]


def credit_line(meta):
    """The film's credit line for one record (a picture's sidecar here, an asset's from asset_fetch.py)."""
    title = re.sub(r"(?i)^file:", "", meta.get("title") or "")
    line = meta.get("credit_line") or "%s — %s. %s" % (title, attribution_line(meta), meta.get("source") or "")
    if meta.get("license_url") and meta["license_url"] not in line:
        line += " Licence: %s" % meta["license_url"]
    return line


def credit_lines(film_dir):
    """One attribution line per sourced picture the film shows (a crop's credit is its original's), each once."""
    decl, out, seen = _declared(film_dir), [], set()
    for rel in film_pictures(film_dir):
        _k, meta, prob = provenance(film_dir, rel, decl)
        if meta and not prob and meta.get("source") not in seen:
            seen.add(meta.get("source"))
            out.append(credit_line(meta))
    return out


def main():
    if len(sys.argv) == 3 and sys.argv[1] in ("--check", "--credits"):
        d = os.path.abspath(sys.argv[2])
        if not os.path.isdir(d):
            print("imagefetch: %s is not a folder" % d, file=sys.stderr)
            raise SystemExit(2)
        if sys.argv[1] == "--credits":
            print("\n".join(credit_lines(d)))
            return
        bad, n = check_film(d), len(film_pictures(d))
        for b in bad:
            print("PICTURE  " + b)
        print("[imagefetch] %s  %d picture(s) the film names, %d without a usable record" % ("OK" if not bad else "RED", n, len(bad)))
        raise SystemExit(1 if bad else 0)
    import argparse
    ap = argparse.ArgumentParser(description="Fetch a real license-clean Commons image (documentary tier).")
    ap.add_argument("query", help="what the picture shows; or one exact file, \"File:<its name on Commons>\"")
    ap.add_argument("out", help="the file to write; with --candidates, - lists them in words and downloads nothing")
    ap.add_argument("--width", type=int, default=None, help="the width to ask Commons for (default %d)" % DEFAULT_WIDTH)
    ap.add_argument("--prefer", default=None, help="rank candidates whose title contains this first (e.g. map)")
    ap.add_argument("--min-width", type=int, default=800,
                    help="refuse a raster narrower than this at its ORIGINAL resolution (default 800)")
    ap.add_argument("--require", nargs="+", default=None, metavar="TERM",
                    help="the terms the file's record must attest (default: every key term of the query) — "
                         "for a query whose qualifiers a picture's record need not repeat")
    ap.add_argument("--duotone", nargs=2, metavar=("SHADOW", "HIGHLIGHT"), default=None,
                    help="hex shadow + highlight, e.g. --duotone '#161412' '#f5f2ea'")
    ap.add_argument("--source", choices=("commons", "nasa"), default="commons",
                    help="Wikimedia Commons (default) or the NASA Image and Video Library")
    ap.add_argument("--candidates", type=int, default=None, metavar="N",
                    help="list up to N relevant candidates and draw them on <out>.candidates.jpg; fetch nothing")
    ap.add_argument("--pick", type=int, default=None, metavar="K",
                    help="fetch the K-th relevant candidate of that list instead of the first")
    a = ap.parse_args()
    if a.out == "-" and not a.candidates:
        ap.error("- goes with --candidates N")
    if a.candidates:
        try:
            _req, keep, refused, _near = ranked(a.query, a.width, a.prefer, a.min_width, True, a.require, a.source)
        except FetchError as e:
            print(f"[imagefetch] FAILED, no answer ({e.kind}) for: {a.query}\n             {e}", file=sys.stderr)
            raise SystemExit(2)
        keep = keep[:a.candidates]
        for k, (c, r) in enumerate(keep):
            if a.out == "-":                         # whole names: one of them is what `File:<name>` fetches
                print("%3d  %-16s %-10s %-12s %s" % (k, (c.get("license") or "")[:16], _px(c), (c.get("date") or "")[:12], c["title"]))
                continue
            print("%3d  %-24s %s — %s  [%s]" % (k, (c.get("license") or "")[:24], re.sub(r"(?i)^file:", "", c["title"] or "")[:60],
                                                (c.get("artist") or "")[:30], r["why"][:60]))
        if a.out == "-":
            other = [c for c, why in refused if why.startswith("off-subject")]
            for c in other:
                print("  ?  %-16s %-10s %-12s %s" % ((c.get("license") or "")[:16], _px(c), (c.get("date") or "")[:12], c["title"]))
            print("[imagefetch] %d whose record names the subject%s, %d refused (licence, size); fetch one by name: imagefetch.py "
                  "\"File:...\" <out>" % (len(keep), ", %d (?) whose record does not say all of it" % len(other) if other else "",
                                         len(refused) - len(other)))
            raise SystemExit(0 if keep or other else 1)
        if keep:
            sheet = os.path.splitext(a.out)[0] + ".candidates.jpg"
            candidate_sheet(keep, sheet)
            print(f"[imagefetch] {len(keep)} relevant candidate(s), {len(refused)} refused; look at {sheet}, then: --pick K")
        raise SystemExit(0 if keep else 1)
    try:
        meta = fetch(a.query, a.out, width=a.width, prefer=a.prefer, min_width=a.min_width, require=a.require,
                     source=a.source, pick=a.pick)
    except FetchError as e:
        # exit 2, not 1: the search never ran to an answer, so nothing may be concluded about the subject
        print(f"[imagefetch] FAILED, no answer from {a.source} ({e.kind}) for: {a.query}\n             {e}",
              file=sys.stderr)
        raise SystemExit(2)
    if not meta:
        # the refused candidates and why were printed to stderr by fetch()
        print(f"[imagefetch] no relevant, license-clean image found for: {a.query}")
        raise SystemExit(1)
    if a.duotone:
        duotone(a.out, a.out, shadow=_hex_rgb(a.duotone[0]), highlight=_hex_rgb(a.duotone[1]))
    print(f"[imagefetch] {a.out}  <-  {meta['title']}  [{meta['license']}]")
    print(f"             {attribution_line(meta)}")
    print("             relevance: " + ", ".join("%s<-%s" % kv for kv in meta["relevance"]["where"].items()))
    if meta.get("restrictions"):
        print("  NOTE      the file page restricts its use: %s (personality rights / trademarks are not cleared by the "
              "licence — check before showing it)" % meta["restrictions"])


if __name__ == "__main__":
    main()
