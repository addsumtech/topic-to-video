"""broll.py: real b-roll by the routing rule (specific subject -> Commons only; generic scene -> Pexels), recorded in
imagefetch's shape so film_qc "images" and film_deliver's credits handle a clip's frames. No network: the API answers
below are recorded in the shape of the Pexels docs' example and Commons' imageinfo, and every download is a clip
ffmpeg makes here."""
import io
import json
import os
import shutil
import subprocess
import sys
import urllib.error

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import broll as B  # noqa: E402
import imagefetch as F  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
KEY = "sk-test-NOT-A-REAL-KEY-0123456789"


def _video(vid, files, slug="aerial-view-of-a-city-at-night", user="Jane Doe"):
    return {"id": vid, "width": 3840, "height": 2160, "url": "https://www.pexels.com/video/%s-%d/" % (slug, vid),
            "image": "https://images.pexels.com/videos/%d/x.jpeg" % vid, "duration": 12,
            "user": {"id": 1, "name": user, "url": "https://www.pexels.com/@jane"},
            "video_files": [dict(id=k, quality="hd", file_type="video/mp4", width=w, height=h, fps=fps,
                                 link="https://videos.pexels.com/video-files/%d/%d_%dx%d.mp4" % (vid, k, w, h))
                            for k, (w, h, fps) in enumerate(files)],
            "video_pictures": [{"id": n, "nr": n, "picture": "https://images.pexels.com/videos/%d/pictures/preview-%d.jpg"
                                % (vid, n)} for n in range(15)]}


RECORDED = {"page": 1, "per_page": 15, "total_results": 3, "videos": [
    _video(11, [(1280, 720, 25), (1920, 1080, 25), (3840, 2160, 25)]),                # fills, but 25 fps
    _video(12, [(640, 360, 30), (1280, 720, 30)], slug="city-traffic"),               # never fills 1920 x 1080
    _video(13, [(3840, 2160, 29.97), (2560, 1440, 29.97), (1920, 1080, 29.97), (960, 540, 29.97)], slug="city-lights")]}


class _Resp(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def pexels(monkeypatch):
    seen = []

    def urlopen(req, timeout=None):
        seen.append(req)
        return _Resp(json.dumps(RECORDED).encode(), {"X-Ratelimit-Remaining": "19000"})
    monkeypatch.setattr(B.urllib.request, "urlopen", urlopen)
    return seen


def _clip(path, w=1920, h=1080, fps=30, dur=1.0, src=None, tag709=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    src = src or "testsrc2=s=%dx%d:r=%s:d=%s" % (w, h, fps, dur)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src]
    if tag709:
        cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
    subprocess.run(cmd + ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", path], check=True)


# ── the key ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_key_comes_from_env_else_a_600_file_and_is_refused_loudly_without_one(tmp_path, monkeypatch):
    kf = tmp_path / "pexels_key"
    monkeypatch.setattr(B, "_KEY_FILE", str(kf))
    monkeypatch.setenv("PEXELS_API_KEY", KEY)
    assert B.api_key() == KEY
    monkeypatch.delenv("PEXELS_API_KEY")
    with pytest.raises(B.BrollError) as e:
        B.api_key()
    assert e.value.kind == "key" and "PEXELS_API_KEY" in str(e.value)
    kf.write_text(KEY + "\n")
    os.chmod(kf, 0o644)
    with pytest.raises(B.BrollError, match="chmod 600"):
        B.api_key()
    os.chmod(kf, 0o600)
    assert B.api_key() == KEY


def test_a_generic_fetch_without_a_key_asks_nothing_of_the_network(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "_KEY_FILE", str(tmp_path / "none"))
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    monkeypatch.setattr(B.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no request without a key"))
    with pytest.raises(SystemExit) as e:
        B.main(["fetch", "--kind", "generic", "office at work", str(tmp_path / "broll" / "o.mp4")])
    assert e.value.code == 2


@pytest.mark.parametrize("code,kind", [(401, "key"), (403, "key"), (429, "rate-limit"), (503, "server")])
def test_a_refused_request_says_so_and_never_shows_the_key(monkeypatch, code, kind):
    def urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
    monkeypatch.setattr(B.urllib.request, "urlopen", urlopen)
    with pytest.raises(B.BrollError) as e:
        B.search_pexels("office at work", KEY, 1920, 1080)
    assert e.value.kind == kind and KEY not in str(e.value)
    if kind != "key":
        assert "NOT a finding that no footage exists" in str(e.value)


# ── the routing rule ────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("q", ["Tokyo street at night", "iPhone on a desk", "1980s office", "street in 1997",
                               "Élysée palace"])
def test_a_generic_query_naming_a_specific_subject_is_refused_not_searched(q, pexels):
    with pytest.raises(ValueError, match="kind specific"):
        B.candidates("generic", q, 1920, 1080, key=KEY)
    assert not pexels


def test_a_lower_case_scene_is_searched_and_a_capital_is_fine_for_a_specific_subject():
    assert B.check_query("generic", "busy city street at night") is None
    assert B.check_query("generic", "hands typing on a laptop keyboard") is None
    assert B.check_query("specific", "Apollo 11 launch 1969") is None


# ── Pexels ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_pexels_search_sends_the_key_only_as_a_header_and_asks_for_the_frame(pexels):
    kept, refused = B.search_pexels("city at night", KEY, 1920, 1080, film_fps=30)
    req = pexels[0]
    assert req.get_header("Authorization") == KEY and KEY not in req.full_url
    assert req.full_url.startswith(B.PEXELS_SEARCH) and "orientation=landscape" in req.full_url and "size=medium" in req.full_url
    # a 9:16 film asks for portrait
    B.search_pexels("city at night", KEY, 1080, 1920)
    assert "orientation=portrait" in pexels[1].full_url


def test_pexels_keeps_what_fills_the_frame_cadence_first_and_picks_the_smallest_such_file(pexels):
    kept, refused = B.search_pexels("city at night", KEY, 1920, 1080, film_fps=30)
    assert [c["id"] for c in kept] == [13, 11], "29.97 fps ranks before 25 fps on a 30 fps film"
    assert (kept[0]["width"], kept[0]["height"], kept[0]["fps"]) == (1920, 1080, 29.97)
    assert kept[0]["file_url"].endswith("_1920x1080.mp4")
    assert [c["id"] for c, _r in refused] == [12] and "1280x720" in refused[0][1]
    c = kept[0]
    assert c["license"] == "Pexels License" and c["license_url"] == "https://www.pexels.com/license/"
    assert c["artist"] == "Jane Doe" and c["author_url"] == "https://www.pexels.com/@jane"
    assert c["title"] == "city lights" and len(c["previews"]) == 2 and c["previews"][0].endswith("preview-0.jpg")
    assert "bad light" in c["restrictions"] and "endorsement" in c["restrictions"]


def test_cadence_fits_only_whole_multiples_of_the_film_rate():
    assert B._cadence_fits(30, 30) and B._cadence_fits(29.97, 30) and B._cadence_fits(60, 30) and B._cadence_fits(59.94, 30)
    assert not B._cadence_fits(25, 30) and not B._cadence_fits(24, 30) and not B._cadence_fits(None, 30)
    assert not B._cadence_fits(15, 30) and B._cadence_fits(25, 25)


@needs_ffmpeg
def test_fetch_measures_the_download_and_writes_a_record_film_qc_and_the_credits_read(tmp_path, pexels, monkeypatch):
    film = tmp_path / "film"
    sizes = iter([(1280, 720), (1920, 1080)])        # the first file is smaller than the API said: refused, removed

    def fake_download(url, out_path, timeout=120):
        w, h = next(sizes)
        _clip(out_path, w, h, fps=30, dur=0.5)
    monkeypatch.setattr(B, "_download", fake_download)
    out = film / "broll" / "city.mp4"
    meta = B.fetch("generic", "city at night", str(out), 1920, 1080, key=KEY)
    assert meta and (meta["pixel_width"], meta["pixel_height"], meta["fps"]) == (1920, 1080, 30)
    assert meta["provider"] == "Pexels" and meta["source"].startswith("https://www.pexels.com/video/")
    assert KEY not in out.with_name("city.mp4.json").read_text()
    for k in ("title", "license", "artist", "credit", "source", "license_url", "restrictions", "relevance", "pixel_width"):
        assert k in meta, k                                  # imagefetch's sidecar shape
    line = meta["credit_line"]
    assert line.startswith("Video by Jane Doe on Pexels") and "pexels.com/@jane" in line and "pexels.com/license" in line


def test_pick_past_the_list_is_refused(pexels):
    with pytest.raises(ValueError, match="--candidates"):
        B.fetch("generic", "city at night", "/nonexistent/x.mp4", 1920, 1080, pick=5, key=KEY)


def test_nothing_usable_returns_none_and_points_to_the_generated_fallback(pexels, capsys):
    why = []
    assert B.fetch("generic", "city at night", "/nonexistent/x.mp4", 7680, 4320, key=KEY, why=why) is None
    assert any("imagegen" in w and "photo_depth" in w and "generated" in w for w in why)


def test_the_contact_sheet_credits_pexels_and_draws_each_candidate(tmp_path, pexels, monkeypatch):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), (200, 40, 40)).save(buf, "JPEG")
    monkeypatch.setattr(F, "_get", lambda url, timeout, what: buf.getvalue())
    kept, _r = B.search_pexels("city at night", KEY, 1920, 1080)
    sheet = tmp_path / "x.candidates.jpg"
    B.candidate_sheet(kept, str(sheet))
    im = Image.open(sheet).convert("RGB")
    assert im.size == (2 * (2 * 300 + 12), 30 + 169 + 48)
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
    monkeypatch.setattr(B.urllib.request, "urlopen", lambda *a, **k: pytest.fail("Pexels is never asked for a specific subject"))
    kept, refused = B.candidates("specific", "Apollo 11", 1920, 1080)
    assert seen["gsrsearch"].startswith("filetype:video filew:>1919 fileh:>1079 ")
    assert [c["title"] for c in kept] == ["File:Apollo 11 launch.webm"]
    reasons = " | ".join(r for _c, r in refused)
    assert "BY-NC" in reasons and "640x480" in reasons and "off-subject" in reasons
    assert kept[0]["provider"] == "Wikimedia Commons" and kept[0]["relevance"]["terms"] == ["apollo", "11"]


# ── conform: the page path ──────────────────────────────────────────────────────────────────────────────────
def _film_with_clip(tmp_path, fps=25, w=1920, h=1080, provider="Pexels", lic="Pexels License", **kw):
    film = tmp_path / "film"
    _clip(str(film / "broll" / "city.mp4"), w, h, fps=fps, dur=1.0, **kw)
    rec = {"title": "city lights", "license": lic, "artist": "Jane Doe", "credit": "Pexels", "provider": provider,
           "source": "https://www.pexels.com/video/city-lights-13/", "license_url": B.PEXELS_LICENSE_URL,
           "credit_line": "Video by Jane Doe on Pexels — https://www.pexels.com/video/city-lights-13/ "
                          "(https://www.pexels.com/@jane). Pexels License: https://www.pexels.com/license/"}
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
    assert len(lines) == 1 and lines[0].startswith("Video by Jane Doe on Pexels") and "pexels.com/license" in lines[0]


@needs_ffmpeg
def test_the_pexels_licence_is_accepted_only_on_a_pexels_record(tmp_path):
    film = _film_with_clip(tmp_path, provider="Wikimedia Commons")
    B.conform(str(film), "broll/city.mp4", 0, 0.2, 640, 360)
    (film / "film.html").write_text("<script>img.src = 'broll/city/' + pad(n) + '.jpg'</script>")
    bad = F.check_film(str(film))
    assert bad and "Pexels License" in bad[0]
    assert not F._license_ok("Pexels License"), "a Commons search never accepts it"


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


def test_the_cli_lists_candidates_draws_the_sheet_and_downloads_nothing(tmp_path, pexels, monkeypatch, capsys):
    monkeypatch.setenv("PEXELS_API_KEY", KEY)
    monkeypatch.setattr(F, "_get", lambda url, timeout, what: b"not an image")       # previews that will not load
    monkeypatch.setattr(B, "_download", lambda *a, **k: pytest.fail("--candidates downloads nothing"))
    out = tmp_path / "broll" / "city.mp4"
    with pytest.raises(SystemExit) as e:
        B.main(["fetch", "--kind", "generic", "city at night", str(out), "--candidates", "4"])
    text = capsys.readouterr().out
    assert e.value.code == 0 and (tmp_path / "broll" / "city.candidates.jpg").is_file()
    assert "  0  1920x1080 29.97fps" in text and "refused  city traffic" in text and "--pick K" in text
    assert KEY not in text and not out.exists()
