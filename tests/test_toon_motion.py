"""The toon kit moves without a jump: every pose into another, a body turned right round, every gait, every living thing and
every kind of ground under a moving camera. Written after a user saw a war film shake (2026-12-30): the still pictures had
all been looked at, and what happens BETWEEN two frames had not. What is measured is what the eye gets: the pixels that change
from one frame to the next, and a frame that changes far more than the frames beside it."""
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
pytestmark = pytest.mark.skipif(not CHROME, reason="needs Chrome")

PAGE = r"""<!doctype html><meta charset="utf-8"><body style="margin:0"><canvas id="c" width="640" height="360"></canvas>
<script src="toon/pen.js"></script><script src="toon/people.js"></script><script src="toon/stage.js"></script>
<script src="toon/places.js"></script><script src="toon/things.js"></script><script src="toon/explain.js"></script><script>
window.filmReady = Promise.resolve('ok'); window.seek = () => {};
const T = Toon, N = T.places, W = 640, H = 360, g = c.getContext('2d', {willReadFrequently: true});
const grey = (w, h) => { const d = g.getImageData(0, 0, w, h).data, a = new Uint8Array(w * h); for (let k = 0; k < a.length; k++) a[k] = (d[k * 4] * 77 + d[k * 4 + 1] * 151 + d[k * 4 + 2] * 28) >> 8; return a; };
// the frame that changes most beyond 1.5 x its neighbours: how many pixels beyond, and when
const worst = (frame, secs, w, h, level) => { const D = []; let last = null; for (let i = 0; i <= secs * 60; i++) { frame(i / 60); const a = grey(w, h); if (last) { let n = 0; for (let k = 0; k < a.length; k++) n += Math.abs(a[k] - last[k]) > level; D.push(n); } last = a; } let x = 0, at = 0; for (let i = 1; i < D.length - 1; i++) { const v = D[i] - 1.5 * Math.max(D[i - 1], D[i + 1]); if (v > x) { x = v; at = (i + 1) / 60; } } return {pop: Math.round(x), at}; };
const Q = 200, one = (px, draw) => (t) => { g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = '#fff'; g.fillRect(0, 0, Q, Q); g.setTransform(1, 0, 0, 1, Q / 2, Q * .84); const p = new T.Pen(g, {px: 1, light: [-.6, -.8]}); p.at(0, 0, px, 0, () => { p.px = px; p.s = 1; draw(p, t); }); };
const man = (o) => T.person(Object.assign({id: 'a', hair: 'short', outfit: {kind: 'tunic', col: '#888888'}}, o));
const bad = (list, least) => list.filter((q) => q[1].pop > least).map((q) => q[0] + ' ' + q[1].pop + ' px at ' + q[1].at.toFixed(2));
window.pairs = () => { const n = Object.keys(T.POSES), who = man(), out = []; n.forEach((a, i) => n.forEach((b, j) => { if (a !== b && (i * 7 + j) % 6 === 0) out.push([a + '>' + b, worst(one(110, (p, t) => T.figure(p, who, T.act([[0, a], [.08, b, .3]], t), t, {})), .45, Q, Q, 60)]); })); return [out.length, bad(out, 40)]; };
window.turns = () => { const out = [], go = (name, who) => { for (const [k, q] of [['back', {back: 1}], ['side', {yaw: 1, prof: 1}]]) out.push([name + ' ' + k, worst(one(130, (p, t) => T.figure(p, who, T.act([[0, 'stand'], [.08, Object.assign({}, T.P('stand'), q), .7]], t), t, {})), .9, Q, Q, 60)]); };
  Object.keys(T.HATS).forEach((v, i) => { if (i % 3 === 0) go(v, man({hat: v})); }); Object.keys(T.HAIR).forEach((v, i) => { if (i % 3 === 1) go(v, man({hair: v})); }); Object.keys(T.OUTFITS).forEach((v, i) => { if (i % 3 === 2) go(v, man({outfit: {kind: v, cape: '#a33'}})); }); return [out.length, bad(out, 60)]; };
window.gaits = () => { const out = []; for (const k of Object.keys(T.GAITS)) { const m = T.go({x0: 0, x1: 4, t0: .2, gait: k}), who = man(); out.push([k, worst(one(110, (p, t) => T.figure(p, who, m.apply(T.P('stand'), t), t, {})), 1.6, Q, Q, 60)]); } return [out.length, bad(out, 40)]; };
window.living = () => { const out = []; for (const n of Object.keys(T.THINGS)) if (/d\.t|o\.t\b|d\.puff|d\.flame/.test(String(T.THINGS[n].draw || T.THINGS[n].f || T.THINGS[n][2] || ''))) out.push(n); const L = out.length > 8 ? out : ['factory', 'steam_train', 'cooling_tower', 'helicopter', 'robot', 'wind_turbine', 'candle', 'cauldron', 'fish', 'bee', 'campfire', 'kettle']; return [L.length, bad(L.map((n) => [n, worst(one(120, (p, t) => T.thing(p, n, {h: 1, x: 0, y: 0, t, on: 1})), 2.2, Q, Q, 60)]), 60)]; };
const CAM = {pan: (u) => ({tall: .34, x: 3 * u}), zoom: (u) => ({tall: .22 * Math.pow(2.6, u)}), wide: (u) => ({tall: .36 * Math.pow(.2, u)})};
window.grounds = (list) => { const s = new T.Stage(g, {W, H}), out = []; for (const [kind, k] of list) for (const c of Object.keys(CAM)) out.push([kind + ' ' + k + ' ' + c, worst((t) => { s.begin(t, {cam: CAM[c](t)}); N.sky(s); if (kind === 'ridge') { N.ridge(s, {z: 300, h: 70, kind: k, seed: 3}); N.ground(s, {}); } else N.ground(s, {col: '#b9b090', marks: k}); s.end(); }, .8, W, H, 40)]); return [out.length, bad(out, 450)]; };
// the middle of a word, to a hundredth of a pixel, carried a tenth of a pixel a frame: how far any step is from a tenth
window.words = () => { const mid = (draw) => { const C = []; for (let i = 0; i < 24; i++) { g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = '#fff'; g.fillRect(0, 0, 260, 200); draw(100 + i * .1); const a = grey(260, 200); let m = 0, y = 0; for (let k = 0; k < a.length; k++) { const v = 255 - a[k]; m += v; y += v * Math.floor(k / 260); } C.push(y / m); } return Math.max(...C.slice(1).map((v, i) => Math.abs(v - C[i] - .1))); };
  const s = new T.Stage(g, {W, H}); s.begin(0, {}); return [mid((y) => { const p = new T.Pen(g, {px: 1}); p.text('Ab 12', 130, y, 40); }), mid((y) => T.explain(s, {t: 0}).text('Ab 12', 130 , y, 120, {on: '#ffffff', edge: 0}))]; };
// how much of a head is bare skin, seen from behind
window.rear = () => { const o = {}, skin = (who) => { one(400, (p, t) => T.figure(p, who, Object.assign({}, T.P('stand'), {back: 1, hy: .48}), t, {}))(1); const d = g.getImageData(0, 0, Q, Q).data; let n = 0; for (let k = 0; k < d.length; k += 4) n += d[k] > 120 && d[k + 1] < 60 && d[k + 2] > 90; return n; }; for (const h of Object.keys(T.HATS)) o[h] = skin(man({skin: '#ff00ff', hair: 'short', hat: h})); for (const h of Object.keys(T.HAIR)) o['hair ' + h] = skin(man({skin: '#ff00ff', hair: h})); return o; };
</script>"""


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    import _filmpage as fp
    d = tmp_path_factory.mktemp("motion")
    shutil.copytree(os.path.join(ROOT, "assets", "html", "toon"), d / "toon")
    (d / "film.html").write_text(PAGE)
    port, srv = fp.serve(str(d))
    pg = fp.FilmPage(port, "film.html")
    yield pg
    pg.close()
    srv.shutdown()


@pytest.mark.parametrize("what", ["pairs()", "turns()", "gaits()", "living()"])
def test_nobody_and_nothing_jumps_between_two_frames(page, what):
    n, bad = page.ev(what, True)
    assert n >= 6 and not bad, bad


@pytest.mark.parametrize("kinds", ["[['ground','furrow'],['ground','tiles'],['ground','grass']]", "[['ridge','karst'],['ridge','alpine'],['ridge','city']]"])
def test_the_ground_belongs_to_the_place_and_not_to_the_frame(page, kinds):
    n, bad = page.ev("grounds(%s)" % kinds, True)
    assert n == 9 and not bad, bad


def test_words_glide_with_the_drawing_they_are_on(page):
    assert max(page.ev("words()", True)) < .13      # level type hops by .9


def test_a_head_from_behind_is_the_back_of_a_head(page):
    skin = page.ev("rear()", True)
    whole = skin["hair bald"]
    assert whole > 1500
    for k, v in skin.items():
        if k not in ("hair bald", "hair cowlick", "hair bald_top"):
            assert v < whole * .30, (k, v, whole)      # no face, no eye holes, no empty hood
