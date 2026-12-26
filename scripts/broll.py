"""B-ROLL — real moving footage for the context shots between designed ones (a city, an office at work, hands on a
keyboard, a factory floor), fetched with its licence record and conformed into frames a seek-pure page draws.

    python3 scripts/broll.py fetch --kind generic "<scene, lower case>" broll/<name>.mp4 [--candidates N | --pick K]
                                   [--size 1920x1080] [--film-fps 30]
    python3 scripts/broll.py fetch --kind specific "<named subject>" broll/<name>.webm [--candidates N | --pick K]
    python3 scripts/broll.py add <film_dir> <the user's own clip>...
    python3 scripts/broll.py conform <film_dir> broll/<name>.mp4 [--from S] [--dur D] [--size WxH] [--grade JSON]

WHY. An explainer needs establishing footage, and the skill had real stills (imagefetch: Commons / NASA), generated
atmosphere (imagegen) and 2.5D photo motion (photo_depth), but no real MOVING picture of a generic scene. The routing
rule (the user's, 2026-12-10) decides the source by what the picture stands for:
  --kind specific  a real named place, person or event ("Shenzhen in 1980", "Apollo 11"): real sources only — Commons
                   video here, Commons / NASA stills through imagefetch.py. Never a stock clip standing in for it.
  --kind generic   a scene that stands for a kind of thing: Mixkit stock video (no key, no account; it replaced
                   Pexels, which paused issuing new API keys, 2026-12). When nothing fits, the fallback is a
                   generated still moved by its depth (imagegen + photo_depth), declared {"generated": why} — never
                   a fact. A generic query is written in lower case: a capital or a year names a specific subject
                   (a place, a brand, a person, a time), and that is refused here, not quietly searched.
B-roll is an accent between designed shots, never the film's spine; it is conformed to the frame without being
magnified past its own pixels and graded with the film's one grade (the stage's `st.finish` grade, same formula).

MIXKIT SEARCH. Mixkit has no query search (`?q=` returns the landing page); its listings are slugs,
mixkit.co/free-stock-video/<slug>/ (a tag, else a redirect to /discover/<slug>/ that matches the words; an unknown
one answers 200 with no items), 24 cards each. So the query is asked as slugs, the whole query hyphenated first, then
shorter runs of its key terms down to single words, until enough cards are in (at most 6 listings); the cards are
ranked by how many of the query's key terms their title + description attest. Each examined card's own page gives
its licence and the files it has (720p / 1080p / 2160p), and ffprobe reads the smallest file that could fill the
frame over the network (size, fps, length, bytes) without downloading it. An older item's file is
assets.mixkit.co/videos/<id>/<id>-<n>.mp4; a newer one's (ids past ~100000 seen 2026-12-10) is an opaque URL that
only its download panel names, so that panel is asked only when the usual URL cannot be read.

MIXKIT TERMS (read 2026-12-10). A clip is used only under the "Mixkit Stock Video Free License"
(mixkit.co/license/#videoFree): "can be used in your commercial and non-commercial projects, for free … download,
copy, modify, distribute, publicly perform and broadcast"; "Attribution is not required, however, we would appreciate
it if you credit Mixkit". Some clips carry the "Mixkit Restricted License" instead — "personal projects only", never
"in a film", a monetized YouTube video or an ad — which only the clip's own page says (data-license="videoRestricted"):
such a clip is refused. The User Terms (mixkit.co/terms) limit: no selling copies "without first altering them" and
no making an Item available "on a stock or inventory basis" (no standalone redistribution); a component "(such as a
trade mark or brand) may be sourced from a third party" and "may not have been cleared for use by you"; no "scripts or
bots to mass download Items" — hence a few listings, one page per examined card and one download. Every record
carries the title, the Mixkit id and page, the contributor and the licence link, its credit line names them
(attribution is optional, appreciated), and the limits travel in the record (printed as a NOTE, like Commons'). A
card whose title or description names a place or brand (a capitalised word past a sentence's first — a heuristic:
"Kyoto busy street" and Title Case titles escape it) is ranked last and flagged on the sheet: a generic scene must
not stand in for a different named place.

THE USER'S OWN CLIPS (2026-12-26). `add` copies each into broll/, declares it theirs in images_ok.json ({"own": ...}: no
licence, no credit line), draws a sheet of its frames to LOOK at, and says its size, fps, length and whether it has sound.
A phone's clip is read as it was held (stored sideways with a turn), at an even fps (a phone's varies), and an HDR one
(an iPhone's default: HLG in BT.2020) is brought to the page's colours; written as it is, its picture is grey and dull.

THE PAGE. `conform` extracts the clip at its NATIVE fps into <clip stem>/0001.jpg ... and declares each frame
{"from": <clip>} in images_ok.json, so film_qc "images" holds the frames to the clip's record and film_deliver credits
it once. The page draws frame floor((t - t0) * fps) + 1 and its seek waits for the decode (director-toolbox, B-roll).

EXIT 0 done · 1 nothing usable was found (the refusals are printed) · 2 a failed request or a refusal.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import imagefetch as F  # noqa: E402

MIXKIT_HOME = "https://mixkit.co"
MIXKIT_LIST = MIXKIT_HOME + "/free-stock-video/%s/"
MIXKIT_FILE = "https://assets.mixkit.co/videos/%s/%s-%d.mp4"
MIXKIT_PANEL = MIXKIT_HOME + "/free-stock-video/download/%s/?context=sidebar&type=%dp"
MIXKIT_THUMB = "https://assets.mixkit.co/videos/%s/%s-thumb-360-%d.jpg"
MIXKIT_LICENSE = "Mixkit Stock Video Free License"
MIXKIT_LICENSE_URL = "https://mixkit.co/license/#videoFree"
MIXKIT_RESTRICTIONS = ("Mixkit User Terms (read 2026-12-10, mixkit.co/terms): no selling or redistributing the clip "
                       "unaltered or on a stock basis; a trade mark or brand in it may belong to a third party and is "
                       "not cleared by the licence")
_MAX_LISTINGS = 6                                   # listing pages asked per search (the terms forbid mass scraping)
_UA = "topic-to-video-skill/1.0 (github.com/addsumtech/topic-to-video; b-roll)"
DEFAULT_SIZE = (1920, 1080)


class BrollError(RuntimeError):
    """A request that failed (the rate limit, a server, the network) — never a finding about what footage exists.
    `kind` is 'rate-limit', 'server', 'network' or 'error'."""

    def __init__(self, message, kind="error"):
        super().__init__(message)
        self.kind = kind


def _get_html(url, what, timeout=30):
    """One Mixkit page GET (redirects followed: a non-tag slug moves to /discover/). No retry: a refusal is said."""
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise BrollError("%s failed: HTTP %d%s. This is a failed request, NOT a finding that no footage exists; run it "
                         "again%s." % (what, e.code, " (rate limited)" if e.code == 429 else "",
                                       " in a few minutes" if e.code == 429 else ""),
                         "rate-limit" if e.code == 429 else "server" if e.code >= 500 else "error")
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, ValueError) as e:
        raise BrollError("%s did not complete (%s). This is a failed request, NOT a finding that no footage exists; "
                         "run it again." % (what, type(e).__name__), "network")


# ── candidates ──────────────────────────────────────────────────────────────────────────────────────────────
def _cadence_fits(fps, film_fps):
    """True when floor(t * fps) gives the film evenly spaced source frames: fps a whole multiple of the film's
    (30 or 60 on a 30 fps film; 29.97 counts as 30). 24/25 fps on 30 repeats a frame every 4th/5th film frame."""
    if not fps:
        return False
    r = fps / film_fps
    return r >= 0.99 and abs(r - round(r)) < 0.01


def query_slugs(query):
    """The Mixkit listing slugs a query is asked as, in order: the whole query hyphenated ('city-at-night'), then
    runs of its key terms from one shorter than all of them down to single words ('city-night', 'city', 'night')."""
    terms = F.key_terms(query)[0]
    slugs = ["-".join(re.findall(r"[a-z0-9]+", F._fold(query)))]
    for n in range(len(terms), 0, -1):
        slugs += ["-".join(terms[i:i + n]) for i in range(len(terms) - n + 1)]
    return [s for k, s in enumerate(slugs) if s and s not in slugs[:k]]


def parse_listing(html):
    """The cards of a Mixkit listing page: [{id, title, description, page}]. Two card layouts were seen (2026-12-10:
    one with title and description spans, one with only the overlay link and a title under the card), so a card is
    read from what both have — its id, the thumbnail's alt sentence, the overlay link — and the rest when present."""
    marks = list(re.finditer(r'data-item-grid--video-player-item-id-value="(\d+)"', html))
    cards, seen = [], set()
    for k, m in enumerate(marks):
        vid = m.group(1)
        chunk = html[m.end(): marks[k + 1].start() if k + 1 < len(marks) else len(html)]
        alt = re.search(r'<img\b[^>]*\balt="([^"]*)"', chunk)
        link = re.search(r'<a\b([^>]*item-grid-video-player__overlay-link[^>]*)>(.*?)</a>', chunk, re.S)
        desc = re.search(r'item-grid-video-player__overlay-video-description">(.*?)</span>', chunk, re.S)
        alt = F._strip_html(alt.group(1)) if alt else ""
        title = F._strip_html(link.group(2)) if link else alt.rstrip(".")
        if vid in seen or not title:
            continue
        seen.add(vid)
        href = re.search(r'href="([^"]+)"', link.group(1)) if link else None
        page = (MIXKIT_HOME + href.group(1)) if href else MIXKIT_LIST % (
            "%s-%s" % ("-".join(re.findall(r"[a-z0-9]+", F._fold(title))), vid))   # any slug + the id redirects
        cards.append({"id": vid, "title": title, "description": F._strip_html(desc.group(1)) if desc else alt,
                      "page": page})
    return cards


def named_words(*texts):
    """Capitalised words past each sentence's first ('Pedestrian walk in Tokyo' -> ['Tokyo']): a card that may show a
    specific place or brand. A heuristic: a sentence that STARTS with the name ('Kyoto busy street') escapes it, and
    a Title Case sentence (every word past the first longer than 3 letters capitalised, at least two: 'Vintage
    Telephone Booth on a Rainy Night', as newer cards are titled) says nothing by its capitals and is skipped — so
    'Walk in New York City' escapes too. The contact sheet prints every title: look."""
    out = []
    for text in texts:
        for sent in re.split(r"(?<=[.!?])\s+", text or ""):
            words = re.findall(r"[^\W\d_][\w'’-]*", sent)[1:]
            caps = [w for w in words if w != "I" and any(ch.isupper() for ch in w)]
            long_ = [w for w in words if len(w) > 3]
            if len(long_) >= 2 and all(w in caps for w in long_):
                continue
            out += [w for w in caps if w not in out]
    return out


def _judge_mixkit(c, W, H):
    """(c, None) with the file it would download, or (c, why refused). The card's own page gives its licence and the
    files it has; ffprobe reads the smallest that could fill W x H over the network (no download)."""
    page = _get_html(c["source"], "the Mixkit page of #%s" % c["id"])
    lic = set(re.findall(r'data-license="(\w+)"', page))
    if lic != {"videoFree"}:
        return c, ("Mixkit Restricted License: personal projects only, never in a film, a monetized video or an ad"
                   if "videoRestricted" in lic else "no Mixkit Stock Video Free License on its page (%s)" % sorted(lic))
    who = re.search(r'contributor-link"[^>]*href="/@([^/"]+)/?"', page)
    if who:
        c.update(artist=who.group(1), author_url="%s/@%s/" % (MIXKIT_HOME, who.group(1)))
    tried = []
    for n in sorted({int(x) for x in re.findall(r'type=(\d+)p"', page)}):
        if n < min(W, H):                     # its short side is under the frame's: it cannot fill it unmagnified
            tried.append("%dp too small" % n)
            continue
        url = MIXKIT_FILE % (c["id"], c["id"], n)
        got = _ffprobe(url, timeout=60)
        if not got:                           # a newer item: its download panel names the file's opaque URL
            try:
                named = re.search(r'modal-url-value="(https://[^"]+)"', _get_html(
                    MIXKIT_PANEL % (c["id"], n), "the Mixkit download panel of #%s %dp" % (c["id"], n)))
            except BrollError as e:
                tried.append("%dp: %s" % (n, str(e).split(". ")[0]))
                continue
            if named and named.group(1) != url:
                url = named.group(1)
                got = _ffprobe(url, timeout=60)
        if not got:
            tried.append("%dp unreadable" % n)
            continue
        w, h, fps, dur, _cs, size = got
        if w >= W and h >= H:
            c.update(file_url=url, width=w, height=h, fps=fps, duration=round(dur, 1), bytes=size)
            return c, None
        tried.append("%dp is %dx%d" % (n, w, h))
    return c, "no file fills %dx%d without magnifying it (%s)" % (W, H, ", ".join(tried) or "no files listed")


def search_mixkit(query, W, H, film_fps=30, per_page=15):
    """(kept, refused) Mixkit candidates for a generic scene: the `per_page` best-matching cards are examined, and the
    kept ones ordered (names no place, cadence fits, relevance). A kept one carries the file it would download."""
    terms = F.key_terms(query)[0]
    cards, seen, asked = [], set(), 0
    for slug in query_slugs(query):
        if len(cards) >= per_page or asked >= _MAX_LISTINGS:
            break
        asked += 1
        for card in parse_listing(_get_html(MIXKIT_LIST % slug, "the Mixkit listing %r" % slug)):
            if card["id"] not in seen:
                seen.add(card["id"])
                card["slug"] = slug
                cards.append(card)
    for card in cards:
        text = F._fold(card["title"] + " " + card["description"])
        card["hits"] = [t for t in terms if F._attested(t, text)]
    cards.sort(key=lambda card: -len(card["hits"]))          # stable: listing order within a score
    todo = []
    for k, card in enumerate(cards[:per_page]):
        vid = card["id"]
        todo.append({"id": vid, "title": card["title"], "description": card["description"], "source": card["page"],
                     "artist": "", "author_url": "", "provider": "Mixkit", "license": MIXKIT_LICENSE,
                     "license_url": MIXKIT_LICENSE_URL, "restrictions": MIXKIT_RESTRICTIONS,
                     "attribution_required": "no (Mixkit appreciates a credit where reasonably possible)",
                     "credit": "Mixkit", "rank": k, "names": named_words(card["title"], card["description"]),
                     "previews": [MIXKIT_THUMB % (vid, vid, 0), MIXKIT_THUMB % (vid, vid, 2)],
                     "relevance": {"terms": terms, "attested": card["hits"], "slug": card["slug"], "rank": k,
                                   "judged": "by eye on the contact sheet"}})
    with ThreadPoolExecutor(max_workers=4) as pool:
        judged = list(pool.map(lambda c: _judge_mixkit(c, W, H), todo))
    kept = [c for c, why in judged if why is None]
    refused = [(c, why) for c, why in judged if why is not None]
    kept.sort(key=lambda c: (bool(c["names"]), not _cadence_fits(c.get("fps"), film_fps), c["rank"]))
    return kept, refused


def search_commons_video(query, W, H):
    """(kept, refused) Wikimedia Commons VIDEO candidates for a real named subject, judged like imagefetch's stills:
    a free licence and every key term of the query attested by the file's own record. CirrusSearch's
    `filetype:video filew:>W fileh:>H` asks only for videos at least that big (mediawiki Help:CirrusSearch)."""
    req, fmt = F.key_terms(query)
    d = F._http_json({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                      "gsrsearch": "filetype:video filew:>%d fileh:>%d %s" % (W - 1, H - 1, query), "gsrlimit": 20,
                      "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 640,
                      "iiextmetadatamultilang": 1})
    kept, refused = [], []
    pages = ((d.get("query") or {}).get("pages") or {}).values()
    for p in sorted(pages, key=lambda p: p.get("index", 1 << 30)):
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime") or ""
        if not (mime.startswith("video/") or mime == "application/ogg") or not ii.get("url"):
            continue
        em = ii.get("extmetadata") or {}
        c = {"title": p.get("title"), "file_url": ii["url"], "previews": [ii["thumburl"]] if ii.get("thumburl") else [],
             "license": F._strip_html(F._em(em, "LicenseShortName")), "license_url": F._strip_html(F._em(em, "LicenseUrl")),
             "attribution_required": F._strip_html(F._em(em, "AttributionRequired")),
             "restrictions": F._strip_html(F._em(em, "Restrictions")), "artist": F._artist(F._em(em, "Artist")),
             "credit": F._strip_html(F._em(em, "Credit")), "object_name": F._strip_html(F._em(em, "ObjectName", every=True)),
             "description": F._strip_html(F._em(em, "ImageDescription", every=True)),
             "categories": F._strip_html(F._em(em, "Categories")), "rank": p.get("index"),
             "source": ii.get("descriptionurl"), "provider": "Wikimedia Commons",
             "width": ii.get("width"), "height": ii.get("height"), "duration": ii.get("duration"), "fps": None}
        if not F._license_ok(c["license"]):
            refused.append((c, "licence %r is not free/attributable" % c["license"]))
            continue
        if (c["width"] or 0) < W or (c["height"] or 0) < H:
            refused.append((c, "%sx%s, under the %dx%d frame" % (c["width"], c["height"], W, H)))
            continue
        r = F.relevance(c, req, fmt)
        if not r["ok"]:
            refused.append((c, "off-subject: " + r["why"]))
            continue
        c["relevance"] = {"terms": req, "where": r["where"], "tier": r["tier"]}
        kept.append(c)
    kept.sort(key=lambda c: (c["relevance"]["tier"], c["rank"] if c["rank"] is not None else 1 << 30))
    return kept, refused


def check_query(kind, query):
    """Refuse a generic query that names a specific subject. A capital letter or a year is how a query names a place,
    a person, a brand or a time ("Tokyo street", "iPhone on a desk", "1980s office"): a stock clip would stand in for
    it, which the routing rule forbids. Returns None or the refusal."""
    if kind != "generic":
        return None
    named = [w for w in re.findall(r"\w+", query) if any(ch.isupper() for ch in w) or re.fullmatch(r"(?:1[89]|20)\d\ds?", w)]
    if named:
        return ("%r names a specific subject (%s): a real place, person, brand, event or time gets real sources only — "
                "`broll.py fetch --kind specific` (Commons video) or imagefetch.py (Commons / NASA stills). If it IS a "
                "generic scene, write the query in lower case without a year." % (query, ", ".join(named)))
    return None


def candidates(kind, query, W, H, film_fps=30, per_page=15):
    """(kept, refused) for either kind. Raises BrollError for a failed request, ValueError for a refused query (a
    query of only format words names no scene)."""
    why = check_query(kind, query)
    if why:
        raise ValueError(why)
    if kind == "generic":
        return search_mixkit(query, W, H, film_fps, per_page)
    try:
        return search_commons_video(query, W, H)
    except F.FetchError as e:
        raise BrollError(str(e), e.kind) from e


# ── the file ────────────────────────────────────────────────────────────────────────────────────────────────
def _ffprobe(src, timeout=None):
    """(width, height, fps, duration, colour matrix or None, bytes or None) of a video's first video stream — a path,
    or a URL ffprobe reads over the network (its header only, not the file)."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-user_agent", _UA, "-select_streams", "v:0", "-show_entries",
                              "stream=width,height,avg_frame_rate,color_space:stream_side_data=rotation:format=duration,size",
                              "-of", "json", src],
                             capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        return None
    try:
        d = json.loads(out or "{}")
        s = d["streams"][0]
        num, den = (s.get("avg_frame_rate") or "0/1").split("/")
        fps = float(num) / float(den) if float(den) else 0.0
        cs = s.get("color_space")
        fmt = d.get("format") or {}
        w, h = int(s["width"]), int(s["height"])
        if any(abs(int(x.get("rotation") or 0)) % 180 == 90 for x in s.get("side_data_list") or []):
            w, h = h, w                 # stored sideways, shown upright (a phone held upright); ffmpeg turns it as it reads
        return w, h, round(fps, 3), float(fmt.get("duration") or 0), \
            (cs if cs and cs != "unknown" else None), (int(fmt["size"]) if fmt.get("size") else None)
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def probe(path):
    """(width, height, fps, duration, colour matrix or None) of a video file's first video stream, from ffprobe."""
    got = _ffprobe(path)
    return got[:5] if got else None


def _download(url, out_path, timeout=120):
    """Stream `url` to out_path (via a .part file, so a broken download never sits there as the clip)."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    part = out_path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except urllib.error.HTTPError:
        if os.path.exists(part):
            os.remove(part)
        raise
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as e:
        if os.path.exists(part):
            os.remove(part)
        raise BrollError("downloading %s did not complete (%s): a failed request, not a bad clip; run it again"
                         % (url.split("?")[0], type(e).__name__), "network")
    os.replace(part, out_path)


def record(c, query, kind, probed):
    """The clip's record, in imagefetch's sidecar shape (title, license, artist, credit, source, provider, licence URL,
    restrictions, relevance, pixel_width) plus what a clip has: its height, fps, duration, the videographer's page."""
    w, h, fps, dur, _cs = probed
    meta = {"title": c["title"], "license": c["license"], "artist": c["artist"], "credit": c.get("credit") or "",
            "source": c["source"], "query": query, "kind": kind,
            "license_url": c.get("license_url") or "", "attribution_required": c.get("attribution_required") or "",
            "restrictions": c.get("restrictions") or "", "provider": c["provider"],
            "relevance": c["relevance"], "pixel_width": w, "pixel_height": h, "fps": fps, "duration": round(dur, 3)}
    if c["provider"] == "Mixkit":
        meta.update(mixkit_id=c["id"], author_url=c.get("author_url") or "", file_url=c["file_url"])
        if c.get("names"):
            meta["names"] = c["names"]
        meta["credit_line"] = "Video: %s%s (Mixkit #%s) — %s. %s: %s" % (
            c["title"], " by %s" % c["artist"] if c.get("artist") else "", c["id"], c["source"],
            MIXKIT_LICENSE, MIXKIT_LICENSE_URL)
    return meta


def fetch(kind, query, out_path, W, H, film_fps=30, pick=None, why=None):
    """Download the best candidate (or the `pick`-th) to out_path and write `out_path + '.json'`. Returns the record,
    or None when the search ANSWERED and nothing in it was usable (each refusal printed and added to `why`). The
    downloaded file is measured: a file smaller than the frame or unreadable is removed and the next one tried."""
    kept, refused = candidates(kind, query, W, H, film_fps, per_page=15)
    if pick is not None:
        if not 0 <= pick < len(kept):
            raise ValueError("--pick %d: %d usable candidate(s) for %r (list them with --candidates)" % (pick, len(kept), query))
        kept = [kept[pick]]
    for c in kept:
        try:
            _download(c["file_url"], out_path)
        except urllib.error.HTTPError as e:
            refused.append((c, "download failed: HTTP %d" % e.code))
            continue
        got = probe(out_path)
        if not got:
            refused.append((c, "the downloaded file is not a readable video"))
            os.remove(out_path)
            continue
        if got[0] < W or got[1] < H:
            refused.append((c, "the downloaded file is %dx%d, under the %dx%d frame" % (got[0], got[1], W, H)))
            os.remove(out_path)
            continue
        meta = record(c, query, kind, got)
        with open(out_path + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)
        return meta
    lines = ["%s — %s" % (c.get("title"), r) for c, r in refused]
    if kind == "generic":
        lines.append("hint: rephrase the scene, or fall back to a generated still moved by its depth (imagegen.py "
                     "--prompt + photo_depth.py), declared {\"generated\": why} in images_ok.json — atmosphere, never a fact")
    else:
        lines.append("hint: a real subject with no usable video is shown in stills: imagefetch.py (Commons / NASA) "
                     "+ photo_depth.py for motion — never a stock or generated stand-in")
    if why is not None:
        why.extend(lines)
    print("[broll] nothing usable for %r (%s). %d candidate(s) refused:%s"
          % (query, kind, len(refused), "".join("\n  - " + ln for ln in lines)), file=sys.stderr)
    return None


def candidate_sheet(kept, path):
    """The usable candidates numbered on one sheet, each as two preview frames (Mixkit's thumbnails 0 and 2: early in
    the clip, seconds apart; Commons' one thumbnail), with size, fps, length, file size and title — to LOOK at before
    `--pick K` (identifiable people, a brand, the wrong place); a card whose words name a place or brand says so in
    red. Mixkit's credit on top."""
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    tw, th, cols = 300, 169, 2
    cell_w, cell_h = 2 * tw + 12, th + 48
    top = 30
    rows = max(1, (len(kept) + cols - 1) // cols)
    im = Image.new("RGB", (cols * cell_w, top + rows * cell_h), "white")
    dr = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 14)
    except OSError:
        f = ImageFont.load_default()
    if any(c["provider"] == "Mixkit" for c in kept):
        dr.text((8, 8), "Videos from Mixkit — mixkit.co (%s)" % MIXKIT_LICENSE, fill="black", font=f)
    for k, c in enumerate(kept):
        x, y = (k % cols) * cell_w, top + (k // cols) * cell_h
        for j, url in enumerate(c.get("previews")[:2] or [None]):
            try:
                t = Image.open(BytesIO(F._get(url, 20, "a preview"))).convert("RGB")
                t.thumbnail((tw - 4, th - 4))
                im.paste(t, (x + j * tw + (tw - t.width) // 2, y + (th - t.height) // 2))
            except Exception:                       # noqa: BLE001 — a preview that will not load is said, not fatal
                dr.text((x + j * tw + 10, y + th // 2), "(no preview)", fill="grey", font=f)
        fps = ("%g fps" % c["fps"]) if c.get("fps") else "fps on fetch"
        mb = ("  %.0f MB" % (c["bytes"] / 1e6)) if c.get("bytes") else ""
        dr.text((x + 6, y + th + 4), "%d  %sx%s  %s  %ss%s" % (k, c.get("width"), c.get("height"), fps, c.get("duration"),
                                                              mb), fill="black", font=f)
        if c.get("names"):
            dr.text((x + 6, y + th + 24), ("NOTE names %s: %s" % (", ".join(c["names"]), c["title"]))[:80], fill="red", font=f)
        else:
            dr.text((x + 6, y + th + 24), ("%s · %s" % (c.get("title") or "", c.get("artist") or ""))[:80], fill="grey", font=f)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path, quality=85)


# ── the user's own clips ─────────────────────────────────────────────────────────────────────────────────────
OWN = "the user's own footage"


def _stream(path):
    """{transfer, variable, sound} of a clip: its transfer curve, whether its frame rate varies, whether it has sound."""
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                   "stream=codec_type,color_transfer,r_frame_rate,avg_frame_rate", "-of", "json", path],
                                  capture_output=True, text=True).stdout or "{}")
    v = next((s for s in d.get("streams") or [] if s.get("codec_type") == "video"), {})

    def rate(k):
        a, b = (v.get(k) or "0/1").split("/")
        return float(a) / float(b) if float(b) else 0.0
    r, avg = rate("r_frame_rate"), rate("avg_frame_rate")
    return {"transfer": v.get("color_transfer"), "variable": bool(avg) and abs(r - avg) > 0.01 * avg,
            "sound": any(s.get("codec_type") == "audio" for s in d.get("streams") or [])}


def _hdr_lut(transfer, n=33):
    """The path of a .cube that takes an HDR signal (HLG or PQ, BT.2020, 0-1) to the page's sRGB, or None for a clip that
    is not HDR. BT.2100's curves to display light (HLG on its 1000-nit reference display), BT.2408's reference white of
    203 nits as 1, BT.2020 to BT.709 primaries, and light over 0.75 rolled off toward white by the brightest channel, so a
    highlight keeps its hue. ffmpeg's own way (zscale) is missing from many builds; lut3d is in all of them."""
    if transfer not in ("arib-std-b67", "smpte2084"):
        return None
    import tempfile
    import numpy as np
    path = os.path.join(tempfile.gettempdir(), "ttv_%s_srgb_%d.cube" % (transfer, n))
    if os.path.isfile(path):
        return path
    g = np.linspace(0, 1, n)
    e = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)[:, ::-1]        # a .cube counts red fastest
    if transfer == "arib-std-b67":
        a, b, c = 0.17883277, 0.28466892, 0.55991073
        s = np.where(e <= 0.5, e * e / 3, (np.exp((e - c) / a) + b) / 12)
        nits = 1000 * s * np.maximum(s @ [0.2627, 0.6780, 0.0593], 1e-9)[:, None] ** 0.2
    else:
        m1, m2, c1, c2, c3 = 0.1593017578125, 78.84375, 0.8359375, 18.8515625, 18.6875
        p = e ** (1 / m2)
        nits = 10000 * (np.maximum(p - c1, 0) / (c2 - c3 * p)) ** (1 / m1)
    x = np.maximum(nits / 203 @ np.array([[1.6605, -0.5876, -0.0728], [-0.1246, 1.1329, -0.0083], [-0.0182, -0.1006, 1.1187]]).T, 0)
    k, top = 0.75, np.maximum(x.max(1, keepdims=True), 1e-9)
    x = x * np.where(top > k, (k + (1 - k) * (1 - np.exp(-(top - k) / (1 - k)))) / top, 1)
    y = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - 0.055)
    with open(path + ".part", "w") as f:
        f.write("LUT_3D_SIZE %d\n" % n + "".join("%.6f %.6f %.6f\n" % tuple(v) for v in np.clip(y, 0, 1)))
    os.replace(path + ".part", path)
    return path


def _to_page(path, W, H, crop=True):
    """The ffmpeg filters that bring a clip's frames to the page's colours, scaled to cover W x H and centre-cropped
    (`crop` False: scaled to fit inside it)."""
    cs, h, lut = probe(path)[4], probe(path)[1], _hdr_lut(_stream(path)["transfer"])
    # an untagged HD file is BT.709 by convention (as a browser reads it); ffmpeg would assume BT.601
    matrix = "auto" if cs else ("bt709" if h >= 720 else "bt601")
    vf = ["scale=%d:%d:force_original_aspect_ratio=%s:flags=lanczos:in_color_matrix=%s"
          % (W, H, "increase" if crop else "decrease", matrix)] + (["crop=%d:%d" % (W, H)] if crop else [])
    return vf + (["format=gbrp10", "lut3d=file='%s':interp=tetrahedral" % lut] if lut else []) + ["format=rgb24"]


def _own_sheet(path, length, out, n=8, w=480):
    """`n` frames spread over the clip, each with its time, on one sheet."""
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    vf, cells = _to_page(path, w, w, crop=False), []
    for i in range(n):
        t = length * (i + 0.5) / n
        png = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", path, "-frames:v", "1", "-vf", ",".join(vf),
                              "-c:v", "png", "-f", "image2pipe", "-"], capture_output=True).stdout
        if png:
            cells.append((t, Image.open(BytesIO(png)).convert("RGB")))
    if not cells:
        raise ValueError("%s is not a readable video" % path)
    cw, ch, cols = cells[0][1].width, cells[0][1].height + 24, 4
    im = Image.new("RGB", (cols * (cw + 8), -(-len(cells) // cols) * (ch + 8)), "white")
    dr = ImageDraw.Draw(im)
    font = ImageFont.load_default(18)
    for k, (t, c) in enumerate(cells):
        x, y = (k % cols) * (cw + 8), (k // cols) * (ch + 8)
        im.paste(c, (x, y + 24))
        dr.text((x + 2, y + 1), "%.1f s" % t, fill="black", font=font)
    im.save(out, quality=88)


def add_own(film_dir, src):
    """Take a clip of the user's own into the film: broll/<name><ext>, declared {"own"} in images_ok.json, its frames on
    broll/<name>.sheet.jpg. Returns {clip, sheet, w, h, fps, length, sound, hdr}. The same file again is the same clip;
    another file of that name gets a number."""
    import filecmp
    got = probe(src) if os.path.isfile(src) else None
    if not got or not got[3]:
        raise ValueError("%s is not a readable video" % src)
    stem, ext = os.path.splitext(os.path.basename(src))
    stem, ext, k = re.sub(r"[^\w-]+", "-", stem.lower()).strip("-") or "clip", ext.lower(), 1
    os.makedirs(os.path.join(film_dir, "broll"), exist_ok=True)
    while True:
        rel = "broll/%s%s%s" % (stem, "-%d" % k if k > 1 else "", ext)
        dst = os.path.join(film_dir, rel)
        if not os.path.exists(dst):
            shutil.copyfile(src, dst + ".part")
            os.replace(dst + ".part", dst)
        elif not filecmp.cmp(src, dst, shallow=False):
            k += 1
            continue
        break
    sheet = os.path.splitext(rel)[0] + ".sheet.jpg"
    _own_sheet(dst, got[3], os.path.join(film_dir, sheet))
    _declare(film_dir, {rel: {"own": OWN}})
    st = _stream(dst)
    return {"clip": rel, "sheet": sheet, "w": got[0], "h": got[1], "fps": got[2], "length": got[3], "sound": st["sound"],
            "hdr": bool(_hdr_lut(st["transfer"]))}


def _declare(film_dir, new, drop=lambda k: False):
    """images_ok.json with `new` in it and the entries `drop` names gone. Returns what it held."""
    p = os.path.join(film_dir, "images_ok.json")
    decl = json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else {}
    out = {k: v for k, v in decl.items() if not drop(k)}
    out.update(new)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    return decl


# ── conform: the clip as frames the page draws ───────────────────────────────────────────────────────────────
def _grade_filters(grade):
    """ffmpeg filters for the stage's grade (assets/html/stage3d/finish.js), on the encoded picture as there:
    y = gain * (x + lift * (1 - x)); y = y ^ (1 / gamma); then mixed toward its Rec.709 luma by `saturation`.
    `lift`/`gamma`/`gain` take a number or [r, g, b]. 8-bit, so a value pushed past white is clipped before the
    saturation mix (the shader clips after it) — the same grade to within a level on everything but such highlights."""
    unknown = set(grade) - {"lift", "gamma", "gain", "saturation"}
    if unknown:
        raise ValueError("--grade takes lift, gamma, gain and saturation (as st.finish's grade); not %s" % sorted(unknown))

    def rgb(v, d):
        v = d if v is None else v
        return [float(v)] * 3 if isinstance(v, (int, float)) else [float(x) for x in v]
    lift, gamma, gain = rgb(grade.get("lift"), 0), rgb(grade.get("gamma"), 1), rgb(grade.get("gain"), 1)
    s = float(grade.get("saturation", 1))
    ch = []
    for c, l, gm, gn in zip("rgb", lift, gamma, gain):
        ch.append("%s='clip(255*pow(max(%g*(val/255+%g*(1-val/255)),0),%g),0,255)'" % (c, gn, l, 1 / gm))
    out = ["lutrgb=" + ":".join(ch)]
    if s != 1:
        w = (0.2126, 0.7152, 0.0722)
        m = [[(1 - s) * w[j] + (s if i == j else 0) for j in range(3)] for i in range(3)]
        out.append("colorchannelmixer=" + ":".join("%s%s=%.6f" % (a, b, m[i][j]) for i, a in enumerate("rgb")
                                                    for j, b in enumerate("rgb")))
    return out


def conform(film_dir, clip, start=0.0, dur=None, W=1920, H=1080, grade=None, film_fps=30):
    """Extract `clip` (a path inside film_dir with a record) from `start` for `dur` seconds at its NATIVE fps into
    <clip stem>/0001.jpg ..., scaled to cover W x H and centre-cropped, refused if that magnifies it; graded with
    `grade` (st.finish's dict) when given. Declares every frame {"from": clip} in images_ok.json (a previous run's
    frames of the same clip replaced). Returns (frames folder relative to film_dir, frame count, fps)."""
    film_dir = os.path.abspath(film_dir)
    path = os.path.abspath(os.path.join(film_dir, clip))
    rel = os.path.relpath(path, film_dir)
    if rel.startswith(".."):
        raise ValueError("%s is outside %s: download b-roll into the film folder (broll/<name>.mp4)" % (clip, film_dir))
    if not os.path.isfile(path + ".json") and not (F._declared(film_dir).get(rel.replace(os.sep, "/")) or {}).get("own"):
        raise ValueError("%s has no record (%s.json): fetch it with broll.py fetch, which writes one, or take in a clip "
                         "of the user's own with broll.py add" % (rel, rel))
    got = probe(path)
    if not got:
        raise ValueError("%s is not a readable video" % rel)
    w, h, fps, length, _cs = got
    scale = max(W / w, H / h)
    if scale > 1.0 + 1e-9:
        raise ValueError("%s is %dx%d: covering %dx%d magnifies it %.2fx past its own pixels — draw it smaller "
                         "(--size), or fetch a larger file" % (rel, w, h, W, H, scale))
    dur = length - start if dur is None else dur
    if start < 0 or dur <= 0 or start + dur > length + 1e-3:
        raise ValueError("--from %.2f --dur %.2f is outside the clip's %.2f s" % (start, dur, length))
    frames_rel = os.path.splitext(rel)[0]
    out = os.path.join(film_dir, frames_rel)
    os.makedirs(out, exist_ok=True)
    for n in os.listdir(out):
        if re.fullmatch(r"\d{4}\.jpg", n):
            os.remove(os.path.join(out, n))
    vf = _to_page(path, W, H) + (_grade_filters(grade) if grade else []) + \
         ["setparams=colorspace=bt470bg:range=pc"]   # a JPEG is read as BT.601 full range: convert to that, not the tag
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-i", path, "-an",
           "-vf", ",".join(vf)] + \
          (["-fps_mode", "cfr", "-r", "%g" % fps] if _stream(path)["variable"] else ["-fps_mode", "passthrough"]) + \
          ["-q:v", "2", os.path.join(out, "%04d.jpg")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    names = sorted(n for n in os.listdir(out) if re.fullmatch(r"\d{4}\.jpg", n))
    if r.returncode != 0 or not names:
        raise RuntimeError("ffmpeg could not extract %s: %s" % (rel, (r.stderr or "no frames written").strip()[-400:]))
    prefix = frames_rel.replace(os.sep, "/") + "/"
    _declare(film_dir, {prefix + n: {"from": rel.replace(os.sep, "/")} for n in names},
             drop=lambda k: k.startswith(prefix) and re.fullmatch(r"\d{4}\.jpg", k[len(prefix):]))
    return frames_rel.replace(os.sep, "/"), len(names), fps


def _size(s):
    m = re.fullmatch(r"(\d+)x(\d+)", s or "")
    if not m:
        raise SystemExit("broll: --size takes WIDTHxHEIGHT, e.g. 1920x1080 (got %r)" % s)
    return int(m.group(1)), int(m.group(2))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Real b-roll: fetch a clip with its record, conform it to page frames.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    fa = sub.add_parser("fetch", help="find and download a clip (writes <out>.json, its record)")
    fa.add_argument("--kind", choices=("specific", "generic"), required=True,
                    help="specific: a real named place/person/event (Commons video); generic: a scene (Mixkit)")
    fa.add_argument("query")
    fa.add_argument("out")
    fa.add_argument("--size", default="%dx%d" % DEFAULT_SIZE, help="the frame the clip must fill unmagnified (default 1920x1080)")
    fa.add_argument("--film-fps", type=float, default=30, help="the film's fps: files whose fps is a multiple rank first")
    fa.add_argument("--candidates", type=int, default=None, metavar="N",
                    help="list up to N usable candidates and draw them on <out>.candidates.jpg; download nothing")
    fa.add_argument("--pick", type=int, default=None, metavar="K", help="download the K-th candidate of that list")
    oa = sub.add_parser("add", help="take the user's own clips into the film (a copy, declared theirs, a sheet to look at)")
    oa.add_argument("film_dir")
    oa.add_argument("clips", nargs="+")
    ca = sub.add_parser("conform", help="extract a fetched clip into frames the page draws, declared in images_ok.json")
    ca.add_argument("film_dir")
    ca.add_argument("clip", help="the clip, relative to film_dir (broll/<name>.mp4)")
    ca.add_argument("--from", dest="start", type=float, default=0.0, help="start, seconds into the clip")
    ca.add_argument("--dur", type=float, default=None, help="seconds to keep (default: to the end)")
    ca.add_argument("--size", default="%dx%d" % DEFAULT_SIZE, help="the frames' size: the box the page draws them in "
                    "(larger than the frame for a push, never past the clip's pixels)")
    ca.add_argument("--grade", default=None, help="the film's grade as st.finish takes it, JSON: "
                    "'{\"lift\": [0.004,0.004,0.012], \"gain\": [1.03,1,0.96], \"saturation\": 0.9}'")
    ca.add_argument("--film-fps", type=float, default=30)
    a = ap.parse_args(argv)
    if a.cmd == "add":
        bad = 0
        for src in a.clips:
            try:
                g = add_own(a.film_dir, src)
            except ValueError as e:
                bad += 1
                print("[broll] NOT TAKEN  %s" % e, file=sys.stderr)
                continue
            print("[broll] %s  %dx%d %g fps %.1f s, %s%s; look at %s" % (
                g["clip"], g["w"], g["h"], g["fps"], g["length"], "with sound" if g["sound"] else "no sound",
                ", HDR (brought to the page's colours)" if g["hdr"] else "", g["sheet"]))
        if bad < len(a.clips):
            print("        then: broll.py conform %s <clip> --from S --dur D --size WxH (frames the page draws; its sound is "
                  "not carried)" % a.film_dir)
        if bad:
            raise SystemExit(2)
        return
    W, H = _size(a.size)
    if a.cmd == "conform":
        try:
            grade = json.loads(a.grade) if a.grade else None
            rel, n, fps = conform(a.film_dir, a.clip, a.start, a.dur, W, H, grade, a.film_fps)
        except (ValueError, RuntimeError) as e:
            print("[broll] REFUSED  %s" % e, file=sys.stderr)
            raise SystemExit(2)
        print("[broll] %s/0001.jpg .. %04d.jpg  %d frames at %g fps, %dx%d, declared from %s in images_ok.json"
              % (rel, n, n, fps, W, H, a.clip))
        print("        page: frameSrc(img, '%s/' + String(Math.min(%d, Math.floor((t - t0) * %g) + 1)).padStart(4, '0') + '.jpg')"
              % (rel, n, fps))
        if not _cadence_fits(fps, a.film_fps):
            print("  NOTE    %g fps on a %g fps film repeats a source frame every few film frames: under a camera move or "
                  "a pan in the footage, picture_glide_qa can read it as steps. Prefer a %g/%g fps file, or keep the "
                  "camera still over it." % (fps, a.film_fps, a.film_fps, 2 * a.film_fps))
        return
    try:
        if a.candidates:
            # the same examined set as a plain fetch (15), so `--pick K` names the clip this list shows as K
            kept, refused = candidates(a.kind, a.query, W, H, a.film_fps, per_page=max(15, a.candidates))
            kept = kept[:a.candidates]
            for k, c in enumerate(kept):
                print("%3d  %sx%s %-9s %5ss %8s  %-28s %s" % (
                    k, c.get("width"), c.get("height"), ("%gfps" % c["fps"]) if c.get("fps") else "", c.get("duration"),
                    ("%.0f MB" % (c["bytes"] / 1e6)) if c.get("bytes") else "", (c.get("artist") or "")[:28],
                    c.get("source")))
                if c.get("names"):
                    print("       NOTE  names %s (%r): a generic scene must not stand in for a named place or brand"
                          % (", ".join(c["names"]), c["title"]))
            for c, r in refused:
                print("  refused  %s — %s" % (c.get("title"), r))
            if kept:
                sheet = os.path.splitext(a.out)[0] + ".candidates.jpg"
                candidate_sheet(kept, sheet)
                print("[broll] %d usable candidate(s), %d refused; look at %s (people shown in a bad light, a brand, "
                      "the wrong place), then: --pick K" % (len(kept), len(refused), sheet))
            raise SystemExit(0 if kept else 1)
        meta = fetch(a.kind, a.query, a.out, W, H, a.film_fps, a.pick)
    except BrollError as e:
        print("[broll] FAILED, no answer (%s) for: %s\n        %s" % (e.kind, a.query, e), file=sys.stderr)
        raise SystemExit(2)
    except ValueError as e:
        print("[broll] REFUSED  %s" % e, file=sys.stderr)
        raise SystemExit(2)
    if not meta:
        raise SystemExit(1)
    print("[broll] %s  <-  %s  [%s]  %dx%d %g fps %.1fs" % (a.out, meta["title"], meta["license"], meta["pixel_width"],
                                                          meta["pixel_height"], meta["fps"], meta["duration"]))
    print("        %s" % (meta.get("credit_line") or F.attribution_line(meta)))
    if meta.get("restrictions"):
        print("  NOTE    %s — check the clip before showing it" % meta["restrictions"])
    if meta.get("names"):
        print("  NOTE    its title/description names %s: check it does not stand in for a different named place or "
              "brand" % ", ".join(meta["names"]))


if __name__ == "__main__":
    main()
