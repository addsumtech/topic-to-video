"""The motion-kit samples: D3 7.9.2 (assets/html/d3/) and simplex-noise 4.0.3 (assets/html/simplex-noise/) are the pinned
npm builds with their licences (the four GSAP plugins are pinned in test_gsapseek.py), and the gallery that pilots
them (assets/html/examples/motion_kit_gallery.html) draws every frame as a pure function of t: no clock of its own
(timers, d3-transition / d3-timer, CSS transitions), no Math.random, and the same picture whatever was drawn before."""
import hashlib
import os
import re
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
    assert code.count("createNoise2D(mulberry32(") == 3, "every noise field is seeded"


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
    assert [s[0] for s in scenes] == ["sA", "sB", "sC", "sD", "sE1", "sE2", "sF"]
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
