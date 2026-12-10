"""assets/html/explainer.js: every explainer move is a pure function of t and keeps the promise its doc makes — the same
t gives the same numbers in any order; a step lights, a value lands, a playhead and an arrow arrive ON their word and
never before it; nothing overshoots what it is about to be said as; a zoom through nested scales is one consistent
camera (each level at home exactly at its time, a child always where its parent's anchor is, the parent kept until the
child covers the frame); callout labels never overlap each other, the diagram or the frame's edge; merged parts meet as
solids. And on the gallery page in Chrome: frames drawn in opposite orders in two pages are identical, the drawn labels
do not overlap, and every digit on screen is set in lining figures (tabular where it changes)."""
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
JS = os.path.join(HTML, "explainer.js")
PAGE = os.path.join(HTML, "examples", "explainer_gallery.html")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:  # no Chrome on this machine
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")

PROBE = r"""
const X = require(process.argv[2]), F = X.F, r = {};
const J = (x) => JSON.stringify(x), EPS = 1e-9;
const frames = (a, b) => { const out = []; for (let f = Math.round(a / F); f <= Math.round(b / F); f++) out.push(f * F); return out; };
const TL = {lines: [{words: [['First', 0.5], ['we', 0.8], ['collect', 1.0], ['then', 1.9], ['clean', 2.1], ['train', 2.95], ['check', 3.85], ['ship', 4.72]]
  .map(([w, t]) => ({w, t})), end: 5.4}]};
const T1 = X.cues(TL, ['collect', 'clean', 'train', 'check', 'ship']);
const LV = [{span: 1000, at: 0.6}, {span: 100, anchor: {x: 1248, y: 378}, at: 2.6}, {span: 10, anchor: {x: 300, y: 800}, at: 4.6},
            {span: 1, anchor: {x: 960, y: 540}, at: 6.6, stop: true}, {span: 0.01, anchor: {x: 1500, y: 200}, at: 8.0}];
const A = {x: 330, y: 360, w: 320, h: 260}, B = {x: 1270, y: 360, w: 320, h: 260};
const BODY = {x: 760, y: 380, w: 480, h: 500};
const PARTS = [[1150, 462, 'right'], [1150, 576, 'right'], [920, 480, 'left'], [800, 560, 'left'], [830, 700, 'left'], [790, 859, 'left'], [965, 833, 'right']]
  .map(([x, y, side], i) => ({x, y, side, w: 90 + 17 * i, h: 39, at: 0.5 + 0.6 * i}));
const CALLS = {
  chain: (t) => X.chain(t, {times: T1}),
  quantity: (t) => X.quantity(t, {keys: [{at: 1.6, value: 72, d: 1.0}, {at: 3.85, value: 35}], decimals: 1}),
  scrub: (t) => X.scrub(t, {keys: [{at: 1.4, value: 2}, {at: 2.65, value: 7}, {at: 3.9, value: 13}, {at: 5.4, value: 20}], range: [0, 24], view: 12, events: [2, 7, 13, 20], step: 1}),
  scaleZoom: (t) => X.scaleZoom(t, {levels: LV}),
  compare: (t) => X.compare(t, {at: 0.6, split: 0.5, complete: 3.0}),
  causeEffect: (t) => X.causeEffect(t, {at: 0.6, hit: 2.4, from: A, to: B, bend: 150}),
  flow: (t) => X.flow(t, {pts: [[420, 720], [1500, 360]], bend: 170, at: 0.3, speed: 300, spacing: 84, stop: 3.0}),
  callouts: (t) => X.callouts(t, {body: BODY, parts: PARTS}),
  split: (t) => X.split(t, {at: 0.8, parts: [{dx: 100, dy: -40}, {dx: -80, dy: 60}, {dx: 0, dy: 110}]}),
  merge: (t) => X.merge(t, {at: 0.6, parts: [{dx: -520, dy: -260}, {dx: 520, dy: -260}, {dx: -520, dy: 260}, {dx: 520, dy: 260}]}),
  peel: (t) => X.peel(t, {at: 0.5, times: [1.4, 2.0, 2.6, 3.2], cx: 760, cy: 540, r: 300}),
};
const T = frames(0, 9);
// purity: the same t twice is the same; a pass run backwards gives the same numbers (no hidden state)
r.pure = Object.keys(CALLS).filter((k) => T.some((t) => J(CALLS[k](t)) !== J(CALLS[k](t))));
r.order = Object.keys(CALLS).filter((k) => { const fw = T.map((t) => J(CALLS[k](t))), bw = T.slice().reverse().map((t) => J(CALLS[k](t))).reverse();
  return fw.some((s, i) => s !== bw[i]); });
r.moves = Object.keys(CALLS).length;

// chain: each step lights ON its word, not before; each link arrives exactly then; passed steps stay lit; focus lands
const ch = CALLS.chain;
r.chain_on_word = T1.every((at, i) => ch(at - F / 2).steps[i].lit === 0 && ch(at + F).steps[i].lit > 0);
r.chain_link_arrives = T1.slice(1).every((at, i) => ch(at).links[i].draw === 1 && ch(at - F).links[i].draw < 1 && ch(T1[i] - EPS).links[i].draw === 0);
r.chain_builds_up = frames(T1[0] + 0.3, 9).every((t) => ch(t).steps.every((s, i) => t < T1[i] + 6 * F || s.emphasis === 1));
r.chain_focus = T1.every((at, i) => ch(at).focus === i) && ch(9).current === 4 && ch(0).current === -1;
r.chain_floor = ch(0).steps.every((s) => Math.abs(s.emphasis - 0.32) < EPS);

// quantity: lands exactly on the word, never passes the value it is said as, holds between keys
const q = CALLS.quantity;
r.qty_lands = q(1.6).value === 72 && q(1.6).text === '72.0' && q(3.85).value === 35 && q(9).text === '35.0';
r.qty_before_word = q(1.6 - F).value < 72 && q(3.85 - F).value > 35;
r.qty_no_overshoot = T.every((t) => { const v = q(t).value; return v >= -EPS && v <= 72 + EPS && (t < 1.6 || v >= 35 - EPS); });
r.qty_holds = frames(1.6, 3.05).every((t) => q(t).value === 72 && !q(t).moving);
r.qty_monotone = frames(0.6, 1.6).every((t, i, a) => i === 0 || q(t).value >= q(a[i - 1]).value);
r.qty_fill = Math.abs(q(1.6).fill - 1) < EPS && Math.abs(q(9).angle - (-120 + 240 * 35 / 72)) < 1e-9;

// scrub: the head lands on each key, the view keeps it in frame, an event lights exactly when the head reaches it
const sb = CALLS.scrub;
r.scrub_lands = [[1.4, 2], [2.65, 7], [3.9, 13], [5.4, 20]].every(([at, v]) => sb(at).head.value === v && sb(at - F).head.value !== v);
r.scrub_in_frame = T.every((t) => { const x = sb(t).head.x; return x >= 160 - EPS && x <= 1760 + EPS; });
r.scrub_events = T.every((t) => sb(t).events.every((e, i) => (sb(t).head.value >= [2, 7, 13, 20][i]) === (e.passed === 1)));
r.scrub_pan_only_moving = frames(0, 9).every((t, i, a) => i === 0 || sb(t).moving || sb(a[i - 1]).moving || sb(t).pan === sb(a[i - 1]).pan);
r.scrub_ticks = sb(0).ticks.length === 25 && sb(0).ticks[0].value === 0 && sb(0).ticks[24].value === 24;

// scaleZoom: each level is home (untransformed, opaque) at its time; a child always sits where its parent's anchor
// maps; the anchor slides to the centre without swinging out; the world width only shrinks; context kept
const z = CALLS.scaleZoom;
r.zoom_home = LV.every((L, i) => { const s = z(L.at).levels[i]; return s.scale === 1 && s.x === 0 && s.y === 0 && s.opacity === 1; });
r.zoom_nested = frames(0.6, 8).every((t) => { const s = z(t).levels;
  return LV.slice(1).every((L, j) => { const p = s[j], c = s[j + 1];      // the child's home centre == the parent's anchor
    const px = p.x + L.anchor.x * p.scale, py = p.y + L.anchor.y * p.scale, cx = c.x + 960 * c.scale, cy = c.y + 540 * c.scale;
    return Math.abs(px - cx) < 1e-6 * Math.max(1, p.scale) && Math.abs(py - cy) < 1e-6 * Math.max(1, p.scale); }); });
r.zoom_span_shrinks = frames(0.6, 8).every((t, i, a) => i === 0 || z(t).span <= z(a[i - 1]).span * (1 + 1e-12));
r.zoom_anchor_slides = LV.slice(1).every((L, j) => frames(LV[j].at, L.at).every((t, i, a) => {
  if (i === 0) return true; const d = (tt) => { const p = z(tt).levels[j]; return Math.hypot(p.x + L.anchor.x * p.scale - 960, p.y + L.anchor.y * p.scale - 540); };
  return d(t) <= d(a[i - 1]) + 1e-6; }));
r.zoom_context = frames(0.6, 8).every((t) => { const s = z(t).levels;     // a faded-in parent stays whole until its child nearly covers the frame
  return s.every((l, i) => i === s.length - 1 || s[i + 1].scale >= 0.7 || (i > 0 && l.scale < 0.25) || l.opacity === 1); });
r.zoom_stops = Math.abs(z(6.6 - F).level - z(6.6).level) < 0.01 && Math.abs(z(6.6 + F).level - z(6.6).level) < 0.01;   // at rest round a stop
r.zoom_constant_log_speed = (() => { const v = (t) => Math.log(z(t - F / 2).span) - Math.log(z(t + F / 2).span); return Math.abs(v(2.6) - v(3.6)) / v(2.6) < 0.25; })();
r.zoom_bar = T.every((t) => { const b = z(t).bar, m = b.value / Math.pow(10, Math.floor(Math.log10(b.value) + 1e-9));
  return [1, 2, 5].some((k) => Math.abs(m - k) < 1e-6) && b.px >= 0.06 * 1920 - 1e-6 && b.px <= 0.15 * 1920 + 1e-6; });
try { X.scaleZoom(1, {levels: [{span: 10, at: 0}, {span: 1, at: 1}]}); r.zoom_needs_anchor = false; } catch (e) { r.zoom_needs_anchor = /anchor/.test(e.message); }

// compare: enters from the right, rests exactly at the split without passing it, then completes; clip follows
const cp = CALLS.compare;
r.compare_rests = cp(1.5).x === 960 && frames(0.6, 3.0).every((t) => cp(t).x >= 960 - EPS) && cp(9).x === 0 && cp(0).x === 1920;
r.compare_clip = T.every((t) => cp(t).clip === 'inset(0 0 0 ' + cp(t).x.toFixed(2) + 'px)') && cp(0).divider === 0 && cp(2).divider === 1;
r.compare_labels = cp(0).after === 0 && cp(0).before === 1 && cp(2).after === 1 && cp(2).before === 1 && cp(9).before === 0;

// causeEffect: the effect does nothing before the head arrives; the head arrives on the word at the effect's edge
// (outside it, at the gap); the knock returns to exactly 0
const ce = CALLS.causeEffect, inR = (p, R) => p.x > R.x && p.x < R.x + R.w && p.y > R.y && p.y < R.y + R.h;
r.ce_waits = frames(0, 2.4 - F).every((t) => { const e = ce(t).effect; return e.x === 0 && e.y === 0 && e.on === 0 && e.flash === 0 && e.ring.opacity === 0; });
r.ce_arrives = ce(2.4).draw === 1 && ce(2.4).arrived && ce(2.4 - F).draw < 1 && ce(0.6).draw === 0;
const hd = ce(2.4).head, gapB = Math.max(B.x - hd.x, hd.x - (B.x + B.w), B.y - hd.y, hd.y - (B.y + B.h));
r.ce_meets_edge = !inR(hd, B) && gapB > 6 && gapB < 14 && !frames(0.6, 3).some((t) => inR(ce(t).head, A) || inR(ce(t).head, B));
r.ce_knock_settles = frames(2.4 + 12 * F, 4).every((t) => ce(t).effect.x === 0 && ce(t).effect.y === 0) && frames(2.4, 2.4 + 0.3).some((t) => ce(t).effect.x > 5);

// flow: constant speed along the route, the spacing held, ids stable, nothing enters after the stop
const fl = CALLS.flow, P = X.path([[420, 720], [1500, 360]], {bend: 170});
r.flow_speed = frames(0.5, 2.5).every((t) => fl(t).every((d) => { const n = fl(t + F).find((e) => e.id === d.id);
  if (!n) return true; return Math.abs(Math.hypot(n.x - d.x, n.y - d.y) - 10) < 0.3; }));            // 300 px/s = 10 px a frame
r.flow_spacing = fl(2.0).every((d, i, a) => i === 0 || a[i - 1].id === d.id - 1);
r.flow_stops = fl(3.0 + P.length / 300 + F).length === 0 && fl(0.2).length === 0;

// callouts: labels never overlap each other or the body, stay in frame, keep their side's order (leaders do not cross)
const ov = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
function layoutOk(o) { const L = X.callouts.layout(o), boxes = L.map((l, i) => ({x: l.x, y: l.y, w: o.parts[i].w, h: o.parts[i].h}));
  const bad = [];
  boxes.forEach((b, i) => { if (ov(b, o.body)) bad.push('body ' + i); if (b.x < 0 || b.y < 0 || b.x + b.w > 1920 || b.y + b.h > 1080) bad.push('frame ' + i);
    boxes.forEach((c, j) => { if (j > i && ov(b, c)) bad.push(i + '/' + j); }); });
  ['left', 'right'].forEach((side) => { const idx = L.map((l, i) => i).filter((i) => L[i].side === side).sort((a, b) => o.parts[a].y - o.parts[b].y);
    idx.forEach((i, k) => { if (k && L[i].y < L[idx[k - 1]].y) bad.push('order ' + i); }); });
  L.forEach((l, i) => { const p = l.pts; if (p[0][0] !== o.parts[i].x || p[0][1] !== o.parts[i].y) bad.push('anchor ' + i); });
  return bad; }
const crowd = {body: {x: 700, y: 300, w: 520, h: 480}, parts: Array.from({length: 9}, (_, i) => ({x: 1000 + (i % 3) * 30, y: 540 + (i % 2) * 4, w: 200, h: 44, at: i}))};
r.callouts_layout = layoutOk({body: BODY, parts: PARTS});
r.callouts_crowded = layoutOk(crowd);
r.callouts_edges = layoutOk({body: BODY, parts: [0, 1, 2].map((i) => ({x: 1200, y: 60 + i * 5, w: 160, h: 40, at: i}))});
try { X.callouts.layout({body: BODY, parts: Array.from({length: 30}, (_, i) => ({x: 1200, y: 500, w: 160, h: 40, at: i}))}); r.callouts_too_many = false; }
catch (e) { r.callouts_too_many = /does not fit/.test(e.message); }
const co = CALLS.callouts;
r.callouts_on_word = PARTS.every((p, i) => co(p.at - F / 2).labels[i].opacity === 0 && co(p.at - F / 2).leaders[i].draw === 0 && co(p.at - F / 2).dots[i].opacity === 0
  && co(p.at + 20 * F).labels[i].opacity === 1 && co(p.at + 20 * F).leaders[i].draw === 1);
r.callouts_focus_one = frames(0.5, 5).every((t) => co(t).focus.filter((f) => f === 1).length <= 1);

// split / merge: split ends exactly at its offsets; merge ends exactly in place, never passing through it, with one dip
const sp = CALLS.split, mg = CALLS.merge;
r.split_ends = sp(0).parts.every((p) => p.x === 0 && p.y === 0) && sp(9).parts.every((p, i) => p.apart === 1) && sp(9).parts[0].x === 100 && sp(9).parts[2].y === 110;
r.split_monotone = frames(0, 3).every((t, i, a) => i === 0 || sp(t).parts.every((p, k) => p.apart >= sp(a[i - 1]).parts[k].apart));
const md = mg(0).done;
r.merge_lands = mg(md).parts.every((p) => p.x === 0 && p.y === 0 && p.landed) && mg(0).parts[0].x === -520;
r.merge_solid = frames(0, 3).every((t, i, a) => mg(t).parts.every((p, k) => Math.sign(p.x) !== -Math.sign([-520, 520, -520, 520][k]) &&
  (i === 0 || Math.abs(p.x) <= Math.abs(mg(a[i - 1]).parts[k].x) + EPS)));
r.merge_dip = frames(0, 3).every((t) => mg(t).dip <= 1) && mg(md + F).dip < 1 && mg(md + 0.5).dip === 1 && mg(md + 1.0).seam === 0 && mg(md).seam === 1;

// peel: whole before the cut; ONE wedge (a quarter) swings open; the surface and the face split the frame at the same
// edges; every layer shows faintly in the face, then lights on its word, outermost first; the outline outside the
// wedge is always there and covers exactly the uncut angles
const pl = CALLS.peel;
r.peel_whole_first = pl(0.5).surface.clip === 'none' && pl(0.5).cuts.opacity === 0 && / Z$/.test(pl(0.5).outline.d);
r.peel_one_quarter = pl(9).a0 === -90 && pl(9).a1 === 0 && frames(0.5, 2).every((t, i, a) => i === 0 || pl(t).a1 >= pl(a[i - 1]).a1);
r.peel_clips_meet = frames(0.6, 2).every((t) => { const p = pl(t), s = p.surface.clip.match(/[-\d.]+px [-\d.]+px/g), f = p.face.clip.match(/[-\d.]+px [-\d.]+px/g);
  return s[0] === f[0] && s[1] === f[f.length - 1] && s[s.length - 1] === f[1]; });     // apex shared; each meets the other's edge
r.peel_layers_on_word = [1.4, 2.0, 2.6, 3.2].every((at, i) => Math.abs(pl(at - F / 2).layers[i].emphasis - 0.22) < EPS && pl(at + 0.5).layers[i].emphasis === 1)
  && pl(1.2).layers.every((l) => Math.abs(l.emphasis - 0.22) < EPS);
const outlineOk = (t) => { const p = pl(t), pts = p.outline.d.match(/-?[\d.]+ -?[\d.]+/g).map((q) => q.split(' ').map(Number));
  const ang = pts.map(([x, y]) => Math.atan2(y - 540, x - 760) * 180 / Math.PI), span = 360 - (p.a1 - p.a0);
  const onCircle = pts.every(([x, y]) => Math.abs(Math.hypot(x - 760, y - 540) - 300) < 0.2);
  const turn = (a, b) => ((b - a + 540) % 360) - 180;                                   // signed degrees from a to b
  const steps = ang.slice(1).map((a, i) => turn(ang[i], a));
  return onCircle && Math.abs(turn(p.a1, ang[0])) < 0.05 && Math.abs(turn(p.a0, ang[ang.length - 1])) < 0.05     // from the cut's moving edge...
    && steps.every((d) => d > 0 && d <= 2.05) && Math.abs(steps.reduce((x, y) => x + y, 0) - span) < 0.1; };   // ...round the uncut side, no gap
r.peel_outline_whole = frames(0, 5).every(outlineOk);
try { X.peel(1, {at: 0, times: [1], cx: 0, cy: 0}); r.peel_needs_r = false; } catch (e) { r.peel_needs_r = /"r"/.test(e.message); }

// a missing option fails loudly; times that do not rise fail loudly
try { X.causeEffect(1, {at: 0, from: A}); r.required = false; } catch (e) { r.required = /"to"/.test(e.message); }
try { X.chain(1, {times: [1, 2, 2]}); r.ascending = false; } catch (e) { r.ascending = /must rise/.test(e.message); }
console.log(JSON.stringify(r));
"""


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    p = tmp_path_factory.mktemp("explainer") / "probe.js"
    p.write_text(PROBE)
    out = subprocess.run([node, str(p), os.path.abspath(JS)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_every_move_is_pure_and_order_free(probe):
    assert probe["moves"] >= 11
    assert probe["pure"] == [], "same t, different result: %s" % probe["pure"]
    assert probe["order"] == [], "result depends on the order of calls: %s" % probe["order"]


@pytest.mark.parametrize("key", ["callouts_layout", "callouts_crowded", "callouts_edges"])
def test_callout_labels_never_overlap(probe, key):
    assert probe[key] == [], "%s: %s" % (key, probe[key])


@pytest.mark.parametrize("key", [
    "chain_on_word", "chain_link_arrives", "chain_builds_up", "chain_focus", "chain_floor",
    "qty_lands", "qty_before_word", "qty_no_overshoot", "qty_holds", "qty_monotone", "qty_fill",
    "scrub_lands", "scrub_in_frame", "scrub_events", "scrub_pan_only_moving", "scrub_ticks",
    "zoom_home", "zoom_nested", "zoom_span_shrinks", "zoom_anchor_slides", "zoom_context", "zoom_stops",
    "zoom_constant_log_speed", "zoom_bar", "zoom_needs_anchor",
    "compare_rests", "compare_clip", "compare_labels",
    "ce_waits", "ce_arrives", "ce_meets_edge", "ce_knock_settles",
    "flow_speed", "flow_spacing", "flow_stops",
    "callouts_too_many", "callouts_on_word", "callouts_focus_one",
    "split_ends", "split_monotone", "merge_lands", "merge_solid", "merge_dip",
    "peel_whole_first", "peel_one_quarter", "peel_clips_meet", "peel_layers_on_word", "peel_outline_whole", "peel_needs_r", "required", "ascending"])
def test_move(probe, key):
    assert probe[key] is True, key


def test_gallery_uses_only_the_library_api():
    """the gallery calls only what explainer.js, promo.js and moments.js export, and demonstrates every move"""
    page = open(PAGE, encoding="utf-8").read()

    def exported(path):
        api = re.search(r"var api = \{(.*?)\};", open(path, encoding="utf-8").read(), re.S).group(1)
        return set(re.findall(r"(\w+):", api))
    lib = exported(JS)
    for name, path in (("X", JS), ("P", os.path.join(HTML, "promo.js")), ("M", os.path.join(HTML, "moments.js"))):
        used = set(re.findall(r"\b%s\.(\w+)" % name, page))
        assert used <= exported(path), (name, used - exported(path))
    moves = {"chain", "quantity", "scrub", "scaleZoom", "compare", "causeEffect", "flow", "callouts", "split", "merge", "peel"}
    assert moves <= lib and moves <= set(re.findall(r"\bX\.(\w+)", page)), moves - set(re.findall(r"\bX\.(\w+)", page))


def test_catalogue_names_every_move():
    doc = open(os.path.join(ROOT, "references", "explainer-moves.md"), encoding="utf-8").read()
    for m in ("chain", "quantity", "scrub", "scaleZoom", "compare", "causeEffect", "flow", "callouts", "split", "merge", "peel"):
        assert "`%s`" % m in doc, m


def _gallery_dir(tmp):
    """the gallery with what it loads, at the same relative paths"""
    (tmp / "html" / "examples").mkdir(parents=True)
    os.symlink(os.path.abspath(os.path.join(ROOT, "assets", "fonts")), tmp / "fonts")
    for f in ("moments.js", "promo.js", "explainer.js"):
        shutil.copy(os.path.join(HTML, f), tmp / "html" / f)
    shutil.copy(PAGE, tmp / "html" / "examples" / "explainer_gallery.html")
    return "html/examples/explainer_gallery.html"


def _scenes():
    page = open(PAGE, encoding="utf-8").read()
    rows = re.findall(r"\['(s\d+)', ([\d.]+), ([\d.]+), '(\w+)'", page)
    return [(sid, float(a), float(b), move) for sid, a, b, move in rows]


@needs_chrome
def test_gallery_frames_are_the_same_in_any_order(tmp_path):
    """mid-move and settled moments of every scene, drawn forwards in one page and backwards in another, are identical"""
    import _filmpage as fp
    page = _gallery_dir(tmp_path)
    times = []
    for _, a, b, _ in _scenes():
        times += [round(a + f * (b - a), 3) for f in (0.3, 0.55, 0.92)]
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


LINING = r"""(() => {
  const bad = [], tab = [];
  for (const e of document.querySelectorAll('.scene, .scene *')) {
    if (!e.getClientRects().length) continue;
    const own = [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('');
    if (!/\d/.test(own)) continue;
    const cs = getComputedStyle(e), v = cs.fontVariantNumeric + ' ' + cs.fontFeatureSettings;
    if (!/lining-nums|"lnum"/.test(v) || /oldstyle-nums|"onum"/.test(v)) bad.push(own.trim());
    if (e.classList.contains('num') && !/tabular-nums/.test(v)) tab.push(own.trim());
  }
  return {bad, tab};
})()"""

LABELS = r"""((ids) => {
  const sc = document.getElementById(ids[0]), r = [...sc.querySelectorAll('.lab')].filter(e => getComputedStyle(e).opacity > 0.5)
    .map(e => { const b = e.getBoundingClientRect(); return {x: b.left, y: b.top, w: b.width, h: b.height, t: e.textContent}; });
  return r; })(%s)"""


@needs_chrome
def test_gallery_digits_lining_and_labels_clear(tmp_path):
    """every digit drawn (counters, ticks, shares, the playhead's week) is in lining figures, changing ones tabular;
    the drawn callout labels (lamp, layered body) do not overlap each other or the diagram they name"""
    import _filmpage as fp
    page = _gallery_dir(tmp_path)
    port, srv = fp.serve(str(tmp_path))
    try:
        p = fp.FilmPage(port, page)
        try:
            for sid, a, b, move in _scenes():
                p.seek(a + 0.92 * (b - a))
                res = p.ev(LINING)
                assert not res["bad"], "%s: digits not in lining figures: %s" % (move, res["bad"])
                assert not res["tab"], "%s: a changing number is not tabular: %s" % (move, res["tab"])
            for sid, body in (("s7", (760, 380, 480, 500)), ("s10", (460, 240, 600, 600))):
                a, b = [(x[1], x[2]) for x in _scenes() if x[0] == sid][0]
                p.seek(a + 0.92 * (b - a))
                labs = p.ev(LABELS % json.dumps([sid]))
                assert len(labs) >= 4, labs
                bx = dict(zip("xywh", body))
                ov = lambda u, v: u["x"] < v["x"] + v["w"] and v["x"] < u["x"] + u["w"] and u["y"] < v["y"] + v["h"] and v["y"] < u["y"] + u["h"]
                for i, u in enumerate(labs):
                    assert not ov(u, bx), (sid, u["t"], "over the diagram")
                    for v in labs[i + 1:]:
                        assert not ov(u, v), (sid, u["t"], v["t"])
        finally:
            p.close()
    finally:
        srv.shutdown()


@needs_chrome
def test_gallery_peel_reads_as_the_object_opened(tmp_path):
    """the peel scene as drawn: the object's outline is on screen all round the uncut side before, during and after the
    cut (the same object, opened), and once open the cut face shows the layers as rings, each a colour apart from the
    lit exterior — a cutaway, not a pie with a slice missing"""
    import _filmpage as fp
    page = _gallery_dir(tmp_path)
    a, b = [(x[1], x[2]) for x in _scenes() if x[3] == "peel"][0]
    port, srv = fp.serve(str(tmp_path))
    try:
        p = fp.FilmPage(port, page)
        try:
            for k, dt in enumerate((0.2, 0.75, 1.0, 0.92 * (b - a))):          # whole, opening, open, settled
                p.seek(a + dt)
                path = tmp_path / ("peel_%d.png" % k)
                p.shot(str(path), "png")
                im = np.asarray(Image.open(path).convert("RGB")).astype(int)
                a1 = p.ev("Explainer.peel(%r, PE10).a1" % dt)                  # the wedge's moving edge, as the page drew it
                for ang in range(int(a1) + 6, 270 - 4, 3):                    # the uncut side, clear of both cut edges
                    x, y = 760 + 300 * np.cos(np.radians(ang)), 540 + 300 * np.sin(np.radians(ang))
                    px = im[int(round(y)) - 1:int(round(y)) + 2, int(round(x)) - 1:int(round(x)) + 2].min(axis=(0, 1))
                    assert px.mean() < 90, "t=%.2f: the outline is broken at %d deg (%s)" % (a + dt, ang, px)
            ext = im[540 + 160, 760 - 160]                                    # the lit exterior, lower left
            for r in (262, 188, 115, 40):                                    # each ring in the cut face, off the leaders
                x, y = 760 + r * np.cos(np.radians(-70)), 540 + r * np.sin(np.radians(-70))
                ring = im[int(y), int(x)]
                assert np.abs(ring - ext).sum() > 60, "the ring at r=%d is not told apart from the exterior (%s vs %s)" % (r, ring, ext)
        finally:
            p.close()
    finally:
        srv.shutdown()
