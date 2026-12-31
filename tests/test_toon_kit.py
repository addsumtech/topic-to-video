"""assets/html/toon: every name references/toon.md gives can be used, every thing in the library draws at its own size, the
starter page is a clean film, and scripts/toon_foley.py hears the feet that land and refuses what it does not know."""
import json
import os
import re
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
needs_chrome = pytest.mark.skipif(not CHROME, reason="needs Chrome")
KIT = os.path.join(ROOT, "assets", "html", "toon")
DOC = open(os.path.join(ROOT, "references", "toon.md"), encoding="utf-8").read()
SCRIPTS = "".join('<script src="toon/%s.js"></script>' % f for f in ("pen", "people", "stage", "places", "things", "explain", "film"))
PAGE = '<!doctype html><meta charset="utf-8"><body style="margin:0"><canvas id="c" width="400" height="400"></canvas>' + SCRIPTS + \
    "<script>window.filmReady = Promise.resolve('ok'); window.seek = () => {}; window.filmShots = [];</script>"


def _words(after, until="\n- "):
    """the bare names of a list in the guide"""
    i = DOC.index(after) + len(after)
    return re.findall(r"[A-Za-z]+", re.sub(r"\([^)]*\)", " ", DOC[i:DOC.index(until, i)]))


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    import _filmpage as fp
    d = tmp_path_factory.mktemp("kit")
    shutil.copytree(KIT, d / "toon")
    shutil.copy(os.path.join(ROOT, "assets", "fonts", "Baloo2-VF.ttf"), d)
    (d / "film.html").write_text(PAGE)
    port, srv = fp.serve(str(d))
    pg = fp.FilmPage(port, "film.html")
    yield lambda js: pg.ev("(async () => { const T = Toon; %s })()" % js, True)
    pg.close()
    srv.shutdown()


@needs_chrome
def test_every_name_in_the_guide_exists(page):
    have = page("""const s = new T.Stage(c.getContext('2d'), {W: 400, H: 400}); s.begin(0); s.end();
      return {light: Object.keys(T.LIGHT), place: Object.keys(T.places), gait: Object.keys(T.GAITS), act: Object.keys(T.A), beast: Object.keys(T.BEASTS),
              explain: Object.getOwnPropertyNames(Object.getPrototypeOf(T.explain(s, {}))), group: Object.values(T.THINGS).map((q) => q.group), pose: Object.keys(T.POSES),
              prop: Object.keys(T.PROPS), field: Object.keys(T.STAND), thing: Object.keys(T.THINGS)}""")
    lights = _words("- **light**:", ". At night")
    assert set(lights) == set(have["light"])
    places = _words("- **places** (`N = T.places`):", ". They are parts")
    assert len(places) > 25 and set(places) <= set(have["place"])
    assert set(_words("Gaits", "; `back")) == set(have["gait"])
    beasts = _words("T.rider(who, perf)})`;", " (`T.BEASTS`)")
    assert set(beasts) == set(have["beast"])
    acts = _words("`A.talk` for the speaker;", ".\n") + ["alive", "talk"]
    assert set(acts) <= set(have["act"]) and len(acts) > 10
    marks = _words("- `X.name", "`, and")
    assert set(marks) <= set(have["explain"]) and len(marks) > 6
    assert set(_words("in groups", "),")) == set(have["group"])
    fields = [w for w in _words("Fields:", ".\n") if len(w) > 1 and w in have["field"]]
    assert {"lean", "tilt", "yaw", "pitch", "prof", "hl", "hr", "mr", "puff", "fl", "smile", "brow", "squeeze", "tear", "sweat"} <= set(fields)
    for name in re.findall(r"P\('(\w+)'|\[\d[^\]]*?'(\w+)'\]", DOC):
        assert (name[0] or name[1]) in have["pose"], name
    for name in re.findall(r"held\('(\w+)'|as: '(\w+)'|thing: '(\w+)'|s\.thing\('(\w+)'", DOC):
        assert next(filter(None, name)) in have["thing"], name


@needs_chrome
def test_every_thing_draws_at_its_own_size_and_can_act(page):
    """its ink stands on the ground and fills its height: a drawing off its grid would tower over the people beside it"""
    bad = page("""const bad = [], cv = document.createElement('canvas'); cv.width = cv.height = 260; const g = cv.getContext('2d');
      for (const [n, q] of Object.entries(T.THINGS)) { if (!(q.h > 0 && q.w > 0)) { bad.push([n, 'no size']); continue; }
        const px = 90 / Math.max(1, q.w / 2); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 260, 260); g.translate(130, 190); g.scale(px, px);
        try { T.thing(new T.Pen(g, {px, K: .6}), n, {h: 1, t: 1.3}); } catch (e) { bad.push([n, String(e)]); continue; }
        const d = g.getImageData(0, 0, 260, 260).data; let y0 = 260, y1 = 0; for (let y = 0; y < 260; y++) for (let x = 0; x < 260; x++) if (d[(y * 260 + x) * 4 + 3] > 120) { y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
        const top = (190 - y0) / px, low = (190 - y1) / px; if (!(top > .55 && top < 1.75) || low < -.42) bad.push([n, 'from ' + low.toFixed(2) + ' to ' + top.toFixed(2)]);
        try { const p = T.person({as: n}), J = T.figurePose(p, (t) => T.A.alive(T.P('shrug'), t), 1); if (![...J.head, ...J.hl, ...J.fl, J.R].every(Number.isFinite)) bad.push([n, 'cannot act']); } catch (e) { bad.push([n, String(e)]); } }
      return bad;""")
    assert not bad


@needs_chrome
def test_what_a_viewer_of_stories_looks_for_is_found_and_every_word_leads_to_a_thing(page):
    got = page("""const out = {}; for (const w of %s) out[w] = T.findThing(w); return out;""" % json.dumps(
        "ship horse horses house tree sword wine soldier king letter money map fire mountain river computer medicine time".split() + ["Sailing ship", "nosuchthing"]))
    assert got.pop("nosuchthing") == []
    assert not [w for w, names in got.items() if not names]
    assert got["ship"][0] == "sailing_ship" and got["horses"] == ["horse"] and got["Sailing ship"][0] == "sailing_ship" and got["house"][0] == "house"
    src = open(os.path.join(KIT, "things.js"), encoding="utf-8").read()
    names = set(page("return Object.keys(T.THINGS)"))
    lists = re.findall(r"(\w+): '([a-z_ ]+)'", re.search(r"const ALSO = \{(.*?)\};", src).group(1))
    assert len(lists) > 60 and not [(w, n) for w, v in lists for n in v.split() if n not in names]


@needs_chrome
def test_somebody_can_be_the_picture_in_a_bubble(page):
    """the same person, drawn in a bubble by handing them over; a name that is no thing is an error, not an empty bubble"""
    ink, err = page("""const cv = document.createElement('canvas'); cv.width = 960; cv.height = 540; const g = cv.getContext('2d'), s = new T.Stage(g, {W: 960, H: 540}), who = T.person({id: 'k', outfit: {kind: 'robe', col: '#ff0000'}});
      const red = (what) => { s.begin(0, {light: 'paper'}); s.end(); T.explain(s, {t: 0}).say([300, 420], what, {w: 500, h: 360}); const d = g.getImageData(0, 0, 960, 540).data; let n = 0; for (let i = 0; i < d.length; i += 4) n += d[i] > 150 && d[i + 1] < 90 && d[i + 2] < 90; return n; };
      let e = ''; try { red(['nosuchthing']); } catch (q) { e = String(q.message); } return [[red([who]), red([{who, full: 1}]), red(['horse'])], e];""")
    assert ink[0] > 300 and ink[1] > 300 and ink[2] == 0 and "no thing" in err


@needs_chrome
def test_a_wrong_name_or_field_is_an_error_that_lists_the_right_ones(page):
    got = page("""const f = (fn) => { try { fn(); return ''; } catch (e) { return String(e.message); } };
      return [f(() => T.person({outfit: {kind: 'robe', sash: 1}})), f(() => T.person({outfit: 'kimono'})), f(() => T.person({as: 'dragonfly'})), f(() => T.P('flying'))];""")
    for words, right in zip(got, ("sleeve", "tunic", "findThing", "stand")):
        assert right in words, got


@needs_chrome
def test_a_caption_ends_with_its_sentence_and_never_on_a_word_that_leans(page):
    def cut(text, most=40):
        w, t = [], 0
        for k in text.split(" "):
            w.append({"w": k, "t": t})
            t += .3
        return [q["s"] for q in page("return T.phrases(%s, %d)" % (json.dumps({"text": text, "start": 0, "end": t, "words": w}), most))]
    assert cut("It was neither. It was an ichthyosaur.") == ["It was neither.", "It was an ichthyosaur."]
    assert cut("In 202 B.C. Hannibal has a plan.") == ["In 202 B.C. Hannibal has a plan."]
    for s in cut("How late the message arrives tells the phone how far away that satellite is.") + cut("And a fourth corrects your phone's cheap little clock."):
        assert s.split()[-1].lower().strip(".") not in ("the", "your", "a", "that", "how", "phone's"), s


@needs_chrome
def test_a_picture_becomes_the_place_as_the_guide_writes_it(page):
    calls = [re.sub(r"\s+", " ", c) for c in re.findall(r"`((?:const C = )?N\.plate[^`]*|s\.begin\(t, \{light: N\.plateLight[^`]*)`", DOC)]
    assert len(calls) == 3
    box = page("""const cv = document.createElement('canvas'); cv.width = 960; cv.height = 540; const s = new T.Stage(cv.getContext('2d'), {W: 960, H: 540}), N = T.places, t = 0;
      const img = document.createElement('canvas'); img.width = 1200; img.height = 800; const q = img.getContext('2d'); q.fillStyle = '#7799bb'; q.fillRect(0, 0, 1200, 800); const o = {hor: .5, feet: .8, tall: .3};
      %s; const m = s.person(T.person({id: 'a'}), () => T.P('stand'), {x: 0, z: 0}); s.end(); const f = T.stage.frame().people[0]; return [f.feet[0][1], f.head[1] - f.headR];""" % "; ".join(calls))
    # drawn to cover 960x540: 640 high, 50 cut off above and below. The feet on the line .8 down it, the person .3 of its height
    assert abs(box[0] - (.8 * 640 - 50)) < 12 and abs((box[0] - box[1]) - .3 * 640) < 25


def _starter(tmp_path, size=None):
    shutil.copytree(KIT, tmp_path / "toon")
    src = open(os.path.join(KIT, "starter.html"), encoding="utf-8").read()
    (tmp_path / "film.html").write_text(src.replace('content="1920x1080"', 'content="%s"' % size) if size else src)
    shutil.copy(os.path.join(ROOT, "assets", "fonts", "Baloo2-VF.ttf"), tmp_path)
    words = [{"w": w, "t": .3 + .45 * i} for i, w in enumerate("Where are we? Ask the phone, it knows.".split())]
    (tmp_path / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 5, "lines": [{"id": "l01", "text": "Where are we? Ask the phone, it knows.", "start": .3, "end": 4, "words": words}]}))
    return str(tmp_path)


@needs_chrome
def test_the_starter_page_is_a_film_without_a_fault_and_with_its_sound(tmp_path):
    import toon_foley as tf
    import toon_qa as tq
    d = _starter(tmp_path)
    frames, fps, seconds, sounds = tf.read(d, "film.html")
    assert len(frames) == 150 and len(sounds["shots"]) == 2 and sounds["shots"][0]["bed"] == "street"
    assert not [q for q in tq.judge_shot(frames[:60], fps, "street") if q[1]]
    assert "steps" not in tf.render(frames, fps, seconds, sounds)[1]                 # under a voice they are noise: asked for, never by themselves
    x, seen, _, _ = tf.render(frames, fps, seconds, sounds, steps=True)
    assert seen["steps"] >= 2 and seen["pop"] >= 2 and "bed room" in seen and .001 < abs(x).max() <= .9
    y = tf.render(frames, fps, seconds, sounds, steps=True)[0]
    assert (x == y).all()


@needs_chrome
def test_a_page_captured_at_another_size_is_refused(tmp_path):
    import _filmpage as fp
    import toon_foley as tf
    with pytest.raises((fp.PageError, SystemExit), match="film-size"):
        tf.read(_starter(tmp_path, "1080x1920"), "film.html")


@needs_chrome
@pytest.mark.parametrize("W,H", [(1920, 1080), (1080, 1920), (1080, 1080)])
def test_a_bubble_moves_off_the_captions_home(page, W, H):
    tall = H > W
    foot = (.656 if tall else .979) * H
    home = [W * .15, foot - 132, W * .85, foot]
    boxes = page("""const cv = document.createElement('canvas'); cv.width = %d; cv.height = %d; const s = new T.Stage(cv.getContext('2d'), {W: %d, H: %d}), out = []; T.home = %s;
      for (const y of [.1, .3, .5, .55, .6, .65, .7, .8, .9]) for (const x of [.1, .5, .9]) { s.begin(0); s.end(); T.explain(s, {t: 0}).say([%d * x, %d * y], ['apple'], {w: 300, h: 220}); out.push(s.notes[s.notes.length - 1].box); } T.home = null; return out;""" % (W, H, W, H, json.dumps(home), W, H))
    for x0, y0, x1, y1 in boxes:
        assert y1 <= home[1] or y0 >= home[3], (x0, y0, x1, y1)
        assert 0 <= y0 and y1 <= H


GUIDE = [      # (what the guide says, word for word; what is run with it)
    ("T.arms('spear', 'shield', {side, flip})", "draw(who, 'stand', {props: %s})"),
    ("T.person({as: 'smartphone'})", "draw(%s, 'cheer')"),
    ("{as: {thing: 'alarm_clock', face: [0, .5, .3], plate, live: (t) => ({time}), legs: 0},\n  limb: '#e9e4d6'}", "draw(T.person(%s), 'sad');"),
    ("g.apply('push', t, {arms: 0})", "{ const g = T.go({x0, x1, t0}); draw(who, (t) => %s, {x: g.x(t)}); }"),
    ("`T.go({..., slope: .3})` with `y: g.y(t), on: 'the ramp'`", "{ const g = T.go({x0, x1, t0, slope: .3}); draw(who, (t) => g.apply('stand', t), {x: g.x(t), y: g.y(t), on: 'the ramp'}); }"),
    ("P('push', {hrA: T.reach({x, tall, flip}, X, Y), wr: 1})", "{ const X = 1, Y = 1; draw(who, %s); }"),
    ("T.go({x0, x1, t0, gait, tall})", "{ const g = %s; s.person(who, (t) => g.apply('stand', t), {x: g.x(t)}); }"),
    ("s.beast('horse', g.perf, {x: g.x(t), rider: T.rider(who, perf)})", "{ const g = T.goBeast({x0, x1, t0, gait: 'gallop'}); for (const o of Object.keys(T.OUTFITS)) { const who = T.person({outfit: {kind: o}}); %s; } }"),
    ("{r: T.held('candle', {h: .3})}", "draw(who, 'hold', {props: %s})"),
    ("X.say(rec, ['wheat', 'cross'], {kind: 'say' | 'think' | 'shout'})", "for (const kind of ['say', 'think', 'shout']) after.push(() => X.say(rec, ['wheat', 'cross'], {kind}))"),
    ("X.say(rec, [cao, 'question'])", "after.push(() => %s)"),
    ("{who: cao, pose: 'angry'}", "after.push(() => X.say(rec, [%s, {who: cao, full: 1}]))"),
    ("T.map(geojson, {box, width})", "{ const m = %s, q = m.at(5, 5); m.draw(s, {}); s.person(who, 'stand', {x: q.x, z: q.z}); }"),
    ("{from: 'indoor', amb: '#ffe9cf', haze: '#cdb48c'}", "{ const q = new T.Stage(c.getContext('2d'), {W: 400, H: 400}); q.begin(0, {light: %s}); q.end(); }"),
    ("`const b = s.plate(u)`", "after.push(() => { %s })"),
    ("`s.plates(t, [{draw: () => {...}, u}, {}])`", "after.push(() => { s.plates(t, [{draw: () => { s.begin(t); s.end(); }, u}, {}]); })"),
    ("(`{tall: .42, at: 0, y: .84}`", "after.push(() => { s.begin(t, {cam: {tall: .42, at: 0, y: .84}}); s.end(); if (Math.abs(s.at(0, 0, 0)[1] - .84 * 400) > .5) throw new Error('feet not on y'); })"),
    ("`road: [-.5, .8]`", "N.country(s, {road: [-.5, .8]})"),
]


@needs_chrome
def test_the_guides_examples_run_as_they_are_written(page):
    """a rider written as the guide wrote it stopped the film"""
    blocks = re.findall(r"```js\n(.*?)```", DOC, re.S)
    assert len(blocks) == 3 and all(q in DOC for q, _ in GUIDE)
    pre = """const s = new T.Stage(c.getContext('2d'), {W: 400, H: 400}), N = T.places, A = T.A, P = T.P, t = 1.2, u = 1, who = T.person({hat: 'guan', outfit: {kind: 'robe'}}), perf = (t) => P('ride'),
      pose = P('stand'), x = 0, x0 = -3, x1 = 3, t0 = 0, gait = 'walk', tall = 1.7, side = 0, flip = 0, cue = 1, plate = '#ffffff', time = 3, rec = {head: [200, 260], headR: 20, feet: [[190, 380], [210, 380]]},
      box = [0, 0, 10, 10], width = 6, geojson = {type: 'FeatureCollection', features: [{type: 'Feature', properties: {}, geometry: {type: 'Polygon', coordinates: [[[1, 1], [9, 1], [9, 9], [1, 9], [1, 1]]]}}]}, after = [];
      const draw = (w, p, o = {}) => s.person(w, typeof p === 'string' ? P(p) : p, Object.assign({x: 0}, o));
      %s
      s.begin(t, {light: 'day', cam: {tall: .4}}); %s; s.end(); const X = T.explain(s, {t}); for (const f of after) f(); return 'ran';"""
    cao = blocks[1]
    assert "const cao" in cao and "s.begin(" in blocks[0]
    for says, runs in GUIDE:
        assert page(pre % (cao, runs.replace("%s", says))) == "ran", says
    assert page("const N = T.places, A = T.A, P = T.P, t = 1, u = 1, who = T.person({}), pose = P('stand'), s = new T.Stage(c.getContext('2d'), {W: 400, H: 400}); let rec = {head: [200, 200], headR: 20, feet: [[190, 380], [210, 380]]};\n%s\nreturn 'ran';" % blocks[0]) == "ran"
    assert page("const P = T.P, cue = 1, who = T.person({}), s = new T.Stage(c.getContext('2d'), {W: 400, H: 400}); for (let t = 0; t < 3; t += .1) { s.begin(t, {}); %s\ns.end(); } return 'ran';" % blocks[2].strip()) == "ran"


@needs_chrome
def test_any_outfit_takes_any_pose_on_foot_from_behind_and_on_a_horse(page):
    got = page("""const cc = document.createElement('canvas'), g = cc.getContext('2d'), bad = [], K = (o, i) => { const k = [null, ...Object.keys(o)]; return k[i % k.length]; }; cc.width = 320; cc.height = 180; let nan = 0, n = 0;
      for (const f of ['moveTo', 'lineTo', 'quadraticCurveTo', 'translate', 'scale']) { const o = g[f].bind(g); g[f] = (...a) => { if (!a.every(Number.isFinite)) nan++; return o(...a); }; }
      for (const kind of Object.keys(T.OUTFITS)) for (const p of Object.keys(T.POSES)) { const i = ++n, mode = ['foot', 'back', 'horse', 'side'][(i + (i / 4 | 0)) % 4], s = new T.Stage(g, {W: 320, H: 180}); nan = 0;
        try { const who = T.person({id: 'x', build: K(T.BUILDS, i) || 'adult', hat: K(T.HATS, i), hair: K(T.HAIR, i * 3), beard: K(T.BEARDS, i * 5), outfit: {kind, trim: '#d9b45b'}}), props = {r: K(T.PROPS, i * 7)}; s.begin(1, {cam: {tall: .5}});
          if (mode === 'horse') s.beast(K(T.BEASTS, i) || 'horse', {gait: 'stand'}, {rider: T.rider(who, p, {props})}); else s.person(who, T.P(p, mode === 'back' ? {back: 1} : mode === 'side' ? {prof: 1, yaw: .9} : {}), {props});
          s.end(); if (nan) bad.push([kind, p, mode, 'not a number']); } catch (e) { bad.push([kind, p, mode, e.message]); } }
      return {n, bad};""")
    assert got["n"] > 500 and got["bad"] == []


@needs_chrome
def test_a_word_stays_on_the_picture_whatever_its_length_and_the_frames_shape(page):
    for W, H in ((1920, 1080), (1080, 1920), (1080, 1080)):
        got = page("""const c = document.createElement('canvas'); c.width = %d; c.height = %d; const s = new Toon.Stage(c.getContext('2d'), {W: %d, H: %d}); s.begin(0, {}); s.end();
          const X = Toon.explain(s, {t: 0}); X.text('Donaudampfschifffahrtsgesellschaft', %d, 200, 120); X.text('Rechts', %d - 10, 400, 90); X.label([20, 600], 'links', {dx: -200}); return s.labels.map((q) => q.box);""" % (W, H, W, H, W // 2, W))
        assert len(got) == 3 and all(b[0] >= 0 and b[2] <= W and b[2] > b[0] for b in got), (W, H, got)


@needs_chrome
def test_a_wall_in_perspective_keeps_its_corners(page):
    """the pen eases short, gently turning runs (a sampled curve); the far corner of a wall in perspective is one too, and was rounded off"""
    ink = page("""const f = (pts) => { const cv = document.createElement('canvas'); cv.width = cv.height = 1200; const g = cv.getContext('2d'); new T.Pen(g, {px: 1, K: 1}).shape(pts, {fill: '#000000', ink: 0, shade: 0}); return g; };
      const g = f([[160, 80], [208, 80], [208, 1084], [160, 1160]]); return g.getImageData(206, 1081, 1, 1).data[3];""")
    assert ink > 200


def _walk(n=90, step=12, crowd=False, on="", x=lambda i: i * .03):
    out = []
    for i in range(n):
        lift = [max(0, .06 * (1 if (i // step) % 2 == s else 0)) for s in (0, 1)]
        out.append({"W": 1920, "H": 1080, "notes": [], "beasts": [], "people": [{"key": "a", "z": 0, "x": x(i), "y": 0, "on": on, "crowd": crowd, "tall": 1.7, "px": 420, "lift": lift, "head": [960, 300]}]})
    return out


def test_a_foot_is_heard_when_it_lands_and_only_then():
    tf = pytest.importorskip("toon_foley")
    assert len(tf.falls(_walk(), 30)) == 7                                    # 90 frames, a foot down every 12
    assert not tf.falls(_walk(crowd=True), 30)
    assert not tf.falls([dict(f, people=[dict(f["people"][0], lift=[0, 0])]) for f in _walk()], 30)      # carried, or gliding
    herd = [{"W": 1920, "H": 1080, "notes": [], "people": [], "beasts": [{"kind": "horse", "id": "", "z": 0, "h": 1.6, "falls": i // 5, "box": [700, 300, 1300, 900]}]} for i in range(60)]
    assert len(tf.falls(herd, 30)) == 11


def test_a_living_voice_is_a_recording_or_silence(monkeypatch, tmp_path):
    """a synthesised elephant was heard at once for what it was"""
    tf, sl = pytest.importorskip("toon_foley"), pytest.importorskip("soundlib")
    names = sl.foley_names()
    assert {"elephant", "neigh", "horn", "trumpets", "cheer", "drum", "march"} <= set(names) and not set(names) & set(tf.SOUNDS)
    monkeypatch.setenv("TTV_SOUND_DIR", str(tmp_path / "nothing"))
    x, seen, ids, silent = tf.render([None] * 90, 30, 3.0, {"cues": [[1, "elephant"]]})
    assert silent == ["elephant"] and not ids and not abs(x).max() > 0
    import numpy as np
    monkeypatch.setattr(sl, "foley", lambda name, nth=0, sr=48000: (np.sin(np.arange(4800) * .1), "voice/%s%d" % (name, nth)))
    x, seen, ids, silent = tf.render([None] * 90, 30, 3.0, {"cues": [[1, "neigh"], [2, "neigh"]]})
    assert ids == ["voice/neigh0", "voice/neigh1"] and not silent and abs(x).max() > .01      # another take each time


def test_an_unknown_sound_place_or_second_is_refused():
    tf = pytest.importorskip("toon_foley")
    for bad, word in (({"cues": [[1, "kazoo"]]}, "no sound"), ({"cues": [[9, "pop"]]}, "outside the film"), ({"shots": [{"start": 0, "end": 3, "bed": "moon"}]}, "no bed"),
                      ({"shots": [{"start": 0, "end": 3, "floor": "lava"}]}, "no floor")):
        with pytest.raises(SystemExit, match=word):
            tf.render(_walk(), 30, 3.0, bad)
    with pytest.raises(SystemExit) as e:                    # every wrong name in one answer: each run over a long film takes minutes
        tf.check({"cues": [[1, "kazoo"], [2, "ocarina"]], "shots": [{"start": 0, "end": 3, "bed": "moon"}]}, 3.0)
    assert all(w in str(e.value) for w in ("kazoo", "ocarina", "moon"))


@needs_chrome
def test_nobody_sinks_into_the_floor_whatever_their_build(page):
    """a pose is drawn on a grown person; a child, a baby and a round coin sit, kneel and lie on the same floor"""
    low = page("""const out = [], who = [...Object.keys(T.BUILDS).map((b) => T.person({id: b, build: b})), ...['smartphone', 'coin', 'alarm_clock'].map((n) => T.person({id: n, as: n}))];
      for (const w of who) for (const k of ['sit', 'sitFloor', 'sleep', 'kneel', 'plead', 'prostrate', 'lie', 'dead', 'crouch']) { const J = T.skeleton(T.P(k), w.b), wide = w.as ? w.b.sh / .92 : 0, a = Math.abs(T.P(k).lean);
        out.push([w.id + ' ' + k, Math.max(J.hip[1] + (a > 1.4 ? wide : 0), J.fl[1], J.fr[1]), Math.max(J.kl[1], J.kr[1])]); } return out""")
    assert len(low) == 9 * 9
    assert [q for q in low if q[1] > .02 or q[2] > .055] == []


@needs_chrome
def test_a_hand_lands_on_the_point_it_is_given_and_a_wide_body_uses_both(page):
    got = page("""const coin = T.person({id: 'c', as: 'coin', tall: 1.4}), man = T.person({id: 'm'}), out = {};
      const at = (w, o, X, Y) => { const J = T.skeleton(T.P('stand', {hrA: T.reach(o, X, Y), wr: 1}), w.b); return [(o.x || 0) + (o.flip ? -1 : 1) * J.hr[0] * o.tall, -J.hr[1] * o.tall, J.over]; };
      out.man = at(man, {x: 2, tall: 1.7}, 2.4, 1.2); out.flip = at(man, {x: 2, tall: 1.7, flip: 1}, 1.6, 1.2);
      const J = T.skeleton(T.P('hold'), coin.b), Q = T.reach({tall: 1.4}, .72, .75), K = T.skeleton(T.P('push', {hlA: Q, hrA: Q, wl: 1, wr: 1}), coin.b); out.hold = J.hl.concat(J.hr); out.edge = coin.b.sh / .92; out.push = K.over; return out""")
    assert got["man"][:2] == pytest.approx([2.4, 1.2], abs=.01) and got["man"][2] < .001
    assert got["flip"][:2] == pytest.approx([1.6, 1.2], abs=.01)
    lx, ly, rx, ry = got["hold"]
    assert abs(lx - rx) < .10 and abs(ly - ry) < .05 and lx > got["edge"]      # both hands under one thing, in front of the body
    assert got["push"] < .02


@needs_chrome
def test_people_blink_apart_and_never_in_a_surprise(page):
    got = page("""const shut = (w, extra) => { const o = []; for (let f = 0; f < 300; f++) if (T.figurePose(w, (t) => T.A.alive(T.P('stand', extra), t), f / 30).p.eye < .5) o.push(f); return o; };
      return {a: shut(T.person({id: 'ann'}), {}), b: shut(T.person({id: 'bob'}), {}), again: shut(T.person({id: 'ann'}), {}), wide: shut(T.person({id: 'ann'}), {wide: 1})}""")
    assert got["a"] and got["b"] and got["a"] == got["again"]
    assert not set(got["a"]) & set(got["b"]) and got["wide"] == []


@needs_chrome
def test_a_long_word_stays_on_its_sack(page):
    w = page("""const c2 = document.createElement('canvas'); c2.width = 600; c2.height = 300; const g = c2.getContext('2d', {willReadFrequently: true}); g.translate(300, 150); const pen = new T.Pen(g, {px: 1, K: 1, ink: '#000000'}), out = [];
      for (const s of ['TEA', 'FERTILISERS AND SEED']) { g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 600, 300); g.restore(); pen.text(s, 0, 0, 60, {max: 200}); const d = g.getImageData(0, 0, 600, 300).data; let a = 600, b = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 40) { const x = (i >> 2) % 600; a = Math.min(a, x); b = Math.max(b, x); } out.push(b - a); } return out""")
    assert 60 < w[0] < 200 and 150 < w[1] <= 204


INK = """const cv = document.createElement('canvas'); cv.width = 960; cv.height = 540; const g = cv.getContext('2d', {willReadFrequently: true}), s = new T.Stage(g, {W: 960, H: 540, font: 'Baloo'}), N = T.places;
  const shot = (light, fn, o = {}) => { s.begin(o.t || 0, {light, cam: Object.assign({x: 0, at: 0, tall: .44, y: .78, eye: 1.4}, o.cam)}); fn(); s.end(); return g.getImageData(0, 0, 960, 540).data; };
  const far = (a, b, box = [0, 0, 960, 540]) => { let n = 0; for (let y = box[1]; y < box[3]; y++) for (let x = box[0]; x < box[2]; x++) { const i = (y * 960 + x) * 4; if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 60) n++; } return n; };"""


@needs_chrome
def test_a_person_can_look_as_a_source_says(page):
    """long ears, a square jaw, arms to the knee, hair to the ground: each is seen; a field that does not exist is an error"""
    q = page(INK + """const base = {id: 'a', outfit: {kind: 'robe', col: '#3f8254'}}, one = (o, yaw = 0) => shot('paper', () => s.person(T.person(Object.assign({}, base, o)), () => T.P('stand', {yaw}), {x: 0})), plain = one({}), out = {};
      for (const [k, o] of Object.entries({ears: {ears: 1.1}, jaw: {jaw: .9}, mouth: {mouth: 1.7}, glint: {glint: 1}, fall: {fall: 1}, arms: {build: {arm: .47}}, trunk: {build: {torso: .30, leg: .355}}})) out[k] = far(plain, one(o)); out.same = far(plain, one({}));
      const J = T.figurePose(T.person(Object.assign({}, base, {build: {arm: .47}})), () => T.P('stand'), 0), J0 = T.figurePose(T.person(base), () => T.P('stand'), 0); out.hand = [J0.hl[1], J.hl[1]]; try { T.person({bread: 'full'}); } catch (e) { out.err = String(e); } return out;""")
    assert q["same"] == 0 and "bread" in q["err"] and "beard" in q["err"]
    assert all(q[k] > n for k, n in {"ears": 60, "jaw": 60, "mouth": 8, "glint": 3, "fall": 800, "arms": 150, "trunk": 150}.items()), q
    assert q["hand"][1] - q["hand"][0] > .06                                  # nearer the ground by a hand's length


@needs_chrome
def test_an_eye_opened_wide_is_no_pair_of_spectacles(page):
    """a white ring round a surprised eye read as glasses at the size people are watched (2026-12-31)"""
    n = page(INK + """const who = T.person({id: 'a', skin: '#a07050'}), d = shot('indoor', () => { N.room(s, {wall: '#5a4a4a', beams: 0}); s.person(who, () => T.P('stand', {wide: 1}), {x: 0}); }, {cam: {tall: .9, y: .96}}); let n = 0; for (let y = 60; y < 330; y++) for (let x = 330; x < 630; x++) { const i = (y * 960 + x) * 4; if (d[i] > 235 && d[i + 1] > 235 && d[i + 2] > 225 && Math.hypot(x - 480, y - 180) < 70) n++; } return n;""")
    assert n < 60                                                              # two small lights, no rings


@needs_chrome
def test_old_china_has_its_own_insides_and_they_differ(page):
    q = page(INK + """const hall = shot('indoor', () => N.timber(s, {drape: '#3f6f9f', windows: [0]})), wall = s.wallZ, posts = s.posts.length, house = shot('indoor', () => N.timber(s, {brackets: 0, tiles: 0})), room = shot('indoor', () => N.room(s, {})), tent = shot('indoor', () => N.marquee(s, {open: [2, 1.6]})), wall2 = s.wallZ, out = shot('day', () => { N.ground(s, {}); N.tent(s, {kind: 'frame', z: 4, w: 5, h: 3.4}); }), ridge = shot('day', () => { N.ground(s, {}); N.tent(s, {z: 4, w: 5, h: 3.4}); });
      return {wall, posts, wall2, d: [far(hall, house), far(hall, room), far(house, room), far(tent, room), far(out, ridge)]};""")
    assert q["wall"] > 2 and q["wall2"] > 2 and q["posts"] == 4 and min(q["d"]) > 15000, q


@needs_chrome
def test_a_rock_a_ruin_and_a_stockade_stand_where_they_are_put_and_no_two_are_alike(page):
    """each on its own feet: nothing drawn left or right of what was asked, taller when asked, another seed another shape"""
    q = page(INK + """const land = () => N.ground(s, {marks: 'none'}), off = shot('day', land), box = (d) => { let a = 960, b = 0, top = 540; for (let y = 0; y < 540; y++) for (let x = 0; x < 960; x++) { const i = (y * 960 + x) * 4; if (Math.abs(d[i] - off[i]) + Math.abs(d[i + 1] - off[i + 1]) + Math.abs(d[i + 2] - off[i + 2]) > 60) { a = Math.min(a, x); b = Math.max(b, x); top = Math.min(top, y); } } return [a, b, top]; }, cam = {tall: .10}, base = shot('day', land, {cam}); off.set(base); const out = {};
      for (const [n, o] of Object.entries({bluff: {w: 12, h: 8}, ruin: {w: 8, h: 3}, palisade: {x0: -4, x1: 4, h: 2.4}})) { const one = (p) => shot('day', () => { land(); N[n](s, Object.assign({z: 6, seed: 2, shadow: 0}, o, p)); }, {cam}), a = one({}), k = s.k(6), W = (o.w || 8) * k; out[n] = [box(a)[0] - (480 - W / 2), box(a)[1] - (480 + W / 2), box(a)[2] - box(one({h: o.h * 1.5}))[2], far(a, one(n === 'palisade' ? {log: .5} : {seed: 5})), k]; } return out;""")
    for name, (left, right, taller, other, k) in q.items():
        assert abs(left) < 1.6 * k and abs(right) < 1.6 * k and taller > .5 * k and other > 200, (name, q)


@needs_chrome
def test_a_shadow_on_a_wall_is_one_flat_form(page):
    q = page(INK + """const who = T.person({id: 'a', hat: 'guan', outfit: {kind: 'robe', col: '#c23b30'}}), room = () => N.room(s, {beams: 0, wall: '#e8e0d0'}), off = shot('indoor', room), on = shot('indoor', () => { room(); s.shadowOn(who, () => T.P('stand'), {x: 0, a: .5}); }), tones = {}; let n = 0;
      for (let i = 0; i < on.length; i += 4) if (Math.abs(on[i] - off[i]) > 25) { n++; const k = [on[i], on[i + 1], on[i + 2]].map((v) => v >> 3).join(); tones[k] = (tones[k] || 0) + 1; } return [n, Math.max(...Object.values(tones)) / n];""")
    assert q[0] > 3000 and q[1] > .4, q                                       # no face, no folds, no ink round it


@needs_chrome
def test_what_stands_on_something_throws_no_shadow_past_it(page):
    q = page(INK + """const who = T.person({id: 'a', outfit: {kind: 'robe', col: '#c23b30'}}), pic = (o) => shot('indoor', () => { N.room(s, {beams: 0, wall: '#e8e0d0'}); if (o) s.person(who, () => T.P('stand'), Object.assign({x: 0, z: 1}, o)); }), diff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) > 6) n++; return n; };
      const none = pic({y: 1, shadow: 0}); return [diff(pic({y: 1, on: 'altar'}), none), diff(pic({y: 1}), none), diff(pic({y: 1, on: 'cart', shadow: 1}), none), diff(pic({y: .06, on: 'mat'}), pic({y: .06, on: 'mat', shadow: 0}))];""")
    assert q[0] == 0 and q[1] > 300 and q[2] > 300 and q[3] > 300, q               # on an altar: none on the floor before it; in the air, or asked for: still there


@needs_chrome
def test_mountains_stand_along_their_range(page):
    q = page("""const M = T.map({features: [{geometry: {type: 'Polygon', coordinates: [[[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]]]}}]}, {box: [0, 0, 20, 10], width: 14}), s = new T.Stage(c.getContext('2d'), {W: 960, H: 540}); s.begin(0, {light: 'paper', cam: M.cam()}); M.draw(s, {}); const n0 = s.q.length; M.ranges(s, [{pts: [[3, 5], [15, 5]], h: 1, snow: 1}]); const q = s.q.slice(n0).map((e) => [e.x, e.z]); s.end(); const a = M.at(3, 5), b = M.at(15, 5); return [q.length, Math.min(...q.map((v) => v[0])) - a.x, b.x - Math.max(...q.map((v) => v[0])), Math.max(...q.map((v) => Math.abs(v[1] - a.z)))];""")
    assert q[0] > 12 and abs(q[1]) < .6 and abs(q[2]) < .6 and q[3] < .3, q


@needs_chrome
def test_the_list_tells_every_place_and_what_it_takes(page):
    import toon_list as tl
    have = set(page("return Object.keys(T.places)"))
    P = tl.places()
    assert set(P) == have
    assert {"wall", "wainscot", "boards"} <= set(P["room"][0]) and {"from", "to", "t0", "t1"} <= set(P["pour"][0]) and "cave" in P["hollow"][1]
    H = tl.things()
    real = page("return Object.fromEntries(Object.entries(T.THINGS).map(([n, q]) => [n, [q.h, q.group]]))")
    assert set(H) == set(real) and {n: q for n, q in real.items() if H[n][3] != q[1] or abs(H[n][0] - q[0]) > .02} == {}
    assert "text" in H["sack"][2] and "oval" in H["scutum"][2]
    kit = page("return {hat: Object.keys(T.HATS), hair: Object.keys(T.HAIR), beard: Object.keys(T.BEARDS), outfit: Object.keys(T.OUTFITS), build: Object.keys(T.BUILDS), pose: Object.keys(T.POSES), prop: Object.keys(T.PROPS), light: Object.keys(T.LIGHT)}")
    mine = dict(tl.person(), light=tl.table("stage", "LIGHT"))
    assert {k: set(v) for k, v in kit.items() if set(v) != set(mine[k])} == {}


def test_the_list_refuses_a_name_it_does_not_know(capsys):
    import toon_list as tl
    assert tl.main(["rooom"]) == 1 and "room" in capsys.readouterr().out
    assert tl.main(["room"]) == 0 and "wainscot" in capsys.readouterr().out


@needs_chrome
def test_a_small_looking_face_is_set_larger_until_its_words_read_on_a_phone(page):
    """the caption of a vertical film in a round face stood 50 px tall at 56 px and was red at the end of the render"""
    q = page("""const line = 'So you need the time from three of them';
      const one = async (font, text, capSize) => { const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080; document.body.appendChild(cv); const words = text.split(' ').map((w, i) => ({w, t: i * .3})); T.film({canvas: cv, font, capSize, timeline: {duration: 4, lines: [{id: 'a', text, start: 0, end: 4, words}]}, shots: [{id: 's', from: 0, draw() { const g = cv.getContext('2d'); g.fillStyle = '#eee'; g.fillRect(0, 0, 1920, 1080); }}]}); await filmReady; const c = [...document.querySelectorAll('[data-caption]')].pop(), px = parseFloat(getComputedStyle(c).fontSize), g = cv.getContext('2d'); g.font = `700 ${px}px ${font}`; const m = g.measureText(text); cv.remove(); c.remove(); return [px, m.actualBoundingBoxAscent + m.actualBoundingBoxDescent]; };
      const st = document.createElement('style'); st.textContent = '@font-face { font-family: Baloo; font-weight: 400 800; src: url(Baloo2-VF.ttf); }'; document.head.appendChild(st);
      return {plain: await one('sans-serif', line), round: await one('Baloo', line), fixed: await one('Baloo', line, 50)};""")
    assert 56 <= q["plain"][0] <= 72 and q["plain"][1] >= 51
    assert 57 < q["round"][0] < 72 and q["round"][1] >= 51
    assert q["fixed"][0] == 50                                                 # a size the film names is the size it gets


@needs_chrome
def test_an_elephant_never_has_all_four_feet_in_the_air(page):
    """it galloped at 56 km/h; a real one keeps a foot down and does about 24 (Hutchinson et al., Nature 422:493, 2003)"""
    q = page("""const G = T.FOURS.amble; let least = 4; for (let c = 0; c < 1; c += .01) least = Math.min(least, G.ph.filter((p) => { const u = c + p; return u - Math.floor(u) < G.duty; }).length);
      const g = T.goBeast({kind: 'elephant', x0: 0, x1: 60, t0: 0, keep: 1}), err = (f) => { try { f(); return ''; } catch (e) { return e.message; } }, pen = new T.Pen(document.createElement('canvas').getContext('2d'), {px: 100});
      return {least, gait: g.perf(1).gait, kmh: (g.x(3) - g.x(2)) * 3.6, run: err(() => T.goBeast({kind: 'elephant', gait: 'gallop', x0: 0, x1: 9, t0: 0})), drawn: err(() => T.beast(pen, 'elephant', {gait: 'gallop', w: 1}, 0)), horse: err(() => T.goBeast({gait: 'gallop', x0: 0, x1: 9, t0: 0}))};""")
    assert q["least"] >= 1 and q["gait"] == "amble" and 18 <= q["kmh"] <= 27
    assert "walk amble" in q["run"] and "walk amble" in q["drawn"] and q["horse"] == ""


@needs_chrome
def test_a_shield_covers_the_hand_that_holds_it(page):
    q = page("""const cv = document.createElement('canvas'); cv.width = cv.height = 600; const g = cv.getContext('2d'), pen = new T.Pen(g, {px: 500, light: [-.6, -.8]}), who = T.person({id: 'a', skin: '#00ff00', outfit: {kind: 'legion', armour: 'mail'}}), out = {};
      for (const kind of ['scutum', 'shield', 'kite', 'spear']) { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 600, 600); g.translate(300, 580); g.scale(1, 1); pen.at(0, 0, 500, 0, () => { pen.s = 1; pen.K = 1; const J = T.figure(pen, who, T.P('stand'), 0, {props: {r: {kind, col: '#0000ff', col2: '#0000ff'}}}); out[kind] = J.hr; });
        const h = out[kind], d = g.getImageData(300 + h[0] * 500 - 8, 580 + h[1] * 500 - 8, 16, 16).data; let n = 0; for (let i = 0; i < d.length; i += 4) n += d[i + 1] > 150 && d[i] < 90 && d[i + 2] < 90; out[kind] = n; }
      return out;""")
    assert q["spear"] > 20 and [q[k] for k in ("scutum", "shield", "kite")] == [0, 0, 0], q


@needs_chrome
def test_the_weapon_is_in_the_persons_own_right_hand_however_they_stand(page):
    q = page("return [{}, {flip: 1}, {side: 1}, {side: 1, flip: 1}].map((o) => T.arms('sword', 'shield', o))")
    assert [x["l"] for x in q] == ["sword", "shield", "shield", "sword"] and all(set(x.values()) == {"sword", "shield"} for x in q)


@needs_chrome
def test_every_date_is_of_something_the_kit_has_and_is_told_for_the_place(page):
    q = page("""const has = {hat: T.HATS, outfit: T.OUTFITS, prop: T.PROPS, thing: T.THINGS, place: T.places}, missing = []; for (const g in T.SINCE) for (const n in T.SINCE[g]) if (!(n in has[g])) missing.push(g + ':' + n);
      T.used = new Set(['hat:cap', 'thing:book', 'place:chair', 'thing:apple']); const names = (y, w) => T.late(y, w).map((x) => x[0]).sort();
      return {missing, none: names(null), rome: names(-44), han: names(208, 'cn'), town: names(1812), now: names(2026)};""")
    assert q == {"missing": [], "none": [], "rome": ["book", "cap"], "han": ["book", "cap", "chair"], "town": ["cap"], "now": []}


@needs_chrome
def test_the_words_change_with_the_picture(page):
    q = page("""const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080; document.body.appendChild(cv); const L = (id, text, start, end) => ({id, text, start, end, words: text.split(' ').map((w, i, a) => ({w, t: start + i * (end - start) / a.length}))});
      T.film({canvas: cv, timeline: {duration: 6, lines: [L('a', 'The first line', .2, 1.9), L('b', 'Then the next', 2.2, 4), L('c', 'and the last', 4.6, 5.6)]}, shots: [{id: 'x', from: 0, draw() {}}, {id: 'y', from: 'b', draw() {}}, {id: 'z', from: 4.1, draw() {}}]}); await filmReady;
      const c = [...document.querySelectorAll('[data-caption]')].pop(), says = (t) => { seek(t); return c.textContent; }, [, y, z] = filmShots, out = [says(y.start - .034), says(y.start + .001), says(z.start - .034), says(z.start + .001)]; cv.remove(); c.remove(); return out;""")
    assert q == ["The first line", "Then the next", "Then the next", ""], q


@needs_chrome
def test_a_caption_in_a_shot_that_goes_dark_is_light(page):
    """'who was guarding it for Liu Bei' stood in dark letters on a black field: the tone was asked once a shot (2026-12-31). In a ground
    that only wavers the letters stay as they are, and a page opens without drawing every shot"""
    q = page("""const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080; document.body.appendChild(cv); const g = cv.getContext('2d'); let drawn = 0;
      const L = (id, text, start, end) => ({id, text, start, end, words: text.split(' ').map((w, i, a) => ({w, t: start + i * (end - start) / a.length}))}), fill = (v) => { drawn++; g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(0, 0, 1920, 1080); };
      T.film({canvas: cv, timeline: {duration: 9, lines: [L('a', 'It was day', .2, 1), L('b', 'and still was', 1.4, 2), L('c', 'then it fell', 3, 3.9), L('d', 'a middling grey', 4.5, 5.4), L('e', 'a bit darker', 6.5, 7.5)]},
        shots: [{id: 'x', from: 0, draw(t) { fill(t < 2.8 ? 220 : 20); }}, {id: 'y', from: 4.2, draw(t) { fill(t < 6 ? 128 : 108); }}]}); await filmReady;
      const opened = drawn, c = [...document.querySelectorAll('[data-caption]')].pop(), on = (t) => { seek(t); return c.dataset.on; }, out = [.6, 1.7, 3.4, 5, 7].map(on), again = on(.6); seek(3.4); const px = g.getImageData(9, 9, 1, 1).data[0], cap = T.caption(true); cv.remove(); c.remove(); return {opened, out, again, px, lit: cap.lit, on: cap.on};""")
    assert q["opened"] == 0 and q["out"] == ["ink", "ink", "paper", "paper", "paper"] and q["again"] == "ink", q
    assert q["px"] == 20 and q["lit"] == 20 and q["on"] == "paper"      # the frame left on the page is the one asked for


@needs_chrome
def test_no_pose_and_no_step_asks_a_body_for_what_it_cannot_do(page):
    """the user saw a girl run with her elbows bent forwards (2026-12-30); every pose, gait and build is held to Toon.anatomy"""
    q = page("""const bad = {}, who = (b) => T.person({id: 'a', build: b, outfit: {kind: 'tee'}}), note = (k, a) => a.forEach((m) => { bad[k + ': ' + m] = 1; });
      for (const n of Object.keys(T.POSES)) note(n, T.anatomy(T.figurePose(who('adult'), n, 0)));
      for (let i = 0; i < 24; i++) for (const r of [.10, .18, .26, .33]) for (const prof of [0, .9]) { const a = i / 24 * 6.283, h = [Math.cos(a) * r, .018 + Math.sin(a) * r]; if (!prof || h[0] > 0) note('a hand at ' + prof + ' ' + h.map((v) => v.toFixed(2)), T.anatomy(T.figurePose(who('adult'), T.P('stand', {prof, hr: h, hl: [prof ? h[0] : -h[0], h[1]]}), 0))); }      // wherever a hand is put (side-on: before the body)
      for (const b of Object.keys(T.BUILDS)) for (const n of Object.keys(T.GAITS)) for (const props of [undefined, {r: 'hammer'}]) { const w = who(b), g = T.go({x0: 0, x1: 7, t0: 0, gait: n, who: w}); for (let t = 0; t < g.t1 + .2; t += 1 / 24) note(b + ' ' + n, T.anatomy(T.figurePose(w, (q) => g.apply('stand', q), t, props))); }
      const say = (p) => T.anatomy(T.figurePose(who('adult'), p, 0)).join(' | '), P = T.P;
      return {bad: Object.keys(bad), back: say(P('hold', {yaw: -.9})), floor: say(P('prostrate', {hrA: [.35, .12]})), chest: say(P('stand', {hr: [.02, .16], er: 1.1})), asked: say(P('hold', {el: -1, er: -1, kl: 1, kr: 1}))}""")
    assert q["bad"] == []
    assert "looks backwards" in q["back"] and "under the floor" in q["floor"] and "through the chest" in q["chest"]
    assert q["asked"] == ""                    # side-on, a pose that asks for a joint the wrong way still gets it the right way


@needs_chrome
def test_people_walk_with_straight_arms_and_run_with_bent_ones_each_against_its_leg(page):
    q = page("""const who = T.person({id: 'a'}), out = {}, bend = (J, k) => { const a = T.sub(J['e' + k], J['s' + k]), b = T.sub(J['h' + k], J['e' + k]); return Math.acos(Math.max(-1, Math.min(1, (a[0] * b[0] + a[1] * b[1]) / (T.len(a) * T.len(b))))) * 57.3; };
      for (const n of Object.keys(T.GAITS)) { const o = {against: 0, flex: 0, hip: [], n: 0}; for (let i = 0; i < 40; i++) { const J = T.figurePose(who, () => T.gait(T.P('stand'), i / 40, 1, n), 0); o.against += (J.hr[0] - J.hl[0]) * (J.fr[0] - J.fl[0]) < 0 ? 1 : 0; o.flex += (bend(J, 'l') + bend(J, 'r')) / 80; o.hip.push(-J.hip[1]); } o.low = o.hip.indexOf(Math.min(...o.hip)) % 20 / 40; out[n] = {against: o.against / 40, flex: o.flex, low: o.low}; }
      return out;""")
    assert all(v["against"] >= .75 for v in q.values()), q
    assert q["walk"]["flex"] < 25 and q["march"]["flex"] < 20 and 75 < q["run"]["flex"] < 110
    assert .12 < q["run"]["low"] < .24 and (q["walk"]["low"] < .08 or q["walk"]["low"] > .42)      # a runner is lowest over the foot, a walker between two


@needs_chrome
def test_a_face_goes_on_any_pose_and_shows_under_any_hat(page):
    q = page("""const g = document.createElement('canvas').getContext('2d', {willReadFrequently: true}); g.canvas.width = g.canvas.height = 220; const pen = new T.Pen(g, {px: 700});
      const shot = (who, p) => { g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = '#fff'; g.fillRect(0, 0, 220, 220); g.setTransform(1, 0, 0, 1, 110, 660); pen.px = 700; pen.s = 1; pen.K = 1; pen.at(0, 0, 700, 0, () => { pen.px = 700; pen.s = 1; T.figure(pen, who, p, 1, {}); }); return g.getImageData(0, 0, 220, 220).data; };
      const diff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) > 60) n++; return n; }, base = T.P('stand', {eye: 1, smile: 0}), dull = [], same = [];
      for (const h of Object.keys(T.HATS)) if (!['greathelm', 'helmet_greek'].includes(h)) { const who = T.person({id: 'h', hat: h}), n = diff(shot(who, base), shot(who, T.P(base, {browA: -.9}))); if (n < 120) dull.push(h + ' ' + n); }
      const F = Object.keys(T.FACES), bare = T.person({id: 'b', hair: 'short'}), pics = F.map((f) => shot(bare, T.P('sit', T.face(f), {hy: 0, fl: [-.05, 0], fr: [.05, 0]}))); F.forEach((a, i) => F.forEach((b, j) => { if (i < j && diff(pics[i], pics[j]) < 90) same.push(a + '=' + b); }));
      let err = ''; try { T.face('hapy'); } catch (e) { err = e.message; } return {dull, same, err, n: F.length, sits: T.P('sit', T.face('grief')).hy === T.POSES.sit.hy};""")
    assert q["dull"] == [] and q["same"] == [] and q["n"] >= 20 and q["sits"]
    assert "hapy" in q["err"] and "grief" in q["err"]


@needs_chrome
def test_the_butt_of_a_pole_rests_on_the_ground_and_never_goes_into_it(page):
    """a spear was drawn a fixed length below the hand, so whoever held it low stood it in the earth"""
    q = page("""const cv = document.createElement('canvas'); cv.width = cv.height = 900; const g = cv.getContext('2d'), pen = new T.Pen(g, {px: 500}), LOW = {spear: .42, ji: .42, glaive: .40, guandao: .40, pike: .42, hoe: .22}, keep = {}, out = [], who = T.person({id: 'a'});
      for (const k in LOW) { keep[k] = T.PROPS[k]; T.PROPS[k] = (p) => { const m = p.g.getTransform(); out.push([k, (m.d * LOW[k] + m.f - 700) / 400, m.d > .35 * 400]); }; }
      try { for (const k in LOW) for (const pose of ['stand', 'proud', 'guard', 'hold', 'kneel', 'crouch', 'point']) for (const s of ['l', 'r']) { g.setTransform(1, 0, 0, 1, 450, 700); pen.at(0, 0, 400, 0, () => T.figure(pen, who, T.P(pose), 0, {props: {[s]: k}})); } } finally { Object.assign(T.PROPS, keep); }
      return out;""")
    upright = [(k, y) for k, y, up in q if up]
    assert len(upright) > 40 and {k for k, y in upright if y > .006} == set(), max(upright, key=lambda r: r[1])


@needs_chrome
def test_a_front_is_a_wall_to_hang_things_on_in_every_style(page):
    q = page("""const cv = document.createElement('canvas'); cv.width = 960; cv.height = 540; const s = new T.Stage(cv.getContext('2d'), {W: 960, H: 540}), N = T.places, out = {};
      for (const style of ['brick', 'stone', 'plaster', 'boards']) { s.begin(0); N.ground(s, {}); N.front(s, {z: 2, style}); const z = s.wallZ; N.window(s, {x: -1, y: 1.6}); N.onWall(s, {x: 1, y: 1.5}, (pen) => pen.shape([[-.3, -.2], [.3, -.2], [.3, .2], [-.3, .2]], {fill: '#fff'})); s.thing('door', {x: 2.2, z: z - .04}); s.end(); out[style] = [z, s.solids().clash.length]; }
      try { N.front(s, {style: 'glass'}); } catch (e) { out.err = e.message; } return out;""")
    assert "brick stone plaster boards" in q.pop("err")
    assert all(abs(z - 1.98) < 1e-6 and n == 0 for z, n in q.values()), q


@needs_chrome
def test_a_beard_has_its_own_colour_and_the_emperor_twelve_strings(page):
    """`beardCol` was taken without a word and never drawn, so an old man could not have a white beard under a dark
    hat; and the crown had nine strings of beads, which were a crown prince's"""
    n = page("""const cv = document.createElement('canvas'); cv.width = cv.height = 500; const g = cv.getContext('2d'), pen = new T.Pen(g, {px: 400}), RED = '#ff0000';
      const red = (who) => { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 500, 500); g.setTransform(400, 0, 0, 400, 250, 480); pen.at(0, 0, 1, 0, () => T.figure(pen, T.person(who), T.P('stand'), 0, {})); const d = g.getImageData(0, 0, 500, 500).data; let k = 0; for (let i = 0; i < d.length; i += 4) k += d[i] - d[i + 1] > 90; return k; };
      const out = Object.keys(T.BEARDS).map((beard) => [beard, red({id: 'a', beard}), red({id: 'b', beard, beardCol: RED})]);
      let strings = 0; const line = T.Pen.prototype.line; T.Pen.prototype.line = function (q, o) { if (o && o.w === .0032) strings++; return line.call(this, q, o); }; try { red({id: 'c', hat: 'mianliu'}); } finally { T.Pen.prototype.line = line; }
      return [out, strings];""")
    assert [b for b in n[0] if b[2] <= b[1] + 5] == []
    assert n[1] == 12


@needs_chrome
def test_water_is_blue_under_a_red_sky_and_an_old_door_has_no_knob(page):
    """a river at dusk took the horizon's colour alone and read as sand; a thatched house of the third century had a
    panelled door with a brass knob"""
    q = page("""const cv = document.createElement('canvas'); cv.width = 960; cv.height = 540; const g = cv.getContext('2d'), s = new T.Stage(g, {W: 960, H: 540}), N = T.places, out = {};
      for (const light of Object.keys(T.LIGHT || {noon: 1, dusk: 1, dawn: 1, night: 1})) { try { s.begin(0, {light, cam: {x: 0, tall: .3, y: .7, at: 0}}); } catch (e) { continue; } if (!s.L.sky) continue; N.sky(s, {seed: 1}); N.water(s, {z0: -50}); s.end(); const near = g.getImageData(480, 530, 1, 1).data; g.fillStyle = s.L.sky[2]; g.fillRect(0, 0, 4, 4); const sky = g.getImageData(1, 1, 1, 1).data; out[light] = [near[2] - near[0], sky[2] - sky[0]]; }
      const knob = (o) => { let n = 0; const dot = T.Pen.prototype.dot; T.Pen.prototype.dot = function (x, y, r, c, w) { if (c === '#d9b45b') n++; return dot.call(this, x, y, r, c, w); }; try { s.begin(0, {light: 'noon', cam: {x: 0, tall: .3, y: .7, at: 0}}); N.house(s, Object.assign({style: 'thatch', x: 0, z: 4}, o)); s.end(); } finally { T.Pen.prototype.dot = dot; } return n; };
      return [out, knob({}), knob({door: 'planks'})];""")
    warm = {k: v for k, v in q[0].items() if v[1] < -40}
    assert warm, q[0]
    assert all(near > sky + 40 for near, sky in warm.values()), warm
    assert q[1] >= 1 and q[2] == 0


STAGE = "const s = new T.Stage(c.getContext('2d'), {W: 400, H: 400}), N = T.places; "


@needs_chrome
def test_one_line_of_acting_breathes_and_never_changes_the_pose_it_was_given(page):
    got = page("""const p = T.P('point', {yaw: .4}), was = JSON.stringify(p), one = T.play(p), says = T.play('stand', {talk: [1, 2]});
      for (let i = 0; i < 300; i++) one(i / 30);
      const mouth = (t0) => Math.max(...[...Array(30)].map((_, i) => says(t0 + i / 30).open || 0));
      return {same: JSON.stringify(p) === was, moves: one(.2).hy !== one(1.6).hy, before: mouth(0), while_: mouth(1), after: mouth(2.1),
              score: Math.round(T.play([[0, 'stand'], [1, T.P('stand', {yaw: .8}), .16]])(3).yaw * 10)}""")
    assert got["same"] and got["moves"] and got["score"] == 8
    assert got["while_"] > .2 and got["before"] < .1 and got["after"] < .1


@needs_chrome
def test_a_finished_frame_becomes_a_plate_and_frames_stand_side_by_side(page):
    """whole pictures on a page: inside the frame, over the caption's home, and u = 0 leaves the frame as it was"""
    got = page(STAGE + """const red = () => { s.begin(0, {light: 'paper'}); s.end(); s.g.setTransform(1, 0, 0, 1, 0, 0); s.g.fillStyle = '#ff0000'; s.g.fillRect(0, 0, 400, 400); };
      const at = (x, y) => [...s.g.getImageData(Math.round(x), Math.round(y), 1, 1).data].slice(0, 3), isRed = (q) => q[0] > 200 && q[1] < 60;
      red(); const b0 = s.plate(0), whole = isRed(at(2, 2)); red(); const b = s.plate(1), mid = isRed(at(b.x + b.w / 2, b.y + b.h / 2)), corner = isRed(at(2, 398));
      const two = s.plates(0, [{draw: red}, {}]), first = isRed(at(two[0].x + two[0].w / 2, two[0].y + two[0].h / 2)), empty = isRed(at(two[1].x + two[1].w / 2, two[1].y + two[1].h / 2));
      return {b0, whole, mid, corner, b, two, first, empty}""")
    assert got["whole"] and got["b0"]["w"] == 400 and got["mid"] and not got["corner"]
    assert got["first"] and not got["empty"]
    for q in [got["b"], *got["two"]]:
        assert q["x"] >= 0 and q["y"] >= 0 and q["x"] + q["w"] <= 400 and q["y"] + q["h"] <= 400 * .86
    assert got["two"][0]["x"] + got["two"][0]["w"] < got["two"][1]["x"]


@needs_chrome
def test_farmed_land_stays_behind_the_actors_and_another_seed_is_another_country(page):
    got = page(STAGE + """const at = (seed, o) => { s.begin(0, {light: 'day', cam: {tall: .4}}); N.sky(s); N.ground(s, {}); N.country(s, Object.assign({seed}, o)); const z = s.q.map((e) => e.z); s.end(); return {n: z.length, near: Math.min(...z), pic: s.g.canvas.toDataURL().length + ':' + s.g.canvas.toDataURL().slice(-400)}; };
      const a = at(1), b = at(5), bare = at(1, {far: 0, road: [-.5, .8]}); return {n: a.n, near: Math.min(a.near, b.near), differ: a.pic !== b.pic, again: at(1).pic === a.pic, bare: bare.n};""")
    assert got["n"] > 10 and got["near"] > 20 and got["differ"] and got["again"] and got["bare"] == 0


@needs_chrome
def test_everybody_in_a_film_is_on_its_model_sheet(tmp_path):
    """named once, with what they carry; a crowd is not a cast; the film's own things are there"""
    import subprocess
    d = tmp_path / "f"
    d.mkdir()
    (d / "timeline.json").write_text(json.dumps({"fps": 30, "duration": 4, "lines": [{"id": "l1", "text": "Hello.", "start": 0, "end": 1, "words": [{"w": "Hello.", "t": 0}]}]}))
    run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "scripts", a[0]), str(d), *a[1:]], capture_output=True, text=True)  # noqa: E731
    assert run("toon_new.py").returncode == 0
    (d / "film.js").write_text("""const T = Toon, N = T.places, s = new T.Stage(document.getElementById('c').getContext('2d'), {W: 1920, H: 1080, font: 'Baloo'}), bo = T.person({id: 'bo', tall: 1.9});
      T.define('kite', {h: .6, draw: (d) => d.p([[-60, 50], [0, 0], [60, 50], [0, 100]], '#c33')});
      T.film({font: 'Baloo', shots: [{id: 'a', from: 0, draw(t) { s.begin(t, {}); N.ground(s, {}); s.person(CAST.ana, T.play('stand'), {x: 0, props: {r: 'hoe'}}); s.person(T.person({id: 'many'}), T.play('stand'), {x: 2, crowd: 1}); s.end(); }},
        {id: 'b', from: 2, draw(t) { s.begin(t, {}); N.ground(s, {}); s.person(bo, T.play('stand'), {x: 0}); s.end(); }}]});""")
    r = run("toon_cast.py")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "2 people, 1 things" in r.stdout and "bo" in r.stdout and "1.90 m" in r.stdout and "many" not in r.stdout
    from PIL import Image
    assert Image.open(d / "design" / "objects.jpg").size == (1920, 1080)


def test_a_new_film_has_its_own_kit_its_table_and_never_loses_work(tmp_path, capsys):
    import toon_new as tn
    d, ser = tmp_path / "f", tmp_path / "series"
    d.mkdir(), ser.mkdir()
    (d / "script.json").write_text(json.dumps({"language": "zh", "sequences": [{"name": "o", "lines": [{"id": "l01", "text": "\u4e09\u56fd|\u5f00\u59cb"}, {"id": "l02", "text": "two"}]}]}))
    (ser / "cast.js").write_text("window.CAST = {};")
    (ser / "land.js").write_text("window.LAND = 1;")
    (ser / "LOOKS.md").write_text("who looks how")
    assert tn.main([str(d), "--size", "1080x1920", "--from", str(ser)]) == 0
    html = (d / "film.html").read_text()
    assert 'content="1080x1920"' in html and 'width="1080" height="1920"' in html and "TTVKaiSC" in html and (d / "TTVKaiSC-Subset.ttf").is_file()
    order = re.findall(r'src="([^"]+\.js)"', html)
    assert order[:7] == ["toon/%s.js" % p for p in tn.PARTS] and order[7:] == ["land.js", "cast.js", "film.js"]
    assert not (d / "toon").is_symlink() and (d / "toon" / "KIT_COMMIT").read_text().strip()
    rows = [x for x in (d / "design" / "treatment.md").read_text().splitlines() if x.startswith("| l0")]
    assert len(rows) == 2 and rows[0].count("|") == 8
    (d / "film.js").write_text("mine")
    (d / "toon" / "pen.js").write_text("old kit")
    assert tn.main([str(d)]) == 0 and (d / "film.js").read_text() == "mine" and (d / "toon" / "pen.js").read_text() == "old kit"
    assert tn.main([str(d), "--update"]) == 0 and (d / "toon" / "pen.js").read_text() != "old kit" and (d / "film.js").read_text() == "mine"
    assert tn.main([str(tmp_path / "nothing"), "--update"]) == 2 and tn.main([str(d), "--from", str(tmp_path / "no")]) == 2


def test_an_update_turns_a_link_into_a_copy_and_leaves_the_skill_alone(tmp_path):
    """the link itself goes, never the files it leads to"""
    import toon_new as tn
    d, other = tmp_path / "f", tmp_path / "kit"
    d.mkdir()
    shutil.copytree(KIT, other)
    (other / "pen.js").write_text("theirs")
    os.symlink(other, d / "toon")
    assert tn.main([str(d), "--update"]) == 0
    assert not (d / "toon").is_symlink() and (other / "pen.js").read_text() == "theirs" and (d / "toon" / "pen.js").read_text() != "theirs"


@needs_chrome
def test_what_misled_a_newcomer_is_refused_with_the_right_way(page):
    """a fresh reader of the guide made a film from it (2026-12-31): faces given on the 0-100 grid were not drawn, a person given as `tall` broke far from the mistake,
    a third argument to F.cue meant something else"""
    err = lambda js: page("try { %s; return ''; } catch (e) { return e.message; }" % js)  # noqa: E731
    assert "0-100 grid" in err("T.person({as: {thing: 'jar', face: [0, 50, 30]}})") and err("T.person({as: {thing: 'jar', face: [0, .5, .3]}})") == ""
    assert "`who`" in err("T.go({x0: 0, x1: 1, t0: 0, tall: T.person({})})")
    q = page("""const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080; document.body.appendChild(cv); let F; const w = (s) => s.split('').map((c, i) => ({w: c, t: i}));
      T.film({canvas: cv, timeline: {duration: 9, lines: [{id: 'a', text: 'abcabd', start: 0, end: 6, words: w('abcabd')}]}, shots: [{id: 'x', from: 0, draw(t, f) { F = f; }}]}); await filmReady; seek(1);
      const tries = (f) => { try { return f(); } catch (e) { return e.message; } }, out = [F.cue('a', 'ab'), F.cue('a', 'ab#2'), F.cue('a', 'ab', 1), tries(() => F.cue('a', 'ab', 2)), tries(() => F.cue('a', 'ab#3'))]; cv.remove(); [...document.querySelectorAll('[data-caption]')].pop().remove(); return out;""")
    assert q[:3] == [0, 3, 2] and "ab#2" in q[3] and "does not say" in q[4]


@needs_chrome
def test_feet_follow_a_slope_and_hands_that_push_go_on_pushing(page):
    q = page("""const out = {}; for (const [n, x0, x1, m] of [['up', 0, 3, .3], ['left', 3, 0, .3], ['down', 0, 3, -.4]]) { const g = T.go({x0, x1, t0: 0, slope: m}), f = T.go({x0, x1, t0: 0}); let worst = 0;
        for (let t = 0; t < g.t1; t += .05) { const a = g.apply('stand', t), b = f.apply('stand', t); for (const k of ['fr', 'fl']) worst = Math.max(worst, Math.abs((a[k][1] - b[k][1]) + g.dir * m * b[k][0])); } out[n] = [worst, g.y(g.t1) - g.y(0)]; }
      const g = T.go({x0: 0, x1: 3, t0: 0}), p = T.P('push'), a = g.apply('push', 1, {arms: 0}), b = g.apply('push', 1); out.kept = a.hr[0] === p.hr[0] && a.hl[1] === p.hl[1]; out.swung = b.hr[0] !== p.hr[0]; out.legs = a.fr[0] === b.fr[0]; return out;""")
    assert q["up"][0] < 1e-9 and abs(q["up"][1] - .9) < 1e-6 and abs(q["left"][1] + .9) < 1e-6 and q["down"][0] < 1e-9 and abs(q["down"][1] + 1.2) < 1e-6
    assert q["kept"] and q["swung"] and q["legs"]


def test_the_list_answers_what_a_newcomer_read_the_source_for(capsys):
    import toon_list as tl
    assert tl.main(["explain", "stage", "pen", "film", "define"]) == 0
    out = capsys.readouterr().out
    for says in ("X.say(who, what, {", "X.arrow(a, b, {", "s.person(who, perf, {", "s.put({}, fn)", "pen.shape(parts, {", "F.cue('l03', 'skull#2')", "d.e(x, y, rx, ry, colour"):
        assert says in out, says
    for cls, name, want in (("Stage", "stage", tl.STAGE), ("Explain", "explain", tl.MARKS), ("Pen", "pen", tl.INKS)):
        assert {n for n, *_ in tl.methods(name, cls, want)} == set(want), cls
