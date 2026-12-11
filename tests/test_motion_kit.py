"""The motion kit: D3 7.9.2 (assets/html/d3/) and simplex-noise 4.0.3 (assets/html/simplex-noise/) are the pinned
npm builds with their licences (the two GSAP plugins are pinned in test_gsapseek.py); assets/html/motionkit.js's moves
are pure functions of t (the same numbers in any order), land on their words, never pass their values, wind land and
bands the way d3-geo reads them (and refuse a band whose area is wrong), seed their noise and refuse grain; its ease is
GSAP's 'film' CustomEase (gsapseek.js); and the gallery that demonstrates them (assets/html/examples/
motion_kit_gallery.html) draws every frame as a pure function of t: no clock of its own (timers, d3-transition /
d3-timer, CSS transitions), no Math.random, and the same picture whatever was drawn before."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:  # no Chrome on this machine
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")
HTML = os.path.join(ROOT, "assets", "html")
PAGE = os.path.join(HTML, "examples", "motion_kit_gallery.html")
PINNED = {"d3": {"d3.min.js": "912111098ea99503a6f4967361d2bbdc9dbf58cf9c678c8e27e5b02d1a07f0c1"},
          "simplex-noise": {"simplex-noise.js": "64e571e6d28da06fdd230110b8ce242285e76137e7258938f3b68a0fd6ff8146"}}


@pytest.mark.parametrize("lib, licence", [("d3", "ISC License"), ("simplex-noise", "MIT License")])
def test_the_vendored_files_are_the_pinned_builds_with_their_licence(lib, licence):
    d = os.path.join(HTML, lib)
    lic = open(os.path.join(d, "LICENSE.md"), encoding="utf-8").read()
    assert licence in lic
    for f, sha in PINNED[lib].items():
        got = hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest()
        assert got == sha and sha in lic, "%s differs from the pinned build (LICENSE.md)" % f
    assert sorted(os.listdir(d)) == sorted(list(PINNED[lib]) + ["LICENSE.md"])


def test_the_land_data_carries_its_record():
    rec = open(os.path.join(HTML, "examples", "motion_kit_land110m.geojson.json"), encoding="utf-8").read()
    assert "Natural Earth" in rec and "Public domain" in rec


def test_the_gallery_has_no_clock_of_its_own():
    page = open(PAGE, encoding="utf-8").read()
    code = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    for bad in ("Math.random", "setTimeout", "setInterval", "requestAnimationFrame", "d3.transition", "d3.timer",
                ".transition(", "performance.now", "Date.now"):
        assert bad not in code, bad
    assert not re.search(r"transition\s*:", code), "a CSS transition runs on the browser's clock"
    assert "createNoise" not in code and len(re.findall(r"K\.noise\(\d+\)", code)) == 2, "every noise field is seeded"


PROBE = r"""
const K = require(process.argv[2] + '/motionkit.js'), H = process.argv[2], r = {};
const J = (x) => JSON.stringify(x), F = 1 / 30, T = []; for (let f = 0; f <= 270; f++) T.push(f * F);
const land = K.land(JSON.parse(require('fs').readFileSync(H + '/examples/motion_kit_land110m.geojson', 'utf8')));
const band = K.band([-70, -18], 104, 140);
const BARS = {values: [42, 67, 31, 88, 55], box: {x: 440, y: 300, w: 1040, h: 550}, times: [1.3, 2.1, 2.9, 3.7, 4.5]};
const CALLS = {
  bars: (t) => K.chart(t, BARS),
  line: (t) => K.chart(t, {kind: 'line', values: [3, 5, 4, 8, 6, 7], box: {x: 0, y: 0, w: 800, h: 400}, at: 0.5, d: 2}),
  trace: (t) => K.trace(t, {series: [[0, 0.5, -0.5, 0.2, 0], [0, 1, -1, 0, 0]], span: [0, 60], box: {x: 0, y: 0, w: 900, h: 200}, at: 1, d: 4, marks: [12, 22]}),
  globe: (t) => K.globe(t, {cx: 960, cy: 540, r: 400, from: [20, 10], land, band, points: [[116.4, 39.9], [4.9, 52.37]],
    turns: [{at: 0.3, to: [170, 30]}, {at: 4.3, to: [-160, -20]}], arcs: [{from: [116.4, 39.9], to: [4.9, 52.37], at: 2.1}]}),
};
// the same t twice is the same; a pass run backwards gives the same numbers (no hidden state)
const fwd = {}; for (const k in CALLS) fwd[k] = T.map((t) => J(CALLS[k](t)));
r.pure = Object.keys(CALLS).filter((k) => T.slice().reverse().some((t, i) => J(CALLS[k](t)) !== fwd[k][T.length - 1 - i]));
// bars: below the value before the word, exactly on it from the word, never above it
r.bars_on_word = BARS.times.every((w, i) => T.every((t) => { const v = CALLS.bars(t).bars[i].value;
  return v <= BARS.values[i] + 1e-9 && (t >= w ? Math.abs(v - BARS.values[i]) < 1e-9 : t > w - 2 * F || v < BARS.values[i]); }));
// a turn crossing the antimeridian goes the short way: the centre's longitude never passes through 0 or 90
r.short_way = T.filter((t) => t > 2.0 && t < 4.3).every((t) => Math.abs(CALLS.globe(t).centre[0]) >= 170)
  && T.filter((t) => t >= 4.3).every((t) => Math.abs(CALLS.globe(t).centre[0]) >= 160 - 1e-9);
// land: no polygon covers more than a hemisphere; the band's area is the zone's; a reversed or empty band throws
const d3 = require(H + '/d3/d3.min.js');
r.land_wound = land.features.every((f) => (f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates)
  .every((p) => d3.geoArea({type: 'Polygon', coordinates: p}) < 2 * Math.PI));
r.band_area = Math.abs(d3.geoArea(band) - 2 * Math.PI * (Math.cos(104 * Math.PI / 180) - Math.cos(140 * Math.PI / 180))) < 0.02;
try { K.band([0, 0], 140, 104); r.band_refuses = false; } catch (e) { r.band_refuses = /r0 < r1/.test(e.message); }
// the ease: GSAP's 'film' CustomEase (gsapseek.js's path) is MotionKit.ease; it lands without a creeping tail
const g = require(H + '/gsap/gsap.min.js'), gsap = g.gsap || g, CE = require(H + '/gsap/CustomEase.min.js'), CustomEase = CE.CustomEase || CE;
gsap.registerPlugin(CustomEase); CustomEase.create('film', process.argv[3]);
const fe = gsap.parseEase('film'); let m = 0; for (let i = 0; i <= 400; i++) m = Math.max(m, Math.abs(fe(i / 400) - K.ease(i / 400)));
r.ease_is_gsaps = m < 1e-3;
// a 400 px move in 1 s spends at most 2 frames creeping under 0.9 px a frame (a cubic-out spends 4, a slow tail ~15)
const creep = (e) => d3.range(1, 31).filter((f) => { const dx = 400 * (e(f / 30) - e((f - 1) / 30)); return dx > 0 && dx < 0.9; }).length;
r.ease_lands = K.ease(0) === 0 && K.ease(1) === 1 && creep(K.ease) <= 2 && creep((u) => 1 - Math.pow(1 - u, 3)) > 2;
// required options and rising times fail loudly
try { K.chart(0, {values: [1]}); r.required = false; } catch (e) { r.required = /"box"/.test(e.message); }
try { K.chart(0, {values: [1, 2], box: BARS.box, times: [2, 1]}); r.ascending = false; } catch (e) { r.ascending = /must rise/.test(e.message); }
// noise: seeded (same seed, same field; another seed, another), and grain refused
Promise.all([K.noise(23), K.noise(23), K.noise(24)]).then(([a, b, c]) => {
  const pts = [[10, 20], [300, 700], [1500, 90]];
  r.noise_seeded = pts.every(([x, y]) => a(x, y, 620) === b(x, y, 620)) && pts.some(([x, y]) => a(x, y, 620) !== c(x, y, 620));
  try { a(1, 1, K.MIN_PX - 1); r.noise_low_only = false; } catch (e) { r.noise_low_only = /grain/.test(e.message); }
  console.log(JSON.stringify(r));
});
"""


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    film = re.search(r"var FILM = '([^']+)'", open(os.path.join(HTML, "gsapseek.js"), encoding="utf-8").read()).group(1)
    p = tmp_path_factory.mktemp("motionkit") / "probe.js"
    p.write_text(PROBE)
    out = subprocess.run([node, str(p), os.path.abspath(HTML), film], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_every_motionkit_move_is_pure_and_order_free(probe):
    assert probe["pure"] == [], probe["pure"]


@pytest.mark.parametrize("key", ["bars_on_word", "short_way", "land_wound", "band_area", "band_refuses", "ease_is_gsaps",
                                 "ease_lands", "required", "ascending", "noise_seeded", "noise_low_only"])
def test_motionkit(probe, key):
    assert probe[key] is True, key


def _scenes():
    page = open(PAGE, encoding="utf-8").read()
    return [(sid, float(a), float(b)) for sid, a, b in re.findall(r"\['(s\w+)', ([\d.]+), ([\d.]+), '", page)]


@needs_chrome
def test_gallery_frames_are_the_same_in_any_order(tmp_path):
    """moving and settled moments of every scene, drawn forwards in one page and backwards in another, are identical"""
    import _filmpage as fp
    os.symlink(os.path.abspath(HTML), tmp_path / "html")
    os.symlink(os.path.abspath(os.path.join(ROOT, "assets", "fonts")), tmp_path / "fonts")
    scenes = _scenes()
    assert [s[0] for s in scenes] == ["sA", "sB", "sC", "sD", "sE", "sF"]
    times = [round(a + f * (b - a), 3) for _, a, b in scenes for f in (0.3, 0.55, 0.92)]
    port, srv = fp.serve(str(tmp_path))
    shots = {}
    try:
        for tag, order in (("f", times), ("b", times[::-1])):
            p = fp.FilmPage(port, "html/examples/motion_kit_gallery.html")
            try:
                for t in order:
                    path = tmp_path / ("%s_%s.png" % (tag, t))
                    p.seek(t)
                    p.shot(str(path), "png")
                    shots.setdefault(t, []).append(np.asarray(Image.open(path).convert("RGB")).astype(int))
            finally:
                p.close()
    finally:
        srv.shutdown()
    bad = [t for t in times if (np.abs(shots[t][0] - shots[t][1]).sum(2) > 24).mean() > 0.0002]
    assert not bad, "frames at t=%s depend on what the page drew before" % bad
