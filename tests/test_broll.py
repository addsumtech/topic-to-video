"""broll.py: real b-roll by the routing rule (specific subject -> Commons only; generic scene -> Mixkit), recorded in
imagefetch's shape so film_qc "images" and film_deliver's credits handle a clip's frames. No network: Mixkit's pages
are real excerpts saved 2026-12-10 (tests/fixtures/mixkit: two listing layouts, a free, a restricted and a 4K item
page), the remote ffprobe answers are canned, Commons' answers are in its imageinfo shape, and every download is a
clip ffmpeg makes here."""
import io
import json
import os
import shutil
import subprocess
import sys
import re
import urllib.error

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import broll as B  # noqa: E402
import imagefetch as F  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
FIX = os.path.join(os.path.dirname(__file__), "fixtures", "mixkit")
LISTINGS = {"city-at-night": "list-city-night.html", "city": "list-busy-street.html"}   # any other slug: no cards
# each card's page: a real item page's excerpt (another card's page stands in where its licence or files are the point)
PAGES = {"49878": "item-49878-free-vertical.html",       # free; 720p + 1080p, and the 1080p file is PORTRAIT
         "42048": "item-22961-restricted.html",          # Mixkit Restricted License: personal projects only
         "40746": "item-41576-free-4k.html",             # free; 720p, 1080p, 2160p
         "41161": "item-49878-free-vertical.html",       # free; 720p + 1080p
         "19544": "item-41576-free-4k.html", "20169": "item-41576-free-4k.html"}
# what ffprobe reads of each remote file, by its name: (w, h, fps, duration, matrix, bytes); any other: unreadable
PROBES = {"opaque19544x2160": (3840, 2160, 25.0, 9.0, "bt709", 120000000),     # named only by its download panel
          "49878-1080": (1080, 1920, 24.0, 14.3, "bt709", 49530918),
          "40746-1080": (1920, 1080, 29.97, 20.0, "bt709", 73111820),
          "40746-2160": (3840, 2160, 29.97, 20.0, "bt709", 263052911),
          "41161-1080": (1920, 1080, 25.0, 12.0, "bt709", 47240000),
          "19544-1080": (1920, 1080, 24.0, 9.0, "bt709", 30000000),
          "20169-1080": (1920, 1080, 30.0, 9.0, "bt709", 31000000)}


def _read(name):
    return open(os.path.join(FIX, name), encoding="utf-8").read()


class _Resp(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def mixkit(monkeypatch):
    """Serves the saved Mixkit pages by URL and the canned remote probes; returns what was asked, in order."""
    seen = {"urls": [], "probes": []}
    real = B._ffprobe

    def urlopen(req, timeout=None):
        url = req.full_url
        seen["urls"].append(url)
        assert req.get_header("User-agent") == B._UA
        panel = re.fullmatch(r"https://mixkit\.co/free-stock-video/download/(\d+)/\?context=sidebar&type=(\d+)p", url)
        if panel:      # the saved panel, naming an opaque file for this id and rendition
            return _Resp(_read("download-100951-1080p.html").replace(
                "https://assets.mixkit.co/fwg97mwoi1wc0wn72dxwphpzi7rj",
                "https://assets.mixkit.co/opaque%sx%s" % panel.groups()).encode())
        m = re.fullmatch(r"https://mixkit\.co/free-stock-video/(.+)/", url)
        assert m, url
        vid = re.search(r"-(\d+)$", m.group(1))
        if vid and vid.group(1) in PAGES:
            return _Resp(_read(PAGES[vid.group(1)]).encode())
        name = LISTINGS.get(m.group(1))
        return _Resp((_read(name) if name else "<html><body>no items</body></html>").encode())

    def ffprobe(src, timeout=None):
        if not src.startswith("http"):
            return real(src, timeout)
        seen["probes"].append(src)
        assert src.startswith("https://assets.mixkit.co/"), src
        return PROBES.get(src.rsplit("/", 1)[1].replace(".mp4", ""))
    monkeypatch.setattr(B.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(B, "_ffprobe", ffprobe)
    return seen


def _clip(path, w=1920, h=1080, fps=30, dur=1.0, src=None, tag709=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    src = src or "testsrc2=s=%dx%d:r=%s:d=%s" % (w, h, fps, dur)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src]
    if tag709:
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
    subprocess.run(cmd + ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", path], check=True)


# ── requests ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("code,kind", [(429, "rate-limit"), (503, "server"), (404, "error")])
def test_a_refused_request_says_it_is_not_a_finding(monkeypatch, code, kind):
    def urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
    monkeypatch.setattr(B.urllib.request, "urlopen", urlopen)
    with pytest.raises(B.BrollError) as e:
        B.search_mixkit("office at work", 1920, 1080)
    assert e.value.kind == kind and "NOT a finding that no footage exists" in str(e.value)


def test_a_network_failure_is_a_failed_request_and_exits_2(tmp_path, monkeypatch):
    def urlopen(req, timeout=None):
        raise urllib.error.URLError("no route")
    monkeypatch.setattr(B.urllib.request, "urlopen", urlopen)
    with pytest.raises(SystemExit) as e:
        B.main(["fetch", "--kind", "generic", "office at work", str(tmp_path / "broll" / "o.mp4")])
    assert e.value.code == 2


# ── the routing rule ────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("q", ["Tokyo street at night", "iPhone on a desk", "1980s office", "street in 1997",
                               "Élysée palace"])
def test_a_generic_query_naming_a_specific_subject_is_refused_not_searched(q, mixkit):
    with pytest.raises(ValueError, match="kind specific"):
        B.candidates("generic", q, 1920, 1080)
    assert not mixkit["urls"]


def test_a_lower_case_scene_is_searched_and_a_capital_is_fine_for_a_specific_subject():
    assert B.check_query("generic", "busy city street at night") is None
    assert B.check_query("generic", "hands typing on a laptop keyboard") is None
    assert B.check_query("specific", "Apollo 11 launch 1969") is None


# ── Mixkit ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_query_is_asked_as_slugs_whole_first_then_shorter_runs_of_its_key_terms():
    assert B.query_slugs("city at night") == ["city-at-night", "city-night", "city", "night"]
    s = B.query_slugs("hands typing on a laptop keyboard")
    assert s[:2] == ["hands-typing-on-a-laptop-keyboard", "hands-typing-laptop-keyboard"] and s[-1] == "keyboard"
    assert len(s) == len(set(s))
    with pytest.raises(ValueError):
        B.query_slugs("a close up photo")           # names no scene


def test_both_listing_layouts_are_read():
    a = B.parse_listing(_read("list-city-night.html"))        # title + description spans
    assert [c["id"] for c in a] == ["49878", "42048", "40746", "41161"]
    assert a[0]["title"] == "Big city at night from an aerial shot"
    assert a[0]["description"].startswith("Aerial view of a big city")
    assert a[0]["page"] == "https://mixkit.co/free-stock-video/big-city-at-night-from-an-aerial-shot-49878/"
    b = B.parse_listing(_read("list-busy-street.html"))       # overlay link + a title under the card, no spans
    assert [(c["id"], c["title"]) for c in b] == [("19544", "Very busy tourist area, time-lapse static shot"),
                                                  ("20169", "Kyoto busy street with crosswalks time lapse")]
    assert b[1]["description"] == "Kyoto busy street with crosswalks time lapse."   # the thumbnail's alt
    assert B.parse_listing("<html>no items</html>") == []


def test_named_words_flag_a_place_past_a_sentences_first_word_a_heuristic():
    assert B.named_words("Pedestrian walk in Tokyo") == ["Tokyo"]
    assert B.named_words("Busy street.", "People cross in New York. I walk.") == ["New", "York"]
    assert B.named_words("Kyoto busy street with crosswalks time lapse") == [], "the heuristic's known gap"
    assert B.named_words("Vintage Telephone Booth on a Rainy Night") == [], "Title Case says nothing by its capitals"


def test_mixkit_keeps_a_free_clip_that_fills_the_frame_cadence_first_from_the_smallest_file(mixkit):
    kept, refused = B.search_mixkit("city at night", 1920, 1080, film_fps=30)
    assert mixkit["urls"][0] == "https://mixkit.co/free-stock-video/city-at-night/"
    listings = [u for u in mixkit["urls"] if not re.search(r"-\d+/$", u)]
    assert listings == [B.MIXKIT_LIST % s for s in ["city-at-night", "city-night", "city", "night"]]
    assert [c["id"] for c in kept] == ["40746", "20169", "41161", "19544"], \
        "29.97/30 fps before 25/24 on a 30 fps film; then relevance"
    c = kept[0]
    assert (c["width"], c["height"], c["fps"], c["bytes"]) == (1920, 1080, 29.97, 73111820)
    assert c["file_url"] == "https://assets.mixkit.co/videos/40746/40746-1080.mp4"
    assert not any(p.endswith("-720.mp4") or p.endswith("-2160.mp4") for p in mixkit["probes"]), \
        "720p cannot fill 1080 and 1080p already does: neither is probed"
    assert c["license"] == "Mixkit Stock Video Free License" and c["license_url"] == "https://mixkit.co/license/#videoFree"
    assert c["artist"] == "mixkit" and c["author_url"] == "https://mixkit.co/@mixkit/"
    assert c["previews"][0] == "https://assets.mixkit.co/videos/40746/40746-thumb-360-0.jpg"
    assert "stock basis" in c["restrictions"] and "brand" in c["restrictions"]
    assert c["relevance"]["attested"] == ["city", "night"]
    why = dict((c["id"], r) for c, r in refused)
    assert "Restricted License" in why["42048"] and "1080p is 1080x1920" in why["49878"]


def test_a_4k_frame_takes_the_2160p_file_and_refuses_a_clip_without_one(mixkit):
    kept, refused = B.search_mixkit("city at night", 3840, 2160)
    assert [c["id"] for c in kept] == ["40746", "19544"]
    assert kept[0]["file_url"].endswith("40746-2160.mp4") and kept[0]["width"] == 3840
    assert kept[1]["file_url"] == "https://assets.mixkit.co/opaque19544x2160", "a newer item's file, named by its panel"
    why = dict((c["id"], r) for c, r in refused)
    assert "720p too small, 1080p too small" in why["41161"] and "2160p unreadable" in why["20169"]
    panels = [u for u in mixkit["urls"] if "/download/" in u]
    assert sorted(panels) == [B.MIXKIT_PANEL % (v, 2160) for v in ("19544", "20169")], \
        "the panel is asked only when the usual file URL cannot be read"


def test_a_card_naming_a_place_ranks_last(mixkit, monkeypatch):
    real = B.parse_listing

    def parse(html):
        cards = real(html)
        for c in cards:
            if c["id"] == "40746":
                c["title"] = "Night walk through the streets of Tokyo"
        return cards
    monkeypatch.setattr(B, "parse_listing", parse)
    kept, _r = B.search_mixkit("city at night", 1920, 1080, film_fps=30)
    assert kept[-1]["id"] == "40746" and kept[-1]["names"] == ["Tokyo"]


def test_cadence_fits_only_whole_multiples_of_the_film_rate():
    assert B._cadence_fits(30, 30) and B._cadence_fits(29.97, 30) and B._cadence_fits(60, 30) and B._cadence_fits(59.94, 30)
    assert not B._cadence_fits(25, 30) and not B._cadence_fits(24, 30) and not B._cadence_fits(None, 30)
    assert not B._cadence_fits(15, 30) and B._cadence_fits(25, 25)


@needs_ffmpeg
def test_fetch_measures_the_download_and_writes_a_record_film_qc_and_the_credits_read(tmp_path, mixkit, monkeypatch):
    film = tmp_path / "film"
    sizes = iter([(1280, 720), (1920, 1080)])        # the first file is smaller than its probe said: refused, removed
    got = []

    def fake_download(url, out_path, timeout=120):
        got.append(url)
        w, h = next(sizes)
        _clip(out_path, w, h, fps=30, dur=0.5)
    monkeypatch.setattr(B, "_download", fake_download)
    out = film / "broll" / "city.mp4"
    meta = B.fetch("generic", "city at night", str(out), 1920, 1080)
    assert got == ["https://assets.mixkit.co/videos/40746/40746-1080.mp4",
                   "https://assets.mixkit.co/videos/20169/20169-1080.mp4"]
    assert meta and (meta["pixel_width"], meta["pixel_height"], meta["fps"]) == (1920, 1080, 30)
    assert meta["provider"] == "Mixkit" and meta["mixkit_id"] == "20169"
    assert meta["source"] == "https://mixkit.co/free-stock-video/kyoto-busy-street-with-crosswalks-time-lapse-20169/"
    for k in ("title", "license", "artist", "credit", "source", "license_url", "restrictions", "relevance", "pixel_width"):
        assert k in meta, k                                  # imagefetch's sidecar shape
    assert json.loads(out.with_name("city.mp4.json").read_text()) == meta
    assert meta["credit_line"] == ("Video: Kyoto busy street with crosswalks time lapse by mixkit (Mixkit #20169) — "
                                   "https://mixkit.co/free-stock-video/kyoto-busy-street-with-crosswalks-time-lapse-20169/"
                                   ". Mixkit Stock Video Free License: https://mixkit.co/license/#videoFree")


def test_pick_past_the_list_is_refused(mixkit):
    with pytest.raises(ValueError, match="--candidates"):
        B.fetch("generic", "city at night", "/nonexistent/x.mp4", 1920, 1080, pick=5)


def test_nothing_usable_returns_none_and_points_to_the_generated_fallback(mixkit, capsys):
    why = []
    assert B.fetch("generic", "city at night", "/nonexistent/x.mp4", 7680, 4320, why=why) is None
    assert any("imagegen" in w and "photo_depth" in w and "generated" in w for w in why)


def test_the_contact_sheet_credits_mixkit_and_draws_each_candidate(tmp_path, mixkit, monkeypatch):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (200, 40, 40)).save(buf, "JPEG")
    monkeypatch.setattr(F, "_get", lambda url, timeout, what: buf.getvalue())
    kept, _r = B.search_mixkit("city at night", 1920, 1080)
    kept[1]["names"] = ["Tokyo"]
    sheet = tmp_path / "x.candidates.jpg"
    B.candidate_sheet(kept, str(sheet))
    im = Image.open(sheet).convert("RGB")
    assert im.size == (2 * (2 * 300 + 12), 30 + 2 * (169 + 48))
    r, g, b = im.getpixel((150, 30 + 84))                  # candidate 0's first frame
    assert r > 150 and g < 90


# ── Commons video (a specific subject) ──────────────────────────────────────────────────────────────────────
def _page(idx, title, lic, w, h, mime="video/webm", cats="Apollo 11"):
    em = {"LicenseShortName": {"value": lic}, "LicenseUrl": {"value": "https://creativecommons.org/x"},
          "Artist": {"value": "NASA"}, "Credit": {"value": "NASA"}, "ObjectName": {"value": title},
          "ImageDescription": {"value": ""}, "Categories": {"value": cats}}
    return {"title": "File:%s.webm" % title, "index": idx,
            "imageinfo": [{"url": "https://upload.wikimedia.org/%s.webm" % idx, "thumburl": "https://upload.wikimedia.org/t%d.jpg" % idx,
                           "descriptionurl": "https://commons.wikimedia.org/wiki/File:%s.webm" % title, "mime": mime,
                           "width": w, "height": h, "duration": 30.0, "extmetadata": em}]}


def test_a_specific_subject_searches_commons_videos_only_and_judges_them_like_stills(monkeypatch):
    seen = {}

    def fake(params, timeout=30, api=None):
        seen.update(params)
        return {"query": {"pages": {"9": _page(3, "Apollo 11 launch", "Public domain", 1920, 1080),
                                    "5": _page(1, "Apollo 11 liftoff", "CC BY-NC 4.0", 1920, 1080),
                                    "7": _page(2, "Apollo 11 crawler", "Public domain", 640, 480),
                                    "8": _page(4, "Saturn V rollout", "Public domain", 1920, 1080, cats="Saturn V"),
                                    "6": _page(5, "Apollo 11 poster", "Public domain", 1920, 1080, mime="image/jpeg")}}}
    monkeypatch.setattr(F, "_http_json", fake)
    monkeypatch.setattr(B.urllib.request, "urlopen", lambda *a, **k: pytest.fail("Mixkit is never asked for a specific subject"))
    kept, refused = B.candidates("specific", "Apollo 11", 1920, 1080)
    assert seen["gsrsearch"].startswith("filetype:video filew:>1919 fileh:>1079 ")
    assert [c["title"] for c in kept] == ["File:Apollo 11 launch.webm"]
    reasons = " | ".join(r for _c, r in refused)
    assert "BY-NC" in reasons and "640x480" in reasons and "off-subject" in reasons
    assert kept[0]["provider"] == "Wikimedia Commons" and kept[0]["relevance"]["terms"] == ["apollo", "11"]


# ── conform: the page path ──────────────────────────────────────────────────────────────────────────────────
def _film_with_clip(tmp_path, fps=25, w=1920, h=1080, provider="Mixkit", lic=B.MIXKIT_LICENSE, **kw):
    film = tmp_path / "film"
    _clip(str(film / "broll" / "city.mp4"), w, h, fps=fps, dur=1.0, **kw)
    page = "https://mixkit.co/free-stock-video/night-walk-through-the-streets-of-a-big-city-40746/"
    rec = {"title": "Night walk through the streets of a big city", "license": lic, "artist": "mixkit",
           "credit": "Mixkit", "provider": provider, "source": page, "license_url": B.MIXKIT_LICENSE_URL,
           "credit_line": "Video: Night walk through the streets of a big city by mixkit (Mixkit #40746) — %s. "
                          "Mixkit Stock Video Free License: https://mixkit.co/license/#videoFree" % page}
    (film / "broll" / "city.mp4.json").write_text(json.dumps(rec))
    return film


@needs_ffmpeg
def test_conform_extracts_native_fps_frames_declared_from_the_clip_and_the_check_credits_it_once(tmp_path):
    film = _film_with_clip(tmp_path, fps=25)
    (film / "images_ok.json").write_text(json.dumps({"img/x.png": {"own": "kept"}, "broll/city/0099.jpg": {"from": "broll/city.mp4"}}))
    rel, n, fps = B.conform(str(film), "broll/city.mp4", 0.2, 0.4, 1280, 720)
    assert (rel, n, fps) == ("broll/city", 10, 25)
    names = sorted(os.listdir(film / "broll" / "city"))
    assert names[0] == "0001.jpg" and len(names) == 10
    from PIL import Image
    assert Image.open(film / "broll" / "city" / "0001.jpg").size == (1280, 720)
    decl = json.loads((film / "images_ok.json").read_text())
    assert decl["img/x.png"] == {"own": "kept"} and "broll/city/0099.jpg" not in decl, "stale frames dropped, others kept"
    assert decl["broll/city/0010.jpg"] == {"from": "broll/city.mp4"}
    # the page names the folder in a template literal, as the toolbox snippet does
    (film / "film.html").write_text("<script>frameSrc(img, `broll/city/${String(n).padStart(4, '0')}.jpg`)</script>")
    assert len(F.film_pictures(str(film))) == 10
    assert F.check_film(str(film)) == []
    lines = F.credit_lines(str(film))
    assert len(lines) == 1 and lines[0].startswith("Video: Night walk") and "(Mixkit #40746)" in lines[0]
    assert "mixkit.co/license/#videoFree" in lines[0]


@needs_ffmpeg
def test_the_mixkit_licence_is_accepted_only_on_a_mixkit_record_and_never_the_restricted_one(tmp_path):
    film = _film_with_clip(tmp_path, provider="Wikimedia Commons")
    B.conform(str(film), "broll/city.mp4", 0, 0.2, 640, 360)
    (film / "film.html").write_text("<script>img.src = 'broll/city/' + pad(n) + '.jpg'</script>")
    bad = F.check_film(str(film))
    assert bad and "Mixkit Stock Video Free License" in bad[0]
    assert not F._license_ok(B.MIXKIT_LICENSE), "a Commons search never accepts it"
    rec = json.loads((film / "broll" / "city.mp4.json").read_text())
    rec.update(provider="Mixkit", license="Mixkit Restricted License")
    (film / "broll" / "city.mp4.json").write_text(json.dumps(rec))
    assert F.check_film(str(film)), "personal projects only: a film may not carry it"
    rec["license"] = B.MIXKIT_LICENSE
    (film / "broll" / "city.mp4.json").write_text(json.dumps(rec))
    assert F.check_film(str(film)) == []


@needs_ffmpeg
def test_conform_refuses_magnifying_a_clip_and_a_clip_without_a_record(tmp_path):
    film = _film_with_clip(tmp_path, w=1280, h=720)
    with pytest.raises(ValueError, match="past its own pixels"):
        B.conform(str(film), "broll/city.mp4", 0, 0.5, 1920, 1080)
    os.remove(film / "broll" / "city.mp4.json")
    with pytest.raises(ValueError, match="no record"):
        B.conform(str(film), "broll/city.mp4", 0, 0.5, 640, 360)
    with pytest.raises(ValueError, match="outside"):
        B.conform(str(film), "../elsewhere.mp4")


@needs_ffmpeg
def test_conform_keeps_a_bt709_clips_colour_and_applies_the_stage_grade(tmp_path):
    """A BT.709 clip written straight to JPEG came out (56, 102, 198) for #3366cc (measured 2026-12-10): the JPEG is
    read as BT.601. The grade is st.finish's formula: y = gain * (x + lift * (1 - x)), then ^(1/gamma), then
    saturation toward Rec.709 luma."""
    from PIL import Image
    film = _film_with_clip(tmp_path, w=640, h=360, src="color=c=0x3366cc:s=640x360:r=30:d=0.5,format=rgb24")
    B.conform(str(film), "broll/city.mp4", 0, 0.1, 640, 360)
    px = Image.open(film / "broll" / "city" / "0001.jpg").convert("RGB").getpixel((320, 180))
    assert all(abs(a - b) <= 4 for a, b in zip(px, (0x33, 0x66, 0xcc))), px
    B.conform(str(film), "broll/city.mp4", 0, 0.1, 640, 360, grade={"lift": 0.1, "gain": [0.5, 1, 1], "saturation": 0})
    px = Image.open(film / "broll" / "city" / "0001.jpg").convert("RGB").getpixel((320, 180))
    x = [0x33 / 255, 0x66 / 255, 0xcc / 255]
    y = [g * (v + 0.1 * (1 - v)) for g, v in zip((0.5, 1, 1), x)]
    luma = 255 * (0.2126 * y[0] + 0.7152 * y[1] + 0.0722 * y[2])
    assert all(abs(c - luma) <= 4 for c in px), (px, luma)
    with pytest.raises(ValueError, match="lift, gamma, gain and saturation"):
        B._grade_filters({"contrast": 1.2})


def test_the_cli_lists_candidates_draws_the_sheet_and_downloads_nothing(tmp_path, mixkit, monkeypatch, capsys):
    monkeypatch.setattr(F, "_get", lambda url, timeout, what: b"not an image")       # previews that will not load
    monkeypatch.setattr(B, "_download", lambda *a, **k: pytest.fail("--candidates downloads nothing"))
    out = tmp_path / "broll" / "city.mp4"
    with pytest.raises(SystemExit) as e:
        B.main(["fetch", "--kind", "generic", "city at night", str(out), "--candidates", "4"])
    text = capsys.readouterr().out
    assert e.value.code == 0 and (tmp_path / "broll" / "city.candidates.jpg").is_file()
    assert "  0  1920x1080 29.97fps" in text and "73 MB" in text and "--pick K" in text
    assert "refused  Top aerial spinning shot" in text and "Restricted License" in text
    assert not out.exists() and not any(p.name.endswith((".mp4", ".part")) for p in tmp_path.rglob("*"))


# ── the user's own footage ──────────────────────────────────────────────────────────────────────────────────
@needs_ffmpeg
def test_a_users_own_clip_is_taken_in_declared_theirs_and_drawn_without_a_credit(tmp_path):
    """A clip the user handed over had no way into a film: ingest refused it and conform wants a licence record
    (2026-12-26)."""
    film, src = tmp_path / "film", tmp_path / "their clips" / "My Harbour 01.MOV"
    film.mkdir()
    _clip(str(src), 1280, 720, fps=30, dur=1.0)
    got = B.add_own(str(film), str(src))
    assert got["clip"] == "broll/my-harbour-01.mov" and (film / got["clip"]).is_file() and src.is_file()
    assert (got["w"], got["h"], got["fps"], got["sound"]) == (1280, 720, 30, False)
    assert (film / got["sheet"]).is_file(), "the frames to look at"
    B.conform(str(film), got["clip"], 0, 0.2, 640, 360)
    (film / "film.html").write_text("<script>img.src = 'broll/my-harbour-01/' + pad(n) + '.jpg'</script>")
    assert len(F.film_pictures(str(film))) == 6
    assert F.check_film(str(film)) == [] and F.credit_lines(str(film)) == []
    # another file of the same name is not written over the first
    other = tmp_path / "day 2" / "My Harbour 01.MOV"
    _clip(str(other), 640, 360, dur=0.5)
    assert B.add_own(str(film), str(other))["clip"] == "broll/my-harbour-01-2.mov"
    assert B.add_own(str(film), str(src))["clip"] == "broll/my-harbour-01.mov", "the same file again is the same clip"


@needs_ffmpeg
def test_a_phone_clip_held_upright_is_measured_upright(tmp_path):
    """A phone stores 1920x1080 plus "turn it 90 degrees"; read as stored, an upright clip was "magnified" by a
    1080x1920 frame and refused, and passed for a landscape one it would have been cropped to a third of."""
    film, flat, up = tmp_path / "film", tmp_path / "flat.mp4", tmp_path / "up.mp4"
    film.mkdir()
    _clip(str(flat), 640, 360, dur=0.5)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(flat), "-c", "copy", str(up)], check=True)
    got = B.add_own(str(film), str(up))
    assert (got["w"], got["h"]) == (360, 640)
    B.conform(str(film), got["clip"], 0, 0.2, 360, 640)
    from PIL import Image
    assert Image.open(film / "broll" / "up" / "0001.jpg").size == (360, 640)


@needs_ffmpeg
def test_a_phones_hdr_clip_comes_out_in_the_pages_colours(tmp_path):
    """An iPhone records HLG in BT.2020 by default; written straight to JPEG its picture is grey and dull. HLG's
    reference white (signal 0.75) is a page's near-white, black stays black, a pure BT.709 red stays red."""
    from PIL import Image
    film = tmp_path / "film"
    (film / "broll").mkdir(parents=True)

    def hlg(rgb709):                                   # a display colour (linear BT.709, 1 = 203 nits) as HLG BT.2020
        import math
        m = ((0.6274, 0.3293, 0.0433), (0.0691, 0.9195, 0.0114), (0.0164, 0.0880, 0.8956))
        d = [203 / 1000 * sum(a * b for a, b in zip(r, rgb709)) for r in m]
        yd = max(1e-9, 0.2627 * d[0] + 0.6780 * d[1] + 0.0593 * d[2])
        e = [v * yd ** (1 / 1.2 - 1) for v in d]
        return [math.sqrt(3 * v) if v <= 1 / 12 else 0.17883277 * math.log(12 * v - 0.28466892) + 0.55991073 for v in e]

    def through(rgb709, trc="arib-std-b67"):
        c = "0x" + "".join("%02x" % round(255 * v) for v in hlg(rgb709))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=%s:s=320x180:r=30:d=0.2,format=rgb24" % c,
                        "-vf", "scale=out_color_matrix=bt2020:out_range=tv,format=yuv420p10le", "-c:v", "libx265",
                        "-x265-params", "log-level=error:lossless=1:colorprim=bt2020:transfer=%s:colormatrix=bt2020nc" % trc,
                        "-color_primaries", "bt2020", "-color_trc", trc, "-colorspace", "bt2020nc", str(tmp_path / "h.mp4")], check=True)
        (film / "broll" / "h.mp4").unlink(missing_ok=True)
        clip = B.add_own(str(film), str(tmp_path / "h.mp4"))
        assert clip["hdr"]
        B.conform(str(film), clip["clip"], 0, 0.1, 320, 180)
        return Image.open(film / "broll" / "h" / "0001.jpg").convert("RGB").getpixel((160, 90))
    white, grey, black, red = through((1, 1, 1)), through((0.18,) * 3), through((0, 0, 0)), through((0.5, 0, 0))
    assert min(white) >= 235 and max(white) - min(white) <= 3, white
    assert all(abs(v - 118) <= 6 for v in grey), grey          # sRGB of 18 % grey
    assert max(black) <= 3, black
    assert abs(red[0] - 188) <= 8 and max(red[1:]) <= 24, red  # sRGB of half-light red


@needs_ffmpeg
def test_the_cli_takes_the_users_clips_and_says_what_each_is(tmp_path, capsys):
    film = tmp_path / "film"
    film.mkdir()
    _clip(str(tmp_path / "a.mp4"), 640, 360, dur=0.5)
    (tmp_path / "b.mp4").write_bytes(b"not a video")
    B.main(["add", str(film), str(tmp_path / "a.mp4")])
    out = capsys.readouterr().out
    assert "broll/a.mp4" in out and "640x360" in out and "conform" in out
    with pytest.raises(SystemExit) as e:
        B.main(["add", str(film), str(tmp_path / "b.mp4")])
    assert e.value.code == 2 and "not a readable video" in capsys.readouterr().err
