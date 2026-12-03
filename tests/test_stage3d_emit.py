"""Stage3D.emit (assets/html/stage3d/emit.js): a swarm is a pure function of t (two fresh pages agree, also after
another frame), a composed constellation keeps every card inside the title-safe area and off the hero's silhouette
(also while it floats), a converge lands every item exactly on its target, screen elements are cut at their exact
rects and corners, and the examples' end states are the ones the toolbox shows."""
import io
import os
import re
import shutil
import sys

import pytest
from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "assets", "html")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")


def _page(page):
    port, srv = _fp.serve(HTML)
    return srv, _fp.FilmPage(port, page, 1920, 1080)


def _png(p, t):
    p.seek(t)
    d = p.cmd("Page.captureScreenshot", {"format": "png"}, p.sid)["result"]["data"]
    import base64
    return Image.open(io.BytesIO(base64.b64decode(d))).convert("RGB")


def _differs(a, b):
    d = ImageChops.difference(a, b).convert("L")
    return sum(1 for v in d.tobytes() if v > 8)


POSES = "JSON.stringify(window.__emit.sw.at(%r).map(s => [s.pos.toArray(), s.quat.toArray(), s.scale, s.on]))"


@chrome
@pytest.mark.parametrize("page,t,other", [("examples/emit_chat.html", 2.0, 5.4), ("examples/emit_converge.html", 1.9, 4.8)])
def test_a_swarm_frame_is_the_same_in_fresh_pages_and_after_another_frame(page, t, other):
    srv1, a = _page(page)
    srv2, b = _page(page)
    try:
        pa = a.ev(POSES % t)
        fa = _png(a, t)
        _png(b, other)                      # b draws another moment first
        fb = _png(b, t)
        pb = b.ev(POSES % t)
        assert pa == pb, "the swarm's poses at %s s differ between two pages" % t
        assert _differs(fa, fb) <= 0.0002 * 1920 * 1080, "the frame at %s s differs after drawing %s s first" % (t, other)
    finally:
        a.close(); b.close(); srv1.shutdown(); srv2.shutdown()


@chrome
def test_the_chat_constellation_stays_inside_the_safe_area_off_the_phone_and_apart_while_it_floats():
    srv, p = _page("examples/emit_chat.html")
    try:
        res = p.ev("""(() => { const {sw, cards, lay, END} = window.__emit, st = Stage3D.stages[0], S = Stage3D.emit, out = [];
          const ph = st.scene.children.find(o => o.userData && o.userData.device === 'phone'), box = S.frameBox(st, ph, END);
          const last = Math.max(...sw.starts.map((s, i) => s + sw.durs[i]));
          for (let t = last; t <= 6.5; t += 0.25) { sw.apply(t);
            out.push({t, rects: S.rects(st, cards, END), owner: cards.map((c, i) => i)}); }
          return {box, out, n: cards.length, last}; })()""")
        assert res["n"] == 8 and res["last"] < 4.0, res["last"]
        bx = res["box"]
        for f in res["out"]:
            R = f["rects"]
            for k, r in enumerate(R):
                assert r["x0"] >= 96 - 1 and r["y0"] >= 54 - 1 and r["x1"] <= 1824 + 1 and r["y1"] <= 1026 + 1, \
                    "card %d leaves the title-safe area at %.2f s: %s" % (k, f["t"], r)
                assert r["x1"] < bx["x0"] or r["x0"] > bx["x1"] or r["y1"] < bx["y0"] or r["y0"] > bx["y1"], \
                    "card %d covers the phone at %.2f s" % (k, f["t"])
            for i in range(len(R)):
                for j in range(i + 1, len(R)):
                    if f["owner"][i] == f["owner"][j]:
                        continue            # a bubble and its own avatar
                    a, b = R[i], R[j]
                    assert a["x1"] + 8 < b["x0"] or b["x1"] + 8 < a["x0"] or a["y1"] + 8 < b["y0"] or b["y1"] + 8 < a["y0"], \
                        "cards %d and %d touch at %.2f s" % (i, j, f["t"])
    finally:
        p.close(); srv.shutdown()


@chrome
def test_each_bubble_leaves_from_exactly_where_the_screen_showed_it():
    srv, p = _page("examples/emit_chat.html")
    try:
        err = p.ev("""(async () => { const {sw, cards} = window.__emit, st = Stage3D.stages[0], S = Stage3D.emit;
          const ph = st.scene.children.find(o => o.userData && o.userData.device === 'phone'); let worst = 0;
          const idx = ORDER.slice().sort((a, b) => a - b);
          for (let k = 0; k < cards.length; k++) { const c = cards[k], i = idx[k], s = sw.at(sw.starts[k])[k];
            // the bubble on the screen as the screen shows it the moment before it leaves
            const sel = MSGS[i][0] !== 'me' ? ['[data-b="' + i + '"]', '[data-a="' + i + '"]'] : '[data-b="' + i + '"]';
            const r = (await S.elements({html: app(state(sw.starts[k] - 1e-4, heights)), css: CSS, size: SIZE}, [sel], {scale: 1}))[0].rect;
            const sp = st.screenPoint(ph, r.x + r.w / 2, r.y + r.h / 2);
            const want = sp.pos.clone().addScaledVector(sp.normal, c.userData.depth / 2 + 0.0005);
            worst = Math.max(worst, s.pos.distanceTo(want) / sp.px, s.on ? 0 : 1e9); }
          return worst; })()""", True)
        assert err < 0.01, "a bubble starts %.3f layout px away from its place on the screen" % err
    finally:
        p.close(); srv.shutdown()


@chrome
def test_a_converge_lands_every_item_exactly_on_its_target_and_the_targets_fill_the_glyphs():
    srv, p = _page("examples/emit_converge.html")
    try:
        res = p.ev("""(() => { const {sw, mesh} = window.__emit, S = Stage3D.emit; const st = Stage3D.stages[0];
          const tgt = window.__emit.targets; let worst = 0;
          for (let i = 0; i < sw.n; i++) { const s = sw.at(sw.starts[i] + sw.durs[i])[i]; worst = Math.max(worst, s.pos.distanceTo(tgt[i].pos)); }
          const t0 = performance.now(); for (let k = 0; k < 10; k++) sw.apply(3 + k * 0.1); const ms = (performance.now() - t0) / 10;
          const end = Math.max(...sw.starts.map((s, i) => s + sw.durs[i]));
          return {worst, n: sw.n, count: mesh.count, ms, end}; })()""")
        assert res["n"] == 3000 and res["count"] == 3000
        assert res["worst"] < 1e-6, "an item lands %.2e from its target" % res["worst"]
        assert res["end"] < 4.5, res["end"]
        assert res["ms"] < 40, "posing 3,000 items took %.1f ms a frame" % res["ms"]
    finally:
        p.close(); srv.shutdown()


def _run(tmp_path, body):
    shutil.copy(os.path.join(HTML, "stage3d.js"), tmp_path)
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#000">
<canvas id="c" width="960" height="540"></canvas><script src="stage3d.js"></script><script>
window.filmReady = (async () => { %s })().then((r) => { window.__res = r; return 'ok'; }, (e) => { window.__res = 'ERR ' + e.message; return 'ok'; });
window.seek = () => {};
</script></body></html>""" % body)
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", 960, 540)
        try:
            return p.ev("window.__res")
        finally:
            p.close()
    finally:
        srv.shutdown()


@chrome
def test_elements_are_cut_at_their_exact_rect_and_four_corners(tmp_path):
    res = _run(tmp_path, """
      const css = '.b{position:absolute;left:40px;top:30px;width:120px;height:44px;background:#2C6BED;border-radius:18px 4px 18px 18px}';
      const [e] = await Stage3D.emit.elements({html: '<div class="b" data-x></div><div style="position:absolute;left:0;top:0;width:30px;height:30px;background:red"></div>',
        css, size: [200, 100]}, ['[data-x]'], {scale: 4});
      const g = e.canvas.getContext('2d'), a = (x, y) => g.getImageData(x, y, 1, 1).data[3];
      return {rect: e.rect, radii: e.radii, bg: e.bg, w: e.canvas.width, h: e.canvas.height,
              tl: a(6, 6), tr: a(e.canvas.width - 7, 6), mid: a(240, 88)};""")
    assert isinstance(res, dict), res
    assert res["rect"] == {"x": 40, "y": 30, "w": 120, "h": 44}
    assert res["radii"] == [18, 4, 18, 18]
    assert (res["w"], res["h"]) == (480, 176)
    assert res["tl"] == 0, "the 18 px corner is cut away"
    assert res["tr"] > 200, "the 4 px corner keeps its pixels"
    assert res["mid"] == 255 and res["bg"] == "rgb(44,107,237)", res["bg"]


@chrome
def test_compose_keeps_items_in_the_safe_area_off_keepouts_apart_and_refuses_what_cannot_fit(tmp_path):
    res = _run(tmp_path, """
      const S = Stage3D.emit, items = [];
      for (let i = 0; i < 14; i++) items.push({w: 160 + (i * 37) % 120, h: 60 + (i * 13) % 40, weight: ((i * 7) % 10) / 10});
      const keepOut = [{x0: 300, y0: 200, x1: 700, y1: 900}];
      const rs = S.compose(items, {keepOut, gap: 24});
      let err = null; try { S.compose([{w: 1900, h: 100, weight: 1}], {}); } catch (e) { err = e.message; }
      const again = JSON.stringify(S.compose(items, {keepOut, gap: 24})) === JSON.stringify(rs);
      return {rs, keepOut, err, again};""")
    assert isinstance(res, dict), res
    rs, k = res["rs"], res["keepOut"][0]
    for r in rs:
        assert r["x"] >= 96 and r["y"] >= 54 and r["x"] + r["w"] <= 1824 and r["y"] + r["h"] <= 1026, r
        assert r["x"] + r["w"] + 24 <= k["x0"] or r["x"] >= k["x1"] + 24 or r["y"] + r["h"] + 24 <= k["y0"] or r["y"] >= k["y1"] + 24, r
    for i in range(len(rs)):
        for j in range(i + 1, len(rs)):
            a, b = rs[i], rs[j]
            assert a["x"] + a["w"] + 24 <= b["x"] or b["x"] + b["w"] + 24 <= a["x"] or a["y"] + a["h"] + 24 <= b["y"] \
                or b["y"] + b["h"] + 24 <= a["y"], (a, b)
    assert res["err"] and "does not fit" in res["err"]
    assert res["again"], "compose is not deterministic"


@chrome
def test_shape_samples_exactly_n_points_inside_the_shape_without_clumps(tmp_path):
    res = _run(tmp_path, """
      const c = document.createElement('canvas'); c.width = 400; c.height = 200; const g = c.getContext('2d');
      g.fillStyle = '#000'; g.fillRect(0, 0, 200, 200);                       // the left half only
      const pts = Stage3D.emit.shape(c, 500, {width: 4, center: [0, 0, 0]});
      let minD = Infinity; for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++) minD = Math.min(minD, pts[i].pos.distanceTo(pts[j].pos));
      return {n: pts.length, xs: [Math.min(...pts.map(p => p.pos.x)), Math.max(...pts.map(p => p.pos.x))],
              ys: [Math.min(...pts.map(p => p.pos.y)), Math.max(...pts.map(p => p.pos.y))], minD};""")
    assert res["n"] == 500
    assert res["xs"][0] >= -2 and res["xs"][1] <= 0.01, res["xs"]      # inside the filled half (x -2 .. 0)
    assert res["ys"][0] >= -1 and res["ys"][1] <= 1
    assert res["minD"] > 0.03, "two points nearly on top of each other: %s" % res["minD"]   # cell ~0.089, >= 0.4 cell


def test_emit_never_draws_on_math_random_and_is_exported():
    s = open(os.path.join(HTML, "stage3d", "emit.js")).read()
    assert not re.search(r"Math\.random\s*\(", s)
    assert "import * as emit from './emit.js'" in open(os.path.join(HTML, "stage3d", "src.js")).read()


def test_the_toolbox_shows_each_example_strip():
    doc = open(os.path.join(ROOT, "references", "director-toolbox.md")).read()
    for name in ("emit_chat", "emit_converge"):
        assert "examples/%s.html" % name in doc
        jpg = os.path.join(HTML, "examples", name + "_strip.jpg")
        assert "examples/%s_strip.jpg" % name in doc and 5000 < os.path.getsize(jpg) <= 300 * 1024, name


READ_PX = 32     # promo-shotcraft 9: words meant to be read are >= ~32 px at 1080p; the rest is texture


@chrome
def test_every_card_is_read_or_texture_nothing_in_between():
    srv, p = _page("examples/emit_chat.html")
    try:
        res = p.ev("""(() => { const {sw, cards, END} = window.__emit, st = Stage3D.stages[0], S = Stage3D.emit;
          sw.apply(6.3); const R = S.rects(st, cards, END);
          return cards.map((c, i) => ({name: c.name, text: c.userData.text * (R[i].y1 - R[i].y0) / c.userData.size[1], dim: c.userData.dim})); })()""")
        read = [c for c in res if c["text"] >= READ_PX]
        assert len(read) >= 3, res
        for c in res:
            if c["text"] >= READ_PX:
                assert c["dim"] in (None, 1), c
            else:
                assert c["text"] <= 0.62 * READ_PX and c["dim"] <= 0.8, "%s: %.1f px words, neither read nor texture" % (c["name"], c["text"])
    finally:
        p.close(); srv.shutdown()


def _overlap(a, b):
    return max(0, min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])) * max(0, min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]))


@chrome
def test_no_card_passes_behind_another_in_flight():
    srv, p = _page("examples/emit_chat.html")
    try:
        res = p.ev("""(() => { const {sw, cards, path} = window.__emit, st = Stage3D.stages[0], S = Stage3D.emit, out = [];
          const last = Math.max(...sw.starts.map((s, i) => s + sw.durs[i]));
          for (let t = Math.min(...sw.starts); t <= last + 0.05; t += 1 / 30) { const s = sw.apply(t);
            const on = cards.map((c, i) => i).filter(i => s[i].on);
            out.push({t, on, u: on.map(i => s[i].u), r: S.rects(st, on.map(i => cards[i]), path(t))}); }
          return out; })()""")
        for f in res:
            for a in range(len(f["on"])):
                for b in range(a + 1, len(f["on"])):
                    ov = _overlap(f["r"][a], f["r"][b])
                    assert ov <= 1, "cards %d and %d overlap by %.0f px2 at %.3f s (u %.2f, %.2f)" % (
                        f["on"][a], f["on"][b], ov, f["t"], f["u"][a], f["u"][b])
    finally:
        p.close(); srv.shutdown()


@chrome
def test_the_constellation_has_no_orphan_every_card_has_two_near_neighbours():
    srv, p = _page("examples/emit_chat.html")
    try:
        R = p.ev("window.__emit.lay.rects")
        edge = lambda a, b: ((max(0, a["x"] - b["x"] - b["w"], b["x"] - a["x"] - a["w"]) ** 2
                              + max(0, a["y"] - b["y"] - b["h"], b["y"] - a["y"] - a["h"]) ** 2) ** 0.5)
        for i, a in enumerate(R):
            near = sum(1 for j, b in enumerate(R) if j != i and edge(a, b) <= 132)
            assert near >= 2, "card %d has %d neighbour(s) within 132 px: an orphan at the cluster's edge" % (i, near)
    finally:
        p.close(); srv.shutdown()


@chrome
def test_the_converged_number_settles_crisp_aligned_pills_filling_the_glyphs_without_holes():
    srv, p = _page("examples/emit_converge.html")
    try:
        res = p.ev("""(() => { const {sw, mesh, shape} = window.__emit, T = Stage3D.THREE; sw.apply(5.4);
          const M = new T.Matrix4(), q = new T.Quaternion(), P = new T.Vector3(), S = new T.Vector3(); let q0 = null, dq = 0;
          for (let i = 0; i < mesh.count; i++) { mesh.getMatrixAt(i, M); M.decompose(P, q, S); if (!q0) q0 = q.clone(); dq = Math.max(dq, 1 - Math.abs(q.dot(q0))); }
          // every pixel of the glyphs within reach of a pill: no hole, and the outline is lined, not frayed
          const m = shape.mask, g = m.canvas.getContext('2d').getImageData(0, 0, m.canvas.width, m.canvas.height).data, pts = shape.map(e => e.uv);
          let worst = 0;
          for (let y = 0; y < m.canvas.height; y += 3) for (let x = 0; x < m.canvas.width; x += 3) { if (g[(y * m.canvas.width + x) * 4 + 3] < 128) continue;
            let best = Infinity; for (const [u, v] of pts) { const d = Math.max(Math.abs(u - x) / m.pitch[0], Math.abs(v - y) / m.pitch[1]); if (d < best) best = d; }
            worst = Math.max(worst, best); }
          return {dq, worst, n: shape.length}; })()""")
        assert res["n"] == 3000
        assert res["dq"] < 1e-6, "the settled pills are not aligned (quaternion spread %.2e)" % res["dq"]
        assert res["worst"] <= 1.0, "a pixel of the glyph lies %.2f pitches from the nearest pill: a hole" % res["worst"]
    finally:
        p.close(); srv.shutdown()


@chrome
def test_emitted_cards_are_seen_by_the_stage_checks():
    srv, p = _page("examples/emit_chat.html")
    try:
        res = p.ev("""(() => { const {sw, path} = window.__emit, st = Stage3D.stages[0], out = {};
          for (const t of [1.0, 1.5, 2.2, 3.0, 6.3]) { sw.apply(t); st.render(path(t)); out[t] = st.contacts(); }
          return {contacts: out, pics: st.pictures().map(p => p.name)}; })()""")
        assert sum(1 for n in res["pics"] if n.startswith("bubble")) == 8, res["pics"]
        for t, c in res["contacts"].items():
            assert c == [], "contacts at %s s: %s" % (t, c)
    finally:
        p.close(); srv.shutdown()
