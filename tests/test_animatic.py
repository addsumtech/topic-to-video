"""animatic: the boards cut to the real voice clock — own boards first, then the hero keyframes, else a grey card that
says BOARD MISSING; --page captures the film's own page; the voice is laid at the timeline's line starts."""
import json
import os
import subprocess
import sys

import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "animatic.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import animatic  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None


def _film(d):
    (d / "voice").mkdir()
    for name, freq in (("l01", 440), ("l02", 660)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=%d:d=1.0" % freq,
                        str(d / "voice" / ("%s.mp3" % name))], check=True)
    (d / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 3.0, "lines": [
        {"id": "l01", "text": "The first line.", "start": 0.2, "end": 1.2, "clip": "voice/l01.mp3", "trim": [0, 1.0]},
        {"id": "l02", "text": "The second line.", "start": 1.8, "end": 2.8, "clip": "voice/l02.mp3", "trim": [0, 1.0]}]}))
    (d / "shot_plan.json").write_text(json.dumps({"shots": [
        {"id": "s01", "start": 0, "end": 1.0, "technique": "open"},
        {"id": "s02", "start": 1.0, "end": 2.0, "technique": "the hero", "hero": True},
        {"id": "s03", "start": 2.0, "end": 3.0, "technique": "close"}],
        "objects_note": "a test film of plain colour cards: no recurring object",
        "physics_note": "colour cards: no physical process shown",
        "register": "designed", "register_why": "a test of colour cards: nothing real to show"}))
    (d / "content_plan.json").write_text(json.dumps({"subject": "story"}))
    (d / "design" / "keyframes").mkdir(parents=True)
    Image.new("RGB", (1920, 1080), (200, 40, 40)).save(d / "design" / "keyframes" / "kf1.png")     # red: the hero
    (d / "design" / "boards").mkdir()
    Image.new("RGB", (1920, 1080), (40, 40, 200)).save(d / "design" / "boards" / "s01.png")       # blue: own board
    (d / "design" / "treatment.md").write_text("**s03 · 2.0-3.0 · close.** The lockup holds.\n")
    return d


def _frame(video, t):
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(video), "-frames:v", "1", "-f", "image2pipe",
                        "-vcodec", "png", "-"], capture_output=True, check=True)
    import io
    return Image.open(io.BytesIO(p.stdout)).convert("RGB")


def test_boards_in_priority_order_and_the_missing_one_named(tmp_path):
    d = _film(tmp_path)
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert "1 BOARD MISSING: s03" in r.stdout, r.stdout
    out = d / "design" / "animatic.mp4"
    assert _frame(out, 0.5).getpixel((320, 150))[2] > 150, "s01 shows its own board (blue)"
    assert _frame(out, 1.5).getpixel((320, 150))[0] > 150, "the hero shot shows the hero keyframe (red)"
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True).stdout.split()
    assert probe == ["video", "audio"], probe


def test_the_voice_sits_on_the_timeline(tmp_path):
    d = _film(tmp_path)
    va = animatic._voice(str(d), json.load(open(d / "timeline.json"))["lines"], 3.0, str(tmp_path / "v.wav"))
    import numpy as np
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", va, "-ac", "1", "-ar", "8000", "-f", "f32le", "-"], capture_output=True)
    x = np.abs(np.frombuffer(p.stdout, np.float32))
    loud = lambda a, b: x[int(a * 8000):int(b * 8000)].mean()   # noqa: E731
    assert loud(0.4, 1.0) > 0.03 and loud(1.3, 1.7) < 0.005 and loud(2.0, 2.6) > 0.03, "lines at 0.2 s and 1.8 s, silence between"


def test_treatment_paragraphs_are_read_per_shot(tmp_path):
    p = tmp_path / "t.md"
    p.write_text("**s01 · 0-4 · open.** The window at night.\nMore of it.\n\n**s02 · 4-9.** Day.\n")
    t = animatic.treatment_lines(str(p))
    assert t["s01"].endswith("The window at night. More of it.") and t["s02"].endswith("Day.")


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_page_mode_captures_the_films_own_frames(tmp_path):
    d = _film(tmp_path)
    for p in (d / "design" / "boards").glob("*"):
        p.unlink()
    for p in (d / "design" / "keyframes").glob("*"):
        p.unlink()
    (d / "film.html").write_text("""<!doctype html><html><body style="margin:0"><canvas id="c" width="1920" height="1080"></canvas>
<script>const g = document.getElementById('c').getContext('2d');
window.seek = (t) => { g.fillStyle = t < 1 ? '#00ff00' : '#ffff00'; g.fillRect(0, 0, 1920, 1080); };</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0 and "0 BOARD MISSING" in r.stdout, r.stdout + r.stderr
    a, b = _frame(d / "design" / "animatic.mp4", 0.5), _frame(d / "design" / "animatic.mp4", 2.5)
    assert a.getpixel((320, 150))[1] > 200 and a.getpixel((320, 150))[0] < 80, "s01 drawn by the page (green)"
    assert b.getpixel((320, 150))[0] > 200 and b.getpixel((320, 150))[1] > 200, "s03 drawn by the page (yellow)"
    led = [json.loads(ln) for ln in (d / "_renders.jsonl").read_text().splitlines()]
    assert [(e["tool"], e["frames"], e["composited"]) for e in led] == [("animatic.py", 9, 36)], led   # 3 shots x 3 captures


def test_missing_inputs_are_refused(tmp_path):
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 2 and "needs shot_plan.json and timeline.json" in r.stderr


def test_wrap_fits_the_width_in_both_scripts_and_never_starts_a_line_with_closing_punctuation():
    f = animatic._font(36)
    zh = animatic.wrap("所以中午，你不看太阳，随便看哪一块天，看到的都是被分子弹开的蓝光，它们从四面八方来到你的眼睛里。", f, 600)
    en = animatic.wrap("They message each other, and pass the work along. You are not the router anymore.", f, 600)
    for lines in (zh, en):
        assert len(lines) >= 2 and all(f.getlength(l) <= 600 + f.getlength("，") for l in lines), lines
    assert not any(l[0] in "，。、；：！？" for l in zh), zh
    assert "".join(zh) == "所以中午，你不看太阳，随便看哪一块天，看到的都是被分子弹开的蓝光，它们从四面八方来到你的眼睛里。"


@pytest.mark.skipif(not CHROME, reason="needs Chrome")
def test_page_mode_draws_the_caption_at_its_home_and_a_shot_covering_the_home_is_red(tmp_path):
    # Apollo 2026-11-26: the animatic showed the line only under the picture, and the shots were re-framed for the
    # captions after approval. Now the caption is ON the picture at its home, and a shot parked on it fails here.
    d = _film(tmp_path)
    for p in list((d / "design" / "boards").glob("*")) + list((d / "design" / "keyframes").glob("*")):
        p.unlink()
    (d / "film.html").write_text("""<!doctype html><html><body style="margin:0"><canvas id="c" width="1920" height="1080"></canvas>
<script>const g = document.getElementById('c').getContext('2d');
window.seek = (t) => { g.fillStyle = '#20242a'; g.fillRect(0, 0, 1920, 1080);
  if (t >= 1.8) { g.fillStyle = '#e8944e'; g.fillRect(700, 980, 520, 70); } };</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "CAPTION HOME  s03" in r.stdout and "CAPTION HOME  s01" not in r.stdout, r.stdout
    im = _frame(d / "design" / "animatic.mp4", 0.6)               # "The first line." burned at the home
    band = [im.getpixel((x, round(360 * 1012 / 1080))) for x in range(200, 440)]
    assert max(sum(p) for p in band) > 600, "white caption ink at the home"



def test_the_objects_are_listed_with_their_reference_and_model_or_the_animatic_is_red(tmp_path):
    # Titanic 2026-11-27: the hero ship was a box-built stand-in from blocking to build; nobody set it beside the ship
    d = _film(tmp_path)
    plan = json.loads((d / "shot_plan.json").read_text())
    plan.pop("objects_note")
    (d / "shot_plan.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "lists no `objects`" in r.stdout, r.stdout + r.stderr
    Image.new("RGB", (1200, 800), (30, 30, 30)).save(d / "design" / "ref.jpg")
    plan["objects"] = [{"name": "the ship", "reference": "design/ref.jpg", "render": "design/model.png"}]
    (d / "shot_plan.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "no render file" in r.stdout, r.stdout
    Image.new("RGB", (1920, 1080), (200, 200, 200)).save(d / "design" / "model.png")
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "design/objects.jpg" in r.stdout, r.stdout + r.stderr
    sheet = Image.open(d / "design" / "objects.jpg")
    assert sheet.size == (1920, 588)
    assert sheet.getpixel((480, 300))[0] < 60 and sheet.getpixel((1440, 300))[0] > 150, "reference left, model right"


def test_the_register_is_declared_and_a_real_subject_without_its_real_pictures_is_red(tmp_path):
    # Shenzhen 2026-11-20: a real city's forty years told as a clay diorama of pawns
    d = _film(tmp_path)
    plan = json.loads((d / "shot_plan.json").read_text())
    plan.pop("register_why")
    (d / "shot_plan.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "needs `register`" in r.stdout and "1 register problem" in r.stdout, r.stdout


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_page_mode_measures_a_real_subjects_real_pictures(tmp_path):
    d = _film(tmp_path)
    for p in list((d / "design" / "boards").glob("*")) + list((d / "design" / "keyframes").glob("*")):
        p.unlink()
    (d / "content_plan.json").write_text(json.dumps({"subject": "real"}))
    (d / "img").mkdir()
    Image.new("RGB", (1920, 1080), (90, 120, 150)).save(d / "img" / "city.jpg")
    (d / "img" / "city.jpg.json").write_text(json.dumps({"license": "CC BY-SA 4.0", "source": "https://commons.example/city"}))
    page = """<!doctype html><html><body style="margin:0;background:#222">
<img id="p" src="img/city.jpg" style="position:absolute;left:0;top:0;width:1920px;height:1080px;opacity:0">
<script>window.seek = (t) => { document.getElementById('p').style.opacity = t < %s ? 1 : 0; };</script></body></html>"""
    (d / "film.html").write_text(page % "3")         # the photograph fills every shot
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0 and "real pictures in 100 %" in r.stdout, r.stdout + r.stderr
    (d / "film.html").write_text(page % "1")         # only the first of three shots
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 1 and "in only 33 %" in r.stdout, r.stdout + r.stderr


def test_the_physics_the_film_shows_is_written_down_or_the_animatic_is_red(tmp_path):
    # Titanic 2026-11-27: the sea sprayed OUT of the hull and a boiler room was half full where the inquiry says water
    # was only coming up from under its floor: nobody had written down how the flooding behaves
    d = _film(tmp_path)
    plan = json.loads((d / "shot_plan.json").read_text())
    plan.pop("physics_note")
    (d / "shot_plan.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "lists no `physics`" in r.stdout, r.stdout + r.stderr
    plan["physics"] = [{"phenomenon": "flooding", "behaviour": "the sea flows in; levels never exceed the sea",
                        "shots": ["s02", "s09"]}]
    (d / "shot_plan.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 1 and "no basis" in r.stdout and "not in the plan: s09" in r.stdout, r.stdout
    plan["physics"][0].update(basis="gradeff#rose steadily", shots=["s02"])
    (d / "shot_plan.json").write_text(json.dumps(plan))
    r = subprocess.run([sys.executable, SCRIPT, str(d)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0 and "physics: flooding (s02)" in r.stdout, r.stdout + r.stderr


def _ink(im, y, x0=150, x1=490):
    """The brightest pixel sum along row y (white caption ink reads > 600)."""
    return max(sum(im.getpixel((x, y))) for x in range(x0, x1))


def test_a_hero_keyframe_carries_its_own_caption_and_gets_no_second_one(tmp_path):
    # the slide-maker intro (2026-12-02): the animatic drew its caption over keyframes that already showed one
    d = _film(tmp_path)
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    home = round(360 * 1012 / 1080)
    kf = _frame(d / "design" / "animatic.mp4", 1.9)             # s02, the hero keyframe, while l02 is spoken
    assert kf.getpixel((320, 150))[0] > 150 and _ink(kf, home) < 600, "no caption drawn over the keyframe"
    bd = _frame(d / "design" / "animatic.mp4", 0.6)             # s01, its own board: the caption is drawn
    assert _ink(bd, home) > 600


@pytest.mark.skipif(not CHROME, reason="needs Chrome")
def test_page_mode_shows_the_pages_own_caption_phrase_by_phrase(tmp_path):
    # the slide-maker intro (2026-12-02): the animatic drew each line white, outlined and wrapped, by the classic
    # chunker; the film's page drew short phrases in its own colour. The animatic now shows the page's own.
    d = _film(tmp_path)
    for p in list((d / "design" / "boards").glob("*")) + list((d / "design" / "keyframes").glob("*")):
        p.unlink()
    (d / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#20242a">
<div data-caption style="position:absolute;left:0;right:0;top:960px;text-align:center;color:#00ff00;font:bold 76px sans-serif"></div>
<script>const c = document.querySelector('[data-caption]');
window.seek = (t) => { c.textContent = t >= 0.2 && t < 0.7 ? 'The first' : t >= 0.7 && t < 1.2 ? 'line.'
  : t >= 1.8 && t < 2.8 ? 'The second line.' : ''; };</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    im = _frame(d / "design" / "animatic.mp4", 0.5)
    rows = [im.getpixel((x, y)) for y in range(325, 350) for x in range(150, 490)]
    assert any(g > 180 and r_ < 100 and b < 100 for r_, g, b in rows), "the page's green caption"
    assert not any(min(p) > 200 for p in rows), "no white caption of the animatic's own"
    # one phrase at a time, as the page shows it: "The first" is narrower than the classic "The first line."
    xs = [x for x in range(640) if any(im.getpixel((x, y))[1] > 180 > im.getpixel((x, y))[0] for y in range(325, 350))]
    later = _frame(d / "design" / "animatic.mp4", 0.9)
    xs2 = [x for x in range(640) if any(later.getpixel((x, y))[1] > 180 > later.getpixel((x, y))[0] for y in range(325, 350))]
    assert xs and xs2 and (max(xs) - min(xs)) > (max(xs2) - min(xs2)), "'The first' then 'line.'"


def test_a_page_drawn_caption_on_busy_ground_is_reported_not_crashed(tmp_path):
    """A caption layer the page draws (a 4th chunk item) over a busy capture is a blocked home, named by shot and step;
    the caption layer's scale must not overwrite the step index (it crashed with a TypeError, 2026-12-04)."""
    import numpy as np
    rng = np.random.default_rng(0)
    shot = tmp_path / "s01_0.png"
    Image.fromarray(rng.integers(0, 256, (360, 640, 3), dtype=np.uint8)).save(shot)
    layer = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    layer.paste((255, 255, 255, 255), (400, 600, 880, 660))
    layer.save(tmp_path / "cap.png")
    out = animatic.home_blocked({"s01": [str(shot)]}, [{"id": "s01", "start": 0, "end": 2}],
                                [(0.0, 1.0, "A caption.", str(tmp_path / "cap.png"))])
    assert out == [("s01", 20, "A caption.")]


def test_a_caption_is_judged_only_on_the_pictures_it_is_shown_over(tmp_path):
    """Every caption of a shot was judged on every step: a line spoken before the camera moved was red on the picture
    it never lies on, and the reds sent a builder reframing a good shot (the GPT-J film, 2026-12-24)."""
    import numpy as np
    rng = np.random.default_rng(0)
    quiet, busy = str(tmp_path / "q.png"), str(tmp_path / "b.png")
    Image.new("RGB", (640, 360), (20, 60, 64)).save(quiet)
    Image.fromarray(rng.integers(0, 256, (360, 640, 3), dtype=np.uint8)).save(busy)
    shots, steps = [{"id": "s01", "start": 0, "end": 10}], {"s01": [quiet, quiet, busy]}      # steps at 2, 5 and 8.5 s
    judged = lambda *caps: animatic.home_blocked(steps, shots, list(caps))
    assert judged((0.0, 6.0, "Early.")) == []
    assert judged((6.0, 10.0, "Late.")) == [("s01", 85, "Late.")]
    assert judged((3.0, 4.0, "Between two, near the quiet one.")) == []
    assert judged((7.0, 8.0, "Between two, near the busy one.")) == [("s01", 85, "Between two, near the busy one.")]
    # a tail of a few hundredths over the cut belongs to the shot it was spoken in (the Costco film, 2026-12-27)
    assert judged((9.95, 14.0, "The next shot's line.")) == [] and judged((9.7, 14.0, "Seen.")) == [("s01", 85, "Seen.")]


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_page_mode_shows_the_hero_moving_and_reads_the_stages_contacts(tmp_path):
    """--page: the hero shot is the page's own (a hero keyframe is a still; the Claude film's reviewer judged its best
    moments frozen), an own board still wins; and a card cutting through a turned screen at a capture is red, named by
    shot and step (the error card at its own angle on the turned terminal, 2026-12-04)."""
    import shutil
    d = _film(tmp_path)
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), d)
    (d / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#0f0"><canvas id="c" width="960" height="540"></canvas>
<script src="stage3d.js"></script><script>
const cv = (w, h, bg) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d'); g.fillStyle = bg; g.fillRect(0, 0, w, h); return c; };
const st = Stage3D.create({canvas: document.getElementById('c'), toneMapping: 'neutral', background: '#00c000'}); st.studio({});
const term = st.panel(cv(600, 300, '#111'), {width: 2, depth: 0.06, bezel: 0, radius: 0.02, name: 'term', y: 0.9, rotY: -0.3});
const card = st.panel(cv(300, 140, '#fee'), {width: 0.6, depth: 0.03, bezel: 0, radius: 0.02, name: 'card', y: -50});
window.filmReady = st.ready().then(() => 'ok');
window.seek = (t) => { if (t >= 1 && t < 2) { card.position.copy(st.screenPoint(term, 300, 150).pos); card.rotation.set(0, 0, 0); } else card.position.y = -50;
  st.render({pos: [0, 1.2, 5], look: [0, 0.9, 0], fov: 40}); };
</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 1, r.stdout + r.stderr
    import re
    assert re.search(r"s02 at 50%: (card cuts through term|term cuts through card)", r.stdout), r.stdout
    assert not re.search(r"s0[13] at \d+%:", r.stdout), r.stdout
    out = d / "design" / "animatic.mp4"
    assert _frame(out, 0.5).getpixel((320, 150))[2] > 150, "s01 shows its own board (blue)"
    hero = _frame(out, 1.5).getpixel((20, 20))
    assert hero[1] > 150 and hero[0] < 100, "the hero shot is the page (green), not the red keyframe: %s" % (hero,)


def test_the_pages_caption_size_is_measured_from_its_own_layers(tmp_path):
    """The Gemini 4 explainer (2026-12-11) found its 44 px captions under film_qc's floor only at the finished film,
    a second full render. The page's caption layers carry the film's own caption: measured here, as caption_size_qa
    measures the film (the ink's height in the bottom band, median over the cues)."""
    import caption_size_qa as csq
    layers = []
    for k, ink in enumerate((40, 40, 60)):            # two small cues and one big: the median is the small one
        im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        im.paste((255, 255, 255, 255), (700, 980 - ink, 1220, 980))
        im.save(tmp_path / ("cap_%d.png" % k))
        layers.append((k, k + 1, "cue", str(tmp_path / ("cap_%d.png" % k))))
    share = animatic.caption_share(layers)
    assert abs(share - 40 / 1080) < 0.002 and share < csq.FLOOR
    big = [(0, 1, "cue", str(tmp_path / "cap_2.png"))]
    assert animatic.caption_share(big) >= csq.FLOOR
    empty = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    empty.save(tmp_path / "none.png")
    assert animatic.caption_share([(0, 1, "", str(tmp_path / "none.png"))]) is None


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_page_mode_is_red_when_the_pages_captions_are_under_the_films_floor(tmp_path):
    d = _film(tmp_path)
    for p in list((d / "design" / "boards").glob("*")) + list((d / "design" / "keyframes").glob("*")):
        p.unlink()
    (d / "film.html").write_text("""<!doctype html><html><body style="margin:0;background:#20242a">
<div data-caption style="position:absolute;left:0;right:0;top:960px;text-align:center;color:#fff;font:bold 36px sans-serif"></div>
<script>const c = document.querySelector('[data-caption]');
window.seek = (t) => { c.textContent = t >= 0.2 && t < 1.2 ? 'The first line.' : t >= 1.8 && t < 2.8 ? 'The second line.' : ''; };
</script></body></html>""")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "640", "--page", "film.html"], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 1 and "CAPTIONS" in r.stdout and "floor" in r.stdout, r.stdout + r.stderr


def test_objects_mode_makes_the_reference_sheet_at_design_time_and_names_a_clay_render(tmp_path):
    # the rail bench (2026-12-19): objects.jpg came only with the animatic, after the keyframes; the designer modelled
    # the rail and its clips from memory (references "TO_FETCH_...") and the keyframe reviewer never saw a reference
    d = tmp_path
    (d / "design").mkdir()
    (d / "shot_plan.json").write_text(json.dumps({"objects": [
        {"name": "clip", "reference": "refs/TO_FETCH_clip.jpg", "render": "design/clip.png"}]}))
    Image.new("RGB", (1920, 1080), (12, 12, 12)).save(d / "design" / "clip.png")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--objects"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and "no reference file" in r.stdout, r.stdout + r.stderr       # no timeline needed
    (d / "refs").mkdir()
    Image.new("RGB", (1200, 800), (90, 90, 90)).save(d / "refs" / "clip.jpg")
    a = Image.new("RGB", (1920, 1080), (12, 12, 12))
    a.paste((150, 150, 150), (500, 150, 1400, 650))                                           # a flat clay slab
    a.save(d / "design" / "clip.png")
    (d / "shot_plan.json").write_text(json.dumps({"objects": [
        {"name": "clip", "reference": "refs/clip.jpg", "render": "design/clip.png"}]}))
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--objects"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "design/objects.jpg" in r.stdout, r.stdout + r.stderr
    assert "CLAY" in r.stdout and "clip" in r.stdout, r.stdout
    assert not (d / "design" / "animatic.mp4").exists()


def test_a_vertical_films_caption_is_drawn_at_phone_size_inside_the_feeds_safe_area():
    """The caption was sized by the height (100 px on a 1080x1920 frame) and set at y = 1799, under the feed's buttons."""
    import caption_spots as cs
    text = "A new study says each one of these is a very young galaxy."
    lines, font, box = animatic.caption_box(text, 1080, 1920)
    assert font.size == 56 and not cs.outside_feed(box, 1080, 1920), box
    assert animatic.caption_box(text, 1920, 1080)[1].size == 56


@pytest.mark.skipif(not CHROME, reason="needs Chrome")
def test_a_vertical_pages_captions_under_the_feeds_buttons_are_red(tmp_path):
    d = _film(tmp_path)
    for p in list((d / "design" / "boards").glob("*")) + list((d / "design" / "keyframes").glob("*")):
        p.unlink()
    page = """<!doctype html><html><head><meta name="film-size" content="1080x1920"></head>
<body style="margin:0;width:1080px;height:1920px;background:#101418"><div data-caption style="position:absolute;left:140px;
width:700px;top:%dpx;font:700 60px Helvetica;color:#fff">A line.</div><script>window.seek = (t) => {};</script></body></html>"""
    for top, red in ((1700, True), (1100, False)):
        (d / "film.html").write_text(page % top)
        r = subprocess.run([sys.executable, SCRIPT, str(d), "--width", "270", "--page", "film.html"], capture_output=True,
                           text=True, timeout=300)
        assert ("FEED" in r.stdout) == red, r.stdout + r.stderr
    w, h = _frame(d / "design" / "animatic.mp4", 0.6).size
    assert w == 270 and h > 480, "the cut has the film's own shape, not a sliver in a 16:9 frame"


# ---- --keyframes: the caption of each hero moment, at its real size, from the script (the Bly film, 2026-12-28) --------

def _keys(d, lines, **frames):
    """design/keyframes/clean/<name>.png per keyword, and captions.json with the line each moment is under."""
    c = d / "design" / "keyframes" / "clean"
    c.mkdir(parents=True, exist_ok=True)
    for n, im in frames.items():
        im.save(c / (n + ".png"))
    (d / "design" / "keyframes" / "captions.json").write_text(json.dumps(lines))
    return subprocess.run([sys.executable, SCRIPT, str(d), "--keyframes"], capture_output=True, text=True)


def _print(w=1920, h=1080):
    im = Image.new("RGB", (w, h), (28, 34, 30))
    from PIL import ImageDraw
    for x in range(0, w, 26):
        ImageDraw.Draw(im).rectangle((x, int(h * .8), x + 11, h), fill=(225, 215, 190))
    return im


def test_a_keyframe_gets_the_films_own_caption_at_the_size_it_will_have(tmp_path):
    import numpy as np
    d = _film(tmp_path)
    dark, pale = Image.new("RGB", (1920, 1080), (28, 34, 30)), Image.new("RGB", (1920, 1080), (236, 230, 218))
    r = _keys(d, {"k1": "l01", "k2": "l02", "k3": None}, k1=dark, k2=pale, k3=dark)
    assert r.returncode == 0, r.stdout + r.stderr
    out = {n: np.asarray(Image.open(d / "design" / "keyframes" / (n + ".png")).convert("L")).astype(int) for n in ("k1", "k2", "k3")}
    rows = np.where((np.abs(out["k1"] - 32) > 60).sum(1) > 0)[0]
    assert 40 <= rows[-1] - rows[0] + 1 <= 60 and 960 < rows[0] and rows[-1] < 1060       # one line of 56 px type, at the home
    assert out["k1"].max() > 240 and out["k2"].min() < 40                                   # the ink its ground asks for
    assert (out["k3"] == out["k3"][0, 0]).all() and "k3" in r.stdout                         # said to be silent: left alone
    assert (d / "design" / "keyframes.jpg").is_file()


def test_a_keyframe_whose_caption_would_lie_on_print_is_red(tmp_path):
    r = _keys(_film(tmp_path), {"k1": "l01"}, k1=_print())
    assert r.returncode == 1 and "k1" in r.stdout and "The first line." in r.stdout
    assert (tmp_path / "design" / "keyframes" / "k1.png").is_file()                          # still drawn, to be looked at


def test_a_keyframe_nobody_named_a_line_for_is_red_not_silent(tmp_path):
    im = Image.new("RGB", (1920, 1080), (28, 34, 30))
    r = _keys(_film(tmp_path), {"k1": "l01", "k9": "l01"}, k1=im, k2=im)
    assert r.returncode == 1 and "k2" in r.stdout and "k9" in r.stdout
    r = _keys(tmp_path, {"k1": "l07", "k2": None}, k1=im, k2=im)
    assert r.returncode == 1 and "l07" in r.stdout


def test_a_vertical_keyframe_has_its_caption_above_the_feeds_own_words(tmp_path):
    import numpy as np
    r = _keys(_film(tmp_path), {"k1": "l01"}, k1=Image.new("RGB", (1080, 1920), (28, 34, 30)))
    assert r.returncode == 0, r.stdout
    a = np.asarray(Image.open(tmp_path / "design" / "keyframes" / "k1.png").convert("L"))
    rows = np.where((a > 120).sum(1) > 0)[0]
    assert rows[0] > 240 and rows[-1] < 1260


def test_keyframes_without_a_clean_copy_are_told_what_to_save(tmp_path):
    r = subprocess.run([sys.executable, SCRIPT, str(_film(tmp_path)), "--keyframes"], capture_output=True, text=True)
    assert r.returncode == 2 and "design/keyframes/clean" in r.stderr and "captions.json" in r.stderr


@pytest.mark.skipif(not CHROME, reason="no headless Chrome")
def test_a_picture_the_page_asks_for_that_is_not_there_is_red_and_named(tmp_path):
    """The Bly film: frames that were never drawn, and nothing in the rough cut said a picture was missing."""
    d = _film(tmp_path)
    (d / "film.html").write_text('<!doctype html><meta name="film-size" content="1280x720"><body style="margin:0;background:#234">'
                                 '<img id="p"><script>window.seek = t => { document.getElementById("p").src = "clips/s3/draft/probe/0007.png" }</script>')
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--page", "film.html", "--width", "320"], capture_output=True, text=True)
    assert r.returncode == 1 and "clips/s3/draft/probe/0007.png" in r.stdout, r.stdout + r.stderr
    assert "MISSING PICTURES" in r.stdout and "favicon" not in r.stdout
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "film_frames.py"), str(d), "--at", "0.5", "--out", "work/look"],
                       capture_output=True, text=True)
    assert "clips/s3/draft/probe/0007.png" in r.stderr


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_the_motion_preview_is_the_page_itself_moving_with_the_films_sound(tmp_path):
    d = _film(tmp_path)
    (d / "shot_plan.json").unlink()                       # a film whose shots live in its page has none
    (d / "film.html").write_text("""<!doctype html><body style="margin:0"><canvas id="c" width="1920" height="1080"></canvas><script>
      const g = document.getElementById('c').getContext('2d'); window.seek = (t) => { g.fillStyle = '#103050'; g.fillRect(0, 0, 1920, 1080);
        g.fillStyle = '#ffcc00'; g.fillRect(t * 500, 400, 200, 200); };</script>""")
    r = subprocess.run([sys.executable, SCRIPT, str(d), "--motion", "--fps", "10"], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    out = d / "design" / "motion_preview.mp4"
    kinds = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True, check=True).stdout.split()
    assert sorted(k.split(",")[0] for k in kinds) == ["audio", "video"] and all(abs(float(k.split(",")[1]) - 3) < .15 for k in kinds), kinds
    assert _frame(out, 1.0).getpixel((600, 500))[0] > 200 and _frame(out, 2.0).getpixel((600, 500))[0] < 60      # it moved
    assert "full render (90 frames at 30 fps)" in r.stdout, r.stdout
