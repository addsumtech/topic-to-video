"""stage3d screen <-> world transitions (assets/html/stage3d/portal.js): the dive hands the device's picture to the live
page with no visible seam, an emerged card keeps the element's exact pixels and the element is never shown twice, a
character inside the screen stays a lit 3D body, the reveal lands the frame exactly in its slot, and the demo's frames
are the same in two fresh pages drawn in opposite orders (probe_creative B, 2026-12-03, did all of this by hand: a
flat 2D twin at the glass, drawn rings for the portal)."""
import os
import shutil
import sys

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")

# a 1512 x 982 page (the laptop's layout): a heading, a striped band and a red chip at a fractional rect
PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#202020}
#film{position:absolute;left:0;top:0;width:960px;height:540px;background:#202020} canvas{position:absolute;left:0;top:0;width:960px;height:540px}
#outer{position:absolute;left:0;top:0;width:1512px;height:982px;background:#d0d8e0;visibility:hidden}
#slot{position:absolute;left:400px;top:300px;width:640px;height:360px;background:#000}</style></head><body>
<div id="outer"><div id="slot"></div></div><div id="film"><canvas id="c" width="960" height="540"></canvas></div>
<script src="stage3d.js"></script><script>
const CSS = '.site{width:1512px;height:982px;position:relative;background:#f3f1ec;font:22px Helvetica,Arial,sans-serif;color:#222}'
  + '.h{position:absolute;left:120px;top:90px;font-size:64px;font-weight:700}'
  + '.band{position:absolute;left:0;top:700px;width:1512px;height:200px;background:repeating-linear-gradient(90deg,#2b6cb0 0 24px,#f6e05e 24px 48px)}'
  + '#chip{position:absolute;left:300.4px;top:400.6px;width:260px;height:180px;border-radius:18px;background:#e0402a;color:#fff;'
  + 'font-size:30px;padding:22px;box-sizing:border-box;border:2px solid #7a1d10}';
const HTML = '<div class="site"><div class="h">Portal page, real type</div><div class="band"></div><div id="chip">Chip 42</div></div>';
let st, lp, P, cam, card, bot, back, wide;
window.filmReady = (async () => {
  const fog = /fog/.test(location.search) ? {color: '#202020', near: 1.2, far: 5} : null;
  st = Stage3D.create({canvas: document.getElementById('c'), background: '#202020', transparent: true, fog});
  st.studio(); st.floor({color: '#303030'});
  const scr = document.createElement('canvas'); scr.width = 3024; scr.height = 1964;
  lp = st.laptop(scr, {width: 3.13, open: 1.9});
  bot = st.inflate('placeholder_character.png', {width: 0.6, front: 0.42, back: 0.34, name: 'bot'});
  await st.ready();
  P = await Stage3D.portal(st, lp, {html: HTML, css: CSS, size: [1512, 982]});
  wide = {pos: [0.6, 1.7, 4.4], look: [0, 1.0, -0.3], fov: 30};
  cam = P.track([{t: 0, pose: wide}, {t: 1, region: {x: 200, y: 150, w: 1000, h: 562.5}}, {t: 2, region: {x: 250, y: 200, w: 900, h: 506.25}}, {t: 3, pose: wide}]);
  // out, the chip hangs in front of the display, where a camera inside the page sees it
  card = await P.emerge('#chip', {leave: 0.5, land: 2.5, lift: 0.4, scale: 2, path: () => {
    const c = st.screenPoint(lp, 640, 420), p = c.pos.clone().addScaledVector(c.normal, 0.35);
    return {pos: [p.x, p.y, p.z], quat: new st.THREE.Quaternion().setFromRotationMatrix(new st.THREE.Matrix4().makeBasis(c.right, c.up, c.normal))}; }});
  P.cross(bot); bot.visible = false;
  back = Stage3D.reveal(document.getElementById('film'), document.getElementById('outer'), {size: [960, 540],
    slot: {x: 400, y: 300, w: 640, h: 360, radius: 8}, view: {x: 0, y: 0, w: 1512, h: 850.5}});
  return 'ok';
})().catch((e) => 'ERR ' + (e && e.stack || e));
window.seek = (t) => P.render(t, cam(t));
</script></body></html>"""


class _Page:
    def __init__(self, tmp_path, page=PAGE, name="p.html", root=None, W=960, H=540, query=""):
        if root is None:
            shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
            shutil.copy(os.path.join(ROOT, "assets", "html", "examples", "portal", "placeholder_character.png"), tmp_path)
            (tmp_path / name).write_text(page)
            root = str(tmp_path)
        self.port, self.srv = _fp.serve(root)
        try:
            self.p = _fp.FilmPage(self.port, name + query, W, H)
        except Exception:
            self.srv.shutdown()
            raise

    def ev(self, js):
        return self.p.ev("(async () => { %s })()" % js, True)

    def shot(self, path):
        self.p.shot(str(path), "png")
        return np.asarray(Image.open(path).convert("RGB")).astype(int)

    def close(self):
        self.p.close()
        self.srv.shutdown()


@pytest.fixture
def page(tmp_path):
    pg = _Page(tmp_path)
    yield pg
    pg.close()


@chrome
def test_the_emerged_card_is_the_elements_own_pixels(page):
    res = page.ev("""
      await P.render(0.2, cam(0.2));                                   // before it leaves: the element is in the page
      const scr = lp.userData.canvas, r = card.rect, pic = card.picture;
      const a = scr.getContext('2d').getImageData(r.x * 2, r.y * 2, r.w * 2, r.h * 2).data;
      const b = pic.getContext('2d').getImageData(0, 0, pic.width, pic.height).data;
      let n = 0, worst = 0, clear = 0;
      for (let i = 0; i < b.length; i += 4) {
        if (b[i + 3] === 0) { clear++; continue; }
        if (b[i + 3] < 255) continue;
        n++; worst = Math.max(worst, Math.abs(a[i] - b[i]), Math.abs(a[i + 1] - b[i + 1]), Math.abs(a[i + 2] - b[i + 2]));
      }
      // in its slot at the moment it leaves, the card stands where the element was
      await P.render(0.5, cam(0.5));
      const c = st.toScreen(card.card.position), e = st.toScreen(st.screenPoint(lp, r.x + r.w / 2, r.y + r.h / 2).pos);
      return {n, worst, clear, size: [pic.width, pic.height], rect: r, off: Math.hypot(c[0] - e[0], c[1] - e[1]), visible: card.card.visible};""")
    assert res["rect"] == {"x": 300, "y": 400, "w": 261, "h": 181}, res["rect"]     # the fractional rect, whole layout px
    assert res["size"] == [522, 362]
    assert res["n"] > 0.9 * 522 * 362, "the picture is the element: opaque almost everywhere"
    assert res["worst"] <= 1, "the card's pixels differ from the element's in the page by %d" % res["worst"]
    assert res["clear"] > 0, "outside the element's rounded corners the picture is clear (nothing of the page behind it)"
    assert res["visible"] and res["off"] < 1.0, res


@chrome
def test_the_element_is_never_shown_twice(page):
    res = page.ev("""
      const out = [], el = P.layer.shadowRoot.querySelector('#chip');
      for (let f = 0; f <= 96; f++) {
        const t = f / 30, pose = cam(t);
        await P.render(t, pose);
        const inPage = pose.inside ? getComputedStyle(el).visibility === 'visible'
          : (() => { const d = lp.userData.canvas.getContext('2d').getImageData(861, 981, 1, 1).data; return d[0] > 180 && d[1] < 110; })();
        out.push([t, inPage, card.card.visible, !!pose.inside]);
      }
      return out;""")
    both = [r for r in res if r[1] and r[2]]
    none = [r for r in res if not r[1] and not r[2]]
    assert not both, "shown twice (page and card) at %s" % both[:3]
    assert not none, "shown nowhere at %s" % none[:3]
    assert any(r[3] and r[2] for r in res) and any(not r[3] and r[2] for r in res) and any(r[1] for r in res)


@chrome
def test_the_dive_hands_the_picture_to_the_live_page_without_a_seam(page, tmp_path):
    page.ev("await P.render(1, cam(1)); return 0;")
    a = page.shot(tmp_path / "layer.png")
    on = page.ev("return P.layer.style.visibility;")
    page.ev("await P.render(1, {...cam(1), inside: false}); return 0;")            # the same pose, drawn by the stage
    b = page.shot(tmp_path / "stage.png")
    off = page.ev("return [P.layer.style.visibility, lp.userData.displayMesh.material.color.r, lp.userData.glass.reflectivity];")
    page.ev("await P.render(0, cam(0)); return 0;")
    far = page.ev("return [lp.userData.displayMesh.material.color.r, lp.userData.glass.reflectivity];")
    assert on == "visible" and off[0] == "hidden"
    assert off[1] == 1 and off[2] == 0, "at the hand-off the display is at full brightness and the glass reflects nothing"
    assert abs(far[0] - 0.95) < 1e-6 and far[1] > 0, "away from it the device is as it was"
    d = np.abs(a - b).max(2)
    assert d.mean() < 2.0 and np.percentile(d, 99) < 40, "the hand-off jumps: mean %.2f, p99 %.1f" % (d.mean(), np.percentile(d, 99))
    # the region fills the frame (layout x 200..1200 -> 0..960): the chip's slot (layout 300..560 x 400..580, frame
    # 96..346 x 240..413) shows the page's ground, the chip being out as a card
    assert np.abs(a[330, 220] - [243, 241, 236]).max() <= 3, a[330, 220]


@chrome
def test_a_character_inside_the_screen_is_still_a_lit_body(page, tmp_path):
    res = page.ev("""
      const pose = {pos: [0, 1.15, 2.6], look: [0, 1.05, -0.2], fov: 30};
      const q = P.inside(bot, 700, 520, {height: 220});
      bot.visible = true; bot.position.copy(q.pos); bot.quaternion.copy(q.quat); bot.scale.setScalar(q.scale);
      await P.render(0.1, pose);
      let clipped = false; bot.traverse((m) => { if (m.isMesh && m.material.clippingPlanes && m.material.clippingPlanes.length === 1) clipped = true; });
      const n = st.screenPoint(lp, 0, 0).normal, d = bot.position.clone().sub(st.screenPoint(lp, 700, 520).pos).dot(n);
      return {clipped, behind: d < 0, at: st.toScreen(st.screenPoint(lp, 700, 430).pos)};""")
    assert res["clipped"] and res["behind"], res
    im = page.shot(tmp_path / "inside.png")
    x, y = int(res["at"][0]), int(res["at"][1])
    box = im[y - 40:y + 40, x - 40:x + 40]
    orange = box[(box[..., 0] > 150) & (box[..., 0] - box[..., 2] > 60)]
    assert len(orange) > 0.4 * 80 * 80, "the body is drawn inside the screen (%d orange px)" % len(orange)
    lum = orange @ np.array([0.2126, 0.7152, 0.0722])
    assert lum.std() > 6, "the body inside is shaded by the light, not a flat fill (luminance std %.1f)" % lum.std()
    page.ev("bot.visible = false; await P.render(0.1, {pos: [0, 1.15, 2.6], look: [0, 1.05, -0.2], fov: 30}); return 0;")
    empty = page.shot(tmp_path / "empty.png")[y - 40:y + 40, x - 40:x + 40]
    assert ((empty[..., 0] > 150) & (empty[..., 0] - empty[..., 2] > 60)).mean() < 0.02


@chrome
def test_the_reveal_lands_the_frame_in_its_slot(page):
    res = page.ev("""
      const f = document.getElementById('film'), s = document.getElementById('slot'), o = document.getElementById('outer');
      back(0); const r0 = f.getBoundingClientRect(), v0 = o.style.visibility;
      back(1); const r1 = f.getBoundingClientRect(), sl = s.getBoundingClientRect();
      back(0.5); const r5 = f.getBoundingClientRect();
      return {r0: [r0.left, r0.top, r0.width], v0, r1: [r1.left, r1.top, r1.width, r1.height], sl: [sl.left, sl.top, sl.width, sl.height], r5: [r5.width]};""")
    assert res["r0"] == [0, 0, 960] and res["v0"] == "hidden"
    assert max(abs(a - b) for a, b in zip(res["r1"], res["sl"])) < 0.5, res
    k = 640 * 960 / 1512 / 960                                  # the slot's share of the frame at the end
    assert abs(res["r5"][0] / 960 - k ** 0.5) < 0.01, "the zoom is geometric: halfway is the square root"


@chrome
def test_a_dive_region_must_fill_the_frame(page):
    res = page.ev("""
      const err = (k) => { try { P.track(k); return ''; } catch (e) { return e.message; } };
      return [err([{t: 0, pose: wide}, {t: 1, region: {x: 0, y: 0, w: 1000, h: 700}}]),
              err([{t: 0, pose: wide}, {t: 1, region: {x: 900, y: 0, w: 1000, h: 562.5}}])];""")
    assert "aspect" in res[0] and "runs off" in res[1], res


@chrome
def test_the_demo_frames_are_the_same_in_two_fresh_pages_drawn_in_opposite_orders(tmp_path):
    times = [1.0, 3.0, 6.2, 9.05, 9.3, 11.0]
    shots = {}
    for k, order in (("a", times), ("b", [0.5] + times[::-1])):
        pg = _Page(tmp_path, root=os.path.join(ROOT, "assets", "html"), name="examples/portal_demo.html", W=1920, H=1080)
        try:
            for t in order:
                pg.p.seek(t)
                if t in times:
                    shots[(k, t)] = pg.shot(tmp_path / ("%s_%s.png" % (k, t)))
        finally:
            pg.close()
    for t in times:
        d = np.abs(shots[("a", t)] - shots[("b", t)]).max(2)
        assert (d > 8).mean() < 1e-4, "the frame at %.2f s depends on the page or the frames before it (%.4f%% of px)" % (t, 100 * (d > 8).mean())


def test_the_portal_never_draws_on_math_random():
    import re
    s = open(os.path.join(ROOT, "assets", "html", "stage3d", "portal.js")).read()
    assert not re.search(r"Math\.random\s*\(", s)


@chrome
def test_the_glass_at_rest_is_the_display_itself(page, tmp_path):
    """The glass moment swaps the display's material; at rest it must draw the same picture, or the moment begins and
    ends with a pop (a comment once swallowed its tint: the page jumped 4-5 levels brighter for the whole moment)."""
    pose = "{pos: [0.4, 1.3, 2.8], look: [0, 1.05, -0.2], fov: 30}"
    page.ev("await P.render(5, %s); return 0;" % pose)
    a = page.shot(tmp_path / "plain.png")
    kind = page.ev("P.ripple(5.0, 700, 400, {amp: 0}); await P.render(5.5, %s); return lp.userData.displayMesh.material.type;" % pose)
    b = page.shot(tmp_path / "glass.png")
    assert kind == "ShaderMaterial"
    d = np.abs(a - b).max(2)
    assert d.mean() < 0.3 and (d > 2).mean() < 0.001, "the glass at rest differs from the display: mean %.2f" % d.mean()


@chrome
def test_a_dive_runs_one_way_no_overshoot(page):
    """Into the page, across it, back out: the zoom grows on the way in, moves straight from one region's to the next
    inside, and shrinks on the way out — never past a key and back (the demo dived past its region and pulled back,
    a little rewind before the pull-out)."""
    res = page.ev("""
      const tr = P.track([{t: 0, pose: {pos: [0.6, 1.7, 6.5], look: [0, 1.0, -0.3], fov: 30}},
                          {t: 1, region: {x: 200, y: 150, w: 1100, h: 618.75}},
                          {t: 2.5, region: {x: 150, y: 110, w: 900, h: 506.25}},
                          {t: 3.2, pose: {pos: [0.9, 1.6, 4.4], look: [0, 1.0, -0.3], fov: 30}, stop: true}]);
      const out = [];
      for (let f = 0; f <= 3.2 * 120; f++) { const t = f / 120, c = tr(t);
        const a = st.toScreen(st.screenPoint(lp, 700, 450).pos, c), b = st.toScreen(st.screenPoint(lp, 800, 450).pos, c);
        out.push([t, Math.hypot(b[0] - a[0], b[1] - a[1]) / 100, a[0]]); }
      return out;""")
    seg = lambda a, b: [r for r in res if a <= r[0] <= b]
    for (a, b, sign) in ((0, 1, 1), (1, 2.5, 1), (2.5, 3.2, -1)):
        z = [r[1] for r in seg(a, b)]
        bad = [i for i in range(1, len(z)) if sign * (z[i] - z[i - 1]) < -1e-6]
        assert not bad, "the zoom turns back between %.1f and %.1f s (at %.3f s)" % (a, b, seg(a, b)[bad[0]][0])



@chrome
def test_a_white_ui_card_stays_white_in_a_warm_light(tmp_path):
    """A UI card is a picture: lit, it shades, but its white must not take the key light's warmth (the demo's white
    template card came off the screen cream, rgb 249/246/242, under the studio's warm key)."""
    pg = _Page(tmp_path, root=os.path.join(ROOT, "assets", "html"), name="examples/portal_demo.html", W=1920, H=1080)
    try:
        pg.p.seek(6.4)
        pts = pg.ev("""const s = card.card.userData.size, d = card.card.userData.depth, out = [];
          for (const [u, v] of [[0.1, 0.62], [0.5, 0.62], [0.85, 0.7], [0.9, 0.55]])
            out.push(st.toScreen(card.card.localToWorld(new st.THREE.Vector3((u - 0.5) * s[0], (0.5 - v) * s[1], d / 2 + 0.001))));
          return out;""")
        im = pg.shot(tmp_path / "card.png")
    finally:
        pg.close()
    for x, y, _ in pts:
        r, g, b = im[int(y), int(x)]
        assert min(r, g, b) > 200, "the sample is on the card's white (%s)" % [r, g, b]
        assert max(r, g, b) - min(r, g, b) <= 2, "the white card took the light's colour: rgb %s" % [r, g, b]


@chrome
def test_3d_stands_over_the_live_page_while_inside(page, tmp_path):
    """Inside a dive the page is a DOM layer; a card that is out and a character in the page must still be seen over it,
    lit, with the same camera (the layer used to cover the whole stage)."""
    res = page.ev("""
      const q = P.inside(bot, 900, 560, {height: 160}); bot.visible = true;
      bot.position.copy(q.pos); bot.quaternion.copy(q.quat); bot.scale.setScalar(q.scale);
      const pose = cam(1.5); await P.render(1.5, pose);
      const c = st.toScreen(card.card.position), b = st.toScreen(st.screenPoint(lp, 900, 500).pos);
      return {inside: pose.inside, layer: P.layer.style.visibility, c, b};""")
    im = page.shot(tmp_path / "over.png")
    assert res["inside"] and res["layer"] == "visible", res
    x, y = int(res["c"][0]), int(res["c"][1])
    assert im[y, x][0] > 170 and im[y, x][1] < 120, "the card that is out shows over the page: %s" % im[y, x]
    x, y = int(res["b"][0]), int(res["b"][1])
    patch = im[y - 6:y + 6, x - 6:x + 6].reshape(-1, 3)
    assert ((patch[:, 0] > 150) & (patch[:, 0] - patch[:, 2] > 60)).mean() > 0.5, "the character in the page shows over it"
    assert np.abs(im[520, 20] - [243, 241, 236]).max() <= 3, "elsewhere the live page shows (%s)" % im[520, 20]


@chrome
def test_fog_is_the_same_on_the_device_and_on_the_live_page(tmp_path):
    """A fogged stage fogs the display; the live page that takes over from it, and the glass, must be fogged alike or
    the hand-off jumps."""
    pg = _Page(tmp_path, query="?fog")
    try:
        pg.ev("await P.render(1, cam(1)); return 0;")
        a = pg.shot(tmp_path / "layer.png")
        pg.ev("await P.render(1, {...cam(1), inside: false}); return 0;")
        b = pg.shot(tmp_path / "stage.png")
        pg.ev("await P.render(1.2, {...cam(1.2), inside: false, near: 1}); return 0;")
        e = pg.shot(tmp_path / "plain.png")
        pg.ev("P.ripple(1.0, 700, 400, {amp: 0}); await P.render(1.2, {...cam(1.2), inside: false, near: 1}); return 0;")
        c = pg.shot(tmp_path / "glass.png")
    finally:
        pg.close()
    d = np.abs(a - b).max(2)
    assert np.abs(b[300, 480] - [243, 241, 236]).max() > 6, "the fog is visible on the device at this distance"
    assert d.mean() < 2.0, "the fogged hand-off jumps: mean %.2f" % d.mean()
    g = np.abs(c - e).max(2)
    assert g.mean() < 0.3, "the glass is fogged unlike the display: mean %.2f" % g.mean()


@chrome
def test_a_character_is_set_down_on_a_surface_with_room_above_it(page):
    """P.anchor gives the top edge of a page element, measured from the DOM, and refuses one with other ink above it
    (the demo's character first stood in the gap between two rows of cards, over the upper row's buttons)."""
    res = page.ev("""
      const ok = P.anchor('#chip', {room: 80}), r = P.rect('#chip'), scrolled = P.anchor('#chip', {scroll: 100});
      let err = ''; try { P.anchor('.band', {room: 620}); } catch (e) { err = e.message; }
      return {ok, r: [r.x, r.y, r.w], scrolled, err};""")
    assert abs(res["ok"]["x"] - (res["r"][0] + res["r"][2] / 2)) < 1e-6 and res["ok"]["y"] == res["r"][1]
    assert abs(res["scrolled"]["y"] - (res["r"][1] - 100)) < 1e-6
    assert "no room above .band" in res["err"] and "div.h" in res["err"], res["err"]


@chrome
def test_the_card_takes_over_from_the_page_without_a_flicker(tmp_path):
    """The frame the element is cut and the card stands in its slot must look like the frame before: in the demo the
    lit card face fought through its unlit twin in shadow-map blocks at the cut (3.9 s, over the live page)."""
    pg = _Page(tmp_path, root=os.path.join(ROOT, "assets", "html"), name="examples/portal_demo.html", W=1920, H=1080)
    try:
        q = pg.ev("""const r = card.rect, a = st.toScreen(st.screenPoint(lp, r.x + 6, r.y + 6 - 1000).pos, cam(3.9)),
            b = st.toScreen(st.screenPoint(lp, r.x + r.w - 6, r.y + r.h - 6 - 1000).pos, cam(3.9)); return [a, b];""")
        pg.p.seek(3.9 - 1 / 600)
        a = pg.shot(tmp_path / "before.png")
        pg.p.seek(3.9)
        b = pg.shot(tmp_path / "cut.png")
    finally:
        pg.close()
    (x0, y0, _), (x1, y1, _) = q
    box = (slice(int(y0), int(y1)), slice(int(x0), int(x1)))
    # (what remains is the card's texture against the live page's sharper type, at glyph edges)
    d = np.abs(a[box] - b[box]).max(2)
    assert d.mean() < 4 and (d > 40).mean() < 0.02, "the card's first frame differs from the page: mean %.1f, %.1f%% px off by 40+" % (d.mean(), 100 * (d > 40).mean())
