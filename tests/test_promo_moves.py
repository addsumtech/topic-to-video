"""assets/html/promo.js: every shot-level move is a pure function of t and keeps the promise its doc makes — the same
t gives the same numbers in any order; a BIG element never grows past its size and shrinks back (rewind_qa's floor);
a dealt batch arrives faster and faster and then rests; a flight ends exactly in its layout slot; a toast settles;
crashZoom stops dead (no rebound); a whip blurs only inside the whip; the marquee lights one row at a time; the filter
dims its leavers in place; a creeping page camera is refused. And on the gallery page in Chrome: frames drawn in
opposite orders in two pages are identical, and the page camera puts its focal point at the frame's centre."""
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
HTML = os.path.join(ROOT, "assets", "html")
JS = os.path.join(HTML, "promo.js")
PAGE = os.path.join(HTML, "examples", "promo_gallery.html")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:  # no Chrome on this machine
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")

PROBE = r"""
const P = require(process.argv[2]), F = P.F, r = {};
const J = (x) => JSON.stringify(x);
const frames = (a, b) => { const out = []; for (let f = Math.round(a / F); f <= Math.round(b / F); f++) out.push(f * F); return out; };
const slots = Array.from({length: 9}, (_, i) => ({x: 364 + (i % 3) * 508, y: 238 + Math.floor(i / 3) * 272}));
// one call per move, the options a page would pass
const CALLS = {
  brandInk: (t) => P.brandInk(t, {at: 0.3, n: 10, kicker: 27}),
  spotlightHero: (t) => P.spotlightHero(t, {at: 0.1, card: {x: 872, y: 510, w: 476, h: 240}, cam0: {cx: 960, cy: 540, zoom: 0.86}}),
  materialize: (t) => P.materialize(t, {at: 0.5}),
  pushStack: (t) => P.pushStack(t, {times: [1.0, 2.6, 4.2]}),
  circleIris: (t) => P.circleIris(t, {at: 2.0, cx: 640, cy: 540, r0: 40}),
  crashZoom: (t) => P.crashZoom(t, {at: 1.5, from: {cx: 960, cy: 540, zoom: 0.86}, to: {cx: 1110, cy: 358, zoom: 2.6}}),
  cardFlip: (t) => P.cardFlip(t, {at: 1.0, i: 1}),
  whip: (t) => P.whip(t, {at: 1.25}),
  pageCam: (t) => P.pageCam(t, {keys: [{at: 0.4, cx: 960, cy: 1150, zoom: 0.47}, {at: 1.5, cx: 760, cy: 330, zoom: 1.35, peak: 0.38}]}),
  orbitSlab: (t) => P.orbitSlab(t, {at: 0.2, d: 3.4}),
  dealIn: (t) => P.dealIn(t, {at: 0.8, n: 9, slots, pile: {x: 1500, y: 1000}}),
  flyToSlot: (t) => P.flyToSlot(t, {at: 0.8, from: {x: 620, y: -560}, room: 116}),
  marquee: (t) => P.marquee(t, {at: 0.2, rows: [{speed: 270, unit: 1300}, {speed: 330, unit: 1500}, {speed: 270, unit: 1000}], off: 3.7}),
  collabCursors: (t) => P.collabCursors(t, {at: 0.2, cursors: [{x: 520, y: 250}, {x: 1330, y: 560}],
    draw: {who: 1, at: 2.6, cx: 1550, cy: 785, rx: 190, ry: 130}, gather: {at: 4.1, to: [{x: 600, y: 280}, {x: 1240, y: 300}]}}),
  themeSwitch: (t) => P.themeSwitch(t, {at: 1.0}),
  typeAndFilter: (t) => P.typeAndFilter(t, {at: 0.9, text: 'launch', n: 9, keep: [0, 4], rects: slots, seed: 4}),
  toast: (t) => P.toast(t, {at: 0.85}),
  groupPhoto: (t) => P.groupPhoto(t, {at: 0.2, items: [{x: -480, y: -320, rot: -4}, {x: 500, y: -360, rot: 3}, {x: 0, y: 420, rot: 2}], word: {at: 1.7, n: 10}}),
  logoLockup: (t) => P.logoLockup(t, {at: 0.2, n: 10, shift: 300}),
  uiToBrand: (t) => P.uiToBrand(t, {at: 0.8, layers: [{cx: 960, cy: 540}, {cx: 960, cy: 540}], n: 10, shift: 300,
    hero: {from: {x: 1060, y: 520, w: 160, h: 64, r: 32}, to: {x: 870, y: 380, w: 180, h: 180, r: 46}}}),
};
const T = frames(0, 6);
// purity: the same t twice is the same; a pass run backwards gives the same numbers (no hidden state)
r.pure = Object.keys(CALLS).filter((k) => T.some((t) => J(CALLS[k](t)) !== J(CALLS[k](t))));
r.order = Object.keys(CALLS).filter((k) => { const fw = T.map((t) => J(CALLS[k](t))), bw = T.slice().reverse().map((t) => J(CALLS[k](t))).reverse();
  return fw.some((s, i) => s !== bw[i]); });
r.moves = Object.keys(CALLS).length;
// THE FLOOR: once a big element has reached its size (scale <= 1) it never grows past it again
const EPS = 1e-9;
function rewinds(seq) { let reached = false; for (const s of seq) { if (s <= 1 + EPS) reached = true; else if (reached) return true; } return false; }
const floor = {};
floor.dealIn = [...Array(9).keys()].some((i) => rewinds(T.map((t) => CALLS.dealIn(t).cards[i].scale)));
floor.flyToSlot = rewinds(T.map((t) => CALLS.flyToSlot(t).el.scale));
floor.groupPhoto = [0, 1, 2].some((i) => rewinds(T.map((t) => CALLS.groupPhoto(t).items[i].scale)));
floor.brandInk = [...Array(10).keys()].some((i) => rewinds(T.map((t) => CALLS.brandInk(t).letters[i].scale)));
floor.uiToBrand = [...Array(10).keys()].some((i) => rewinds(T.map((t) => CALLS.uiToBrand(t).letters[i].scale)));
floor.cardFlipBack = rewinds(T.map((t) => CALLS.cardFlip(t).back.scale));
floor.spotlightCard = T.some((t) => CALLS.spotlightHero(t).dip > 1 + EPS);
// the hero control only ever grows to its final size; pushes never bounce; the iris's old scene never comes back
floor.uiToBrandHero = T.some((t, i) => { const h = CALLS.uiToBrand(t).hero; return h.w > 180 + EPS || h.h > 180 + EPS ||
  (i && (h.w < CALLS.uiToBrand(T[i - 1]).hero.w - EPS)); });
floor.pushStack = [0, 1, 2, 3].some((c) => T.some((t, i) => i && CALLS.pushStack(t)[c].y > CALLS.pushStack(T[i - 1])[c].y + EPS));
floor.irisOld = frames(2.0, 4).some((t, i, a) => i && CALLS.circleIris(t).old.scale < CALLS.circleIris(a[i - 1]).old.scale - EPS);
r.floor = Object.keys(floor).filter((k) => floor[k]);
// crashZoom stops dead: never past the target, and exactly the target from the landing on (no rebound)
const cz = (t) => CALLS.crashZoom(t);
r.crash_no_rebound = T.every((t) => cz(t).cam.zoom <= 2.6 + EPS) && frames(cz(0).landed, 6).every((t) => Math.abs(cz(t).cam.zoom - 2.6) < 1e-9);
r.crash_shake_dies = cz(cz(0).landed + 9 * F).shake.x === 0 && cz(cz(0).landed + 9 * F).shake.y === 0 && cz(1.0).shake.x === 0;
r.crash_blur_only_in_punch = T.every((t) => cz(t).blur === 0 || (t > 1.5 && t < 1.5 + 6 * F));
// dealIn: the intervals shrink (hard acceleration, R2), the batch then rests 0.5 s, every card lands in its slot
const dl = CALLS.dealIn(0);
const gaps = dl.times.slice(1).map((c, i) => c - dl.times[i]);
r.deal_accelerates = gaps.every((g, i) => i === 0 || g < gaps[i - 1]) && gaps[0] / gaps[gaps.length - 1] > 5;
r.deal_rests = Math.abs(dl.end - (dl.times[8] + 8 * F + 0.5)) < 1e-9;
r.deal_lands = CALLS.dealIn(dl.end).cards.every((c) => c.x === 0 && c.y === 0 && c.rot === 0 && c.scale === 1 && c.landed);
// flyToSlot ends EXACTLY in its slot, and the room is open before it lands
const fy = CALLS.flyToSlot(0);
const fe = CALLS.flyToSlot(fy.done + 8 * F);
r.fly_in_slot = fe.el.x === 0 && fe.el.y === 0 && fe.el.rot === 0 && fe.el.scale === 1 && fe.el.shadow === 0 && fe.room === 116;
r.fly_room_first = CALLS.flyToSlot(fy.done - 2 * F).room === 116;
// toast: a small settle (it passes its rest by under 2 px and comes back), then exactly still; scale only grows to 1
const ts = CALLS.toast(0), tsT = frames(0.85, ts.settled);
const ys = tsT.map((t) => CALLS.toast(t).y);
r.toast_settles = frames(ts.settled, ts.settled + 1.0).every((t) => { const s = CALLS.toast(t); return s.y === 0 && s.scale === 1 && s.opacity === 1; });
r.toast_small_overshoot = Math.min(...ys) < 0 && Math.min(...ys) > -2;
r.toast_scale_grows = tsT.every((t, i) => i === 0 || CALLS.toast(t).scale >= CALLS.toast(tsT[i - 1]).scale - EPS);
// whip: no blur outside the whip, <= 0.5 s, the strip moves on one continuous curve
const wp = (t) => CALLS.whip(t);
r.whip_blur_inside = T.every((t) => wp(t).out.blurX === 0 || (t > 1.05 && t < 1.45)) && T.some((t) => wp(t).out.blurX > 20);
r.whip_capped = P.whip(0.5, {at: 1, d: 2}).u === 0 && P.whip(1.26, {at: 1, d: 2}).u === 1;
r.whip_continuous = T.every((t, i) => i === 0 || wp(t).out.x <= wp(T[i - 1]).out.x) && wp(2).in.x === 0 && wp(0).out.x === 0;
// marquee: at most one row fully lit at a time (after power-on), the rows wrap within one unit
const mq = frames(0.6, 3.6).map((t) => CALLS.marquee(t));
r.marquee_one_lit = mq.every((rows) => rows.filter((x) => x.lit >= 0.9).length <= 1)   // (a 2 f hand-over overlaps by design)
                     && mq.some((rows) => rows.some((x) => x.lit === 1));
r.marquee_wraps = mq.every((rows) => rows.every((x, i) => x.x <= 1e-9 && x.x > -[1300, 1500, 1000][i] - 1e-9));
// typeAndFilter: leavers dim IN PLACE (no motion while dimming), the matches end in the first slots
const tf0 = CALLS.typeAndFilter(0);
const mid = CALLS.typeAndFilter(tf0.responded + 0.3), end = CALLS.typeAndFilter(tf0.done);
r.filter_in_place = mid.items.every((it, i) => [0, 4].includes(i) || (it.x === 0 && it.y === 0 && it.opacity < 1));
r.filter_slots = end.items[0].x === 0 && end.items[0].y === 0 && end.items[4].x === slots[1].x - slots[4].x && end.items[4].y === slots[1].y - slots[4].y;
r.filter_human_pace = CALLS.typeAndFilter(0.9 + 6 * 2 * F).query.shown.length < 6;    // 3 f a character: not done in 12 f
// brandInk holds >= 1 s whole before it leaves; materialize draws every stroke on ONE progress
const bi = CALLS.brandInk(0);
r.brand_holds = bi.out - bi.settled >= 1 - 1e-9 && frames(bi.settled, bi.out - F).every((t) => J(CALLS.brandInk(t).group) === J({y: 0, scale: 1, opacity: 1}));
r.materialize = CALLS.materialize(0.5).draw === 0 && CALLS.materialize(0.5 + 50 * F).draw === 1 && CALLS.materialize(0).end - CALLS.materialize(0).settled >= 1 - 1e-9;
// spotlightHero: one protagonist's arc is >= 3 s from the lock to the reseat
const sh = CALLS.spotlightHero(0);
r.spot_arc = sh.settled - sh.locked >= 3 - 1e-9 && sh.end - sh.settled >= 1 - 1e-9;
// pageCam: lands exactly on its keys; a creeping move is refused; a draw past the raster is refused
const pk = CALLS.pageCam(1.5);
r.cam_lands = pk.cx === 760 && pk.cy === 330 && Math.abs(pk.zoom - 1.35) < 1e-12 && !pk.moving;
try { P.pageCam.lint([{at: 0, cx: 960, cy: 540, zoom: 1}, {at: 3, cx: 990, cy: 540, zoom: 1}]); r.cam_creep_refused = false; } catch (e) { r.cam_creep_refused = /creeps/.test(e.message); }
r.cam_lint_ok = P.pageCam.lint([{at: 0.4, cx: 960, cy: 1150, zoom: 0.47}, {at: 1.5, cx: 760, cy: 330, zoom: 1.35}]) === true;
try { P.pageCam.draw({style: {}, parentNode: null}, {cx: 0, cy: 0, zoom: 2, rx: 0, ry: 0, rz: 0}, {raster: 1.5}); r.cam_raster_refused = false; }
catch (e) { r.cam_raster_refused = /past the raster/.test(e.message); }
// a missing option fails loudly
try { P.dealIn(1, {at: 0, n: 3}); r.required = false; } catch (e) { r.required = /slots/.test(e.message); }
// cardFlip: the back's number is there once the back turns into view, and the turn settles at 180
const cf = (t) => CALLS.cardFlip(t);
r.flip_settles = Math.abs(cf(4).ry - 180) < 0.05 && frames(1.4, 3).every((t) => cf(t).face === 'front' || cf(t).back.opacity > 0);
console.log(JSON.stringify(r));
"""


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    p = tmp_path_factory.mktemp("promo") / "probe.js"
    p.write_text(PROBE)
    out = subprocess.run([node, str(p), os.path.abspath(JS)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_every_move_is_pure_and_order_free(probe):
    assert probe["moves"] >= 18
    assert probe["pure"] == [], "same t, different result: %s" % probe["pure"]
    assert probe["order"] == [], "result depends on the order of calls: %s" % probe["order"]


def test_no_big_element_grows_past_its_size_and_shrinks_back(probe):
    assert probe["floor"] == [], "the rewind floor is broken by: %s" % probe["floor"]


@pytest.mark.parametrize("key", [
    "crash_no_rebound", "crash_shake_dies", "crash_blur_only_in_punch", "deal_accelerates", "deal_rests", "deal_lands",
    "fly_in_slot", "fly_room_first", "toast_settles", "toast_small_overshoot", "toast_scale_grows", "whip_blur_inside",
    "whip_capped", "whip_continuous", "marquee_one_lit", "marquee_wraps", "filter_in_place", "filter_slots",
    "filter_human_pace", "brand_holds", "materialize", "spot_arc", "cam_lands", "cam_creep_refused", "cam_lint_ok",
    "cam_raster_refused", "required", "flip_settles"])
def test_move(probe, key):
    assert probe[key] is True, key


def test_gallery_uses_only_the_library_api():
    """the gallery calls only what promo.js and moments.js export (a renamed move breaks the regression reel)"""
    page = open(PAGE, encoding="utf-8").read()

    def exported(path):
        api = re.search(r"var api = \{(.*?)\};", open(path, encoding="utf-8").read(), re.S).group(1)
        return set(re.findall(r"(\w+):", api))
    promo, moments = exported(JS), exported(os.path.join(HTML, "moments.js"))
    used_p = set(re.findall(r"\bP\.(\w+)", page))
    assert used_p <= promo, used_p - promo
    used_m = set(re.findall(r"\bM\.(\w+)", page))
    assert used_m <= moments, used_m - moments
    # every move the library exports is demonstrated
    moves = {"brandInk", "spotlightHero", "materialize", "pushStack", "circleIris", "crashZoom", "cardFlip", "whip",
             "pageCam", "orbitSlab", "dealIn", "flyToSlot", "marquee", "collabCursors", "themeSwitch", "typeAndFilter",
             "toast", "groupPhoto", "logoLockup", "uiToBrand"}
    assert moves <= promo and moves <= used_p, moves - used_p


def _gallery_dir(tmp):
    """the gallery with what it loads, at the same relative paths"""
    (tmp / "html" / "examples").mkdir(parents=True)
    os.symlink(os.path.abspath(os.path.join(ROOT, "assets", "fonts")), tmp / "fonts")
    for f in ("moments.js", "promo.js"):
        shutil.copy(os.path.join(HTML, f), tmp / "html" / f)
    shutil.copy(PAGE, tmp / "html" / "examples" / "promo_gallery.html")
    return "html/examples/promo_gallery.html"


@needs_chrome
def test_gallery_frames_are_the_same_in_any_order(tmp_path):
    """mid-move moments of every scene, drawn forwards in one page and backwards in another, are identical — the
    page camera's raster too (a page that drew the close-up first once rasterised the wide differently)"""
    import _filmpage as fp
    page = _gallery_dir(tmp_path)
    sc = [0, 3.6, 9.8, 13.4, 19.2, 24.6, 28.8, 33.8, 36.4, 42.4, 46.4, 50.4, 53.8, 58.2, 63.8, 68.2, 73.8, 76.8, 82.4, 87.4, 92.6]
    times = [round(sc[i] + 0.45 * (sc[i + 1] - sc[i]), 3) for i in range(20)] + [25.992, 26.442, 5.3, 39.3]
    port, srv = fp.serve(str(tmp_path))
    shots = {}
    try:
        for tag, order in (("f", times), ("b", times[::-1])):
            p = fp.FilmPage(port, page)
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


@needs_chrome
def test_page_camera_puts_its_focal_point_at_the_centre(tmp_path):
    """CSS zoom (laid out once at the raster) + one transform: a page point lands where the pose says, held and
    mid-move, at a zoom below the raster (pageCam scene) and at it (crashZoom's close-up)"""
    import _filmpage as fp
    page = _gallery_dir(tmp_path)
    port, srv = fp.serve(str(tmp_path))
    try:
        p = fp.FilmPage(port, page)
        try:
            def rect(t, sel):
                p.seek(t)
                return p.ev("(() => { const r = document.querySelector(%s).getBoundingClientRect(); return [r.left, r.top]; })()"
                            % json.dumps(sel))
            # pageCam scene: the document sheet sits at page (260, 60); the held pose is (760, 330) at 1.35
            x, y = rect(36.4 + 2.2, "#s9 > div > div > div > div")
            assert abs(x - (960 + (260 - 760) * 1.35)) < 1 and abs(y - (540 + (60 - 330) * 1.35)) < 1, (x, y)
            # mid-move: the pose the library reports for that t
            pose = p.ev("Promo.pageCam(1.0, {keys: [{at: 0.4, cx: 960, cy: 1150, zoom: 0.47}, {at: 1.5, cx: 760, cy: 330, zoom: 1.35, peak: 0.38}]})")
            x, y = rect(36.4 + 1.0, "#s9 > div > div > div > div")
            assert abs(x - (960 + (260 - pose["cx"]) * pose["zoom"])) < 1 and abs(y - (540 + (60 - pose["cy"]) * pose["zoom"])) < 1, (x, y, pose)
            # crashZoom landed (scale 1 of its raster, the shake spent): the target card's top-left, page (872, 238)
            # (the layer carries the 1/1024 baseline unlock, a skewY: a point x page px from the left sits x/1024 lower)
            x, y = rect(24.6 + 3.0, "#s6 .card[data-i='1']")
            assert abs(x - (960 + (872 - 1110) * 2.6)) < 1 and abs(y - (540 + (238 + 872 / 1024 - 358) * 2.6)) < 1, (x, y)
        finally:
            p.close()
    finally:
        srv.shutdown()
