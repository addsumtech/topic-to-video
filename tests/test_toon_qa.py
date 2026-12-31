"""toon_qa: each fault a puppet can have is caught where it was planted, the same film without the faults is clean, and
working a frame out without drawing it (Toon.dry) gives the figures the drawn frame has."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "toon_qa.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import toon_qa as tq  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="needs Chrome")

PAGE = """<!doctype html><meta charset="utf-8"><body style="margin:0"><canvas id="c" width="960" height="540"></canvas>
<script src="toon/pen.js"></script><script src="toon/people.js"></script><script src="toon/stage.js"></script>
<script src="toon/places.js"></script><script src="toon/things.js"></script><script src="toon/explain.js"></script><script>
const T = Toon, N = T.places, A = T.A, s = new T.Stage(c.getContext('2d'), {W: 960, H: 540}), BAD = %(bad)s;
const ann = T.person({id: 'ann', hair: 'bun', outfit: {kind: 'tee', col: '#d9a441'}}), bo = T.person({id: 'bo', hair: 'short'});
const alive = (pose, i = 0) => (t) => A.alive(T.P(pose), t, i), base = (t, o) => { s.begin(t, o); N.sky(s); N.ground(s, {col: '#a9b56e'}); };
const street = (t) => { s.begin(t); N.ground(s, {col: '#8f8c86'}); N.front(s, {z: 1.8}); N.window(s, {x: 0, y: 1.6, w: 1.0, h: 1.2}); };
const plate = (x) => N.onWall(s, {x, y: 1.5, what: 'plate'}, (pen) => { pen.shape([[-.45, -.2], [.45, -.2], [.45, .2], [-.45, .2]], {fill: '#d9b45b', ink: .012}); pen.text('Bakery', 0, 0, .2, {weight: 700}); });
const SHOTS = {
  slide: (t) => { base(t); const g = T.go({x0: -2, x1: 2, t0: 0, t1: 2.6}); s.person(ann, BAD ? alive('stand') : (t) => g.apply(alive('stand')(t), t), {x: g.x(t)}); s.end(); },
  jump: (t) => { base(t); s.person(ann, alive('stand'), {x: BAD && t > 4.4 ? 1.5 : -.5}); s.end(); },
  floats: (t) => { base(t); s.person(ann, alive('stand'), {x: 0, y: .6, on: BAD ? '' : 'a rock'}); s.end(); },
  water: (t) => { s.begin(t); N.sky(s); N.ground(s, {z1: 2}); N.water(s, {z0: 2}); s.person(ann, alive('stand'), {x: 0, z: BAD ? 4 : 1}); s.end(); },
  cut: (t) => { base(t, {cam: {tall: .9, at: BAD ? .42 : .95}}); s.person(ann, alive('stand'), {x: 0}); s.end(); },
  hidden: (t) => { base(t); s.person(ann, alive('stand'), {x: 0, z: .5}); s.person(bo, alive('stand', 2), {x: BAD ? .05 : 1.2}); s.end(); },
  bubble: (t) => { base(t); const a = s.person(ann, alive('stand'), {x: -1}), b = s.person(bo, alive('stand', 2), {x: .5}); s.end();
    T.explain(s, {t}).say(a, ['apple'], {w: 260, h: 190, side: 1, dx: BAD ? 262 : -160, dy: BAD ? 190 : -20}); },
  reach: (t) => { base(t); s.person(ann, (t) => A.alive(T.P('stand', {wr: 1, hrA: [BAD ? .9 : .25, -.55]}), t), {x: 0}); s.end(); },
  snap: (t) => { base(t); s.person(ann, BAD ? (t) => A.alive(t < 1.5 ? T.P('stand') : T.P('dead'), t) : (t) => A.alive(T.act([[0, 'stand'], [1.2, 'dead', .5]], t), t), {x: 0}); s.end(); },
  shake: (t) => { base(t); s.person(ann, (t) => { const p = A.alive(T.P('scared'), t); if (BAD) p.hx += .004 * Math.sin(t * 6.28 * 9); return BAD ? p : A.shiver(p, t); }, {x: 0}); s.end(); },
  strobe: (t) => { base(t, {cam: {tall: .5, x: 0}}); s.person(ann, alive('stand'), {x: -2.4 + (BAD ? 3.4 : 1.6) * Math.min(t, 1.4), on: 'a cart'}); s.end(); },
  flip: (t) => { s.begin(t); N.sky(s); N.ground(s, {col: BAD && t > 1.6 ? '#2a2c30' : '#e8e2d0'}); s.end(); T.explain(s, {t}).text('Rome', 480, 420, 60); },
  label: (t) => { base(t); const a = s.person(ann, alive('stand'), {x: 0}); s.end(); const X = T.explain(s, {t}); X.text('Ann', BAD ? a.head[0] : a.head[0] + 180, a.head[1], 60, {on: '#ffffff'}); },
  plate: (t) => { street(t); plate(BAD ? .55 : 1.4); s.thing('jar', {x: -2.2, z: .5, y: .9, h: .3}); N.table(s, {x: -2.2, z: .5, w: 1.2}); s.end(); },      // the name plate half over the window
  words: (t) => { street(t); plate(1.6); s.thing('barrel', {x: BAD ? 1.32 : 3.2, z: 1.0, h: 1.5}); s.end(); },
  post: (t) => { s.begin(t, {light: 'indoor'}); N.room(s, {w: 6, h: 2.8, d: 2, beams: 1}); N.window(s, {x: BAD ? 0 : .5, y: 1.6, w: .6, h: .8}); s.end(); },
  cards: (t) => { base(t); s.end(); const X = T.explain(s, {t}); X.card({x: 300, y: 200, w: 260, h: 200}, ['apple']); X.card({x: BAD ? 480 : 640, y: 210, w: 260, h: 200}, ['crown']); },
};
const ids = Object.keys(SHOTS);
window.filmShots = ids.map((id, i) => ({id, start: i * 3, end: i * 3 + 3}));
window.filmReady = Promise.resolve('ok');
window.seek = (t) => { const i = Math.min(ids.length - 1, Math.floor(t / 3 + 1e-9)), u = t - i * 3; SHOTS[ids[i]](ids[i] === 'jump' ? u + 3 : u); };
</script>"""
KIND = {"slide": "SLIDE", "jump": "JUMP", "floats": "FLOATS", "water": "WATER", "cut": "CUT", "hidden": "HIDDEN", "bubble": "HIDDEN",
        "reach": "REACH", "snap": "SNAP", "shake": "SHAKE", "strobe": "STROBE", "flip": "FLIP", "label": "LABEL",
        "plate": "CLASH", "words": "SIGN", "post": "CLASH", "cards": "CLASH"}


def _film(tmp_path, bad):
    shutil.copytree(os.path.join(ROOT, "assets", "html", "toon"), tmp_path / "toon")
    (tmp_path / "film.html").write_text(PAGE % {"bad": "true" if bad else "false"})
    (tmp_path / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 3 * len(KIND), "lines": []}))
    return str(tmp_path)


def _run(d, *extra):
    r = subprocess.run([sys.executable, SCRIPT, d, "--json", *extra], capture_output=True, text=True)
    assert r.stdout.strip().startswith("["), r.stdout + r.stderr
    return r.returncode, json.loads(r.stdout)


def _solids(tmp_path, fn, args):
    """fn(arg) for each of args, on the page's own stage"""
    if not CHROME:
        pytest.skip("needs Chrome")
    import _filmpage as fp
    port, srv = fp.serve(_film(tmp_path, False))
    pg = fp.FilmPage(port, "film.html")
    try:
        return pg.ev("%s.map(%s)" % (args, fn), True)
    finally:
        pg.close()
        srv.shutdown()


@needs_chrome
def test_every_planted_fault_is_caught_in_its_own_shot(tmp_path):
    code, found = _run(_film(tmp_path, True))
    red = {(x["shot"], x["kind"]) for x in found if x["red"]}
    assert red == set(KIND.items())
    assert code == 1


@needs_chrome
def test_the_same_film_done_right_has_no_red(tmp_path):
    code, found = _run(_film(tmp_path, False))
    assert [x for x in found if x["red"]] == [] and code == 0


@needs_chrome
def test_a_frame_worked_out_is_the_frame_drawn(tmp_path):
    d = _film(tmp_path, False)
    times = [0.4, 1.7, 7.2, 16.0, 19.5, 22.1]
    dry, _ = tq.read(d, "film.html", times)
    drawn, _ = tq.read(d, "film.html", times, dry=False)
    for a, b in zip(dry, drawn):
        for f in (a, b):
            for p in f["people"]:
                p.pop("bg")
        assert a["people"] == b["people"] and a["notes"] == b["notes"]


@needs_chrome
def test_a_page_without_the_kit_passes_and_says_so(tmp_path):
    (tmp_path / "film.html").write_text("<canvas width=960 height=540></canvas><script>window.seek = (t) => {}; window.filmReady = Promise.resolve('ok')</script>")
    (tmp_path / "timeline.json").write_text('{"fps": 30, "duration": 1, "lines": []}')
    r = subprocess.run([sys.executable, SCRIPT, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0 and "does not use the toon kit" in r.stdout


def test_acting_boxes_leave_out_the_crowd_and_the_unseen():
    p = lambda box, crowd=False: {"box": box, "crowd": crowd}                     # noqa: E731
    f = {"W": 1000, "H": 500, "people": [p([100, 50, 200, 450]), p([300, 50, 400, 450], True), p([-300, 50, -200, 450])],
         "beasts": [{"kind": "horse", "box": [500, 100, 900, 450]}]}
    assert tq.boxes([f, None]) == [[[.1, .1, .2, .9], [.5, .2, .9, .9]], []]


def test_a_head_shaken_is_not_a_rewind_and_a_push_that_returns_still_is(monkeypatch):
    np = pytest.importorskip("numpy")
    import rewind_qa as rq
    rng = np.random.default_rng(5)
    base = np.repeat(np.repeat(rng.random((12, 20)) * 255, 8, 0), 8, 1)[:rq.H, :rq.W].astype(np.float32)
    swing = lambda f: int(round(14 * np.sin(np.pi * min(f, 40) / 40)))             # noqa: E731   out and back once, then still
    head = np.stack([base] * 70)
    for f in range(70):
        head[f, 15:75, 40:100] = np.roll(base, swing(f), axis=1)[15:75, 40:100]
    push = np.stack([np.roll(base, swing(f), axis=1) for f in range(70)])
    monkeypatch.setattr(tq, "read", lambda d, page, times, **k: ([{"W": 160, "H": 90, "beasts": [], "people": [
        {"crowd": False, "box": [40, 15, 100, 75]}]}] * len(times), (None, None)))
    acting = rq.acting_of("film")
    assert rq.returns(head, 0, 70) and not rq.returns(head, 0, 70, acting)
    assert rq.returns(push, 0, 70, acting)


GAITS = """<!doctype html><meta charset="utf-8"><body style="margin:0"><canvas id="c" width="960" height="540"></canvas>
<script src="toon/pen.js"></script><script src="toon/people.js"></script><script src="toon/stage.js"></script><script src="toon/places.js"></script><script>
(() => { const T = Toon, s = new T.Stage(document.getElementById('c').getContext('2d'), {W: 960, H: 540}), ids = Object.keys(T.GAITS), FAR = [.2, .5, 1.1, 2.3, 4, 7.7], L = 14;
const who = FAR.map((d, i) => ['adult', 'child'].map((b) => T.person({id: b + ' ' + d, build: b})));
window.filmShots = ids.map((id, i) => ({id, start: i * L, end: i * L + L}));
window.filmReady = Promise.resolve('ok');
window.seek = (t) => { const i = Math.min(ids.length - 1, Math.floor(t / L + 1e-9)), u = t - i * L; s.begin(u, {cam: {tall: .2}}); T.places.ground(s, {});
  FAR.forEach((d, j) => [1.7, 1.1].forEach((tall, k) => { const x0 = j - 3, g = T.go({x0, x1: x0 + (k ? -d : d), t0: .5, gait: ids[i], tall, t1: k ? .5 + Math.max(1, d) : null, back: j % 2}); s.person(who[j][k], (t) => g.apply(T.P('stand'), t), {x: g.x(u), z: j, tall, flip: (k === 1) !== (j % 2 === 1)}); })); s.end(); };
})();
</script>"""


@needs_chrome
def test_no_gait_drags_a_planted_foot_at_any_distance_height_or_way_round(tmp_path):
    shutil.copytree(os.path.join(ROOT, "assets", "html", "toon"), tmp_path / "toon")
    (tmp_path / "film.html").write_text(GAITS)
    (tmp_path / "timeline.json").write_text(json.dumps({"fps": 15, "duration": 14 * 6, "lines": []}))
    code, out = _run(str(tmp_path))
    assert not [f for f in out if "SLIDE" in str(f)], json.dumps(out, indent=1)[:1500]


def _cap(box, other=0.0, notes=(), head=(400, 300), touch=False, labels=()):
    person = {"key": "a", "id": "ann", "x": 0, "z": 0, "y": 0, "on": "", "crowd": False, "flip": False, "tall": 1.7, "px": 300, "head": list(head), "headR": 40, "lift": [0, 0], "hands": [[380, 450], [420, 450]],
              "step": [0, 0], "feet": [[380, 600], [420, 600]], "over": 0, "face": [], "pose": [0, -.9], "halo": False, "box": [300, 200, 500, 600]}
    return {"W": 960, "H": 540, "people": [person], "beasts": [], "floors": [], "waters": [], "labels": [{"s": "Ann", "box": list(b)} for b in labels], "notes": [{"kind": "bubble", "box": list(b)} for b in notes],
            "caption": {"s": "one two", "box": list(box), "other": other, "touch": touch}}


def test_a_caption_over_a_bubble_or_a_face_is_red_and_over_an_edge_is_a_look():
    home = [300, 470, 660, 520]
    kinds = lambda f: {(k, r) for k, r, *_ in tq.judge_shot([f] * 12, 30) if k == "CAPTION"}       # noqa: E731
    assert not kinds(_cap(home))
    assert kinds(_cap(home, notes=[[500, 400, 800, 490]])) == {("CAPTION", True)}
    assert kinds(_cap(home, head=(400, 480))) == {("CAPTION", True)}
    assert kinds(_cap(home, other=.12)) == {("CAPTION", False)}
    assert not kinds(_cap(home, notes=[[500, 300, 800, 460]], other=.01))
    assert kinds(_cap(home, touch=True)) == {("CAPTION", True)}                       # an arrow, a wave, a letter in flight
    assert kinds(_cap(home, labels=[[600, 440, 760, 490]])) == {("CAPTION", True)}
    assert not kinds(_cap(home, labels=[[600, 400, 760, 460]]))
    read = lambda on, lit: kinds(dict(_cap(home), caption={"s": "one", "box": home, "other": 0, "touch": False, "on": on, "lit": lit}))  # noqa: E731
    assert read("ink", 20) == {("CAPTION", True)} and read("paper", 230) == {("CAPTION", True)} and not read("ink", 200) and not read("paper", 40)


def test_what_is_fixed_to_a_thing_may_lie_over_its_edge_and_a_lamp_that_is_on_is_not_fixed(tmp_path):
    q = _solids(tmp_path, "(on) => { s.begin(1); N.ground(s, {}); s.thing('crate', {x: 0, z: 1, h: 1.2}); s.thing('lantern', {x: .55, z: .95, y: .5, h: .5, on}); s.end(); return s.solids().clash.length; }",
                "['the crate', 1, undefined]")
    assert q[0] == 0 and q[1] > 0 and q[2] > 0


def test_something_far_that_grows_out_of_a_head_is_pointed_at(tmp_path):
    q = _solids(tmp_path, "(x) => { s.begin(1); N.ground(s, {}); s.person(ann, alive('stand'), {x: 0}); s.thing('signpost', {x, z: 4, h: 2.6}); s.end(); return s.solids().behind.length; }", "[0, 2.2]")
    assert q == [1, 0]


def test_a_pole_a_post_or_a_trunk_that_runs_up_out_of_a_head_is_pointed_at(tmp_path):
    """Three Kingdoms, 2026-12-31: a tent's middle pole stood right behind a head in three shots, found by eye: the tent draws its
    poles itself, and only things of the library were read. [head's x, what stands at 0] -> seen or not"""
    fn = """([x, what]) => { s.begin(1, {cam: {tall: .44}}); s.floors = []; if (what === 'tent') N.marquee(s, {w: 8, d: 3, poles: [.5]}); else if (what === 'open') N.marquee(s, {w: 8, d: 3, poles: [.5], open: [0, 2]});
      else if (what === 'hall') N.timber(s, {w: 8, d: 3, bays: 4}); else { N.ground(s, {}); if (what === 'lamp') N.lampstand(s, {x: 0, z: 1, h: 2.4}); if (what === 'tree') N.tree(s, {x: 0, z: 3, h: 7, kind: 'palm'}); if (what === 'house') N.house(s, {x: 0, z: 6}); }
      s.person(ann, alive('stand'), {x}); s.end(); return s.solids().stem.length; }"""
    got = _solids(tmp_path, fn, "[[0, 'tent'], [.8, 'tent'], [0, 'open'], [0, 'hall'], [1, 'hall'], [0, 'lamp'], [.6, 'lamp'], [0, 'tree'], [1.2, 'tree'], [0, 'house'], [0, 'none']]")
    assert got == [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0], got


def test_standing_on_a_thing_that_is_not_drawn_there_is_pointed_at(tmp_path):
    """the same film: rows of men `on: 'cliff'` half way up a bare rock face"""
    fn = """([y, on, block]) => { s.begin(1); N.ground(s, {}); if (block) s.put({x: 0, z: 0}, (pen) => pen.shape([[-1, 0], [-1, -1], [1, -1], [1, 0]], {fill: '#998877'})); s.person(ann, alive('stand'), {x: 0, y, on, order: 1}); s.end(); return s.solids().bare.map((b) => b.on); }"""
    got = _solids(tmp_path, fn, "[[1, 'cliff', 0], [1, 'the cliff', 1], [1, 'orbit', 0], [0, 'cliff', 0]]")
    assert got == [["cliff"], [], [], []], got


def test_a_caption_over_the_edge_of_a_thing_is_seen_and_one_wholly_on_it_or_beside_it_is_not(tmp_path):
    q = _solids(tmp_path, "([x0, x1]) => { s.begin(1); N.ground(s, {}); s.put({x: 0, z: .5, what: 'crate'}, (pen) => pen.shape([[-1, 0], [1, 0], [1, -1.4], [-1, -1.4]], {fill: '#a9744a', ink: .012})); s.end(); const y = s.Y(.7, .5); if (x1 < 0) x1 += Math.round(s.X(-1, .5)); T.caption = () => ({s: 'one two', lines: [[x0, y - 14, x1, y + 14]]}); return s.solids().under.length; }",
                "[[300, 660], [440, 520], [20, 160], [20, -5]]")
    assert q == [1, 0, 0, 1]                                   # the last one ends a hair before the crate


def test_a_joint_that_stays_wrong_is_red_and_one_passed_through_is_not():
    def film(n):
        out = [_cap([0, 0, 1, 1]) for _ in range(30)]
        for f in out[5:5 + n]:
            f["people"][0]["joints"] = ["an elbow bends forwards"]
        return [(k, r) for k, r, *_ in tq.judge_shot(out, 30) if k == "JOINT"]
    assert film(12) == [("JOINT", True)] and film(3) == [] and film(0) == []


def test_the_pages_own_shots_beat_a_cut_plan_left_from_an_older_voice(tmp_path):
    """a line voiced again moves every cut; read with the old plan, people "jump" at the new ones"""
    d = str(tmp_path)
    (tmp_path / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 4, "lines": []}))
    (tmp_path / "_plan.json").write_text(json.dumps({"fps": 30, "frames": 90, "segments": [{"id": "a", "start": 0, "end": 30}, {"id": "b", "start": 30, "end": 90}]}))
    shots = [{"id": "a", "start": 0, "end": 1.5}, {"id": "b", "start": 1.5, "end": 4}]
    assert tq.cuts_of(d, 120, 30, shots) == [("a", 0, 45), ("b", 45, 120)]


def _row(xs):
    """one frame of people drawn with one id, feet on the ground"""
    one = _cap([0, 0, 1, 1])
    p = one["people"][0]
    del one["caption"]
    one["people"] = [dict(p, id="yeast", key=7, x=x, step=[x - .1, x + .1], head=[480 + 60 * x, 300], headR=8, feet=[[476 + 60 * x, 400], [484 + 60 * x, 400]],
                          box=[465 + 60 * x, 290, 495 + 60 * x, 400]) for x in xs]
    return one


def test_a_crowd_the_camera_backs_away_from_does_not_slide_and_one_who_jumps_still_does():
    """more of them come into the frame from the left, so the first drawn is another person each time"""
    crowd = [_row([x * .9 for x in range(-2 - i // 3, 6)]) for i in range(24)]
    assert [f for f in tq.judge_shot(crowd, 30) if f[0] in ("SLIDE", "JUMP")] == []
    jump = [_row([0, 1, 2 if i < 12 else 5]) for i in range(24)]
    assert [f[0] for f in tq.judge_shot(jump, 30) if f[1]] == ["JUMP"]


HISTORY = """<!doctype html><meta charset="utf-8"><body style="margin:0"><canvas id="c" width="960" height="540"></canvas>
<script src="toon/pen.js"></script><script src="toon/people.js"></script><script src="toon/stage.js"></script><script src="toon/places.js"></script><script src="toon/things.js"></script><script>
const T = Toon, s = new T.Stage(c.getContext('2d'), {W: 960, H: 540}), BAD = %s, man = T.person({id: 'man', hat: BAD ? 'cap' : 'straw', outfit: {kind: 'legion', armour: 'mail'}});
window.filmShots = [{id: 'camp', start: 0, end: 3}]; window.filmReady = Promise.resolve('ok');
window.seek = (t) => { T.year = -202; s.begin(t); T.places.ground(s, {}); s.person(man, (t) => T.A.alive(T.P('stand', {yaw: t > 2 ? .9 : 0}), t), {x: 0, props: BAD ? {l: 'shield', r: 'spear'} : T.arms('spear', 'shield')}); s.end(); };
</script>"""


@needs_chrome
@pytest.mark.parametrize("bad", [True, False])
def test_a_young_hat_and_a_shield_on_the_wrong_arm_are_pointed_at(tmp_path, bad):
    shutil.copytree(os.path.join(ROOT, "assets", "html", "toon"), tmp_path / "toon")
    (tmp_path / "film.html").write_text(HISTORY % ("true" if bad else "false"))
    (tmp_path / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 3, "lines": []}))
    code, out = _run(str(tmp_path))
    assert code == 0 and {x["kind"] for x in out} == ({"HAND", "LATE"} if bad else set()), out
    assert not bad or any("cap was first seen about 1900, and the shot is in 202 BC" in x["msg"] for x in out)


def test_a_letter_none_of_the_films_faces_has_is_named(tmp_path):
    """the browser draws it in some face of the machine without a word; one of the machine's faces, named, is a choice"""
    for f in ("Baloo2-VF.ttf", "TTVKaiSC-Subset.ttf"):
        shutil.copy(os.path.join(ROOT, "assets", "fonts", f), tmp_path)
    (tmp_path / "film.html").write_text("<style>@font-face{font-family:Baloo;src:url(Baloo2-VF.ttf);font-weight:400 800}"
                                        "@font-face { font-family: 'Kai'; src: url('TTVKaiSC-Subset.ttf') }</style>")
    said = ["Hello \u2014 it\u2019s 1,200!", "\u8340\u5f67\u6765\u4e86"]
    look = lambda faces: [c for c, _ in tq.missing_letters(str(tmp_path), "film.html", faces, said)]  # noqa: E731
    assert look("Baloo, Kai") == ["\u5f67"]
    assert len(look("Baloo, sans-serif")) == 4
    assert look("Baloo, 'PingFang SC'") == [] and look("") == []


def test_a_hint_that_holds_for_everybody_in_a_shot_is_said_once():
    """seventy-six lines for an eleven-minute film, four of them one shot's four officials (2026-12-31)"""
    f = _cap([0, 0, 1, 1])
    one = dict(f["people"][0], bg=[0, 999])
    f = dict(f, caption=None, people=[one, dict(one, key="b", id="bo", head=[600, 300])])
    busy = [w for k, _, _, _, w in tq.judge_shot([f] * 12, 30) if k == "BUSY"]
    assert len(busy) == 1 and "ann, bo" in busy[0]
