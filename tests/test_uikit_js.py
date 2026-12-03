"""uikit.js (assets/html/uikit.js): a cursor or a character acting on a real screen's DOM. A character stands on the
element it was put on WHILE that element moves (its anchor is measured each frame), the cursor's approach aims at a
moving target and then rests where it arrived (a mouse does not ride the element away), a frame is the same from a fresh page and after other frames (the screen's state is
replayed from the start each frame, so seeking back undoes a click), a dragged item keeps its offset to the pointer and
a carried one rides on the character's head, and the Mac's own pointers load at their real sizes
(scripts/macos_cursors.py)."""
import json
import os
import shutil
import subprocess
import sys

import pytest
from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")
mac = pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("swift"), reason="needs macOS with swift")

# a chat screen: a bubble that rises 160 px between t = 1 and t = 2 (as a sent message does), a Send button that a
# click turns into "Sent" and marks pressed
SCREEN = r"""
const html = '<div class="app"><div id="bubble" class="b">See you there!</div><button id="send">Send</button><span id="st">draft</span></div>';
const css = '.app{position:absolute;inset:0;background:#f4f5f7;font:16px Helvetica,Arial,sans-serif}'
  + '.b{position:absolute;left:600px;top:600px;width:240px;height:56px;border-radius:28px;background:#2f7bf6;color:#fff;'
  + 'display:flex;align-items:center;justify-content:center}#send{position:absolute;left:1200px;top:820px;width:120px;'
  + 'height:44px;cursor:pointer;border:0;border-radius:10px;background:#222;color:#fff}#send[aria-pressed=true]{background:#2a9d4b}'
  + '#send:hover{outline:3px solid #f0a}#st{position:absolute;left:40px;top:40px}';
const s = await UIKit.surface({html, css, size: [1512, 982], scale: 2});
const st = Stage3D.create({canvas: document.getElementById('c'), background: '#20232a', pixelRatio: 1}); st.studio();
const lp = st.laptop(s.canvas, {width: 3.13, open: 1.9});
const bot = st.inflate('figure.png', {width: 1});
await st.ready();
const ui = UIKit.timeline(s, %(opts)s).attach(st, lp);
ui.hook((t) => ui.style('#bubble', 'translate', '0 ' + (-160 * Math.min(1, Math.max(0, t - 1))).toFixed(3) + 'px'));
const m = ui.character(bot, {width: 60}); m.stand('#bubble', 0);
ui.move('#bubble', 0.5, 1.5).move('#send', 2.2, 2.8).click('#send', 3.0, {then: () => {
  ui.attr('#send', 'aria-pressed', 'true'); ui.text('#send', 'Sent'); ui.text('#st', 'sent'); }});
const pose = st.frameRegion(lp, {x: 0, y: 0, w: 1512, h: 982}, {fill: 0.95});
window.seek = async (t) => { const r = await ui.seek(t); st.render(pose); return r; };
window.__ui = ui; window.__s = s; window.__st = st; window.__lp = lp; window.__bot = bot;
"""


def _page(tmp_path, opts="{}"):
    for f in ("stage3d.js", "uikit.js"):
        shutil.copy(os.path.join(ROOT, "assets", "html", f), tmp_path)
    shutil.copy(os.path.join(ROOT, "assets", "html", "examples", "uikit_site", "placeholder_figure.png"), tmp_path / "figure.png")
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"><meta name="film-size" content="960x540">
</head><body style="margin:0;background:#000"><canvas id="c" width="960" height="540" style="width:960px;height:540px"></canvas>
<script src="stage3d.js"></script><script src="uikit.js"></script><script>
window.filmReady = (async () => { %s; return 'ok'; })().catch((e) => 'ERR ' + (e && e.stack || e));
</script></body></html>""" % (SCREEN % {"opts": opts}))


@chrome
def test_a_character_rides_a_moving_element_and_the_cursor_lands_where_its_target_is_now(tmp_path):
    _page(tmp_path)
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 960, 540)
        try:
            out = p.ev("""(async () => { const r = [];
              for (const t of [0.2, 1.0, 1.4, 1.7, 2.1]) {
                await window.seek(t);
                const b = __s.rect('#bubble'), sp = __st.screenPoint(__lp, b.x + b.w / 2, b.y), g = __bot.position;
                const off = g.clone().sub(sp.pos), along = off.dot(sp.normal), side = off.clone().addScaledVector(sp.normal, -along).length();
                r.push({t, top: b.y, side: side / sp.px, along: along / sp.px, cur: __ui.cursorAt(t), centre: [b.x + b.w / 2, b.y + b.h / 2]});
              } return r; })()""", True)
        finally:
            p.close()
    finally:
        srv.shutdown()
    assert abs(out[0]["top"] - 600) < 0.01 and abs(out[3]["top"] - 488) < 0.01, "the hook moved the bubble"
    for r in out:
        # the body's feet are ON the bubble's top edge as measured this frame (it rides the rise), just off the glass
        assert r["side"] < 0.01, "t=%s: the character is %.2f layout px off the bubble's top centre" % (r["t"], r["side"])
        assert 0 < r["along"] < 30, "t=%s: the body sits %.1f layout px in front of the screen" % (r["t"], r["along"])
    # the approach AIMED at the rising bubble and ended on its centre at 1.5 s (top 520): there the pointer rests while
    # the bubble rises on from under it, as a mouse does
    assert max(abs(a - b) for a, b in zip(out[3]["cur"], [720, 548])) < 0.01, out[3]
    assert out[3]["centre"][1] < 530 and out[4]["cur"] == out[3]["cur"], out[3:]


def _frame(port, ts, path):
    p = _fp.FilmPage(port, "p.html", 960, 540)
    try:
        info = []
        for t in ts:
            info.append(p.ev("window.seek(%r).then((r) => ({kind: r.kind, sent: __s.q('#send').textContent,"
                        " pressed: __s.q('#send').getAttribute('aria-pressed'), st: __s.q('#st').textContent}))" % t, True))
        p.ev("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))", True)
        p.shot(str(path), "png")
        return info
    finally:
        p.close()


@chrome
def test_a_frame_is_the_same_from_a_fresh_page_and_after_other_frames_and_seeking_back_undoes_a_click(tmp_path):
    _page(tmp_path)
    port, srv = _fp.serve(str(tmp_path))
    try:
        a = _frame(port, [2.6], tmp_path / "a.png")[-1]                      # a page's first frame
        c, _, _, b = _frame(port, [3.4, 0.7, 3.05, 2.6], tmp_path / "b.png")  # after the click and others
    finally:
        srv.shutdown()
    assert a == b and a["sent"] == "Send" and a["pressed"] is None and a["st"] == "draft", (a, b)
    assert c["sent"] == "Sent" and c["pressed"] == "true" and c["st"] == "sent", c
    diff = ImageChops.difference(Image.open(tmp_path / "a.png").convert("RGB"), Image.open(tmp_path / "b.png").convert("RGB"))
    assert diff.getbbox() is None, "the same t drew differently after other frames: %s" % (diff.getbbox(),)


@mac
@chrome
def test_the_macs_own_pointers_load_at_their_real_size_and_the_pointer_follows_the_screens_css(tmp_path):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "macos_cursors.py"), str(tmp_path)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    meta = json.loads((tmp_path / "cursors" / "cursors.json").read_text())
    assert set(meta) == {"arrow", "pointinghand", "ibeam", "openhand", "closedhand"}
    for k, v in meta.items():
        im = Image.open(tmp_path / "cursors" / (k + ".png"))
        assert im.size == (round(v["size"][0] * 8), round(v["size"][1] * 8)), (k, im.size, v)
        assert 0 <= v["hot"][0] < v["size"][0] and 0 <= v["hot"][1] < v["size"][1], (k, v)
        a = im.getchannel("A")
        assert a.getextrema()[1] == 255 and a.getpixel((0, 0)) == 0, "%s: an opaque pointer on a clear ground" % k
    # the arrow's tip is its hot spot: dark ink right below-right of it
    arrow = Image.open(tmp_path / "cursors" / "arrow.png").convert("RGBA")
    hx, hy = (int(c * 8) for c in meta["arrow"]["hot"])
    assert arrow.getpixel((hx + 16, hy + 40))[3] > 200 and sum(arrow.getpixel((hx + 16, hy + 40))[:3]) < 120
    _page(tmp_path, "{cursors: await UIKit.cursors('cursors/'), start: [300, 300]}")
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 960, 540)
        try:
            kinds = p.ev("(async () => { const o = {}; for (const t of [0.2, 1.5, 2.9]) { const r = await window.seek(t);"
                         " o[t] = [r.kind, __s.q('#send').hasAttribute('data-hover'), __s.q('#bubble').hasAttribute('data-hover')]; }"
                         " return o; })()", True)
        finally:
            p.close()
    finally:
        srv.shutdown()
    assert kinds["0.2"][0] == "arrow", kinds
    assert kinds["1.5"][0] == "ibeam" and kinds["1.5"][2], "over the bubble's words: the I-beam, and the bubble hovered: %s" % kinds
    assert kinds["2.9"][0] == "pointinghand" and kinds["2.9"][1], "over cursor:pointer, the hand and the site's :hover: %s" % kinds


@chrome
def test_a_dragged_item_rides_lifted_under_the_pointer_and_a_carried_one_sits_on_the_characters_head(tmp_path):
    _page(tmp_path)
    (tmp_path / "p.html").write_text((tmp_path / "p.html").read_text().replace(
        "const pose = st.frameRegion", """ui.move('#st', 3.4, 3.9).drag('#st', [900, 300], 4.0, 4.8);
const m2 = ui.character(st.inflate('figure.png', {width: 1}), {width: 50}); m2.stand('#send', 0);
m2.carry('#bubble', '#st', 5.0, 6.0);
const pose = st.frameRegion"""))
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 960, 540)
        try:
            out = p.ev("""(async () => { const r = {};
              for (const t of [3.9, 4.4, 5.6]) { const res = await window.seek(t);
                const st = __s.rect('#st'), b = __s.rect('#bubble');
                r[t] = {cur: __ui.cursorAt(t), st: [st.x + st.w / 2, st.y + st.h / 2], lift: __s.q('#st').style.scale, bubble: [b.x + b.w / 2, b.y + b.h],
                        head: (() => { const q = res.chars[1]; return [q.x, q.y - q.h]; })()}; }
              return r; })()""", True)
        finally:
            p.close()
    finally:
        srv.shutdown()
    a, b = out["3.9"], out["4.4"]
    moved = [b["st"][0] - a["st"][0], b["st"][1] - a["st"][1]]
    pointer = [b["cur"][0] - a["cur"][0], b["cur"][1] - a["cur"][1]]
    assert max(abs(x - y) for x, y in zip(moved, pointer)) < 0.5, "the dragged item keeps its offset to the pointer: %s %s" % (moved, pointer)
    assert float(b["lift"]) > 1.01, "a dragged item is lifted"
    c = out["5.6"]
    assert abs(c["bubble"][0] - c["head"][0]) < 1 and 0 < c["head"][1] - c["bubble"][1] < 8, "the carried bubble sits just above the head: %s" % c


@chrome
def test_any_object_the_film_supplies_can_be_the_figure_and_a_press_shows_the_apps_pressed_look(tmp_path):
    _page(tmp_path)
    (tmp_path / "p.html").write_text((tmp_path / "p.html").read_text().replace(
        "const pose = st.frameRegion", """const T = st.THREE, box = new T.Mesh(new T.BoxGeometry(1, 2, 0.5), new T.MeshStandardMaterial({color: '#3a7'}));
box.position.y = 1; const prop = new T.Group(); prop.add(box); st.scene.add(prop);      // a film's own figure, feet on y = 0
const p2 = ui.character(prop, {width: 30}); p2.stand('#send', 0); p2.press('#send', 3.5, {down: {filter: 'brightness(0.5)'}});
const pose = st.frameRegion"""))
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 960, 540)
        try:
            out = p.ev("""(async () => { const r = {};
              for (const t of [3.3, 3.55, 3.9]) { await window.seek(t);
                const b = __s.rect('#send'), sp = __st.screenPoint(__lp, b.x + b.w / 2, b.y), g = window.__prop || null;
                r[t] = {filter: __s.q('#send').style.filter, top: b.y}; }
              return r; })()""", True)
            fig = p.ev("""(async () => { await window.seek(2.5); const o = __st.scene.children.find((c) => c.type === 'Group' && c.children[0]
                && c.children[0].geometry && c.children[0].geometry.type === 'BoxGeometry');
              const b = __s.rect('#send'), sp = __st.screenPoint(__lp, b.x + b.w / 2, b.y), off = o.position.clone().sub(sp.pos);
              const along = off.dot(sp.normal); return {side: off.addScaledVector(sp.normal, -along).length() / sp.px,
                along: along / sp.px, w: 1 * o.scale.x / sp.px}; })()""", True)
        finally:
            p.close()
    finally:
        srv.shutdown()
    assert out["3.3"]["filter"] == "" and out["3.55"]["filter"] == "brightness(0.5)" and out["3.9"]["filter"] == "", out
    assert out["3.55"]["top"] > out["3.3"]["top"], "the landing presses the button down: %s" % out
    assert fig["side"] < 0.01 and 0 < fig["along"] < 30, "a plain Object3D stands on the button's top edge: %s" % fig
    assert abs(fig["w"] - 30) < 0.01, "and is the width asked for, in layout px: %s" % fig
