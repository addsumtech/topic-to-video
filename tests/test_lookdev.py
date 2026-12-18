"""blender/kit/lookdev.py — every recipe builds a Principled graph whose colour and roughness are procedural, spans at
least two decades of feature size (multi-scale), samples each texture layer in its own domain (no shared lattice, no
default coordinates: the astra trial's regolith repeated in rows), refuses out-of-range parameters; pbr_set loads a
Poly Haven set with the right colour spaces, displacement in metres and box/stochastic tiling; the bench renders and
writes a sheet. Skipped where Blender is not installed."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_blender_runner import BLENDER, needs_blender  # noqa: E402
import lookdev_bench  # noqa: E402

SCRIPT = r'''
import sys, os, bpy
sys.path.insert(0, %r)
from blender.kit import lookdev as L
TEX = {"TEX_NOISE", "TEX_VORONOI", "TEX_WAVE"}

def sizes(m):
    out = []
    for n in m.node_tree.nodes:
        if n.type not in TEX:
            continue
        v = n.inputs["Vector"]
        assert v.is_linked, "%%s: %%s samples default coordinates" %% (m.name, n.name)
        s = n.inputs["Scale"].default_value
        size = (0.31416 if n.type == "TEX_WAVE" else 1.0) / s
        src = v.links[0].from_node
        st = tuple(src.inputs["Scale"].default_value) if src.type == "MAPPING" else (1.0, 1.0, 1.0)
        out += [size / max(st), size / min(st)]
    return out

def check(m):
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    assert out.inputs["Surface"].links[0].from_node.type == "BSDF_PRINCIPLED", m.name
    p = out.inputs["Surface"].links[0].from_node
    metal = not p.inputs["Metallic"].is_linked and p.inputs["Metallic"].default_value == 1.0
    assert p.inputs["Base Color"].is_linked or metal, m.name + ": constant colour"   # a bare metal's F0 is constant
    assert p.inputs["Roughness"].is_linked or p.inputs["Roughness"].default_value >= 0.95, m.name + ": constant gloss"
    s = sizes(m)
    assert len(s) >= 6 and max(s) / min(s) >= 30, "%%s: not multi-scale (%%s)" %% (m.name, s)
    doms = [tuple(n.inputs["Location"].default_value) for n in nt.nodes if n.type == "MAPPING"
            and tuple(n.inputs["Location"].default_value) != (0.0, 0.0, 0.0)]
    assert len(doms) == len(set(doms)), m.name + ": two layers share a domain"

for k, f in L.RECIPES.items():
    check(f())
extremes = [L.asphalt(wetness=1, puddles=1, tyre_polish=1, cracks=1), L.asphalt(age=0, wetness=0, cracks=0),
            L.steel(rust=1, pitting=1), L.granite(lichen=1, weathering=1, wetness=1, tint="pink"),
            L.concrete(age=1, wetness=1, puddles=1), L.desert_sand(ripples=0, pebbles=1, wetness=1),
            L.painted_metal(edge_wear=1, dirt=1, rivet_pitch=0), L.aluminium(brush=0, anodised="#2244aa"),
            L.lunar_regolith(seed=3, space="object", units=100.0)]
for m in extremes:
    check(m)
dry, wet = L.asphalt(wetness=0), L.asphalt(wetness=0.8, puddles=1)
assert len(wet.node_tree.nodes) > len(dry.node_tree.nodes) + 15
a, b = L.granite(seed=1), L.granite(seed=2)
la = sorted(tuple(n.inputs["Location"].default_value) for n in a.node_tree.nodes if n.type == "MAPPING")
lb = sorted(tuple(n.inputs["Location"].default_value) for n in b.node_tree.nodes if n.type == "MAPPING")
assert la != lb, "a seed must move the domains"
for bad in (lambda: L.asphalt(wetness=1.5), lambda: L.steel(rust=-0.1), lambda: L.concrete(space="uv"),
            lambda: L.granite(tint="green"), lambda: L.lunar_regolith(albedo=0.9), lambda: L.glass(ior=0.9),
            lambda: L.painted_metal(panel_axes="xx"), lambda: L.fabric(pitch=0), lambda: L.desert_sand(units=0),
            lambda: L.aluminium(brush_axis="w")):
    try:
        bad(); raise SystemExit("an out-of-range parameter must be refused")
    except ValueError:
        pass
try:
    L.basalt(colour="#000000"); raise SystemExit("an unknown parameter must be refused")
except TypeError:
    pass

# pbr_set on a fake Poly Haven folder
d = %r
os.makedirs(d, exist_ok=True)
for mp in ("diff", "rough", "nor_gl", "disp"):
    im = bpy.data.images.new(mp, 8, 8)
    im.filepath_raw = os.path.join(d, "x_%%s_1k.png" %% mp); im.file_format = "PNG"; im.save()
assert set(L.find_maps(d)) == {"diff", "rough", "nor", "disp"}
d2 = d + "_acg"                         # an ambientCG set as asset_fetch.py saves it: <id>_<res>-JPG_<Map>.jpg
os.makedirs(d2, exist_ok=True)
for mp in ("Color", "Roughness", "NormalGL", "NormalDX", "Displacement"):
    im = bpy.data.images.new(mp, 8, 8)
    im.filepath_raw = os.path.join(d2, "Grass004_1K-JPG_%%s.png" %% mp); im.file_format = "PNG"; im.save()
m2 = L.find_maps(d2)
assert set(m2) == {"diff", "rough", "nor", "disp"} and m2["nor"].endswith("NormalGL.png"), m2
def imgs(m):
    return [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"]
u = L.pbr_set(d, tile_m=2.0, disp_m=0.05, tiling="uv")
for n in imgs(u):
    want = "sRGB" if "_diff_" in n.image.filepath else "Non-Color"
    assert n.image.colorspace_settings.name == want, (n.image.filepath, n.image.colorspace_settings.name)
    assert n.projection == "FLAT"
assert any(n.type == "NORMAL_MAP" for n in u.node_tree.nodes)
assert any(n.type == "MATH" and n.operation == "MULTIPLY_ADD" and abs(n.inputs[1].default_value - 0.05) < 1e-9
           for n in u.node_tree.nodes), "displacement must span disp_m metres"
st = L.pbr_set(d, tile_m=2.0, disp_m=0.05)
assert len(imgs(st)) == 2 * 3 and all(n.projection == "BOX" for n in imgs(st)), [n.projection for n in imgs(st)]
assert not any(n.type == "NORMAL_MAP" for n in st.node_tree.nodes), "a projected/turned normal map is wrong"
assert len(imgs(L.pbr_set(d, tile_m=2.0, tiling="box"))) == 2
for bad in (lambda: L.pbr_set(d, tile_m=0), lambda: L.pbr_set(d, 1.0, tiling="hex"),
            lambda: L.pbr_set(d, 1.0, disp_m=-1)):
    try:
        bad(); raise SystemExit("a bad pbr_set parameter must be refused")
    except ValueError:
        pass
os.remove(os.path.join(d, "x_disp_1k.png"))
try:
    L.pbr_set(d, 1.0, disp_m=0.01); raise SystemExit("stochastic tiling without a height map must be refused")
except ValueError:
    pass
os.remove(os.path.join(d, "x_diff_1k.png"))
try:
    L.pbr_set(d, 1.0); raise SystemExit("a set without a colour map must be refused")
except FileNotFoundError:
    pass
print("LOOKDEV-OK")
'''


@needs_blender
def test_recipes_and_texture_sets_build_correct_graphs(tmp_path):
    f = tmp_path / "t.py"
    f.write_text(SCRIPT % (ROOT, str(tmp_path / "ph")))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "LOOKDEV-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]


@needs_blender
def test_bench_renders_a_sheet(tmp_path):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "lookdev_bench.py"), str(tmp_path),
                        "--recipes", "concrete", "--size", "64x40", "--samples", "2"],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert (tmp_path / "concrete.jpg").is_file()
    assert len(list((tmp_path / "cells").glob("concrete_*.png"))) == 4


def test_bench_knows_every_recipe_and_refuses_unknown(tmp_path):
    names = lookdev_bench._recipe_names()
    assert len(names) == 13 and "asphalt" in names and "lunar_regolith" in names and "fabric" in names
    assert lookdev_bench.main([str(tmp_path), "--recipes", "lava"]) == 2
    assert lookdev_bench.main([str(tmp_path), "--recipes", "glass", "--pbr", "x=1"]) == 2
