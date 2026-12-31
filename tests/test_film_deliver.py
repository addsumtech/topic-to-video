"""film_deliver: the subtitles timed on the voice's words, a cover from the FINAL film with its captions hidden, and the
graded encode; loud when the cover could not hide a caption."""
import json
import os
import subprocess
import sys

import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "film_deliver.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import film_deliver as fd  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None

TL = {"duration": 4.0, "lines": [
    {"id": "l01", "text": "Hand it the work. Keep the final say.", "start": 0.5, "end": 3.0,
     "words": [{"w": w, "t": t} for w, t in [("Hand", 0.55), ("it", 0.8), ("the", 0.9), ("work.", 1.0),
                                              ("Keep", 1.8), ("the", 2.0), ("final", 2.15), ("say.", 2.5)]]}]}


def test_subtitles_start_on_their_first_word():
    s = fd.srt(TL)
    blocks = [b.split("\n") for b in s.strip().split("\n\n")]
    assert len(blocks) == 2, s
    assert blocks[0][1].startswith("00:00:00,5") and blocks[0][2] == "Hand it the work."
    # each later chunk appears CAPTION_LEAD (0.1 s) before its first word ("Keep" at 1.8 s): the classic rule, kept
    assert blocks[1][1].startswith("00:00:01,700") and blocks[1][2] == "Keep the final say."


def _film(d, page=True):
    (d / "timeline.json").write_text(json.dumps(TL))
    (d / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 120, "cuts": [],
                                              "segments": [{"id": "s01", "start": 0, "end": 120}]}))
    (d / "shot_plan.json").write_text(json.dumps({"shots": [{"id": "s01", "start": 0, "end": 4, "hero": True}]}))
    (d / "work" / "frames").mkdir(parents=True)
    for i in range(120):
        Image.new("RGB", (640, 360), (20, 30, 60)).save(d / "work" / "frames" / ("f_%05d.jpg" % i))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=4", str(d / "mix.wav")], check=True)
    if page:
        (d / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#103050">
<div data-caption style="position:absolute;left:0;right:0;top:900px;height:120px;background:#ff0000"></div>
<script>window.seek = (t) => {};</script></body></html>""")
        recorded(d)
    return d


def recorded(d):
    """The frames as film_frames.py leaves them: drawn from the page as it is now."""
    import made_from
    made_from.frames_done(str(d), os.path.join("work", "frames"), range(120), "film.html", 30,
                          {"film.html": made_from.stamp(str(d / "film.html"))})


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_encode_srt_and_a_cover_without_its_caption(tmp_path):
    d = _film(tmp_path)
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--encode", "--audio", "mix.wav", "--no-copy"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "captions hidden" in r.stdout
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                            str(d / "final.mp4")], capture_output=True, text=True).stdout.split()
    assert probe == ["video", "audio"]
    assert (d / "final.srt").read_text().count(" --> ") == 2
    px = Image.open(d / "out.cover.png").convert("RGB").getpixel((960, 960))
    assert px[0] < 100, "the red caption box was not hidden on the cover: %s" % (px,)


PHRASED = """<!doctype html><html><body style="margin:0;background:#103050">
<div data-caption style="position:absolute;left:0;right:0;top:960px;color:#fff;font:56px sans-serif"></div>
<script>const c = document.querySelector('[data-caption]');
window.seek = (t) => { c.textContent = t >= 0.5 && t < 1.0 ? 'Hand it' : t >= 1.0 && t < 1.7 ? 'the work.'
  : t >= 1.7 && t < 3.0 ? 'Keep the final say.' : ''; };</script></body></html>"""


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_the_srt_is_the_captions_the_page_shows(tmp_path):
    # the slide-maker intro (2026-12-02): final.srt had the classic chunker's 32 cues, the film burned 48 phrase-split
    (tmp_path / "film.html").write_text(PHRASED)
    cues = fd.page_captions(str(tmp_path), "film.html", 4.0)
    assert [c[2] for c in cues] == ["Hand it", "the work.", "Keep the final say."], cues
    assert [(round(a, 2), round(b, 2)) for a, b, _ in cues] == [(0.5, 1.0), (1.0, 1.7), (1.7, 3.0)], cues
    s = fd.srt_text(cues)
    assert s.count(" --> ") == 3 and s.split("\n")[1] == "00:00:00,500 --> 00:00:01,000", s


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_heavy_film_is_asked_for_its_captions_a_little_at_a_time_and_without_drawing(tmp_path):
    # one call for a whole 47 s film of armies ran past the 300 s a call may take, after the encode (2026-12-31)
    import _filmpage as fp
    (tmp_path / "film.html").write_text(PHRASED.replace("window.seek = (t) => {", "window.Toon = {dry: false}; window.drawn = 0; window.seek = (t) => { if (!Toon.dry) window.drawn++;"))
    port, srv = fp.serve(str(tmp_path))
    pg = fp.FilmPage(port, "film.html")
    try:
        asked, ev = [], pg.ev
        pg.ev = lambda js, *a: (asked.append(js), ev(js, *a))[1]
        before = ev("window.drawn")
        cues = fd.page_cues(pg, 12.0)
        assert [c[2] for c in cues] == ["Hand it", "the work.", "Keep the final say."], cues
        assert len(asked) == 1 + -(-121 // fd.CUE_BATCH)
        assert ev("window.drawn") == before and ev("Toon.dry") is False
    finally:
        pg.close()
        srv.shutdown()


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_frames_nobody_recorded_are_not_encoded_against_another_page_without_a_written_reason(tmp_path):
    # the slide-maker intro (2026-12-02): film.html edited, only some shots re-rendered, the film encoded; a full
    # re-render showed the s21 fix missing from final.mp4
    import made_from
    d = _film(tmp_path)
    doc = json.loads((d / "_made.json").read_text())
    k = doc["frames"]["work/frames"]["ranges"][0][2]
    doc["frames"]["work/frames"]["ranges"] = [[0, 10, k], [20, 40, k], [41, 120, k]]      # 10-19 and 40: from somewhere else
    (d / "_made.json").write_text(json.dumps(doc))
    assert made_from.frames_state(str(d), total=120)["unknown"] == [(10, 19), (40, 40)]
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--encode", "--audio", "mix.wav", "--no-copy"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and not (d / "final.mp4").exists(), r.stdout + r.stderr
    assert "11 frame(s) with no record" in r.stderr and "f_00010-00019, f_00040" in r.stderr, r.stderr
    assert "film_frames.py %s" % d in r.stderr and "--stale-ok" in r.stderr, r.stderr
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--encode", "--audio", "mix.wav", "--no-copy",
                        "--stale-ok", "only the colour of s09's title changed"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and (d / "final.mp4").exists(), r.stdout + r.stderr
    assert "only the colour of s09's title changed" in (d / "NOTES.md").read_text()
    led = [json.loads(ln) for ln in (d / "_renders.jsonl").read_text().splitlines()]
    assert led[-1]["stale"] == [[10, 19], [40, 40]] and "s09's title" in led[-1]["purpose"], led


def test_without_a_page_the_cover_says_it_carries_a_caption(tmp_path):
    d = _film(tmp_path, page=False)
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--encode", "--audio", "mix.wav", "--no-copy"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "WITH its caption" in r.stdout, r.stdout + r.stderr


def test_missing_inputs_are_refused(tmp_path):
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 2 and "no video at" in r.stderr     # no plan and no timeline: a stand-alone shot, unencoded


def test_a_frame_is_as_good_at_60_as_at_30(tmp_path):
    """x264 spends by the second: twice the frames, and each was coarser; a night sky banded"""
    import numpy as np
    assert fd.crf_at(17, 30) == fd.crf_at(17, 24) == "17" and fd.crf_at(17, 60) == "14.6"      # a film at 30 is made as it always was
    fr = tmp_path / "work" / "frames"
    fr.mkdir(parents=True)
    y, x = np.mgrid[0:180, 0:320]
    rng = np.random.default_rng(1)
    for i in range(60):
        im = 20 + 25 * y / 180 + 60 * (np.hypot(x - 40 - 3 * i, y - 90) < 25) + rng.normal(0, 1.2, (180, 320))
        Image.fromarray(np.dstack([im, im, im * 1.3]).clip(0, 255).astype("uint8")).save(fr / ("f_%05d.jpg" % i), quality=95)
    size = {}
    for fps in (30, 60):
        (tmp_path / "timeline.json").write_text(json.dumps({"fps": fps, "duration": 60 / fps, "lines": []}))
        out = tmp_path / ("v%d.mp4" % fps)
        fd.encode(str(tmp_path), str(fr), None, str(out), 3)
        size[fps] = out.stat().st_size
        assert fd.video_fps(str(out)) == fps
    assert abs(size[60] / size[30] - 1) < .08, size


def test_a_share_copy_is_made_beside_the_master_and_capped(tmp_path):
    import film_deliver as fd
    d = _film(tmp_path)
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--encode", "--audio", "mix.wav", "--no-copy"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    sh = d / "final.share.mp4"
    assert sh.exists() and "final.share.mp4" in r.stdout
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(sh)],
                           capture_output=True, text=True).stdout.split()
    assert probe == ["video", "audio"]
    # over the cap, the copy is re-encoded at a bitrate that fits (a tiny cap stands in for a long, rich film)
    sh.unlink()
    out = fd.share(str(d / "final.mp4"), cap_mb=0.01)
    assert os.path.getsize(out) < os.path.getsize(d / "final.mp4") * 4      # it ran the capped encode and finished
    assert abs(fd.video_seconds(out) - fd.video_seconds(str(d / "final.mp4"))) < .2      # the first pass stops at the cap; what is delivered is whole


def test_deliver_hands_over_the_share_copy_and_the_credits_when_the_film_has_them(tmp_path):
    import deliver
    d = tmp_path / "film"
    d.mkdir()
    (d / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 30, "frames": 3}))
    for f in ("final.mp4", "final.share.mp4", "final.credits.txt"):
        (d / f).write_bytes(b"x")
    to = tmp_path / "desk"
    to.mkdir()
    got = [os.path.basename(p) for p in deliver.deliver(str(d), to=str(to))]
    assert any(p.endswith(" - share.mp4") for p in got) and any(p.endswith(" - credits.txt") for p in got), got


def test_a_delivered_film_is_remembered_as_a_strip_for_the_next_designer(tmp_path, monkeypatch):
    # no anchor bias (2026-11-26): the designer looks at every film the skill delivered and designs away from them
    import subprocess as sp
    from PIL import Image
    v = tmp_path / "my_film" / "final.mp4"
    v.parent.mkdir()
    sp.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1920x1080:d=3:r=30", "-pix_fmt", "yuv420p", str(v)],
           check=True)
    monkeypatch.setenv("TTV_FILMS", str(tmp_path / "films"))
    out = fd.remember(str(v.parent), str(v))
    assert out == str(tmp_path / "films" / "my_film.jpg")
    im = Image.open(out)
    assert im.size == (1440, 540)
    tiles = {im.crop(((k % 3) * 480, (k // 3) * 270, (k % 3 + 1) * 480, (k // 3 + 1) * 270)).tobytes() for k in range(6)}
    assert len(tiles) == 6, "six different moments of the film"


PAGE_T = """<!doctype html><html><body style="margin:0"><canvas id="c" width="640" height="360"></canvas><script>
const g = document.getElementById('c').getContext('2d');
window.seek = (t) => { g.fillStyle = '#204060'; g.fillRect(0, 0, 640, 360); g.fillStyle = '#ffffff';
  g.fillRect(40 + 100 * t, 150, 60, 60); %s };</script></body></html>"""


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_frames_too_slow_to_draw_again_are_sampled_against_the_page_not_taken_on_trust(tmp_path, monkeypatch, capsys):
    """The Claude intro (2026-12-04): eight page edits, each encode needed a human --stale-ok. On a page too slow to draw
    all its stale frames again (test_made_from.py has the ones that are), a sample is drawn: an edit that reaches none of
    them passes, and is said and recorded as sampled; a change that reaches them is named."""
    monkeypatch.setattr(fd, "REDRAW_MAX_S", 0)
    import made_from
    d = _film(tmp_path, page=False)
    (d / "film.html").write_text(PAGE_T % "")
    frames = os.path.join(ROOT, "scripts", "film_frames.py")
    subprocess.run([sys.executable, frames, str(d), "--probe", "0"], check=True, capture_output=True, timeout=300)
    # a comment added, nothing it draws changed: sampled, no reason asked
    (d / "film.html").write_text(PAGE_T % "" + "<!-- checked -->")
    assert fd.bring_up_to_date(str(d), os.path.join("work", "frames"), 120) is None
    assert "13 of them sampled against the page, all alike" in capsys.readouterr().out
    st = made_from.frames_state(str(d), total=120, fps=30)
    assert (st["stale"], st["unknown"], st["sampled"]) == ([], [], 120), st
    # a word added from 1.5 s to 2.0 s: those frames now differ, and the encode is refused naming them
    (d / "film.html").write_text(PAGE_T % "if (t >= 1.5 && t < 2.0) { g.fillStyle = '#ffcc00'; g.fillRect(400, 40, 180, 40); }")
    why = fd.bring_up_to_date(str(d), os.path.join("work", "frames"), 120)
    assert "f_00050 (1.67 s)" in why and "f_00040" not in why.split("differently")[1], why


def test_a_silent_stand_alone_shot_is_delivered_without_a_plan_a_timeline_or_a_mix(tmp_path):
    """The astra trial (2026-12-13) encoded its three Blender shots by hand: film_deliver needed _plan.json,
    timeline.json and frames named f_NNNNN.jpg, and a stand-alone shot has none of them."""
    rgba = tmp_path / "clips" / "shot" / "rgba"
    rgba.mkdir(parents=True)
    for i in range(1, 46):                                       # blender_clip.py --env: opaque, numbered from 1
        Image.new("RGB", (320, 180), (10 + 4 * i, 40, 90)).save(rgba / ("%04d.png" % i))
    hdr = tmp_path / "assets" / "polyhaven" / "forest_slope" / "forest_slope_2k.hdr"   # asset_fetch.py's record
    hdr.parent.mkdir(parents=True)
    hdr.write_bytes(b"x")
    (tmp_path / "assets" / "polyhaven" / "forest_slope" / "forest_slope_2k.hdr.json").write_text(json.dumps(
        {"title": "Forest Slope", "license": "CC0", "artist": "Andreas Mischok", "provider": "Poly Haven",
         "source": "https://polyhaven.com/a/forest_slope", "fetched_by": "asset_fetch"}))
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--encode", "--frames", "clips/shot/rgba", "--no-copy"],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=codec_type,nb_read_frames",
                            "-of", "csv=p=0", str(tmp_path / "final.mp4")], capture_output=True, text=True).stdout.split()
    assert probe == ["video,45"], probe                          # every frame, from the first, and no audio stream
    assert "no subtitles" in r.stdout and not (tmp_path / "final.srt").exists()
    assert (tmp_path / "final.credits.txt").read_text() == (
        "Assets\nForest Slope — Andreas Mischok · CC0 · Poly Haven. https://polyhaven.com/a/forest_slope\n")
    assert (tmp_path / "out.cover.png").exists() and (tmp_path / "final.share.mp4").exists()
    import deliver_check
    assert deliver_check.film_video(str(tmp_path)) == str(tmp_path / "final.mp4")
    (tmp_path / "audio").mkdir()                                 # a mix without its timeline is still refused
    (tmp_path / "audio" / "mix.wav").write_bytes(b"RIFF")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--no-copy"], capture_output=True, text=True)
    assert r.returncode == 2 and "needs its timeline.json" in r.stderr


def test_a_stretch_with_its_audio_encodes_and_the_audio_starts_at_the_stretch(tmp_path):
    """encode(start, count) with audio: ffmpeg refused it (-frames:v landed before the audio input, 2026-12-18), and a
    stretch's sound must be the film's sound at that time, not the film's first seconds."""
    fr = tmp_path / "frames"
    fr.mkdir()
    for i in range(60):          # film_frames.py's own naming, from 0
        Image.new("RGB", (64, 64), (i * 4, 0, 0)).save(fr / ("f_%05d.jpg" % i))
    wav = tmp_path / "a.wav"     # 2 s: silence for the first second, a tone in the second
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=1", "-f", "lavfi",
                    "-i", "sine=f=440:r=48000:d=1", "-filter_complex", "[0][1]concat=n=2:v=0:a=1", str(wav)], check=True)
    out = tmp_path / "s.mp4"
    fd.encode(str(tmp_path), str(fr), str(wav), str(out), 0, start=30, count=30)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,nb_frames,duration",
                            "-of", "json", str(out)], capture_output=True, text=True, check=True)
    st = {s["codec_type"]: s for s in json.loads(probe.stdout)["streams"]}
    assert int(st["video"]["nb_frames"]) == 30 and "audio" in st
    vol = subprocess.run(["ffmpeg", "-v", "info", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    mean = float(vol.split("mean_volume:")[1].split("dB")[0])
    assert mean > -40, "the stretch's audio is the tone (film seconds 1-2), not the opening silence: %s dB" % mean


def test_a_film_planned_at_24_fps_is_drawn_verified_and_encoded_at_24(tmp_path):
    """The heartbeat film (2026-12-23) is 24 fps: the encode wrote `-framerate 30`, so 97 s of picture would have run
    in 78 s under a 97 s sound, and the capture tool counted 77.77 s of film."""
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 24, "frames": 48}))
    fr = tmp_path / "work" / "frames"
    fr.mkdir(parents=True)
    for i in range(48):
        Image.new("RGB", (64, 64), (i * 5, 0, 0)).save(fr / ("f_%05d.jpg" % i))
    assert _c.plan_fps(str(tmp_path)) == 24 and _c.plan_fps(str(tmp_path / "work")) == 30     # no plan: 30
    out = tmp_path / "final.mp4"
    fd.encode(str(tmp_path), str(fr), None, str(out), 0)
    st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=r_frame_rate,nb_frames,duration",
                                    "-of", "json", str(out)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    assert st["r_frame_rate"] == "24/1" and int(st["nb_frames"]) == 48 and abs(float(st["duration"]) - 2.0) < 0.01, st
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), "--encode", "--from", "24", "--to", "48"],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "(1.00 s)" in r.stdout, r.stdout + r.stderr


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_24_fps_film_is_captured_and_verified_at_its_own_rate(tmp_path):
    (tmp_path / "_plan.json").write_text(json.dumps({"video": "final.mp4", "fps": 24, "frames": 48}))
    (tmp_path / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#000">
<div id=b style="position:absolute;inset:0"></div>
<script>window.seek = (t) => { b.style.background = t >= 1.0 - 1e-6 ? '#ffffff' : '#000000'; };</script></body></html>""")
    frames = os.path.join(ROOT, "scripts", "film_frames.py")
    subprocess.run([sys.executable, frames, str(tmp_path), "--probe", "0"], check=True, capture_output=True, timeout=300)
    lum = [Image.open(tmp_path / "work" / "frames" / ("f_%05d.jpg" % i)).convert("L").getpixel((500, 500)) for i in (23, 24)]
    assert lum[0] < 20 and lum[1] > 235, "frame 24 of a 24 fps film is second 1: %s" % lum
    picks, changed = fd.verify_stale(str(tmp_path), str(tmp_path / "work" / "frames"), [(0, 47)])
    assert len(picks) > 3 and not changed, changed
