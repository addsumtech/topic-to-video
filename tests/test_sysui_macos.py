"""assets/html/sysui/macos.js: the macOS 27 desktop a film shows on a Mac's screen, measured from real references.
WHY: a probe's laptop showed a hand-drawn desktop (gradient wallpaper, flat placeholder Dock, toy Notes window) and the
user saw at once it was nothing like a Mac (2026-12-03). These pin the measured constants (a change to one is a change
to what was measured, so it must come with a new measurement), check that the browser lays the markup out at exactly
those numbers, and that the Dock's magnification and launch bounce are pure functions of time (seek)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "assets", "html", "sysui", "macos.js")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")


def _node(body):
    out = subprocess.run(["node", "-e", "const M = require(process.argv[1]);\n" + body, JS], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@needs_node
def test_the_measured_constants_are_the_measured_ones():
    m = _node("console.log(JSON.stringify(M.M))")
    assert m["screen"] == [1512, 982]
    assert (m["menu"]["h"], m["menu"]["hFlat"], m["menu"]["font"], m["menu"]["inset"]) == (34, 28, 13, 21)
    w = m["win"]
    assert (w["radius"], w["titleH"], w["toolbarH"], w["light"], w["lightPitch"]) == (16, 32, 52, 14, 23)
    assert (w["lightInsetTitle"], w["lightInsetToolbar"], w["sidebarW"], w["rowH"], w["button"]) == (16, 26, 180, 32, 36)
    d = m["dock"]
    at64 = {k: round(d[k] * 64, 2) for k in ("pitch", "padY", "padX", "radius", "bottom", "dot", "dotY", "sep", "sepInset")}
    assert at64 == {"pitch": 68, "padY": 9, "padX": 5.75, "radius": 24, "bottom": 6, "dot": 3.5, "dotY": 4.5, "sep": 28, "sepInset": 10.25}
    assert (d["tile"], d["large"], d["reach"], d["bounceT"]) == (48, 128, 3, 0.7) and abs(d["bounceH"] - 1 / 3) < 1e-12


@needs_node
def test_magnification_follows_the_measured_cosine_and_is_pure():
    r = _node("""
const a = M.magnify(9, 4, {tile: 64, large: 128}), b = M.magnify(9, 4, {tile: 64, large: 128});
console.log(JSON.stringify({a, same: JSON.stringify(a) === JSON.stringify(b), none: M.magnify(5, null), off: M.magnify(3, 1, {tile: 64, large: 64})}));""")
    a = r["a"]
    norm = [(s - 1) / (2 - 1) for s in a]
    # measured on a macOS 26 recording: 1, 0.87, 0.48, 0.04 at 0, 1, 2, 3 pitches from the pointer
    assert [round(v, 2) for v in norm[4:]] == [1.0, 0.87, 0.5, 0.0, 0.0]
    assert a[:4] == a[5:][::-1], "symmetric about the pointer"
    assert r["same"] and r["none"] == [1] * 5 and r["off"] == [1, 1, 1]


@needs_node
def test_the_launch_bounce_is_a_gravity_hop_that_ends_and_is_pure():
    r = _node("""
const f = (t) => M.bounce(t, 1.0, {tile: 48, count: 2});
const ts = []; for (let k = 0; k <= 200; k++) ts.push(k / 100);
console.log(JSON.stringify({before: f(0.99), at: f(1.0), peak: f(1.35), land: f(1.7), second: f(2.05), after: f(2.41), late: f(9),
  same: ts.every((t) => f(t) === f(t)), nonneg: ts.every((t) => f(t) >= 0)}));""")
    assert r["before"] == 0 and r["at"] == 0 and r["after"] == 0 and r["late"] == 0
    assert abs(r["peak"] - 16) < 1e-9 and abs(r["second"] - 16) < 1e-9, "a third of the tile at mid-hop"
    assert abs(r["land"]) < 1e-9
    assert r["same"] and r["nonneg"]


@needs_node
def test_dock_layout_magnifies_up_from_one_baseline_and_shrinks_to_fit():
    r = _node("""
const items = M.APPS.map((a) => a.sep ? {sep: true} : {id: a.id});
const L = M.dockLayout({items, hover: 3}), N = M.dockLayout({items});
const many = M.dockLayout({items: Array.from({length: 40}, (_, i) => ({id: 'files'}))});
const apps = L.items.filter((i) => !i.sep);
console.log(JSON.stringify({bottoms: apps.map((i) => +(i.y + i.size).toFixed(6)), sizes: apps.map((i) => i.size), plain: N.items.filter((i) => !i.sep).map((i) => i.size),
  wider: L.panel.w > N.panel.w, manyTile: many.tile, manyW: many.panel.w, centred: Math.abs(N.panel.x + N.panel.w / 2 - 756) < 1e-9,
  same: JSON.stringify(M.dockLayout({items, hover: 3, t: 2})) === JSON.stringify(M.dockLayout({items, hover: 3, t: 2}))}));""")
    assert len(set(r["bottoms"])) == 1, "magnified icons grow up from the same baseline"
    assert max(r["sizes"]) == 128 and r["plain"] == [48] * len(r["plain"])
    assert r["wider"] and r["centred"] and r["same"]
    assert r["manyTile"] < 48 and r["manyW"] <= 1512 - 16 + 1e-9


@needs_node
def test_a_launching_app_bounces_in_the_markup_and_an_unknown_icon_is_refused():
    r = _node("""
const at = (t) => M.desktop({t, dock: {launch: {app: 'notes', at: 1}}});
let err = ''; try { M.icon({id: 'nope'}, 48); } catch (e) { err = String(e.message); }
const own = M.icon({id: 'acme', name: 'Acme', src: 'acme.png'}, 48);
console.log(JSON.stringify({still: at(0.5) === at(0.9), moves: at(0.5) !== at(1.35), lands: at(5) === at(9) && at(5).includes('mac-dot') && !at(0.5).includes('mac-dot'), same: at(1.2) === at(1.2), err, own}));""")
    assert r["still"] and r["moves"] and r["lands"] and r["same"], r
    assert "no icon" in r["err"] and "acme.png" in r["own"]


@needs_chrome
def test_the_browser_lays_the_chrome_out_at_the_measured_numbers(tmp_path):
    shutil.copy(JS, tmp_path)
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<script src="macos.js"></script><script>
window.filmReady = (async () => {
  const st = document.createElement('style'); st.textContent = MacOS.css(); document.head.appendChild(st);
  document.body.innerHTML = MacOS.desktop({size: [2240, 1260], menu: {notch: false}, dock: {tile: 64, running: ['files']},
    windows: [MacOS.window({x: 100, y: 100, w: 760, h: 460, title: 'Documents', buttons: ['grid'], sidebar: {sections: []}}),
              MacOS.window({x: 1000, y: 100, w: 520, h: 372, title: 'Untitled', toolbar: false})]});
  await document.fonts.ready;
  const R = (q, i) => document.querySelectorAll(q)[i || 0].getBoundingClientRect();
  const tiles = [...document.querySelectorAll('.mac-tile')].map((e) => e.getBoundingClientRect());
  const dock = R('.mac-dock'), ws = [...document.querySelectorAll('.mac-window')];
  const tl = (w) => [...w.querySelectorAll('.mac-tl')].map((e) => e.getBoundingClientRect());
  const c = (w) => { const r = w.getBoundingClientRect(), l = tl(w); return [l[0].left + l[0].width / 2 - r.left, l[0].top + l[0].height / 2 - r.top]; };
  window.__r = {menuH: R('.mac-menubar').height, dockH: dock.height, dockGap: 1260 - dock.bottom, tile: tiles[0].width, pitch: tiles[1].left - tiles[0].left,
    squircleInset: tiles[0].left + tiles[0].width * 100 / 1024 - dock.left, dot: R('.mac-dot').width,
    light: tl(ws[0])[0].width, lightPitch: tl(ws[0])[1].left - tl(ws[0])[0].left, toolbarLight: c(ws[0]), titleLight: c(ws[1]),
    toolbarH: R('.mac-toolbar').height, titleH: R('.mac-titlebar').height, sidebarW: R('.mac-side').width,
    winR: getComputedStyle(ws[0]).borderRadius, dockR: getComputedStyle(document.querySelector('.mac-dock')).borderRadius};
  return 'ok'; })();
window.seek = () => {};</script></body></html>""")
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 2240, 1260)
        try:
            r = p.ev("window.__r")
        finally:
            p.close()
    finally:
        srv.shutdown()
    near = lambda a, b: abs(a - b) < 0.01  # noqa: E731
    assert near(r["menuH"], 28) and near(r["dockH"], 82) and near(r["dockGap"], 6), r
    assert near(r["tile"], 64) and near(r["pitch"], 68) and near(r["squircleInset"], 14) and near(r["dot"], 3.5), r
    assert near(r["light"], 14) and near(r["lightPitch"], 23), r
    assert [round(v, 2) for v in r["toolbarLight"]] == [26, 26] and [round(v, 2) for v in r["titleLight"]] == [16, 16], r
    assert near(r["toolbarH"], 52) and near(r["titleH"], 32) and near(r["sidebarW"], 180), r
    assert r["winR"] == "16px" and r["dockR"] == "24px", r


# ---- the gaps closed 2026-12-03: the Dock's name label, the lights' hover glyphs, dropped menus, the pressed icon ----
# References (kept out of git, Apple's pixels): ~/code_project/film_work/cr_probe_refs — a macOS 27 screen recording
# (the Dock label over "Mail", a click on Mail's icon) and window captures of this Mac's own NSMenu and hovered lights.

@needs_node
def test_the_new_measured_constants_are_the_measured_ones():
    m = _node("console.log(JSON.stringify(M.M))")
    assert m["dock"]["pressed"] == 0.47
    lb = m["label"]
    assert (lb["font"], lb["h"], lb["pad"], lb["tail"], lb["gap"], lb["glass"]) == (14, 26, 13.5, 7.45, 2, 0.53)
    d = m["drop"]
    assert (d["dx"], d["dy"], d["pad"], d["row"], d["inset"], d["hlRadius"], d["textX"], d["font"]) == (-15, 1, 5, 24, 5, 6, 16, 13)
    assert (d["sep"], d["sepLine"], d["sepInset"], d["keyC"], d["modsEnd"], d["modW"], d["gap"], d["radius"]) == (11, 5, 16, 23.7, 30.1, 13.75, 22.3, 12)
    assert m["lightGlyph"] == {"close": "#951d12", "min": "#b34d1f", "zoom": "#4d8625"}
    assert m["open"] == {"dur": 0.22, "scale0": 0.94}, "the window's open is APPROXIMATE (not measured): changing it is not a measurement"


@needs_node
def test_label_lights_menu_and_press_markup():
    r = _node("""
const d0 = M.dock({}), d1 = M.dock({label: 'mail', pressed: 'mail'});
const w0 = M.window({title: 'a', toolbar: false}), w1 = M.window({title: 'a', toolbar: false, lights: 'hover'});
const items = [{label: 'New Window', keys: '⌘N'}, {sep: true}, {label: 'Close Window', keys: '⇧⌘W'}, {label: 'Open Recent', sub: true}, {label: 'Print…', keys: '⌘P', disabled: true}];
const mb = M.menuBar({menus: ['File', 'Edit'], open: {title: 'File', items, highlight: 2}});
let err = ''; try { M.menuBar({menus: ['File'], open: {title: 'Nope', items}}); } catch (e) { err = String(e.message); }
const css = M.css(), o = [0, 0.08, 0.16, 5].map((t) => M.opening(t, 0));
console.log(JSON.stringify({labels: (d0.match(/mac-label/g) || []).length, on0: d0.includes('mac-label mac-on'), on1: (d1.match(/mac-label mac-on/g) || []).length,
  mailLabel: /mac-label mac-on[^>]*><span>Mail<\\/span>/.test(d1), pressed: d1.includes('mac-tile mac-pressed" data-app="mail"'),
  glyphs: (w0.match(/<svg/g) || []).length, lightsOn: w1.includes('mac-lights mac-on'), drop: (mb.match(/mac-drop/g) || []).length,
  rows: (mb.match(/class="mac-mi/g) || []).length, hl: /mac-mi mac-hl" data-i="2"/.test(mb), dis: mb.includes('mac-mi mac-dis'), err,
  hoverCss: css.includes('.mac-tile:hover+.mac-label') && css.includes('.mac-lights:hover svg') && css.includes('.mac-mi:not(.mac-dis):hover'),
  activeCss: css.includes('.mac-tile:active .mac-icon,.mac-pressed .mac-icon{filter:brightness(0.47)}'), o}));""")
    assert r["labels"] == 12 and not r["on0"] and r["on1"] == 1 and r["mailLabel"] and r["pressed"], r
    assert r["glyphs"] == 3 and r["lightsOn"], r
    assert r["drop"] == 1 and r["rows"] == 4 and r["hl"] and r["dis"] and "not a menu title" in r["err"], r
    assert r["hoverCss"] and r["activeCss"], "uikit's pointer (:hover / :active rewritten to its attributes) drives them"
    o = r["o"]
    assert o[0] == {"opacity": 0, "scale": 0.94} and o[-1] == {"opacity": 1, "scale": 1} and o[1]["opacity"] < o[2]["opacity"] < 1


@needs_chrome
def test_the_browser_lays_the_label_menu_and_glyphs_out_at_the_measured_numbers(tmp_path):
    shutil.copy(JS, tmp_path)
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<script src="macos.js"></script><script>
window.filmReady = (async () => {
  // as uikit does: its pointer sets data-hover / data-active and the screen's CSS is rewritten to them
  const st = document.createElement('style'); st.textContent = MacOS.css().replace(/:hover\\b/g, '[data-hover]').replace(/:active\\b/g, '[data-active]'); document.head.appendChild(st);
  const items = [{label: 'New Window', keys: '⌘N'}, {label: 'New Tab', keys: '⌘T'}, {label: 'Open…', keys: '⌘O'}, {sep: true},
    {label: 'Close Window', keys: '⇧⌘W'}, {label: 'Open Recent', sub: true}, {label: 'Print…', keys: '⌘P', disabled: true}];
  document.body.innerHTML = MacOS.desktop({size: [1512, 982], menu: {app: 'Notes', menus: ['File', 'Edit'], open: {title: 'File', items, highlight: 1}},
    dock: {label: 'mail', running: ['files']}, windows: [MacOS.window({x: 100, y: 100, w: 520, h: 372, title: 'Untitled', toolbar: false}),
    MacOS.window({x: 700, y: 100, w: 520, h: 372, title: 'Untitled', toolbar: false, lights: 'hover'})]});
  await document.fonts.ready;
  const R = (e) => e.getBoundingClientRect(), Q = (q) => document.querySelector(q), QA = (q) => [...document.querySelectorAll(q)];
  const vis = (e) => getComputedStyle(e).visibility, op = (e) => getComputedStyle(e).display;
  const tile = R(Q('.mac-tile[data-app=mail]')), pill = R(Q('.mac-label.mac-on span')), tail = R(Q('.mac-label.mac-on .mac-tail')), panel = R(Q('.mac-dock'));
  const labels = QA('.mac-label'), firstTile = Q('.mac-tile');
  const hidden0 = op(labels[0]);
  firstTile.setAttribute('data-hover', ''); const hovered = op(labels[0]); firstTile.removeAttribute('data-hover');
  firstTile.setAttribute('data-active', ''); const activeF = getComputedStyle(firstTile.querySelector('.mac-icon')).filter; firstTile.removeAttribute('data-active');
  const restF = getComputedStyle(firstTile.querySelector('.mac-icon')).filter;
  const ws = QA('.mac-window'), g0 = vis(ws[0].querySelector('.mac-tl svg')), g1 = vis(ws[1].querySelector('.mac-tl svg'));
  ws[0].querySelector('.mac-lights').setAttribute('data-hover', ''); const g0h = vis(ws[0].querySelector('.mac-tl svg'));
  const drop = R(Q('.mac-drop')), rows = QA('.mac-mi').map(R), sep = R(Q('.mac-msep')), bar = R(Q('.mac-menubar'));
  const title = QA('.mac-menus > span').find((e) => e.firstChild.textContent === 'File'), rg = document.createRange(); rg.selectNodeContents(title.firstChild);
  const hl = Q('.mac-mi.mac-hl');
  window.__r = {pillH: pill.height, pillCx: pill.left + pill.width / 2, tileCx: tile.left + tile.width / 2, tip: tail.bottom, panelTop: panel.top,
    tailTop: tail.top, pillBottom: pill.bottom, hidden0, hovered, onVis: op(Q('.mac-label.mac-on')),
    overlapOk: ['.mac-wall', '.mac-dock', '.mac-drop'].map((q) => Q(q).hasAttribute('data-overlap-ok')), activeF, restF, g0, g1, g0h,
    dropTop: drop.top, barBottom: bar.bottom, dropLeft: drop.left, titleLeft: rg.getBoundingClientRect().left, dropW: drop.width, dropH: drop.height,
    rowTop0: rows[0].top - drop.top, pitch: rows[1].top - rows[0].top, rowH: rows[0].height, inset: rows[0].left - drop.left, rightInset: drop.right - rows[0].right,
    sepH: sep.height, afterSep: rows[3].top - sep.bottom, hlBg: getComputedStyle(hl).backgroundColor, hlR: getComputedStyle(hl).borderRadius,
    textX: (() => { const r = document.createRange(); r.selectNodeContents(Q('.mac-mt')); return r.getBoundingClientRect().left - drop.left; })(),
    keyC: (() => { const k = R(QA('.mac-key')[0]); return drop.right - (k.left + k.width / 2); })(), dropR: getComputedStyle(Q('.mac-drop')).borderRadius};
  return 'ok'; })();
window.seek = () => {};</script></body></html>""")
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 1512, 982)
        try:
            r = p.ev("window.__r")
        finally:
            p.close()
    finally:
        srv.shutdown()
    near = lambda a, b, e=0.01: abs(a - b) < e  # noqa: E731
    # the label: a 26-pt capsule centred over its icon, the tail's tip 2 pt above the Dock's glass, hidden until hovered
    assert near(r["pillH"], 26) and near(r["pillCx"], r["tileCx"], 0.5) and near(r["tailTop"], r["pillBottom"], 0.6), r
    assert near(r["panelTop"] - r["tip"], 2 - (8 - 7.45), 0.05), r
    assert r["hidden0"] == "none" and r["hovered"] == "flex" and r["onVis"] == "flex", r
    # the ground, the Dock's glass and a dropped menu lie under / over other ink by construction: the screen lint skips them
    assert r["overlapOk"] == [True, True, True], r
    assert r["activeF"] == "brightness(0.47)" and r["restF"] == "none", r
    # the lights' glyphs: hidden, shown for lights: 'hover' and under the pointer
    assert (r["g0"], r["g1"], r["g0h"]) == ("hidden", "visible", "visible"), r
    # the dropped menu: under its title, the capture's geometry
    assert near(r["dropTop"], r["barBottom"] + 1) and near(r["dropLeft"], r["titleLeft"] - 15), r
    assert near(r["dropH"], 165) and abs(r["dropW"] - 182) <= 2, r          # AppKit's 182 x 165; Chrome's SF widths differ ~1 pt
    assert near(r["rowTop0"], 5) and near(r["pitch"], 24) and near(r["rowH"], 24) and near(r["inset"], 5) and near(r["rightInset"], 5), r
    assert near(r["sepH"], 11) and near(r["afterSep"], 0) and near(r["textX"], 16, 0.05) and near(r["keyC"], 23.7, 0.05), r
    assert r["hlBg"] == "rgb(52, 120, 246)" and r["hlR"] == "6px" and r["dropR"] == "12px", r


# ---- this Mac's own icons and wallpaper (scripts/macos_icons.py at film time), lookalikes only as a flagged fallback;
# the Liquid Glass of the Dock, its label and a dropped menu (fitted on the newsroom iMac image and a macOS 27 recording)

@needs_node
def test_without_this_macs_icons_the_lookalikes_are_flagged_never_silent():
    r = _node("""
const errs = []; console.error = (m) => errs.push(String(m));
const d = M.desktop({});
console.log(JSON.stringify({flag: d.includes('data-lookalike'), real: M.real, said: errs.some((e) => e.includes('LOOKALIKES')),
  glass: M.M.glass, cal: M.M.cal}));""")
    assert r["flag"] and r["real"] is False and r["said"], r
    g = r["glass"]
    assert (g["sat"], g["dock"]) == (1.3, 0.06) and "1.3px" in g["rim"], g
    assert r["cal"]["dow"]["y"] == 333 and r["cal"]["day"]["size"] == 529, r


@needs_chrome
def test_with_this_macs_icons_the_dock_is_macos_27s_default_in_liquid_glass(tmp_path):
    from PIL import Image
    shutil.copy(JS, tmp_path)
    d = tmp_path / "macos"
    d.mkdir()
    ids = ["finder", "apps", "safari", "calendar", "settings", "terminal", "downloads", "trash"]
    for k, i in enumerate(ids + ["calendar_face", "reminders"]):       # stand-in pictures (the test never ships Apple's)
        Image.new("RGBA", (64, 64), (40 * k % 255, 90, 160, 255)).save(d / (i + ".png"))
    Image.new("RGB", (400, 260), (30, 80, 140)).save(d / "wallpaper.jpg")
    apps = [{"id": i, "name": i.title(), "src": i + ".png", "dock": i not in ("terminal", "downloads", "trash")} for i in ids[:6]]
    apps += [{"id": i, "name": i.title(), "src": i + ".png", "end": True} for i in ("downloads", "trash")]
    (d / "macos.json").write_text(json.dumps({"apps": apps, "wallpaper": "wallpaper.jpg", "calendarFace": "calendar_face.png"}))
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<script src="macos.js"></script><script>
window.filmReady = (async () => {
  const ok = await MacOS.load('macos/');
  const st = document.createElement('style'); st.textContent = MacOS.css(); document.head.appendChild(st);
  const html = MacOS.desktop({dock: {add: ['terminal'], label: 'safari', date: {dow: 'Thu', day: 2}},
    menu: {menus: ['File'], open: {title: 'File', items: [{label: 'New'}]}}});
  document.body.innerHTML = html;
  await Promise.all([...document.images].map((i) => i.decode()));
  const bf = (q) => getComputedStyle(document.querySelector(q)).backdropFilter;
  window.__r = {ok, real: MacOS.real, flag: html.includes('data-lookalike'), order: [...document.querySelectorAll('.mac-tile')].map((e) => e.dataset.app),
    sepAfter: document.querySelector('.mac-sep').previousElementSibling.previousElementSibling.dataset.app,
    wall: document.querySelector('.mac-wall').tagName + ' ' + document.querySelector('.mac-wall').getAttribute('src'),
    cal: [...document.querySelectorAll('.mac-cal text')].map((t) => t.textContent),
    glass: [bf('.mac-dock'), bf('.mac-label.mac-on span'), bf('.mac-label.mac-on .mac-tail'), bf('.mac-drop')]};
  return 'ok'; })();
window.seek = () => {};</script></body></html>""")
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 1512, 982)
        try:
            r = p.ev("window.__r")
        finally:
            p.close()
    finally:
        srv.shutdown()
    assert r["ok"] and r["real"] and not r["flag"], r
    assert r["order"] == ["finder", "apps", "safari", "calendar", "settings", "terminal", "downloads", "trash"], r
    assert r["sepAfter"] == "terminal" and r["wall"] == "IMG macos/wallpaper.jpg", r
    assert r["cal"] == ["Thu", "2"], "the Calendar tile shows the film's own day and date, as the Dock draws it"
    assert r["glass"] == ["blur(6px) saturate(1.3)"] * 4, r


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("swift"), reason="reads this Mac's own icons (macOS + swift)")
def test_macos_icons_reads_this_macs_icons_and_wallpaper_into_an_ignored_folder(tmp_path):
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "macos_icons.py"), str(tmp_path)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    m = json.loads((tmp_path / "macos" / "macos.json").read_text())
    ids = [a["id"] for a in m["apps"]]
    assert ids[0] == "finder" and ids[-2:] == ["downloads", "trash"] and "terminal" in ids, ids
    assert [a["id"] for a in m["apps"] if a.get("dock")][:3] == ["finder", "apps", "safari"], "the default Dock's order"
    assert all((tmp_path / "macos" / a["src"]).is_file() for a in m["apps"]) and m["calendarFace"] and m["wallpaper"], m
    ign = subprocess.run(["git", "-C", ROOT, "check-ignore", "-q", "assets/html/examples/uikit_site/macos/finder.png"])
    assert ign.returncode == 0, "the extracted artwork is git-ignored wherever a film puts it"


def test_a_page_that_loads_the_macs_real_assets_gets_them_before_any_tool_opens_it(tmp_path, monkeypatch):
    # the user (2026-12-03): realism is made on the user's own Mac by default, never the committed lookalike; a film
    # whose author forgot to run the extractors must still render the real icons, wallpaper and pointers
    (tmp_path / "film.html").write_text("<script>await MacOS.load('macos/'); const c = await UIKit.cursors('ui/cursors/');</script>")
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "page.html").write_text("<script>await MacOS.load()</script>")   # default dir: macos/
    calls = []

    class R:
        returncode, stdout, stderr = 0, "written", ""

    monkeypatch.setattr(_fp.sys, "platform", "darwin")
    monkeypatch.setattr(_fp.subprocess, "run", lambda cmd, **k: calls.append((os.path.basename(cmd[1]), cmd[2])) or R())
    got = _fp.ensure_mac_assets(str(tmp_path))
    assert sorted(calls) == sorted([("macos_icons.py", str(tmp_path)), ("macos_cursors.py", str(tmp_path / "ui")),
                                    ("macos_icons.py", str(tmp_path / "ui"))]), calls
    assert len(got) == 3
    # already there: nothing runs again
    for d in (tmp_path / "macos", tmp_path / "ui" / "macos"):
        d.mkdir()
        (d / "macos.json").write_text("{}")
    (tmp_path / "ui" / "cursors").mkdir()
    (tmp_path / "ui" / "cursors" / "cursors.json").write_text("{}")
    calls.clear()
    assert _fp.ensure_mac_assets(str(tmp_path)) == [] and calls == []


def test_off_a_mac_the_missing_real_assets_are_said_loudly_not_faked_quietly(tmp_path, monkeypatch, capsys):
    (tmp_path / "film.html").write_text("<script>await MacOS.load('macos/')</script>")
    monkeypatch.setattr(_fp.sys, "platform", "linux")
    monkeypatch.setattr(_fp.subprocess, "run", lambda *a, **k: pytest.fail("no extractor off a Mac"))
    assert _fp.ensure_mac_assets(str(tmp_path)) == []
    assert "LOOKALIKES" in capsys.readouterr().err
