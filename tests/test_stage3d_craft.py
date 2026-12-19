"""The page's finish pass (assets/html/stage3d/craft.js) and its default light (st.studio). WHY: three bench rounds
(2026-12) built their heroes from bare boxes in MeshStandardMaterial({color}) under st.studio()'s procedural room and a
sun; every review said clay. These pin: the bevel rule is detail.py's; the embedded studio HDRI is the library's file;
st.studio() lights from a real HDRI with no file beside the page, and with {subject, cam} places the product rig; a
part built with Stage3D.craft + Stage3D.surface is not clay by surface_qa's own measure where the bare box is; the
finish stays a pure function of the state; and surface() refuses what it would draw wrong."""
import base64
import os
import re
import sys

import numpy as np
import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_stage3d_render import _run, needs_chrome  # noqa: E402
import surface_qa  # noqa: E402
from blender.kit import detail  # noqa: E402
from blender.kit.hdri import read_hdr  # noqa: E402

CRAFT = os.path.join(ROOT, "assets", "html", "stage3d", "craft.js")
ENV = os.path.join(ROOT, "assets", "html", "stage3d", "studio_env.js")


def studio_env_rgbe(path, w=256):
    """The library HDRI box-averaged to w x w/2 in linear light, as RGBE bytes (rows top-down): studio_env.js's data."""
    a = read_hdr(path).astype(np.float64)
    H, W, _ = a.shape
    f = W // w
    a = a.reshape(H // f, f, W // f, f, 3).mean(axis=(1, 3))
    m = a.max(axis=2)
    e = np.where(m > 1e-32, np.floor(np.log2(np.maximum(m, 1e-32))) + 1, 0)
    s = np.where(m > 1e-32, 256.0 / np.exp2(e), 0)
    rgb = np.clip(np.floor(a * s[..., None]), 0, 255)
    return np.concatenate([rgb, np.where(m > 1e-32, e + 128, 0)[..., None]], axis=2).astype(np.uint8)


def test_the_bevel_rule_is_detail_pys():
    src = open(CRAFT).read()
    px, lo = re.search(r"PX_EDGE = ([\d.]+), MIN_EDGE_M = ([\d.]+)", src).groups()
    assert float(px) == detail.PX_EDGE and float(lo) == detail.MIN_EDGE_M


def test_the_embedded_studio_is_the_librarys_file():
    src = open(ENV).read()
    got = base64.b64decode(re.search(r"RGBE = '([^']+)'", src).group(1))
    want = studio_env_rgbe(os.path.join(ROOT, "blender", "kit", "hdri", "studio_small_09_1k.hdr"))
    assert got == want.tobytes()


SCENE = """
  const st = Stage3D.create({canvas: document.getElementById('c'), width: 960, height: 540, background: '#1a1c20',
                             toneMapping: 'agx', passes: 8});
  const T = st.THREE, C = Stage3D.craft;
  %s
  st.scene.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; });
  await st.ready();
  const cam = {pos: [0.55, 0.42, 0.75], look: [0, 0.06, 0], fov: 32};
  st.render(cam); const a = st.renderer.domElement.toDataURL();
  st.render(cam); const b = st.renderer.domElement.toDataURL();
  return {same: a === b, env: !!st.scene.environment};
"""
# a sleeper-sized block and a rail-like bar on a slab: the bench page's way, and the finish pass
BARE = """
  st.studio();
  const slab = new T.Mesh(new T.BoxGeometry(2, 0.1, 2), new T.MeshStandardMaterial({color: '#8e8a83', roughness: 0.92}));
  slab.position.y = -0.05; st.scene.add(slab);
  const blk = new T.Mesh(new T.BoxGeometry(0.62, 0.2, 0.29), new T.MeshStandardMaterial({color: '#a29d94', roughness: 0.85}));
  blk.position.y = 0.1; st.scene.add(blk);
  const bar = new T.Mesh(new T.BoxGeometry(0.07, 0.06, 1.6), new T.MeshStandardMaterial({color: '#4a4c4e', metalness: 0.75, roughness: 0.38}));
  bar.position.set(0, 0.23, 0); st.scene.add(bar);
"""
CRAFTED = """
  const blk = new T.Mesh(C.roundedBox(0.62, 0.2, 0.29, C.bevelWidth(0.62, 700) * 4), Stage3D.surface('concrete', {seed: 2}));
  blk.position.y = 0.1; st.scene.add(blk);
  const bar = new T.Mesh(C.extrude(C.profile([[-0.035, 0], [0.035, 0], [0.035, 0.06], [-0.035, 0.06]], 0.006), 1.6, 0.004),
                         Stage3D.surface('steel'));
  bar.position.set(0, 0.2, -0.8); st.scene.add(bar);
  const floor = st.floor({surface: 'concrete', y: 0, size: 4});
  await st.studio({subject: blk, cam: [0.55, 0.42, 0.75]});
"""


@needs_chrome
def test_the_finish_pass_is_not_clay_where_the_bare_box_is_and_stays_deterministic(tmp_path):
    bare, made = tmp_path / "bare", tmp_path / "craft"
    bare.mkdir(); made.mkdir()
    r0 = _run(bare, SCENE % BARE, "f.png", 960, 540)
    r1 = _run(made, SCENE % CRAFTED, "f.png", 960, 540)
    assert isinstance(r0, dict) and isinstance(r1, dict), (r0, r1)
    assert r0["env"] and r1["env"], "st.studio() lights from an environment with no file beside the page"
    assert r1["same"], "the finish must be a pure function of the state"
    big = lambda p: np.asarray(Image.open(p).convert("RGB").resize((1920, 1080), Image.LANCZOS), dtype="float32")
    c0, c1 = surface_qa.clay_stats(big(bare / "f.png")), surface_qa.clay_stats(big(made / "f.png"))
    assert c0["clay"] >= surface_qa.CLAY_SHARE, c0
    assert c1["clay"] < surface_qa.CLAY_SHARE, c1


@needs_chrome
def test_surface_refuses_what_it_would_draw_wrong(tmp_path):
    body = """
  const tries = [() => Stage3D.surface('marble'), () => Stage3D.surface('painted'), () => Stage3D.surface('steel', {colour: '#fff'}),
                 () => Stage3D.craft.roundedBox(1, 1, 1, 0.6), () => Stage3D.craft.extrude(new Stage3D.THREE.Shape(), 0.01, 0.01)];
  return tries.map((f) => { try { f(); return 'no error'; } catch (e) { return e.message; } });
"""
    out = _run(tmp_path, body)
    assert "unknown kind" in out[0] and "colour" in out[1] and "unknown option" in out[2], out
    assert "half the smallest side" in out[3] and "depth must exceed" in out[4], out


@needs_chrome
def test_weighted_normals_keep_a_big_face_flat_beside_its_bevel(tmp_path):
    body = """
  const C = Stage3D.craft, g = C.extrude(C.profile([[0, 0], [0.4, 0], [0.4, 0.2], [0, 0.2]], 0.01), 0.5, 0.005);
  const n = g.attributes.normal, p = g.attributes.position;
  let worst = 0;                                // the top face (y = 0.2, away from its rounded corners)
  for (let i = 0; i < n.count; i++) if (Math.abs(p.getY(i) - 0.2) < 1e-6 && p.getX(i) > 0.02 && p.getX(i) < 0.38)
    worst = Math.max(worst, Math.acos(Math.min(1, n.getY(i))) * 180 / Math.PI);
  return worst;
"""
    worst = _run(tmp_path, body)
    assert isinstance(worst, (int, float)) and worst < 2.0, worst


@needs_chrome
def test_a_scan_takes_the_same_path_its_colour_in_linear_light(tmp_path):
    Image.new("RGB", (64, 64), (188, 120, 60)).save(tmp_path / "c.png")             # a scan set's maps, as asset_fetch
    Image.new("RGB", (64, 64), (128, 128, 128)).save(tmp_path / "r.png")            # lands them (sRGB colour)
    Image.new("RGB", (64, 64), (128, 128, 128)).save(tmp_path / "h.png")
    body = """
  const m = await Stage3D.surface('scan', {maps: {color: 'c.png', roughness: 'r.png', height: 'h.png'}, tile: 0.5});
  const d = m.userData.craft.uniforms.craftA.value.image.data, B = m.userData.craft.uniforms.craftB.value.image.data;
  const f = Stage3D.THREE.DataUtils.fromHalfFloat;
  return [f(d[0]), f(d[1]), f(d[2]), f(B[0]), m.userData.craft.tile];
"""
    r = _run(tmp_path, body)
    assert isinstance(r, list), r
    lin = lambda c: ((c / 255 + 0.055) / 1.055) ** 2.4
    assert all(abs(a - lin(b)) < 0.01 for a, b in zip(r[:3], (188, 120, 60))), r
    assert abs(r[3] - 128 / 255) < 0.01 and r[4] == 0.5, r
