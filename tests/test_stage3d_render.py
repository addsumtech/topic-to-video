"""The 3D stage's offline renderer and its Blender hand-off (references/3d-engines.md).
WHY: measured on an MRI scanner rendered every way (2026-11-25): the kit's defaults (a procedural room, one hard key)
read as CG beside Cycles; an HDRI, area lights averaged over many passes and an occlusion atlas baked by Cycles brought
three.js to within ~10 % of Cycles' luminance in 0.3 s a frame instead of ~45 s. These pin what that promises: passes
turn a shadow edge into a penumbra and stay a pure function of the state; the lens needs passes and the old bokeh
cannot be mixed in; a baked atlas darkens a model where it says and is refused on a model with no second UV set; and
the Blender export keeps a sheen's weight and writes the atlas."""
import base64
import json
import os
import shutil
import struct
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import _common as _c  # noqa: E402
import _filmpage as _fp  # noqa: E402
from test_blender_runner import needs_blender  # noqa: E402

try:
    CHROME = _c.find_chrome()
except Exception:
    CHROME = None
needs_chrome = pytest.mark.skipif(not CHROME, reason="Chrome not installed")
HDRI = os.path.join(ROOT, "blender", "kit", "hdri", "studio_small_09_1k.hdr")


def _run(tmp_path, body, shot=None, W=480, H=270):
    shutil.copy(os.path.join(ROOT, "assets", "html", "stage3d.js"), tmp_path)
    (tmp_path / "p.html").write_text("""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#000">
<canvas id="c" width="%d" height="%d"></canvas><script src="stage3d.js"></script><script>
window.filmReady = (async () => { %s })().then((r) => { window.__res = r; return 'ok'; }, (e) => { window.__res = 'ERR ' + e.message; return 'ok'; });
window.seek = () => {};
</script></body></html>""" % (W, H, body))
    port, srv = _fp.serve(str(tmp_path))
    try:
        p = _fp.FilmPage(port, "p.html", W, H)
        try:
            res = p.ev("window.__res")
            if shot:
                p.shot(str(tmp_path / shot), "png")
            return res
        finally:
            p.close()
    finally:
        srv.shutdown()


SHADOW = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#808080',
                             toneMapping: 'agx', passes: %d});
  const T = st.THREE;
  const floor = new T.Mesh(new T.PlaneGeometry(40, 40), new T.MeshStandardMaterial({color: '#dddddd', roughness: 1}));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; st.scene.add(floor);
  const box = new T.Mesh(new T.BoxGeometry(1, 2, 1), new T.MeshStandardMaterial({color: '#dddddd', roughness: 1}));
  box.position.set(0, 1, 0); box.castShadow = true; st.scene.add(box);
  st.areaLight({pos: [-3, 5, 0], aim: [0, 0, 0], size: 2.5, power: 900});
  await st.ready();
  const draw = () => { st.render({pos: [0, 9, 0.01], look: [0, 0, 0], fov: 40}); return st.renderer.domElement.toDataURL(); };
  const a = draw(), b = draw();
  return a === b;
"""


def _penumbra(png):
    """Rows of the column just beside the box that sit between the shadow's core and the lit floor above it: the width
    of the shadow's side edge (one pass: a stepped hard edge; many passes over an area light: a penumbra)."""
    a = np.asarray(Image.open(png).convert("L")).astype(float)
    col = a[60:135, 285]
    lit, core = col[:8].mean(), col.min()
    assert lit - core > 60, "the test scene should cast a visible shadow beside the box (lit %.0f, core %.0f)" % (lit, core)
    lo, hi = core + 0.1 * (lit - core), lit - 0.1 * (lit - core)
    return int(((col > lo) & (col < hi)).sum())


@needs_chrome
def test_passes_turn_a_hard_shadow_edge_into_a_penumbra_and_stay_deterministic(tmp_path):
    hard = tmp_path / "one"; hard.mkdir()
    soft = tmp_path / "many"; soft.mkdir()
    assert _run(hard, SHADOW % 1, "f.png") is True
    assert _run(soft, SHADOW % 48, "f.png") is True, "two renders of the same state must be identical (Halton, no clock)"
    w1, w48 = _penumbra(hard / "f.png"), _penumbra(soft / "f.png")
    assert w48 >= 3 * max(w1, 2), "an area light averaged over passes should widen the soft edge (1 pass %d px, 48 passes %d px)" % (w1, w48)


@needs_chrome
def test_the_lens_needs_passes_and_bokeh_does_not_mix_with_them(tmp_path):
    r = _run(tmp_path, """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270});
  st.render({pos: [0, 2, 8], look: [0, 1, 0], lens: 0.02});""")
    assert r.startswith("ERR") and "passes" in r
    r = _run(tmp_path, """
  Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, passes: 16, dof: {aperture: 0.002}});""")
    assert r.startswith("ERR") and "lens" in r


def _glb(path, uv1=True):
    """A 2 x 2 m quad facing +Z with TEXCOORD_0 and (optionally) TEXCOORD_1, one white rough material."""
    pos = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], "<f4")
    nrm = np.array([[0, 0, 1]] * 4, "<f4")
    uv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], "<f4")
    idx = np.array([0, 1, 2, 0, 2, 3], "<u2")
    blobs = [pos.tobytes(), nrm.tobytes(), uv.tobytes()] + ([uv.tobytes()] if uv1 else []) + [idx.tobytes()]
    views, acc, off = [], [], 0
    for i, b in enumerate(blobs):
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(b)})
        off += (len(b) + 3) // 4 * 4
    acc = [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3", "min": [-1, -1, 0], "max": [1, 1, 0]},
           {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC3"},
           {"bufferView": 2, "componentType": 5126, "count": 4, "type": "VEC2"}]
    attrs = {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}
    if uv1:
        acc.append({"bufferView": 3, "componentType": 5126, "count": 4, "type": "VEC2"})
        attrs["TEXCOORD_1"] = 3
    acc.append({"bufferView": len(blobs) - 1, "componentType": 5123, "count": 6, "type": "SCALAR"})
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": attrs, "indices": len(acc) - 1, "material": 0}]}],
           "materials": [{"pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1}}],
           "buffers": [{"byteLength": off}], "bufferViews": views, "accessors": acc}
    js = json.dumps(doc).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    binb = b"".join(b + b"\0" * ((4 - len(b) % 4) % 4) for b in blobs)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(binb), 0x004E4942) + binb)


AO_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', shadows: false});
  st.hdri('studio.hdr', {intensity: 1});
  st.glb('%s', {ao: 'ao.png'});
  await st.ready();
  st.render({pos: [0, 0, 3], look: [0, 0, 0], fov: 50});
  return 'drawn';
"""


@needs_chrome
def test_a_baked_occlusion_atlas_darkens_a_model_where_it_says_and_needs_a_second_uv_set(tmp_path):
    shutil.copy(HDRI, tmp_path / "studio.hdr")
    ao = np.full((64, 64), 255, np.uint8)
    ao[:, :32] = 40                                            # occluded on the atlas's left half
    Image.fromarray(ao).save(tmp_path / "ao.png")
    _glb(tmp_path / "quad.glb")
    _glb(tmp_path / "flat.glb", uv1=False)
    assert _run(tmp_path, AO_PAGE % "quad.glb", "f.png") == "drawn"
    a = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
    left, right = a[100:170, 170:225].mean(), a[100:170, 255:310].mean()
    assert right - left > 25, "the occluded half should render darker (left %.0f, right %.0f)" % (left, right)
    r = _run(tmp_path, AO_PAGE % "flat.glb")
    assert r.startswith("ERR") and "second UV set" in r


AGX_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 400, height: 100, toneMapping: 'agx',
                             passes: %d, background: '#000000'});
  const T = st.THREE;
  [[0.18, 0.18, 0.18], [0.05, 0.3, 0.05], [0.5, 0.1, 0.03], [1, 1, 1]].forEach((c, i) => {
    const m = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({color: new T.Color().setRGB(...c, T.LinearSRGBColorSpace)}));
    m.position.set(-1.5 + i, 0, 0); st.scene.add(m);
  });
  await st.ready();
  st.render({pos: [0, 0, 10], look: [0, 0, 0], fov: 2 * Math.atan(0.5 / 10) * 180 / Math.PI});
  return 'drawn';
"""
# Blender 5.2's OCIO: view AgX, look "AgX - Medium High Contrast", display sRGB (8-bit), for the linear colours above
BLENDER_AGX_MHC = [(117.6, 117.6, 117.6), (53.8, 145.7, 44.8), (187.6, 80.8, 15.8), (207.5, 207.5, 207.5)]


@needs_chrome
@pytest.mark.parametrize("passes", [1, 8])
def test_agx_is_blenders_own_view_with_the_kits_look(tmp_path, passes):
    # kit bench 2026-12-15: three's AgX (Filament's fit) put mid grey at 127.6 and a green at (93, 149, 82) where
    # Blender shows 117.6 and (54, 146, 45): the two engines could not match under "the same" AgX
    assert _run(tmp_path, AGX_PAGE % passes, "f.png", W=400, H=100) == "drawn"
    a = np.asarray(Image.open(tmp_path / "f.png").convert("RGB")).astype(float)
    for i, want in enumerate(BLENDER_AGX_MHC):                 # four 100 px patches side by side
        got = a[35:65, 100 * i + 35:100 * i + 65].reshape(-1, 3).mean(0)
        assert np.abs(got - want).max() < 3, "patch %d: stage %s, Blender %s" % (i, got.round(1), want)


AREA_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: 16});
  const T = st.THREE;
  const ball = new T.Mesh(new T.SphereGeometry(1, 128, 64), new T.MeshStandardMaterial({color: '#ffffff', metalness: 1, roughness: 0.03}));
  st.scene.add(ball);
  st.areaLight({pos: [0, 3, 6], aim: [0, 0, 0], width: 3, height: 0.12, power: 400});
  await st.ready();
  st.render({pos: [0, 0, 5], look: [0, 0, 0], fov: 30});
  return 'drawn';
"""


@needs_chrome
def test_a_soft_box_mirrors_as_its_own_rectangle_not_as_dots(tmp_path):
    # kit bench 2026-12-15: chrome mirrored an area light as 64 dotted points, one per pass position of the spot that
    # stands in for it; Cycles shows the soft box's strip
    from scipy import ndimage
    assert _run(tmp_path, AREA_PAGE, "f.png") == "drawn"
    a = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
    hot = a > 0.6 * a.max()
    lab, n = ndimage.label(hot)
    assert n == 1, "one highlight, not %d spots" % n
    ys, xs = np.nonzero(hot)
    w, h = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    assert w > 2.5 * h, "a 3 m x 0.12 m strip mirrors as a strip (highlight %d x %d px)" % (w, h)


MAPS_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: 4});
  const T = st.THREE;
  st.hdri('studio.hdr', {intensity: 0.5});
  for (let i = 0; i < 5; i++) st.areaLight({pos: [Math.cos(i) * 4, 3, Math.sin(i) * 4 + 2], aim: [0, 0, 0], size: 1, power: 60});
  const tex = () => { const t = new T.DataTexture(new Uint8Array([200, 160, 120, 255]), 1, 1); t.needsUpdate = true; return t; };
  const m = new T.MeshStandardMaterial({map: tex(), normalMap: tex(), roughnessMap: tex(), metalnessMap: tex(), aoMap: tex(),
                                        emissiveMap: tex(), bumpMap: tex()});
  st.scene.add(new T.Mesh(new T.PlaneGeometry(4, 4), m));
  await st.ready();
  st.render({pos: [0, 0, 5], look: [0, 0, 0], fov: 40});
  return 'drawn';
"""


@needs_chrome
def test_a_material_with_many_maps_still_compiles_under_five_area_lights(tmp_path):
    # kit bench 2026-12-15: marking each area light's spot with a light map took a texture unit per light; the leather
    # scan (colour, normal, roughness, occlusion maps) went past WebGL's 16 and did not draw at all
    shutil.copy(HDRI, tmp_path / "studio.hdr")
    assert _run(tmp_path, MAPS_PAGE, "f.png") == "drawn"
    a = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
    assert a[100:170, 200:280].mean() > 20, "the plane did not draw (a shader that failed to compile)"


ORDER_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: 8});
  const T = st.THREE;
  const floor = new T.Mesh(new T.PlaneGeometry(10, 10), new T.MeshStandardMaterial({color: '#808080', roughness: 0.25}));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; st.scene.add(floor);
  const box = new T.Mesh(new T.BoxGeometry(0.6, 1, 0.6), new T.MeshStandardMaterial({color: '#c04020', roughness: 0.5}));
  box.position.set(0.8, 0.5, 0); box.castShadow = true; st.scene.add(box);
  const lights = [() => st.areaLight({pos: [-2.5, 2, 1], aim: [0, 0, 0], width: 1.2, height: 0.3, power: 200, shadows: false}),
                  () => st.areaLight({pos: [2.5, 3, -1], aim: [0, 0, 0], size: 1, power: 400})];
  (%s ? lights.reverse() : lights).forEach((f) => f());
  await st.ready();
  st.render({pos: [0, 3, 5], look: [0, 0, 0], fov: 40});
  return 'drawn';
"""


@needs_chrome
def test_area_lights_light_the_same_whatever_order_a_page_makes_them_in(tmp_path):
    # the rect-to-spot shadow pairing assumed shadowed area lights were made first and refused the MRI baseline film
    # (a shadowless pulse light made before its shadowed key); the stage now orders the rects as three orders the spots
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    assert _run(tmp_path / "a", ORDER_PAGE % "false", "f.png") == "drawn"
    assert _run(tmp_path / "b", ORDER_PAGE % "true", "f.png") == "drawn"
    a = np.asarray(Image.open(tmp_path / "a" / "f.png").convert("RGB")).astype(float)
    b = np.asarray(Image.open(tmp_path / "b" / "f.png").convert("RGB")).astype(float)
    assert a.mean() > 20 and np.abs(a - b).max() <= 3, "max diff %.0f" % np.abs(a - b).max()


PROBE_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: 8});
  const T = st.THREE;
  st.hdri('studio.hdr', {intensity: 0.05});
  // a white wall behind the camera, lit by a soft box; the card faces it and the camera, no light reaches it directly
  const wall = new T.Mesh(new T.PlaneGeometry(8, 6), new T.MeshStandardMaterial({color: '#ffffff', roughness: 1}));
  wall.position.set(0, 0, 6); wall.rotation.y = Math.PI; st.scene.add(wall);
  st.areaLight({pos: [0, 0, 1.5], aim: [0, 0, 6], size: 1, power: 300, shadows: false});
  const card = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshStandardMaterial({color: '#808080', roughness: 1}));
  st.scene.add(card);
  %s
  await st.ready();
  st.render({pos: [0, 0, 3], look: [0, 0, 0], fov: 30});
  return 'drawn';
"""


@needs_chrome
def test_the_probe_brings_the_lit_room_onto_a_surface_and_needs_the_hdri(tmp_path):
    # kit bench 2026-12-15: lit by the bare HDRI the grey card got 0.06 of environment light against Cycles' 0.13 (and
    # chrome mirrored a dark studio): the white sweep's bounce was missing
    shutil.copy(HDRI, tmp_path / "studio.hdr")
    lum = []
    for probe in ("", "st.probe({at: [0, 0, 0.5], room: wall});"):
        assert _run(tmp_path, PROBE_PAGE % probe, "f.png") == "drawn"
        lum.append(np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)[120:150, 225:255].mean())
    assert lum[1] > 1.5 * lum[0] + 10, "the card facing a lit wall should take its bounce (bare HDRI %.0f, probe %.0f)" % tuple(lum)
    r = _run(tmp_path, """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, passes: 4});
  const wall = new st.THREE.Mesh(new st.THREE.PlaneGeometry(1, 1)); st.scene.add(wall);
  st.probe({at: [0, 0, 0], room: wall}); await st.ready();""")
    assert r.startswith("ERR") and "hdri" in r


GLASS_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000'});
  const T = st.THREE;
  st.scene.add(new T.AmbientLight('#ffffff', 3));
  for (const [x, c] of [[-2, '#ff0000'], [2, '#0000ff']]) {    // the backdrop: red on the left, blue on the right
    const m = new T.Mesh(new T.PlaneGeometry(4, 8), new T.MeshBasicMaterial({color: c})); m.position.set(x, 0, -2); st.scene.add(m);
  }
  st.scene.add(new T.Mesh(new T.SphereGeometry(1, 96, 48),
    new T.MeshPhysicalMaterial({color: '#ffffff', roughness: 0, metalness: 0, transmission: 1, ior: 1.47, thickness: %s})));
  await st.ready();
  st.render({pos: [0, 0, 8], look: [0, 0, 0], fov: 30});
  return 'drawn';
"""


@needs_chrome
def test_a_solid_glass_ball_inverts_what_is_behind_it_and_a_thin_one_does_not(tmp_path):
    # kit bench 2026-12-15: three refracts once and samples the frame at entry + thickness: a solid ball showed blurred
    # rings where Cycles shows the card behind it inverted; the stage now refracts out at the far surface too
    side = {}
    for name, thick in (("solid", "2"), ("thin", "0")):
        assert _run(tmp_path, GLASS_PAGE % thick, "f.png") == "drawn"
        a = np.asarray(Image.open(tmp_path / "f.png").convert("RGB")).astype(float)
        left = a[125:145, 215:228].reshape(-1, 3).mean(0)        # left of the ball's centre (centre x 240)
        side[name] = "blue" if left[2] > left[0] + 30 else "red" if left[0] > left[2] + 30 else "mixed %s" % left.round()
    assert side == {"solid": "blue", "thin": "red"}, side


@needs_chrome
def test_under_passes_the_buffer_behind_glass_is_drawn_every_eighth_pass_and_still_refracts(tmp_path):
    # kit bench 2026-12-16: 8.0 s a frame with its glass ball, 3.2 s without: three drew every opaque thing again into
    # a full-size buffer for the glass at every pass. It is drawn at every 8th pass now (kit bench 9.2 -> 4.1 s, the
    # glass crop within 0.3 levels on average of drawing it every pass); the ball still shows the backdrop inverted.
    body = GLASS_PAGE.replace("background: '#000000'", "background: '#000000', passes: 16").replace(
        "  return 'drawn';", """  const R = st.renderer; R.info.autoReset = false; R.info.reset();
  st.render({pos: [0, 0, 8], look: [0, 0, 0], fov: 30});
  return JSON.stringify({calls: R.info.render.calls});""")
    r = json.loads(_run(tmp_path, body % "2", "f.png"))
    a = np.asarray(Image.open(tmp_path / "f.png").convert("RGB")).astype(float)
    left = a[125:145, 215:228].reshape(-1, 3).mean(0)
    assert left[2] > left[0] + 30, "the solid ball should show the blue backdrop inverted on its left (%s)" % left.round()
    # per pass: 2 backdrop planes and the ball, plus the 2 planes again for the glass's buffer at 2 of the 16 passes
    # (and the accumulation's own quads): drawing that buffer every pass costs 16 x 2 more
    assert r["calls"] <= 16 * 3 + 2 * 2 + 16 + 4, r


CONTACT_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: 4});
  const T = st.THREE, white = new T.MeshStandardMaterial({color: '#dddddd', roughness: 1});
  const floor = new T.Mesh(new T.PlaneGeometry(4, 4), white); floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true;
  const cube = new T.Mesh(new T.BoxGeometry(0.02, 0.02, 0.02), white); cube.position.y = 0.01; cube.castShadow = cube.receiveShadow = true;
  st.scene.add(floor, cube);
  // a sun-like box 8 m away, 43 degrees up, its map fitted to a 0.5 m subject (as st.rig fits it)
  const L = st.areaLight({pos: [0, 8 * Math.sin(0.75), 8 * Math.cos(0.75)], aim: [0, 0, 0], size: 0.06, power: 1000});
  L.shadow.focus = Math.atan(0.5 / 8) / L.angle;
  await st.ready();
  st.render({pos: [0, 0.6, 0], look: [0, 0, 0], fov: 30, up: [0, 0, -1]});
  return 'drawn';
"""


@needs_chrome
def test_a_small_part_keeps_its_contact_shadow_under_a_distant_light(tmp_path):
    # daylight_side 2026-12-16: fixed offsets (1 cm along the normal; depth bias 0.0002, 13 cm along the ray from the
    # sun at 8 m) erased the 11 mm knot's shadow and the chrome ball's; shadows began a hand's width from the base.
    # Offsets of a texel at the aim keep a 2 cm cube's shadow touching it, and the lit floor and cube free of acne.
    assert _run(tmp_path, CONTACT_PAGE, "f.png") == "drawn"
    a = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
    # 0.6 m over the floor at fov 30: 0.32 m over 270 px, the cube 17 px wide at the centre; its shadow falls up the image
    shadow, lit, top = a[110:124, 234:246], a[160:180, 200:280], a[130:140, 236:244]
    assert shadow.mean() < 0.6 * lit.mean(), "no contact shadow beside the cube (shadow %.0f, lit floor %.0f)" % (shadow.mean(), lit.mean())
    assert lit.std() < 3 and top.std() < 3, "acne: stripes on lit surfaces (floor std %.1f, cube top std %.1f)" % (lit.std(), top.std())


ENVOCC_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: %d,
                             toneMapping: 'agx'});
  const T = st.THREE, white = new T.MeshStandardMaterial({color: '#dddddd', roughness: 1});
  st.hdri('studio.hdr', {intensity: 0.5});
  const floor = new T.Mesh(new T.PlaneGeometry(8, 8), white); floor.rotation.x = -Math.PI / 2; floor.receiveShadow = floor.castShadow = true;
  const box = new T.Mesh(new T.BoxGeometry(0.3, 0.6, 0.3), white); box.position.y = 0.3; box.castShadow = box.receiveShadow = true;
  st.scene.add(floor, box);
  st.probe({at: [0, 0.3, 0], room: floor});
  await st.ready();
  st.render({pos: [0, 3, 0.01], look: [0, 0, 0], fov: 40, up: [0, 0, -1]});
  return 'drawn';
"""


@needs_chrome
def test_the_environment_is_occluded_by_the_props_on_the_floor(tmp_path):
    # daylight_side on the kit bench 2026-12-16: the probe's SH lit the floor as if nothing stood on it, so the props'
    # shadows read L* ~50 where Cycles has 31-35 and nothing darkened where they meet the floor. With 32+ passes each
    # pass takes the light of one region of the environment away where a prop hides it: the floor at a box's foot
    # darkens, the open floor keeps its light (the SH, no noise), and below 32 passes nothing changes.
    shutil.copy(HDRI, tmp_path / "studio.hdr")
    m = {}
    for k in (4, 64):
        assert _run(tmp_path, ENVOCC_PAGE % k, "f.png") == "drawn"
        a = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
        # 3 m over the floor at fov 40: 124 px a metre; the box's side at 19 px from the centre (240, 135)
        m[k] = dict(foot=np.r_[a[128:142, 261:265].ravel(), a[128:142, 215:219].ravel()].mean(),
                    open=np.r_[a[128:142, 330:345].ravel(), a[128:142, 135:150].ravel()].mean())
    assert abs(m[4]["foot"] - m[4]["open"]) < 6, "below 32 passes the floor should be as before (%s)" % m
    assert m[64]["foot"] < m[64]["open"] - 12, "the floor at the box's foot should lose the light the box hides (%s)" % m
    assert abs(m[64]["open"] - m[4]["open"]) < 3, "the open floor should keep its light (%s)" % m


MIRROR_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000', passes: 4});
  const T = st.THREE;
  st.hdri('studio.hdr', {intensity: 0.5});
  const floor = new T.Mesh(new T.PlaneGeometry(6, 6), new T.MeshStandardMaterial({color: '#cccccc', roughness: 1}));
  floor.rotation.x = -Math.PI / 2; st.scene.add(floor);
  st.areaLight({pos: [0, 3, 2], aim: [0, 0, 0], size: 1, power: 300});
  const ball = new T.Mesh(new T.SphereGeometry(0.3, 64, 32), new T.MeshStandardMaterial({color: '#ffffff', metalness: 1, roughness: 0.05}));
  ball.position.set(0, 0.3, 0);
  // a red panel beside the ball, out of the camera's view
  const red = new T.Mesh(new T.BoxGeometry(0.1, 0.8, 1.2), new T.MeshStandardMaterial({color: '#ff0000', roughness: 1}));
  red.position.set(0.8, 0.4, 0.4); st.scene.add(ball, red);
  st.probe({at: [0, 0.3, 0], room: floor%s});
  await st.ready();
  st.render({pos: [0, 0.4, 2.5], look: [0, 0.3, 0], fov: 16});
  return 'drawn';
"""


@needs_chrome
def test_a_mirror_shows_its_neighbours_and_the_probe_alone_does_not(tmp_path):
    # kit bench 2026-12-16: the probe hides every prop, so the brushed-steel cylinder mirrored only the bright floor and
    # sky (a pale even tube) where Cycles shows the stand, the chrome ball and the knot in it; `mirrors` gives an object
    # its own capture of the stage but itself
    shutil.copy(HDRI, tmp_path / "studio.hdr")
    red = []
    for m in ("", ", mirrors: [ball]"):
        assert _run(tmp_path, MIRROR_PAGE % m, "f.png") == "drawn"
        a = np.asarray(Image.open(tmp_path / "f.png").convert("RGB")).astype(float)[90:180, 240:300]   # the ball's right half
        red.append(float(((a[..., 0] > 80) & (a[..., 0] > 2 * a[..., 1])).mean()))
    assert red[0] < 0.01 and red[1] > 0.05, "the red panel in the ball (probe only %.3f, mirrors %.3f)" % tuple(red)


ANISO_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, background: '#000000'});
  const T = st.THREE;
  st.hdri('studio.hdr', {intensity: 0.5});
  // the kit bench's brushed steel as exported (glb.py): roughness 0.166, strength 0.243 along the UV tangent, round
  // the cylinder; and the same steel without the stretch
  st.scene.add(new T.Mesh(new T.CylinderGeometry(0.8, 0.8, 2, 128),
    new T.MeshPhysicalMaterial({color: '#c4c4c6', metalness: 1, roughness: 0.166, anisotropy: %s})));
  await st.ready();
  st.render({pos: [0, 0, 5], look: [0, 0, 0], fov: 30});
  return 'drawn';
"""


@needs_chrome
def test_brushed_metal_keeps_its_reflection_across_the_cylinder(tmp_path):
    # kit bench 2026-12-16: three reflects an anisotropic surface along one normal bent towards the viewer; on the
    # cylinder every column mirrored what lies behind the camera (a pale even tube). A line of isotropic lookups along
    # the tangent keeps the reflection's change across the cylinder, as the unstretched steel shows it
    shutil.copy(HDRI, tmp_path / "studio.hdr")
    prof = []
    for a in ("0", "0.243"):
        assert _run(tmp_path, ANISO_PAGE % a, "f.png") == "drawn"
        im = np.asarray(Image.open(tmp_path / "f.png").convert("L")).astype(float)
        cols = im[60:210].mean(0)
        x = np.nonzero(cols > 5)[0]
        prof.append(cols[x.min() + 6:x.max() - 6])
    assert len(prof[0]) > 100 and len(prof[0]) == len(prof[1])
    assert np.ptp(prof[1]) > 0.7 * np.ptp(prof[0]), "the stretched steel flattened the reflection (range %.0f vs %.0f)" % (np.ptp(prof[1]), np.ptp(prof[0]))


def _sun_hdr(path, key, sun=True):
    """A flat (uncompressed) Radiance HDR, 2048 x 1024: a sky of 0.5 and, with sun, a 3 x 3 px disc of 2000 at the
    library's measured key (azimuth_u, elevation). Returns the disc's irradiance over the sky (facing it)."""
    W, H = 2048, 1024
    img = np.full((H, W, 3), 0.5, np.float32)
    r0, c0 = int((0.5 - key["elevation"] / 180) * H), int(key["azimuth_u"] / 360 * W)
    e = 0.0
    if sun:
        img[r0 - 1:r0 + 2, c0 - 1:c0 + 2] = 2000.0
        for r in range(r0 - 1, r0 + 2):
            e += 3 * 1999.5 * np.cos((0.5 - (r + 0.5) / H) * np.pi) * (np.pi / H) * (2 * np.pi / W)
    m = img.max(-1)
    ex = np.ceil(np.log2(np.maximum(m, 1e-32))).astype(int)
    rgbe = np.zeros((H, W, 4), np.uint8)
    ok = m > 1e-32
    rgbe[..., :3] = np.where(ok[..., None], img / (2.0 ** ex)[..., None] * 256, 0).clip(0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(ok, ex + 128, 0).astype(np.uint8)
    with open(path, "wb") as fh:
        fh.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (H, W))
        fh.write(rgbe.tobytes())
    return e


RIG_SUN_PAGE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 480, height: 270, toneMapping: 'agx', passes: 1});
  const R = await st.rig('daylight_side', {min: [-0.5, 0, -0.3], max: [0.5, 0.3, 0.3]}, {cam: [0, 0.46, 1.62], url: 'sky.hdr'});
  await st.ready();
  const D = R.lights[0].key;
  return [R.hdri_strength, D.isDirectionalLight, D.castShadow, D.intensity,
          D.position.clone().sub(D.target.position).normalize().dot(R.lights[0].light.position.clone().sub(R.lights[0].light.target.position).normalize())];
"""


@needs_chrome
def test_the_rig_moves_the_hdris_sun_into_a_shadowed_light(tmp_path):
    # daylight_side 2026-12-16: the environment light is never shadowed, so the HDRI's own sun lit the placed sun's
    # shadows (L* 65 where Cycles has 42). The rig cuts the measured sun out of the HDRI and gives its irradiance to a
    # shadowed directional light where the rig put the sun; an HDRI with no sun there is refused
    sys.path.insert(0, ROOT)
    from blender.kit import hdri
    key = hdri.entry("kloofendal_43d_clear")["measured"]["key"]
    e = _sun_hdr(str(tmp_path / "sky.hdr"), key)
    strength, directional, shadowed, E, along = _run(tmp_path, RIG_SUN_PAGE)
    assert directional and shadowed and along > 0.9999
    assert E == pytest.approx(e * strength, rel=0.05), "the cut irradiance (%.3f) is the sun's (%.3f)" % (E, e * strength)
    _sun_hdr(str(tmp_path / "sky.hdr"), key, sun=False)
    r = _run(tmp_path, RIG_SUN_PAGE)
    assert isinstance(r, str) and r.startswith("ERR") and "library" in r


@needs_blender
def test_the_blender_export_keeps_sheen_weight_and_writes_the_occlusion_atlas(tmp_path):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "blender_clip.py"), str(tmp_path),
                        os.path.join(ROOT, "tests", "fixtures", "blender", "glb_scene.py"), "--glb", "--ao", "128",
                        "--name", "m"], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    b = open(tmp_path / "models" / "m.glb", "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    doc = json.loads(b[20:20 + n])
    sheen = {m["name"]: m.get("extensions", {}).get("KHR_materials_sheen") for m in doc["materials"]}
    assert sheen["plinth"]["sheenColorFactor"] == pytest.approx([0.25] * 3, abs=1e-3), \
        "a 0.25 sheen must not export as a full white one (%s)" % sheen["plinth"]
    assert all("TEXCOORD_1" in p["attributes"] for m in doc["meshes"] for p in m["primitives"])
    ao = np.asarray(Image.open(tmp_path / "models" / "m_ao.png").convert("L")).astype(float)
    assert ao.min() < 100 < ao.max(), "the atlas should hold both open and occluded surface"


@needs_blender
def test_the_occlusion_bake_sees_only_the_model_it_exports(tmp_path):
    # kit bench 2026-12-15: the bake ran on a joined copy while the originals stood visible in the same place, so every
    # ray started on a coplanar twin: a lone ball on the ground baked to median 102/255 (near white once they're hidden).
    # Nor may the scene's other objects (here a wall beside it) darken it: on the page their light is the probe's.
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "blender_clip.py"), str(tmp_path),
                        os.path.join(ROOT, "tests", "fixtures", "blender", "glb_ao_open.py"), "--glb", "--ao", "256",
                        "--name", "m"], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    ao = np.asarray(Image.open(tmp_path / "models" / "m_ao.png").convert("L")).astype(float)
    painted = ao[ao > 0]
    assert np.median(painted) > 170, "a lone ball is mostly open sky: median %.0f/255" % np.median(painted)


@needs_blender
def test_the_export_maps_anisotropy_coat_roughness_and_glass_thickness_as_cycles_means_them(tmp_path):
    # kit bench 2026-12-15: the exporter copied Blender's anisotropy 0.75 into glTF's strength (three 7x rougher along
    # the tangent: brushed steel read matte), dropped a coat roughness equal to Blender's default 0.03 (glTF's is 0),
    # and wrote glass with no thickness (three drew a thin sheet: no refraction)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "blender_clip.py"), str(tmp_path),
                        os.path.join(ROOT, "tests", "fixtures", "blender", "glb_materials.py"), "--glb", "--name", "m"],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    b = open(tmp_path / "models" / "m.glb", "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    assert len(b) == struct.unpack("<I", b[8:12])[0]
    mats = {m["name"]: m for m in json.loads(b[20:20 + n])["materials"]}
    steel = mats["steel"]
    alpha, aspect = 0.22 ** 2, (1 - 0.9 * 0.75) ** 0.5                       # Cycles' principled BSDF
    r_ = steel["pbrMetallicRoughness"]["roughnessFactor"]
    s_ = steel["extensions"]["KHR_materials_anisotropy"]["anisotropyStrength"]
    assert r_ ** 2 == pytest.approx(alpha * aspect, rel=1e-3)                # across the tangent
    assert r_ ** 2 + s_ ** 2 * (1 - r_ ** 2) == pytest.approx(alpha / aspect, rel=1e-3)   # along it (glTF's mix)
    assert mats["glaze"]["extensions"]["KHR_materials_clearcoat"]["clearcoatRoughnessFactor"] == pytest.approx(0.03, abs=1e-4)
    assert mats["glass"]["extensions"]["KHR_materials_volume"]["thicknessFactor"] == pytest.approx(0.1, rel=0.02)


def test_glb_flags_are_checked_before_blender_runs(tmp_path, capsys):
    script = os.path.join(ROOT, "scripts", "blender_clip.py")
    scene = os.path.join(ROOT, "tests", "fixtures", "blender", "glb_scene.py")
    r = subprocess.run([sys.executable, script, str(tmp_path), scene], capture_output=True, text=True)
    assert r.returncode == 2 and "--seconds" in r.stderr
    r = subprocess.run([sys.executable, script, str(tmp_path), scene, "--seconds", "1", "--ao", "256"], capture_output=True, text=True)
    assert r.returncode == 2 and "--ao goes with --glb" in r.stderr
