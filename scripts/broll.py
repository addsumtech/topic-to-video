"""B-ROLL — real moving footage for the context shots between designed ones (a city, an office at work, hands on a
keyboard, a factory floor), fetched with its licence record and conformed into frames a seek-pure page draws.

    python3 scripts/broll.py fetch --kind generic "<scene, lower case>" broll/<name>.mp4 [--candidates N | --pick K]
                                   [--size 1920x1080] [--film-fps 30]
    python3 scripts/broll.py fetch --kind specific "<named subject>" broll/<name>.webm [--candidates N | --pick K]
    python3 scripts/broll.py conform <film_dir> broll/<name>.mp4 [--from S] [--dur D] [--size WxH] [--grade JSON]

WHY. An explainer needs establishing footage, and the skill had real stills (imagefetch: Commons / NASA), generated
atmosphere (imagegen) and 2.5D photo motion (photo_depth), but no real MOVING picture of a generic scene. The routing
rule (the user's, 2026-12-10) decides the source by what the picture stands for:
  --kind specific  a real named place, person or event ("Shenzhen in 1980", "Apollo 11"): real sources only — Commons
                   video here, Commons / NASA stills through imagefetch.py. Never a stock clip standing in for it.
  --kind generic   a scene that stands for a kind of thing: Pexels stock video. When nothing fits, the fallback is a
                   generated still moved by its depth (imagegen + photo_depth), declared {"generated": why} — never
                   a fact. A generic query is written in lower case: a capital or a year names a specific subject
                   (a place, a brand, a person, a time), and that is refused here, not quietly searched.
B-roll is an accent between designed shots, never the film's spine; it is conformed to the frame without being
magnified past its own pixels and graded with the film's one grade (the stage's `st.finish` grade, same formula).

PEXELS TERMS (read 2026-12-10, https://www.pexels.com/license/ and https://www.pexels.com/api/documentation/):
"Attribution is not required" (appreciated); "Identifiable people may not appear in a bad light or in a way that is
offensive"; "Don't imply endorsement of your product by people or brands on the imagery"; no use as a trademark; no
resale of unaltered copies. The API asks to "show a prominent link to Pexels" and to "always credit our photographers
when possible"; "200 requests per hour and 20,000 requests per month". So every Pexels record carries the
videographer, both pages and the licence link, its credit line names them ("Video by X on Pexels"), the contact sheet
says "Videos provided by Pexels", and the restrictions travel in the record (printed as a NOTE, like Commons').

THE KEY. env PEXELS_API_KEY, else ~/.pexels_key (mode 600). It is sent only to api.pexels.com — never to the file
hosts the downloads come from — and is never printed, logged or written to a record.

THE PAGE. `conform` extracts the clip at its NATIVE fps into <clip stem>/0001.jpg ... and declares each frame
{"from": <clip>} in images_ok.json, so film_qc "images" holds the frames to the clip's record and film_deliver credits
it once. The page draws frame floor((t - t0) * fps) + 1 and its seek waits for the decode (director-toolbox, B-roll).

EXIT 0 done · 1 nothing usable was found (the refusals are printed) · 2 a failed request, a missing key, or a refusal.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import imagefetch as F  # noqa: E402

PEXELS_SEARCH = "https://api.pexels.com/v1/videos/search"
PEXELS_HOME = "https://www.pexels.com"
PEXELS_LICENSE = "Pexels License"
PEXELS_LICENSE_URL = "https://www.pexels.com/license/"
PEXELS_RESTRICTIONS = ("Pexels License (read 2026-12-10): identifiable people may not appear in a bad light or in a way "
                       "that is offensive; do not imply endorsement by people or brands shown; not as a trademark or "
                       "business name; no resale of unaltered copies")
_UA = "topic-to-video-skill/1.0 (github.com/addsumtech/topic-to-video; b-roll)"
_KEY_FILE = os.path.expanduser("~/.pexels_key")
DEFAULT_SIZE = (1920, 1080)


class BrollError(RuntimeError):
    """A request that failed (the key, the rate limit, a server, the network) — never a finding about what footage
    exists. `kind` is 'key', 'rate-limit', 'server', 'network' or 'error'."""

    def __init__(self, message, kind="error"):
        super().__init__(message)
        self.kind = kind


# ── the key ─────────────────────────────────────────────────────────────────────────────────────────────────
def api_key():
    """The Pexels key from env PEXELS_API_KEY, else ~/.pexels_key — which must be readable by its owner only (600),
    since a key in a world-readable file is a key anyone on the machine can use. Raises BrollError('key')."""
    k = os.environ.get("PEXELS_API_KEY", "").strip()
    if k:
        return k
    if not os.path.isfile(_KEY_FILE):
        raise BrollError("no Pexels API key: set PEXELS_API_KEY, or put the key in ~/.pexels_key and chmod 600 it "
                         "(a free key: https://www.pexels.com/api/). Generic b-roll is not searched without it.", "key")
    if os.stat(_KEY_FILE).st_mode & 0o077:
        raise BrollError("~/.pexels_key is readable by other users: chmod 600 ~/.pexels_key, then run this again", "key")
    k = open(_KEY_FILE, encoding="utf-8").read().strip()
    if not k:
        raise BrollError("~/.pexels_key is empty: put the Pexels API key in it (chmod 600)", "key")
    return k


def _pexels_json(params, key, timeout=30):
    """One Pexels API GET. No retry: its limit is hourly (200 an hour, 20,000 a month), so a 429 does not clear in
    seconds. The key goes in the Authorization header and nowhere else (no URL, no message)."""
    url = PEXELS_SEARCH + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": _UA})
    what = "the Pexels search for %r" % params.get("query")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            left = r.headers.get("X-Ratelimit-Remaining")
            if left is not None and left.isdigit() and int(left) < 20:
                print("[broll] NOTE  %s Pexels requests left this month" % left, file=sys.stderr)
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise BrollError("%s was refused (HTTP %d): Pexels did not accept the key in PEXELS_API_KEY / "
                             "~/.pexels_key — check it at https://www.pexels.com/api/" % (what, e.code), "key")
        if e.code == 429:
            raise BrollError("%s hit the Pexels rate limit (HTTP 429; 200 requests an hour, 20,000 a month). This is a "
                             "failed request, NOT a finding that no footage exists; run it again after the hour."
                             % what, "rate-limit")
        raise BrollError("%s failed: HTTP %d. This is a failed request, NOT a finding that no footage exists; run it "
                         "again." % (what, e.code), "server" if e.code >= 500 else "error")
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


def _best_file(files, W, H, film_fps):
    """The mp4 rendition that fills W x H without being magnified (width >= W and height >= H), cadence-fitting
    first, then the smallest such file (b-roll is an accent: a 4K file is a slower download for no more frame)."""
    ok = [f for f in files or [] if f.get("link") and (f.get("file_type") or "video/mp4") == "video/mp4"
          and (f.get("width") or 0) >= W and (f.get("height") or 0) >= H]
    ok.sort(key=lambda f: (not _cadence_fits(f.get("fps"), film_fps), f["width"] * f["height"]))
    return ok[0] if ok else None


def _slug_title(url, vid):
    """'aerial-view-of-a-city-12345' off a Pexels page URL -> 'aerial view of a city'; else 'Pexels video <id>'."""
    m = re.search(r"/video/([^/]+?)-?\d*/?$", url or "")
    words = m.group(1).replace("-", " ").strip() if m else ""
    return words or "Pexels video %s" % vid


def search_pexels(query, key, W, H, film_fps=30, per_page=15):
    """(kept, refused) Pexels candidates for a generic scene, kept in (cadence fits, Pexels rank) order. A kept one
    carries the rendition it would download (`file`)."""
    orientation = "landscape" if W > H else "portrait" if H > W else "square"
    size = "large" if max(W, H) >= 3840 else "medium" if max(W, H) >= 1920 else "small"
    d = _pexels_json({"query": query, "orientation": orientation, "size": size, "per_page": min(80, per_page)}, key)
    kept, refused = [], []
    for k, v in enumerate(d.get("videos") or []):
        user = v.get("user") or {}
        pics = sorted(v.get("video_pictures") or [], key=lambda p: p.get("nr", 0))
        c = {"id": v.get("id"), "title": _slug_title(v.get("url"), v.get("id")), "source": v.get("url") or "",
             "artist": user.get("name") or "", "author_url": user.get("url") or "", "provider": "Pexels",
             "license": PEXELS_LICENSE, "license_url": PEXELS_LICENSE_URL, "restrictions": PEXELS_RESTRICTIONS,
             "attribution_required": "no (appreciated; the Pexels API asks for a credit and a link to Pexels)",
             "credit": "Pexels", "duration": v.get("duration"), "rank": k,
             "previews": [p["picture"] for p in (pics[:1] + pics[len(pics) // 2:len(pics) // 2 + 1]) if p.get("picture")]}
        f = _best_file(v.get("video_files"), W, H, film_fps)
        if not f:
            big = max(v.get("video_files") or [{}], key=lambda x: (x.get("width") or 0) * (x.get("height") or 0))
            refused.append((c, "no mp4 file fills %dx%d without magnifying it (largest %sx%s)"
                            % (W, H, big.get("width"), big.get("height"))))
            continue
        c.update(file_url=f["link"], width=f["width"], height=f["height"], fps=f.get("fps"))
        kept.append(c)
    kept.sort(key=lambda c: (not _cadence_fits(c.get("fps"), film_fps), c["rank"]))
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


def candidates(kind, query, W, H, film_fps=30, per_page=15, key=None):
    """(kept, refused) for either kind. Raises BrollError for a failed request, ValueError for a refused query."""
    why = check_query(kind, query)
    if why:
        raise ValueError(why)
    if kind == "generic":
        F.key_terms(query)                              # a query of only format words names no scene: refused
        return search_pexels(query, key or api_key(), W, H, film_fps, per_page)
    try:
        return search_commons_video(query, W, H)
    except F.FetchError as e:
        raise BrollError(str(e), e.kind) from e


# ── the file ────────────────────────────────────────────────────────────────────────────────────────────────
def probe(path):
    """(width, height, fps, duration, colour matrix or None) of a video file's first video stream, from ffprobe."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,avg_frame_rate,color_space:format=duration", "-of", "json", path],
                         capture_output=True, text=True).stdout
    try:
        d = json.loads(out or "{}")
        s = d["streams"][0]
        num, den = (s.get("avg_frame_rate") or "0/1").split("/")
        fps = float(num) / float(den) if float(den) else 0.0
        cs = s.get("color_space")
        return int(s["width"]), int(s["height"]), round(fps, 3), float((d.get("format") or {}).get("duration") or 0), \
            (cs if cs and cs != "unknown" else None)
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def _download(url, out_path, timeout=120):
    """Stream `url` to out_path (via a .part file, so a broken download never sits there as the clip). No key is sent:
    the file hosts are not the API."""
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
            "relevance": c.get("relevance") or {"terms": F.key_terms(query)[0], "pexels_rank": c.get("rank"),
                                                "judged": "by eye on the contact sheet"},
            "pixel_width": w, "pixel_height": h, "fps": fps, "duration": round(dur, 3)}
    if c["provider"] == "Pexels":
        meta["author_url"] = c.get("author_url") or ""
        meta["credit_line"] = "Video by %s on Pexels — %s (%s). %s: %s" % (
            c["artist"] or "a Pexels videographer", c["source"], c.get("author_url") or PEXELS_HOME,
            PEXELS_LICENSE, PEXELS_LICENSE_URL)
    return meta


def fetch(kind, query, out_path, W, H, film_fps=30, pick=None, key=None, why=None):
    """Download the best candidate (or the `pick`-th) to out_path and write `out_path + '.json'`. Returns the record,
    or None when the search ANSWERED and nothing in it was usable (each refusal printed and added to `why`). The
    downloaded file is measured: a file smaller than the frame or unreadable is removed and the next one tried."""
    kept, refused = candidates(kind, query, W, H, film_fps, per_page=15, key=key)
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
    """The usable candidates numbered on one sheet, each as its first and middle frame, with size, fps, length and
    author — to LOOK at before `--pick K` (identifiable people, a brand, the wrong place). Pexels' credit on top."""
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
    if any(c["provider"] == "Pexels" for c in kept):
        dr.text((8, 8), "Videos provided by Pexels — %s" % PEXELS_HOME, fill="black", font=f)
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
        dr.text((x + 6, y + th + 4), "%d  %sx%s  %s  %ss" % (k, c.get("width"), c.get("height"), fps, c.get("duration")),
                fill="black", font=f)
        dr.text((x + 6, y + th + 24), ("%s · %s" % (c.get("artist") or "", c.get("license") or ""))[:70], fill="grey", font=f)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path, quality=85)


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
    if not os.path.isfile(path + ".json"):
        raise ValueError("%s has no record (%s.json): fetch it with broll.py fetch, which writes one" % (rel, rel))
    got = probe(path)
    if not got:
        raise ValueError("%s is not a readable video" % rel)
    w, h, fps, length, cs = got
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
    # an untagged HD file is BT.709 by convention (as a browser reads it); ffmpeg would assume BT.601
    matrix = "auto" if cs else ("bt709" if h >= 720 else "bt601")
    vf = ["scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos:in_color_matrix=%s" % (W, H, matrix),
          "crop=%d:%d" % (W, H), "format=rgb24"] + (_grade_filters(grade) if grade else []) + \
         ["setparams=colorspace=bt470bg:range=pc"]   # a JPEG is read as BT.601 full range: convert to that, not the tag
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-i", path, "-an",
           "-vf", ",".join(vf), "-fps_mode", "passthrough", "-q:v", "2", os.path.join(out, "%04d.jpg")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    names = sorted(n for n in os.listdir(out) if re.fullmatch(r"\d{4}\.jpg", n))
    if r.returncode != 0 or not names:
        raise RuntimeError("ffmpeg could not extract %s: %s" % (rel, (r.stderr or "no frames written").strip()[-400:]))
    ok_path = os.path.join(film_dir, "images_ok.json")
    decl = json.load(open(ok_path, encoding="utf-8")) if os.path.isfile(ok_path) else {}
    prefix = frames_rel.replace(os.sep, "/") + "/"
    decl = {k: v for k, v in decl.items() if not (k.startswith(prefix) and re.fullmatch(r"\d{4}\.jpg", k[len(prefix):]))}
    decl.update({prefix + n: {"from": rel.replace(os.sep, "/")} for n in names})
    with open(ok_path, "w", encoding="utf-8") as f:
        json.dump(decl, f, indent=1)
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
                    help="specific: a real named place/person/event (Commons video); generic: a scene (Pexels)")
    fa.add_argument("query")
    fa.add_argument("out")
    fa.add_argument("--size", default="%dx%d" % DEFAULT_SIZE, help="the frame the clip must fill unmagnified (default 1920x1080)")
    fa.add_argument("--film-fps", type=float, default=30, help="the film's fps: files whose fps is a multiple rank first")
    fa.add_argument("--candidates", type=int, default=None, metavar="N",
                    help="list up to N usable candidates and draw them on <out>.candidates.jpg; download nothing")
    fa.add_argument("--pick", type=int, default=None, metavar="K", help="download the K-th candidate of that list")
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
            kept, refused = candidates(a.kind, a.query, W, H, a.film_fps, per_page=max(15, 2 * a.candidates))
            kept = kept[:a.candidates]
            for k, c in enumerate(kept):
                print("%3d  %sx%s %-9s %5ss  %-28s %s" % (k, c.get("width"), c.get("height"),
                                                         ("%gfps" % c["fps"]) if c.get("fps") else "", c.get("duration"),
                                                         (c.get("artist") or "")[:28], c.get("source")))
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


if __name__ == "__main__":
    main()
