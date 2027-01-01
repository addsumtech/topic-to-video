"""film_frames: renders every frame (never skips a stale one), and its probe catches a page-dependent frame."""
import os
import subprocess
import sys

import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "film_frames.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:  # no Chrome on this machine
    CHROME = None

PAGE = """<!doctype html><html><body style="margin:0;background:#000"><canvas id="c" width="1920" height="1080"></canvas>
<script>
const g = document.getElementById('c').getContext('2d');
window.filmReady = Promise.resolve(%(ready)s);
window.seek = (t) => { g.fillStyle = '#102030'; g.fillRect(0, 0, 1920, 1080);
  g.fillStyle = %(fill)s; g.fillRect(200 + t * 600, 300, 400, 300); };
</script></body></html>"""


def _film(tmp_path, fill="'#ff8800'", ready="'ok'", seconds=0.2):
    (tmp_path / "film.html").write_text(PAGE % {"fill": fill, "ready": ready})
    (tmp_path / "timeline.json").write_text('{"duration": %s}' % seconds)
    return tmp_path


def _run(d, *extra):
    return subprocess.run([sys.executable, SCRIPT, str(d), "--workers", "2", *extra], capture_output=True, text=True,
                          timeout=300)


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_renders_every_frame_and_replaces_a_stale_one(tmp_path):
    d = _film(tmp_path)
    out = d / "work" / "frames"
    out.mkdir(parents=True)
    (out / "f_00002.jpg").write_bytes(b"stale")                   # a leftover from an earlier render
    r = _run(d, "--probe", "2")
    assert r.returncode == 0, r.stdout + r.stderr
    files = sorted(p.name for p in out.glob("f_*.jpg"))
    assert files == ["f_%05d.jpg" % i for i in range(6)], files
    im = Image.open(out / "f_00002.jpg").convert("RGB")          # replaced by a real render, not skipped
    assert im.size == (1920, 1080)
    x = int(200 + 2 / 30 * 600) + 200
    assert im.getpixel((x, 450))[0] > 200, "frame 2 is not the frame-2 picture"
    assert "probe OK" in r.stdout


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_probe_fails_a_frame_that_depends_on_the_page(tmp_path):
    # Math.random: each page draws a different colour at the same t (what a font loaded late does to canvas text)
    d = _film(tmp_path, fill="'hsl(' + Math.floor(Math.random() * 360) + ',90%,50%)'")
    r = _run(d, "--probe", "2")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "PAGE-DEPENDENT" in r.stdout
    assert list((d / "work" / "frames" / "_probe").glob("a_*.png")), "the differing pictures are kept to compare"


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
@pytest.mark.parametrize("k", ["1", "2"])
def test_probe_fails_a_frame_that_depends_on_the_frame_drawn_before_it(tmp_path, k):
    # probe_creative B (2026-12-03): a helper read world matrices that only a first render updates, so each render
    # page's FIRST frame put the camera elsewhere; two fresh pages made the same error at the same t and agreed
    d = _film(tmp_path, seconds=0.4)
    html = (d / "film.html").read_text().replace("window.seek = (t) => {", "let drawn = false;\nwindow.seek = (t) => {", 1)
    html = html.replace("g.fillRect(200 + t * 600, 300, 400, 300);", "g.fillRect(drawn ? 200 + t * 600 : 1400, 300, 400, 300); drawn = true;")
    assert "drawn = true" in html
    (d / "film.html").write_text(html)
    r = _run(d, "--probe", k)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "PAGE-DEPENDENT" in r.stdout and "drew other moments first" in r.stdout, r.stdout


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_failed_film_ready_stops_loudly(tmp_path):
    d = _film(tmp_path, ready="'ERR the cast did not load'")
    r = _run(d, "--probe", "0")
    assert r.returncode == 2, r.stdout + r.stderr
    assert "filmReady failed" in r.stderr and "cast did not load" in r.stderr


def test_usage_errors(tmp_path):
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 2 and "no page" in r.stderr
    (tmp_path / "film.html").write_text("<html></html>")
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 2 and "no frame count" in r.stderr



@pytest.mark.parametrize("flag,value", [("--from", "14.6"), ("--to", "21.5"), ("--from", "3.0"), ("--to", "12s")])
def test_a_range_given_in_seconds_is_refused_naming_the_unit(tmp_path, flag, value):
    """--from/--to are frame numbers, --at is seconds; three runs passed seconds to --from. A value that is not a
    whole number cannot be a frame, so it is refused with the unit and the frame it meant, never rendered as a range."""
    (tmp_path / "film.html").write_text("<html></html>")
    (tmp_path / "timeline.json").write_text('{"duration": 30}')
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path), flag, value], capture_output=True, text=True)
    assert r.returncode == 2, r.stderr
    assert "frame number" in r.stderr and "--at" in r.stderr and "Traceback" not in r.stderr
    if value.replace(".", "").isdigit():
        assert "frame %d" % round(float(value) * 30) in r.stderr


def test_the_usage_names_the_units():
    r = subprocess.run([sys.executable, SCRIPT], capture_output=True, text=True)
    assert r.returncode == 2 and "frame" in r.stderr and "seconds" in r.stderr


FONT_PAGE = """<!doctype html><html><head><style>@font-face { font-family: "TestF"; src: url(f.ttf); }</style></head>
<body style="margin:0"><canvas id="c" width="1920" height="1080"></canvas><script>
const c = document.getElementById('c'), g = c.getContext('2d');
const label = () => { g.fillStyle = '#fff'; g.font = '700 70px TestF, sans-serif'; g.fillText('Pipeline \\u2192 drafts', 60, 100); };
%(early)s
window.filmReady = (async () => { await document.fonts.load('700 70px TestF'); %(late)s return 'ok'; })();
window.seek = (t) => {};
</script></body></html>"""


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
@pytest.mark.parametrize("when,ok", [("early", False), ("late", True)])
def test_canvas_text_drawn_before_its_font_loaded_is_refused(tmp_path, when, ok):
    # the Grok Bot arrow: text drawn at script load took the web font in one render page and a fallback in another
    import shutil
    shutil.copy(os.path.join(ROOT, "assets", "fonts", "DejaVuSans.ttf"), tmp_path / "f.ttf")
    (tmp_path / "film.html").write_text(FONT_PAGE % {"early": "label();" if when == "early" else "",
                                                       "late": "label();" if when == "late" else ""})
    (tmp_path / "timeline.json").write_text('{"duration": 0.1}')
    r = _run(tmp_path, "--probe", "0")
    if ok:
        assert r.returncode == 0, r.stdout + r.stderr
    else:
        assert r.returncode == 2 and "before its font loaded" in r.stderr and "Pipeline" in r.stderr, r.stdout + r.stderr


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_vertical_page_renders_at_its_declared_size(tmp_path):
    # every frame tool opened 1920x1080, so a 9:16 page was captured as its top half (webb-little-red-dots, 2026-11-19)
    page = ('<!doctype html><html><head><meta name="film-size" content="1080x1920"></head>'
            '<body style="margin:0;background:#000"><div id="b" style="position:absolute;left:0;top:1800px;'
            'width:1080px;height:120px;background:#ff8800"></div><script>window.seek = (t) => {};</script></body></html>')
    (tmp_path / "film.html").write_text(page)
    (tmp_path / "timeline.json").write_text('{"duration": 0.04}')
    r = _run(tmp_path, "--probe", "0")
    assert r.returncode == 0, r.stdout + r.stderr
    im = Image.open(tmp_path / "work" / "frames" / "f_00000.jpg").convert("RGB")
    assert im.size == (1080, 1920)
    assert im.getpixel((540, 1860))[0] > 200, "the bottom of the vertical page is in the frame"


def test_page_size_defaults_to_landscape(tmp_path):
    import _filmpage as fp
    (tmp_path / "a.html").write_text("<html><body></body></html>")
    (tmp_path / "b.html").write_text('<html><head><meta name="film-size" content="1080x1920"></head></html>')
    assert fp.page_size(str(tmp_path / "a.html")) == (1920, 1080)
    assert fp.page_size(str(tmp_path / "b.html")) == (1080, 1920)
    assert fp.page_size(str(tmp_path / "missing.html")) == (1920, 1080)


def test_a_face_first_used_mid_film_is_loaded_before_the_first_frame(tmp_path):
    """document.fonts.ready resolves with a face that no element uses yet still 'unloaded' (it loads only when its
    element appears, differently in each render page); the ready gate loads every declared face first."""
    import shutil
    import _filmpage as _fp
    try:
        _c.find_chrome()
    except Exception:
        pytest.skip("Chrome not installed")
    shutil.copy(os.path.join(ROOT, "assets", "fonts", "PlayfairDisplay-VF.ttf"), tmp_path / "late.ttf")
    (tmp_path / "film.html").write_text("""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face { font-family: Late; src: url(late.ttf); }
#later { font-family: Late; display: none; font-size: 60px; }
</style></head><body><div id="later">Appears at t = 2</div>
<script>window.seek = (t) => { document.getElementById('later').style.display = t >= 2 ? 'block' : 'none'; };</script>
</body></html>""")
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "film.html", 640, 360)
        try:
            assert p.ev("[...document.fonts].map(f => f.status).join(',')") == "loaded"
        finally:
            p.close()
    finally:
        srv.shutdown()


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_every_run_is_counted_in_the_ledger_and_at_renders_only_its_moments(tmp_path):
    import json
    d = _film(tmp_path, seconds=1.0)                                   # 30 frames
    r = _run(d, "--probe", "0")
    assert r.returncode == 0 and "30 page frames rendered for this 30-frame film (1.00x)" in r.stdout, r.stdout + r.stderr
    r = _run(d, "--at", "0.1,0.5", "--out", "work/look")
    assert r.returncode == 0, r.stdout + r.stderr
    assert sorted(p.name for p in (d / "work" / "look").glob("f_*.jpg")) == ["f_00003.jpg", "f_00015.jpg"]
    led = [json.loads(ln) for ln in (d / "_renders.jsonl").read_text().splitlines()]
    assert [(e["tool"], e["frames"], e["purpose"].split(" ")[0]) for e in led] == [
        ("film_frames.py", 30, "full"), ("film_frames.py", 2, "2")], led
    assert "32 page frames rendered" in r.stdout
    (d / "shot_plan.json").write_text(json.dumps({"shots": [{"id": "s01", "start": 0, "end": 0.3},
                                                          {"id": "s02", "start": 0.3, "end": 1.0}]}))
    r = _run(d, "--at", "0.1,0.5,0.9", "--out", "work/look2")
    sheet = Image.open(d / "work" / "look2" / "sheet.jpg")             # the moments, one labelled sheet
    assert r.returncode == 0 and "sheet -> work/look2/sheet.jpg" in r.stdout and sheet.width == 3 * 640
    assert "shots from shot_plan.json" in r.stdout, r.stdout
    page = (d / "film.html").read_text().replace(
        "window.seek", "window.filmShots = [{id: 'p01', start: 0, end: 1}];\nwindow.seek", 1)
    (d / "film.html").write_text(page)                                 # the page's own table is what it draws
    r = _run(d, "--at", "0.1", "--out", "work/look3")
    assert r.returncode == 0 and "shots from the page's window.filmShots" in r.stdout, r.stdout + r.stderr


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_page_dependent_frame_names_a_picture_drawn_under_half_its_pixels(tmp_path):
    # the slide-maker intro (2026-12-02): a ~3200 px picture drawn at 0.46 decoded differently in two fresh pages
    d = _film(tmp_path, fill="'hsl(' + Math.floor(Math.random() * 360) + ',90%,50%)'")
    Image.new("RGB", (2000, 200), (200, 200, 200)).save(d / "big.png")
    Image.new("RGB", (400, 40), (200, 200, 200)).save(d / "fit.png")
    html = (d / "film.html").read_text().replace(
        "<script>", '<img src="big.png" style="position:absolute;left:0;top:0;width:600px">'
                    '<img src="fit.png" style="position:absolute;left:0;top:200px;width:300px"><script>', 1)
    (d / "film.html").write_text(html)
    r = _run(d, "--probe", "2")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "big.png (2000 px wide) is drawn at 0.30" in r.stdout, r.stdout
    assert "fit.png" not in r.stdout, "a picture drawn at 0.75 is not named"


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_page_that_threw_before_defining_seek_names_its_error(tmp_path):
    # Phase 5 b07: SciKit.signalTube's bend-radius guard threw at load; the only message was "no window.seek(t)" and the
    # real error was found by hooking window.onerror by hand
    (tmp_path / "film.html").write_text(
        '<!doctype html><html><body><script>function tube(r) { if (r < 2) throw new Error("bend radius 1 < 2"); }\n'
        'tube(1);\nwindow.seek = (t) => {};</script></body></html>')
    (tmp_path / "timeline.json").write_text('{"duration": 0.04}')
    r = _run(tmp_path, "--probe", "0")
    assert r.returncode != 0 and "no window.seek" in r.stderr and "bend radius 1 < 2" in r.stderr, r.stdout + r.stderr


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_an_inline_module_whose_import_fails_names_the_import(tmp_path):
    # audit 2026-12-18: an inline <script type=module> whose import 404s said "failed to load undefined"
    (tmp_path / "film.html").write_text(
        "<!doctype html><html><body><script type='module'>import './nope_mod.js'; window.seek=()=>0;</script>"
        "</body></html>")
    (tmp_path / "timeline.json").write_text('{"duration": 0.04}')
    r = _run(tmp_path, "--probe", "0")
    assert r.returncode != 0 and "no window.seek" in r.stderr, r.stdout + r.stderr
    assert "undefined" not in r.stderr and "nope_mod.js" in r.stderr and "404" in r.stderr, r.stderr
    # not built for: a module FILE whose own import is missing (two levels: the file loads, its import 404s)
    (tmp_path / "main.js").write_text("import './lib/missing_dep.js';\nwindow.seek = () => 0;\n")
    (tmp_path / "film.html").write_text("<!doctype html><html><body><script type='module' src='main.js'></script>"
                                        "</body></html>")
    r = _run(tmp_path, "--probe", "0")
    assert r.returncode != 0 and "missing_dep.js" in r.stderr and "404" in r.stderr, r.stderr


SHOTS = [{"id": "gate", "start": 0.0, "end": 2.0}, {"id": "duel", "start": 2.0, "end": 6.0}]


def test_moments_are_seconds_shots_or_the_whole_film():
    import film_frames as ff
    assert ff.moments(["1.5", "0.5"], None, 30) == [15, 45]
    assert ff.moments(["gate"], SHOTS, 30) == [51]                       # its settled picture, inside the shot
    assert ff.moments(["duel:.25", "gate:1"], SHOTS, 30) == [59, 90]      # its last frame, never the next shot's first
    assert ff.moments(["all"], SHOTS, 30) == [21, 51, 102, 162]
    for bad in ("gat", "gate:2", "gate:x"):
        with pytest.raises(ValueError, match="gate duel"):
            ff.moments([bad], SHOTS, 30)
    with pytest.raises(ValueError, match="filmShots"):
        ff.moments(["all"], None, 30)


@pytest.mark.parametrize("size,n", [((1920, 1080), 30), ((1080, 1920), 30), ((1080, 1080), 3)])
def test_many_moments_go_on_several_sheets_that_can_be_read(tmp_path, size, n):
    import film_frames as ff
    for f in range(n):
        Image.new("RGB", size, (f * 8, 90, 90)).save(tmp_path / ("f_%05d.jpg" % f))
    (tmp_path / "sheet_09.jpg").write_bytes(b"from an earlier, longer look")
    paths, _ = ff.sheet(str(tmp_path), str(tmp_path), list(range(n)), 30, SHOTS)
    assert sorted(os.path.basename(p) for p in paths) == sorted(p.name for p in tmp_path.glob("sheet*.jpg"))
    sizes = [Image.open(p).size for p in paths]
    assert all(w <= 1920 and h <= 1560 for w, h in sizes), sizes
    assert (len(paths) == 1 and paths[0].endswith("sheet.jpg")) if n == 3 else len(paths) >= 3


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_at_takes_the_pages_shots_by_name(tmp_path):
    d = _film(tmp_path, seconds=6)
    (d / "film.html").write_text((d / "film.html").read_text().replace("window.seek =", "window.filmShots = %s; window.seek =" % __import__("json").dumps(SHOTS)))
    r = _run(d, "--at", "gate,duel:.5", "--out", "work/look", "--sheet", "design/keyframes.jpg")
    assert r.returncode == 0, r.stdout + r.stderr
    assert sorted(p.name for p in (d / "work/look").glob("f_*.jpg")) == ["f_00051.jpg", "f_00120.jpg"]
    assert (d / "design/keyframes.jpg").read_bytes() == (d / "work/look/sheet.jpg").read_bytes()
    r = _run(d, "--at", "gaet")
    assert r.returncode == 2 and "gate duel" in r.stderr


@pytest.mark.skipif(not CHROME, reason="Chrome not installed")
def test_a_stopped_render_leaves_no_page_drawing(tmp_path):
    """the main program was stopped, its six pages went on for twelve minutes and wrote old pictures into the film (2027-01-01)"""
    import time
    d = _film(tmp_path, seconds=300)
    p = subprocess.Popen([sys.executable, SCRIPT, str(d), "--workers", "2"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        kids, out = [], os.path.join(str(d), "frames")
        for _ in range(240):
            kids = [int(q) for q in subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()]
            if len(kids) >= 2 and any(f.endswith(".jpg") for _r, _d, fs in os.walk(str(d)) for f in fs):
                break
            time.sleep(.25)
        assert len(kids) >= 2, out
    finally:
        p.kill()
        p.wait()
    alive = lambda q: subprocess.run(["ps", "-o", "stat=", "-p", str(q)], capture_output=True, text=True).stdout.strip()[:1] not in ("", "Z")      # noqa: E731
    for _ in range(120):
        if not any(alive(q) for q in kids):
            return
        time.sleep(.25)
    assert not [q for q in kids if alive(q)]
