#!/usr/bin/env python3
"""asset_fetch — an HDRI, texture, model or raster for a film's 3D shots, from a source whose licence is on record,
with that licence and credit written beside every file (imagefetch.py's record, so film_deliver.py credits it).

    python3 scripts/asset_fetch.py <film_dir> polyhaven <id> [--res 2k]     # an HDRI (.hdr), a texture set or a model
    python3 scripts/asset_fetch.py <film_dir> svs <page id> <file> [--rows R0-R1]   # a file of a NASA SVS page
    python3 scripts/asset_fetch.py <film_dir> nasa-image <nasa_id>          # NASA Image and Video Library, the original
    python3 scripts/asset_fetch.py <film_dir> nasa-3d <model folder>        # github.com/nasa/NASA-3D-Resources
    python3 scripts/asset_fetch.py <film_dir> khronos <Model>               # the glTF Sample Assets
    python3 scripts/asset_fetch.py <film_dir> ambientcg <id> [--res 2k]     # an ambientCG texture set (its maps)
    python3 scripts/asset_fetch.py <film_dir> smithsonian <record id> [<file.glb>]   # a Smithsonian Open Access 3D model
    python3 scripts/asset_fetch.py <film_dir> archive "<words>"             # old books and magazines about it: their ids
    python3 scripts/asset_fetch.py <film_dir> archive <item id> "<words>"   # the pages of one that say those words
    python3 scripts/asset_fetch.py <film_dir> archive <item id> <page | A-B>  # a page of it, or pages on one sheet
    python3 scripts/asset_fetch.py <film_dir> font "<Family>"               # a free typeface (Google Fonts)
    python3 scripts/asset_fetch.py <film_dir> --credits                     # the credit lines of every asset fetched

Files land in <film_dir>/assets/<source>/<id>/, each with `<file>.json` (title, licence, artist, credit, source,
provider). film_deliver.py writes every one into the film's .credits.txt ("Assets"), so delete an asset the film
does not use.

Licences on record: Poly Haven, CC0 for every asset (polyhaven.com/license); NASA (SVS, the image library, 3D
Resources), public domain by NASA's media guidelines, credit NASA, no endorsement and no insignia: a NASA image
credited to someone else, or an SVS page naming a copyright, is REFUSED; Khronos, each model's own metadata.json
`legal`, and every entry must be a free licence (CC0, CC BY, CC BY-SA; an NC/ND part or a licence such as SCEA
refuses the model); ambientCG, CC0 for every asset (docs.ambientcg.com/license), its creation method (photo-
approximated, photogrammetry or procedural) kept in the record; Smithsonian Open Access, CC0 only: the record's
metadata_usage AND the 3D package's usage must both say "CC0" (si.edu/openaccess), anything else is REFUSED. Internet Archive,
only an item its catalogue dates to a year whose publications are out of US copyright (95 full years); Google Fonts, its
METADATA.pb's OFL, Apache or UFL licence, the licence text saved beside the font. No other
source has a licence on record here: fetch pictures with imagefetch.py.

smithsonian  <record id> is the Open Access id (ld1-...) or edanmdm:<record_ID> (si.edu/object/<slug>:<record_ID>).
         It takes the package's uncompressed .glb (the Draco-compressed web copies are left out); a record with several
         names them and wants one. The package's UNITS (m, cm, mm) go in the record: a model in cm is 100x too big in
         glTF metres (scripts/model_check.py --size shows it). The API key is $DATA_GOV_API_KEY, else api.data.gov's
         DEMO_KEY (works, but ~10 requests an hour per IP); a free key: https://api.data.gov/signup/.

archive  Words alone search the texts whose catalogue year is out of US copyright (the archive's own syntax works:
         'title:(catalogue lamps) AND year:[1880 TO 1895]'); an item and words list its pages whose scanned text has
         them, most first; both write nothing. <item id> is the last part of archive.org/details/<item id>; the page is
         the scan's number in the viewer's address (/page/n58 is 58). A-B draws those pages small on one numbered sheet, to find the picture; one number
         fetches the page at its full size (crop the picture out and declare it in images_ok.json `from`). The date is
         the CATALOGUE's: a modern edition can carry the original's year, so look at the title page.

--res    the resolution Poly Haven serves (1k, 2k, 4k, 8k ...): the one asked for, else the largest under it, else
         the smallest it has. A texture set is its Diffuse, Rough, nor_gl and Displacement maps; a model is its glTF
         with the textures at that resolution. An ambientCG set is the JPG maps of its zip (Color, Roughness,
         NormalGL, Displacement, Opacity), never the .blend/.usdc files beside them.
--rows   rows R0..R1-1 of an uncompressed strip TIFF read by HTTP range requests, only those bytes, into
         <file>_rows<R0>_<R1>.npy: the astra trial needed 640 rows of the 506 MB LOLA DEM and fetched 23.6 MB.

WHY. The astra trial (2026-12-13) fetched Poly Haven, NASA SVS and NASA 3D assets by hand, read a huge raster with a
script of its own, and wrote every licence into credits.md by hand.
Exit 0 fetched, 1 refused (no free licence on record), 2 usage error or the service failed.
"""
import argparse
import io
import json
import os
import re
import struct
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import imagefetch  # noqa: E402

PH = "https://api.polyhaven.com"
SVS = "https://svs.gsfc.nasa.gov/api/"
NASA_IMAGES = "https://images-api.nasa.gov/search"
NASA_3D = "https://api.github.com/repos/nasa/NASA-3D-Resources/contents/3D%20Models/"
KHRONOS = "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/main/Models/"
ACG = "https://ambientcg.com/api/v2/full_json"
ACG_MAPS = {"color": "Color", "roughness": "Roughness", "normal": "NormalGL", "displacement": "Displacement",
            "opacity": "Opacity"}
PH_MAPS = ("Diffuse", "Rough", "nor_gl", "Displacement")
NASA_TERMS = ("NASA media: no NASA insignia or logo, and no endorsement implied (nasa.gov/nasa-brand-center/"
              "images-and-media)")
SI = "https://api.si.edu/openaccess/api/v1.0/content/"
SI_KEY = "DATA_GOV_API_KEY"
SI_SIGNUP = "get a free api.data.gov key at https://api.data.gov/signup/ and export %s=<key>" % SI_KEY
IA = "https://archive.org/"
GF = "https://raw.githubusercontent.com/google/fonts/main/"
FONT_LICENCES = {"ofl": "SIL Open Font License 1.1", "apache": "Apache License 2.0", "ufl": "Ubuntu Font Licence 1.0"}
SOURCES = ("polyhaven", "svs", "nasa-image", "nasa-3d", "khronos", "ambientcg", "smithsonian", "archive", "font")
_USAGE = ("usage: asset_fetch.py <film_dir> polyhaven <id> [--res 2k] | svs <page id> <file> [--rows R0-R1] | "
          "nasa-image <nasa_id> | nasa-3d <folder> | khronos <Model> | ambientcg <id> [--res 2k] | "
          "smithsonian <record id> [<file.glb>] | archive \"<words>\" | archive <item id> <\"words\" | page | A-B> | font \"<Family>\";  "
          "asset_fetch.py <film_dir> --credits")


class Refused(Exception):
    """The asset has no free licence on record: nothing is written."""


def _fetch(url):
    return imagefetch._get(url, 120, url)


def _json(url):
    return json.loads(_fetch(url))


def read_range(url, a, b):
    """Bytes a..b-1 of `url` by an HTTP range request. A server that ignores the range (200, the whole file) is an
    error, not a slow success: a huge raster must never be downloaded whole by accident."""
    req = urllib.request.Request(url, headers={"User-Agent": imagefetch._UA, "Range": "bytes=%d-%d" % (a, b - 1)})
    with urllib.request.urlopen(req, timeout=120) as r:
        if r.status != 206:
            raise ValueError("%s ignored the range request (HTTP %d): not downloading the whole file" % (url, r.status))
        return r.read()


def tiff_rows(url, r0, r1, rng=None):
    """Rows r0..r1-1 of an uncompressed, single-band, strip-organised classic TIFF at `url`, as a numpy array, reading
    only the header, the directory and those rows. Anything else (compressed, tiled, several bands) is refused."""
    import numpy as np
    rng = rng or (lambda a, b: read_range(url, a, b))
    head = rng(0, 8)
    e = "<" if head[:2] == b"II" else ">"
    if head[:2] not in (b"II", b"MM") or struct.unpack(e + "H", head[2:4])[0] != 42:
        raise ValueError("%s is not a classic TIFF" % url)
    ifd = struct.unpack(e + "I", head[4:8])[0]
    n = struct.unpack(e + "H", rng(ifd, ifd + 2))[0]
    raw = rng(ifd + 2, ifd + 2 + 12 * n)
    tags = {}
    for i in range(n):
        tag, typ, cnt, val = struct.unpack(e + "HHI4s", raw[12 * i:12 * i + 12])
        if typ not in (3, 4):
            continue
        size = (2 if typ == 3 else 4) * cnt
        data = val[:size] if size <= 4 else rng(struct.unpack(e + "I", val)[0], struct.unpack(e + "I", val)[0] + size)
        tags[tag] = list(struct.unpack(e + ("H" if typ == 3 else "I") * cnt, data))
    if 273 not in tags or tags.get(259, [1])[0] != 1 or tags.get(277, [1])[0] != 1:
        raise ValueError("%s is not an uncompressed single-band strip TIFF (rows cannot be read in place)" % url)
    w, h, bps, fmt = tags[256][0], tags[257][0], tags[258][0], tags.get(339, [1])[0]
    if not 0 <= r0 < r1 <= h:
        raise ValueError("rows %d-%d are outside the TIFF's %d rows" % (r0, r1, h))
    dt = {(8, 1): "u1", (16, 1): "u2", (16, 2): "i2", (32, 1): "u4", (32, 2): "i4", (32, 3): "f4"}[(bps, fmt)]
    rps, offs, rowb = tags.get(278, [h])[0], tags[273], w * bps // 8
    out = []
    for s in range(r0 // rps, (r1 - 1) // rps + 1):         # each strip's own offset: strips need not be contiguous
        a, b = max(r0, s * rps), min(r1, (s + 1) * rps)
        out.append(rng(offs[s] + (a - s * rps) * rowb, offs[s] + (b - s * rps) * rowb))
    return np.frombuffer(b"".join(out), dtype=np.dtype(e + dt)).reshape(r1 - r0, w)


def pick_res(avail, want):
    """The resolution asked for, else the largest under it, else the smallest there is ('2k' from 1k/2k/4k...)."""
    k = lambda r: int(re.match(r"(\d+)", r).group(1))  # noqa: E731
    keys = sorted((r for r in avail if re.match(r"\d+k$", r)), key=k)
    if not keys:
        raise ValueError("no resolutions offered (%s)" % ", ".join(avail))
    under = [r for r in keys if k(r) <= k(want)]
    return under[-1] if under else keys[0]


def polyhaven(asset, res):
    info, files = _json(PH + "/info/" + asset), _json(PH + "/files/" + asset)
    meta = {"title": info.get("name") or asset, "license": "CC0", "license_url": "https://polyhaven.com/license",
            "artist": ", ".join(info.get("authors") or {}), "credit": "Poly Haven",
            "source": "https://polyhaven.com/a/" + asset, "provider": "Poly Haven"}
    if info.get("type") == 0:
        r = pick_res(files["hdri"], res)
        u = files["hdri"][r]["hdr"]["url"]
        return meta, [(os.path.basename(u), u)], r
    if info.get("type") == 1:
        maps = [m for m in PH_MAPS if m in files]
        r = pick_res(files[maps[0]], res)
        out = []
        for m in maps:
            rr = pick_res(files[m], r)
            u = (files[m][rr].get("jpg") or files[m][rr].get("png"))["url"]
            out.append((os.path.basename(u), u))
        return meta, out, r
    r = pick_res(files["gltf"], res)
    g = files["gltf"][r]["gltf"]
    return meta, [(os.path.basename(g["url"]), g["url"])] + [(p, v["url"]) for p, v in g.get("include", {}).items()], r


def svs(page, name):
    d = _json(SVS + str(page))
    inst = [it["instance"] for g in d.get("media_groups") or [] for it in g.get("items") or []
            if it.get("type") == "media" and it.get("instance")]
    hit = next((i for i in inst if i.get("filename") == name), None)
    if not hit:
        raise ValueError("SVS %s has no file %r (it has %s)" % (page, name, ", ".join(sorted({i["filename"] for i in inst}))[:600]))
    text = "%s\n%s\n%s" % (d.get("description") or "", json.dumps(d.get("credits") or []), hit.get("alt_text") or "")
    if "©" in text or "copyright" in text.lower():
        raise Refused("SVS %s names a copyright: not NASA's to give (ask its owner)" % page)
    people = ["%s (%s)" % (p["name"], c.get("role", "")) for c in d.get("credits") or [] for p in c.get("people") or []]
    meta = {"title": "%s — %s" % (d.get("title") or page, name), "license": "Public domain (NASA)",
            "artist": "; ".join(people), "credit": "NASA's Scientific Visualization Studio",
            "source": "https://svs.gsfc.nasa.gov/%s" % page, "provider": "NASA's Scientific Visualization Studio",
            "restrictions": NASA_TERMS}
    return meta, [(name, hit["url"].replace("http://", "https://", 1))], None


def nasa_image(nasa_id):
    items = (_json(NASA_IMAGES + "?" + urllib.parse.urlencode({"nasa_id": nasa_id})).get("collection") or {}).get("items") or []
    if not items:
        raise ValueError("no NASA image %r" % nasa_id)
    m = (items[0].get("data") or [{}])[0]
    third = imagefetch._third_party_credit((m.get("description") or "") + "\n" + (m.get("secondary_creator") or ""))
    if third:
        raise Refused("NASA image %s is credited to %s: not NASA's to give (ask its owner)" % (nasa_id, third))
    u = imagefetch._nasa_asset(items[0]["href"])
    meta = {"title": m.get("title") or nasa_id, "license": "Public domain (NASA)",
            "artist": "NASA" + ("/" + m["center"] if m.get("center") else ""), "credit": "NASA",
            "source": "https://images.nasa.gov/details/" + nasa_id, "provider": "NASA Image and Video Library",
            "restrictions": NASA_TERMS}
    return meta, [(os.path.basename(urllib.parse.unquote(u.split("?")[0])), u)], None


def nasa_3d(folder):
    files = [f for f in _json(NASA_3D + urllib.parse.quote(folder)) if f.get("type") == "file"]
    if not files:
        raise ValueError("NASA 3D Resources has no files under %r" % folder)
    meta = {"title": "%s (NASA 3D Resources)" % folder, "license": "Public domain (NASA)", "artist": "NASA",
            "credit": "NASA", "source": "https://github.com/nasa/NASA-3D-Resources/tree/master/3D%20Models/"
            + urllib.parse.quote(folder), "provider": "NASA 3D Resources", "restrictions": NASA_TERMS}
    return meta, [(f["name"], f["download_url"]) for f in files], None


def khronos(model):
    md = _json(KHRONOS + model + "/metadata.json")
    legal = md.get("legal") or []
    bad = [l.get("license") for l in legal if not imagefetch._license_ok(l.get("license"))]
    if not legal or bad:
        raise Refused("Khronos %s is under %s, which a film may not carry (CC0, CC BY, CC BY-SA)"
                      % (model, ", ".join(map(str, bad)) or "no licence on record"))
    meta = {"title": "%s (glTF Sample Assets)" % model, "license": ", ".join(sorted({l["license"] for l in legal})),
            "license_url": urllib.parse.urljoin(KHRONOS + model + "/", legal[0].get("licenseUrl") or ""),
            "artist": "; ".join("%s (%s)" % (l.get("artist") or l.get("owner"), l.get("what", "")) for l in legal),
            "credit": "Khronos glTF Sample Assets", "provider": "Khronos glTF Sample Assets",
            "source": "https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/" + model}
    entry = next((m for m in _json(KHRONOS + "model-index.json") if m.get("name") == model), None)
    var = (entry or {}).get("variants") or {}
    if var.get("glTF-Binary"):
        return meta, [(var["glTF-Binary"], KHRONOS + "%s/glTF-Binary/%s" % (model, var["glTF-Binary"]))], None
    if not var.get("glTF"):
        raise ValueError("Khronos %s has no glTF or glTF-Binary variant" % model)
    base = KHRONOS + "%s/glTF/" % model
    g = json.loads(_fetch(base + var["glTF"]))
    uris = [x["uri"] for x in (g.get("buffers") or []) + (g.get("images") or []) if x.get("uri") and ":" not in x["uri"]]
    return meta, [(var["glTF"], base + var["glTF"])] + [(u, base + u) for u in uris], None


def ambientcg(asset, res):
    """An ambientCG material's JPG maps: (name, "<zip url>#<member>") per map, read out of the one zip."""
    found = _json(ACG + "?" + urllib.parse.urlencode({"id": asset, "include": "downloadData"})).get("foundAssets")
    a = next((x for x in found or [] if x.get("assetId") == asset), None)
    if not a:
        raise ValueError("no ambientCG asset %r" % asset)
    zips = {d["attribute"]: d["downloadLink"] for c in a["downloadFolders"]["default"]["downloadFiletypeCategories"]
            .values() for d in c["downloads"] if d["attribute"].endswith("-JPG")}
    r = pick_res([k[:-4].lower() for k in zips], res)
    meta = {"title": a.get("displayName") or asset, "license": "CC0", "license_url": "https://docs.ambientcg.com/license/",
            "artist": "ambientCG", "credit": "ambientCG", "source": "https://ambientcg.com/a/" + asset,
            "provider": "ambientCG", "creation_method": a.get("creationMethod")}
    z = zips[r.upper() + "-JPG"]
    names = ["%s_%s-JPG_%s.jpg" % (asset, r.upper(), ACG_MAPS[m]) for m in a.get("maps") or [] if m in ACG_MAPS]
    return meta, [(n, z + "#" + n) for n in names], r


def smithsonian(record, name=None):
    """A Smithsonian Open Access 3D model: the uncompressed .glb of a CC0 3D package of the record."""
    url = SI + urllib.parse.quote(record, safe=":") + "?api_key=" + (os.environ.get(SI_KEY) or "DEMO_KEY")
    try:
        r = _json(url).get("response") or {}
    except imagefetch.FetchError as e:
        raise imagefetch.FetchError("Smithsonian Open Access %s (%s): %s" % (
            "rate-limited the key" if e.kind == "rate-limit" else "failed", e.kind, SI_SIGNUP), e.kind)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ValueError("no Smithsonian Open Access record %r" % record)
        raise imagefetch.FetchError("Smithsonian Open Access answered HTTP %d (%s): %s" % (
            e.code, "the key was refused" if e.code == 403 else "error", SI_SIGNUP))
    dn = (r.get("content") or {}).get("descriptiveNonRepeating") or {}
    packs = [m for m in (dn.get("online_media") or {}).get("media") or [] if str(m.get("type")).startswith("3d")]
    if not packs:
        raise ValueError("Smithsonian %s has no 3D package" % record)
    glbs = [(m, f) for m in packs for f in m.get("resources") or [] if str(f.get("filename")).lower().endswith(".glb")
            and not any(a.get("DRACO_COMPRESSED") for a in f.get("attributes") or [])]
    if name:
        glbs = [(m, f) for m, f in glbs if f["filename"] == name]
    usage = lambda d: str((d or {}).get("access"))  # noqa: E731
    if usage(dn.get("metadata_usage")) != "CC0" or (glbs and all(usage(m.get("usage")) != "CC0" for m, _ in glbs)):
        raise Refused("Smithsonian %s is marked %r, not CC0: not free to use (si.edu/openaccess)" % (
            record, usage(dn.get("metadata_usage")) if usage(dn.get("metadata_usage")) != "CC0"
            else usage(glbs[0][0].get("usage"))))
    glbs = [(m, f) for m, f in glbs if usage(m.get("usage")) == "CC0"]
    if len(glbs) != 1:
        have = sorted({f.get("filename") for m in packs for f in m.get("resources") or []
                       if str(f.get("filename")).lower().endswith(".glb")})
        raise ValueError("Smithsonian %s: %s (its uncompressed .glb files: %s)" % (
            record, "name one of its models" if glbs else "no uncompressed .glb%s" % (" %r" % name if name else ""),
            ", ".join(f for f in have if not f.endswith("_draco.glb")) or "none"))
    pack, f = glbs[0]
    units = next((a["UNITS"] for a in f.get("attributes") or [] if a.get("UNITS")), None)
    meta = {"title": "%s — %s" % (r.get("title") or record, f.get("title") or f["filename"]), "license": "CC0",
            "license_url": "https://www.si.edu/openaccess", "artist": dn.get("data_source") or "Smithsonian Institution",
            "credit": "Smithsonian Institution", "provider": "Smithsonian Open Access", "units": units,
            "source": dn.get("record_link") or pack.get("content")}
    return meta, [(f["filename"], f["url"])], None


def _last_free_year(today=None):
    import datetime
    return (today or datetime.date.today()).year - 96


def archive_find(words):
    """Lines naming the Internet Archive's texts about `words` that are old enough to use: year, pages, id, title."""
    q = urllib.parse.urlencode({"q": "(%s) AND mediatype:texts AND year:[1000 TO %d]" % (words, _last_free_year()),
                                "rows": 20, "output": "json"})
    q += "".join("&fl[]=" + k for k in ("identifier", "title", "year", "imagecount"))
    r = _json(IA + "advancedsearch.php?" + q).get("response")
    if r is None:
        raise ValueError("archive.org did not understand %r" % words)
    return ["%s  %4s pages  %s  %s" % (d.get("year"), d.get("imagecount") or "?", d["identifier"], str(d.get("title"))[:80])
            for d in r["docs"]] + ["%d in all" % r["numFound"]]


def archive_pages(item, words):
    """[(page, times)] of the pages whose scanned text says `words`, most first. The text and its page index are the
    item's own small files (the page's OCR with positions is 80 MB for a catalogue)."""
    import gzip
    names = [f["name"] for f in _json(IA + "metadata/%s/files" % urllib.parse.quote(item)).get("result") or []]
    text = next((n for n in names if n.endswith("_hocr_searchtext.txt.gz")), None)
    index = text and text.replace("_searchtext.txt.gz", "_pageindex.json.gz")
    if index not in names:
        raise ValueError("%s has no searchable text; look through its pages (archive %s 0-39)" % (item, item))
    get = lambda n: gzip.decompress(_fetch(IA + "download/%s/%s" % (urllib.parse.quote(item), urllib.parse.quote(n))))  # noqa: E731
    t, want = get(text).decode("utf-8", "replace"), re.sub(r"\s+", " ", words.lower()).strip()
    hits = [(n, re.sub(r"\s+", " ", t[p[0]:p[1]].lower()).count(want)) for n, p in enumerate(json.loads(get(index)))]
    return sorted([h for h in hits if h[1]], key=lambda h: (-h[1], h[0]))


def archive(item, page, today=None):
    """A page (or the pages A-B, small) of an Internet Archive book or magazine that is out of US copyright."""
    md = _json(IA + "metadata/%s/metadata" % urllib.parse.quote(item)).get("result")
    if not md:
        raise ValueError("no item %r on archive.org" % item)
    # catalogues write "c.1885", "[1890?]" and "1885-1890": the latest year said is the one that has to be old enough
    m = re.search(r"(\d{4})(?!.*\d{4})", str(md.get("date") or md.get("year") or ""), re.S)
    last = _last_free_year(today)
    if not m or int(m.group(1)) > last:
        raise Refused("%s: dated %s; only publications of %d or earlier are out of US copyright by age" % (
            item, m.group(1) if m else "nowhere in its record", last))
    span = re.match(r"(\d+)-(\d+)$", page)
    if not span and not page.isdigit():
        raise ValueError("a page is a number (58) or a span (50-62), not %r" % page)   # words are answered in main()
    title = md.get("title") if isinstance(md.get("title"), str) else item
    first, name = (int(span.group(1)), "pages_%s.jpg" % page) if span else (int(page), "page_%s.jpg" % page)
    meta = {"title": "%s (%s)" % (title, m.group(1)), "license": "Public domain (published %s)" % m.group(1),
            "artist": md.get("creator") if isinstance(md.get("creator"), str) else "", "provider": "Internet Archive",
            "source": IA + "details/%s/page/n%d" % (item, first)}
    if not span:
        return meta, [(name, IA + "download/%s/page/n%s.jpg" % (urllib.parse.quote(item), page))], None
    a, b = int(span.group(1)), int(span.group(2))
    if not 0 <= b - a < 40:
        raise ValueError("a sheet shows 1 to 40 pages, not %d-%d" % (a, b))
    return meta, [(name, [(n, IA + "download/%s/page/n%d_small.jpg" % (urllib.parse.quote(item), n)) for n in range(a, b + 1)])], None


def _sheet(pages):
    """JPEG bytes of the pages [(number, url)] small on one numbered sheet."""
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image, ImageDraw
    tw, th, cols = 300, 420, min(6, len(pages))
    im = Image.new("RGB", (cols * tw, -(-len(pages) // cols) * (th + 24)), "white")
    d = ImageDraw.Draw(im)
    with ThreadPoolExecutor(4) as ex:                # one at a time took 2.5 s a page
        raw = list(ex.map(_fetch, [u for _n, u in pages]))
    for k, (n, _url) in enumerate(pages):
        t = Image.open(io.BytesIO(raw[k])).convert("RGB")
        t.thumbnail((tw - 8, th))
        x, y = (k % cols) * tw, (k // cols) * (th + 24)
        im.paste(t, (x + (tw - t.width) // 2, y))
        d.text((x + 8, y + th + 6), "page %d" % n, fill="black")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return b.getvalue()


def font(family):
    """Every file of a Google Fonts family, with its licence text."""
    slug = re.sub(r"[^a-z0-9]", "", family.lower())
    for lic in FONT_LICENCES:
        try:
            md = _fetch(GF + "%s/%s/METADATA.pb" % (lic, slug)).decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    else:
        raise ValueError("no family %r on Google Fonts (fonts.google.com spells the name)" % family)
    who = re.search(r'^designer: "([^"]*)"', md, re.M)
    text = {"ofl": "OFL.txt", "apache": "LICENSE.txt", "ufl": "LICENCE.txt"}[lic]
    base = GF + "%s/%s/" % (lic, slug)
    files = re.findall(r'filename: "([^"]+\.ttf)"', md)
    return ({"title": family, "license": FONT_LICENCES[lic], "artist": who.group(1) if who else "", "provider": "Google Fonts",
             "source": "https://fonts.google.com/specimen/" + family.replace(" ", "+")},
            [(f, base + urllib.parse.quote(f)) for f in dict.fromkeys(files)] + [(text, base + text)], None)


def fetch(film_dir, source, args, res="2k", rows=None):
    """Fetch one asset into <film_dir>/assets/<source>/<id>/; returns the paths written. Raises Refused (no free
    licence on record: nothing written), ValueError (no such asset or file), imagefetch.FetchError (the service)."""
    if source not in SOURCES:
        raise Refused("%r has no licence on record here (sources: %s)" % (source, ", ".join(SOURCES)))
    get = {"polyhaven": lambda: polyhaven(args[0], res), "svs": lambda: svs(args[0], args[1]),
           "nasa-image": lambda: nasa_image(args[0]), "nasa-3d": lambda: nasa_3d(args[0]),
           "khronos": lambda: khronos(args[0]), "ambientcg": lambda: ambientcg(args[0], res),
           "smithsonian": lambda: smithsonian(args[0], args[1] if len(args) > 1 else None),
           "archive": lambda: archive(args[0], args[1]), "font": lambda: font(args[0])}[source]
    meta, files, r = get()
    ok = imagefetch._license_ok(meta.get("license")) or (source == "font" and meta.get("license") in FONT_LICENCES.values())
    if not (ok and meta.get("source")):
        raise Refused("%s %s: no free licence on record (%r)" % (source, args[0], meta.get("license")))
    folder = os.path.join(film_dir, "assets", source, re.sub(r"[^\w.-]+", "_", args[0]))
    meta.update(fetched_by="asset_fetch", **({"resolution": r} if r else {}))
    out, zips = [], {}
    for rel, url in files:
        path = os.path.normpath(os.path.join(folder, rel))
        assert path.startswith(folder + os.sep), "an asset file outside its folder: %s" % rel
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if isinstance(url, list):                    # pages to look through, drawn on one sheet
            with open(path, "wb") as fh:
                fh.write(_sheet(url))
            rec = dict(meta, pages=[n for n, _u in url])
        elif rows:
            arr = tiff_rows(url, rows[0], rows[1])
            path = os.path.splitext(path)[0] + "_rows%d_%d.npy" % rows
            import numpy as np
            np.save(path, arr)
            rec = dict(meta, file_url=url, rows=list(rows))
        else:
            zurl, _, member = url.partition("#")
            if member:                               # one file of a zip archive, the archive fetched once
                if zurl not in zips:
                    zips[zurl] = zipfile.ZipFile(io.BytesIO(_fetch(zurl)))
                try:
                    data = zips[zurl].read(member)
                except KeyError:
                    raise ValueError("%s has no %s" % (zurl, member))
            else:
                data = _fetch(url)
            with open(path, "wb") as fh:
                fh.write(data)
            rec = dict(meta, file_url=url)
        with open(path + ".json", "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=2, ensure_ascii=False)
        out.append(path)
    return out


def credit_lines(film_dir):
    """One line per asset fetched into <film_dir>/assets/ (its source page once, however many files it has)."""
    out, seen = [], set()
    for root, _d, fs in sorted(os.walk(os.path.join(film_dir, "assets"))):
        for f in sorted(fs):
            if not f.endswith(".json"):
                continue
            try:
                meta = json.load(open(os.path.join(root, f), encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(meta, dict) and meta.get("fetched_by") == "asset_fetch" and meta.get("source") not in seen:
                seen.add(meta.get("source"))
                out.append(imagefetch.credit_line(meta))
    return out


def main(argv):
    ap = argparse.ArgumentParser(prog="asset_fetch.py", usage=_USAGE)
    ap.add_argument("pos", nargs="+")
    ap.add_argument("--res", default="2k")
    ap.add_argument("--rows")
    ap.add_argument("--credits", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:          # an unknown flag or a missing value: the usage error, never ignored
        return e.code
    pos = a.pos
    if len(pos) == 1 and a.credits and os.path.isdir(pos[0]):
        print("\n".join(credit_lines(os.path.abspath(pos[0]))))
        return 0
    want = {"polyhaven": (3,), "svs": (4,), "nasa-image": (3,), "nasa-3d": (3,), "khronos": (3,), "ambientcg": (3,),
            "smithsonian": (3, 4), "archive": (3, 4), "font": (3,)}
    if len(pos) < 2 or a.credits or not os.path.isdir(pos[0]) or len(pos) not in want.get(pos[1], (len(pos),)):
        print(_USAGE, file=sys.stderr)
        return 2
    rows = None
    if a.rows is not None:
        m = re.match(r"(\d+)-(\d+)$", a.rows)
        if not m or pos[1] != "svs":
            print("asset_fetch: --rows R0-R1 goes with an svs TIFF\n" + _USAGE, file=sys.stderr)
            return 2
        rows = (int(m.group(1)), int(m.group(2)))
    try:
        if pos[1] == "archive" and len(pos) == 3:
            print("\n".join(archive_find(pos[2])))
            return 0
        if pos[1] == "archive" and not re.match(r"\d+(-\d+)?$", pos[3]):
            hits = archive_pages(pos[2], pos[3])
            print("%s: %d page(s) say %r%s" % (pos[2], len(hits), pos[3], "".join("\n  page %d  x%d" % h for h in hits[:30])))
            return 0
        paths = fetch(os.path.abspath(pos[0]), pos[1], pos[2:], a.res, rows)
    except Refused as e:
        print("asset_fetch: REFUSED %s" % e, file=sys.stderr)
        return 1
    except (ValueError, imagefetch.FetchError, OSError) as e:
        print("asset_fetch: %s" % e, file=sys.stderr)
        return 2
    meta = json.load(open(paths[0] + ".json", encoding="utf-8"))
    for p in paths:
        print("[asset_fetch] %s  %.1f MB" % (os.path.relpath(p, os.path.abspath(pos[0])), os.path.getsize(p) / 1e6))
    print("[asset_fetch] %s%s — credited in the film's .credits.txt" % (
        imagefetch.attribution_line(meta), " (%s)" % meta["resolution"] if meta.get("resolution") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
