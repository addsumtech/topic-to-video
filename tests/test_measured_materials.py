"""blender/kit/measured.json + materials.measured / wear / bake: every vendored value carries its sources and a CC0
licence and sits in a physical range (a metal's F0 agrees with its own complex IOR); measured() builds a metal as F0 +
F82 edge tint and a dielectric through its IOR, dispersion as a Cycles-only second output; wear() wires a scan into the
top layer's roughness (or normal, for scratches) with stochastic box tiling; the GLB a measured ball exports carries
the values as glTF/KHR fields. Blender parts are skipped where Blender is not installed."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_blender_runner import BLENDER, needs_blender  # noqa: E402

DATA = json.load(open(os.path.join(ROOT, "blender", "kit", "measured.json"), encoding="utf-8"))


def _f0(n, k):
    return ((n - 1) ** 2 + k ** 2) / ((n + 1) ** 2 + k ** 2)


def test_measured_material_data_has_sources_a_cc0_licence_and_physical_values():
    assert DATA["physicallybased"]["license"] == "CC0-1.0" and "srgb-linear" in DATA["physicallybased"]["color_space"]
    mats = DATA["materials"]
    assert {"chrome", "stainless_steel", "aluminium", "titanium", "gold", "copper", "brass", "silver", "mercury",
            "porcelain", "glass", "diamond", "car_paint", "plastic_pc", "rubber"} <= set(mats)
    for k, e in mats.items():
        assert e["license"] == "CC0-1.0" and e["sources"], k
        assert all(s.get("url") or s.get("doi") for s in e["sources"]), k
        assert all(0.0 <= c <= 1.1 for c in e["color"]) and 0.0 <= e["roughness"] <= 1.0, k
        if e.get("metal"):
            assert all(0.0 <= c <= 1.1 for c in e["f82_tint"]) and "ior" not in e, k
            f0 = [_f0(n, kk) for n, kk in zip(e["complex_ior"]["n"], e["complex_ior"]["k"])]
            assert all(abs(a - b) < 0.08 for a, b in zip(f0, e["color"])), (k, f0, e["color"])
        else:
            assert 1.0 <= e["ior"] < 3.0 and 0.0 <= e.get("transmission", 0.0) <= 1.0, k
            assert e.get("abbe") is None or 10 < e["abbe"] < 100, k
    cf = DATA["carbon_fibre"]
    assert cf["sources"] and "CC0" in cf["license"] and cf["tow_pitch_m"] == 0.002      # 5.0 ends/cm
    ci = cf["fibre_complex_ior"]
    assert all(0.2 < _f0(n, k) < 0.4 for n, k in zip(ci["n"], ci["k"]))                 # graphite, ~0.3
    for kind in ("fingerprints", "smudges", "dust", "scratches"):
        s = DATA["imperfections"][kind]
        assert s["license"] == "CC0-1.0" and s["source"] == "https://ambientcg.com/a/" + s["id"], kind
        assert 0.0 <= s["lo"] < s["hi"] <= 1.0 and s["tile_m"] > 0 and s["tile_from"] and s["method"], kind
    assert DATA["imperfections"]["fingerprints"]["map"] == "Roughness"    # the scan's own roughness, as shipped
    gb = DATA["grain"]["brushed"]
    assert gb["license"] == "CC0-1.0" and gb["source"] == "https://ambientcg.com/a/" + gb["id"] and gb["method"]
    assert gb["p1"] < gb["median"] < gb["p99"] and gb["tile_m"] > 0 and gb["depth_m"] > 0 and gb["set_on_sheet"]


SCRIPT = r'''
import sys, os, json, struct, bpy
sys.path.insert(0, %r)
from blender.kit import materials as M
TMP = %r
D = M.data()
# a fake scan cache: every imperfection map as a tiny image under its real name
M.SCANS = os.path.join(TMP, "scans")
for k in list(M.WEAR) + list(D["grain"]):
    s = D["imperfections"].get(k) or D["grain"][k]
    d = os.path.join(M.SCANS, s["id"]); os.makedirs(d, exist_ok=True)
    im = bpy.data.images.new(k, 8, 8); im.filepath_raw = os.path.join(d, "%%s_%%s-JPG_%%s.jpg" %% (s["id"], s["res"].upper(), s["map"]))
    im.file_format = "JPEG"; im.save()

def P(m):
    out = next(n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    return out, out.inputs["Surface"].links[0].from_node

def close(a, b, tol=1e-4):
    return all(abs(x - y) < tol for x, y in zip(a, b))

g = M.measured("gold"); out, p = P(g)
e = D["materials"]["gold"]
assert out.target == "ALL" and p.type == "BSDF_PRINCIPLED" and p.inputs["Metallic"].default_value == 1.0
assert close(p.inputs["Base Color"].default_value[:3], [min(1.0, c) for c in e["color"]]), "F0 is the base colour (clamped)"
assert close(p.inputs["Specular Tint"].default_value[:3], [min(1.0, c) for c in e["f82_tint"]]), "the F82 edge tint"
assert not any(s.is_linked for s in p.inputs), "a polished measured metal is constants only"
gl = M.measured("glass"); out, p = P(gl)
e = D["materials"]["glass"]
assert abs(p.inputs["IOR"].default_value - e["ior"]) < 1e-6 and p.inputs["Transmission Weight"].default_value == 1.0
assert p.inputs["Metallic"].default_value == 0.0
cyc = [n for n in gl.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.target == "CYCLES"]
iors = sorted(n.inputs["IOR"].default_value for n in gl.node_tree.nodes if n.type == "BSDF_GLASS")
assert len(cyc) == 1 and not cyc[0].is_active_output and len(iors) == 3, "dispersion: a Cycles-only 3-glass output"
assert abs(M.cauchy_ior(e["ior"], e["abbe"], 0.58756) - e["ior"]) < 1e-9
dn = M.cauchy_ior(e["ior"], e["abbe"], 0.48613) - M.cauchy_ior(e["ior"], e["abbe"], 0.65627)
assert abs(dn - (e["ior"] - 1) / e["abbe"]) < 1e-9 and iors[0] < e["ior"] < iors[-1]
po = M.measured("porcelain"); _, p = P(po)
e = D["materials"]["porcelain"]
assert not any(n.type == "BSDF_GLASS" for n in po.node_tree.nodes)
assert p.inputs["Coat Weight"].default_value == 1.0 and p.inputs["Coat IOR"].default_value == e["ior"], "the glaze"
assert p.inputs["Coat Roughness"].default_value == e["roughness"] and p.inputs["Subsurface Weight"].default_value > 0
cp = M.measured("car_paint", color="#802020"); _, p = P(cp)
assert p.inputs["Coat Weight"].default_value == 1.0 and p.inputs["Coat IOR"].default_value == 1.5
assert p.inputs["Base Color"].default_value[0] > p.inputs["Base Color"].default_value[1]
pc = M.measured("plastic_pc", transmission=0.0, roughness=0.3); _, p = P(pc)
assert p.inputs["Transmission Weight"].default_value == 0.0 and abs(p.inputs["Roughness"].default_value - 0.3) < 1e-6
cf = M.measured("carbon_fibre"); _, p = P(cf)
ci = D["carbon_fibre"]["fibre_complex_ior"]
assert close(p.inputs["Base Color"].default_value[:3], [M.conductor_f0(n, k, 1.5) for n, k in zip(ci["n"], ci["k"])])
assert p.inputs["Anisotropic Rotation"].is_linked and p.inputs["Normal"].is_linked and p.inputs["Coat Weight"].default_value == 1.0
bs = M.measured("brushed_steel"); _, p = P(bs)
assert p.inputs["Roughness"].is_linked and p.inputs["Tangent"].is_linked and p.inputs["Anisotropic"].default_value > 0
assert p.inputs["Normal"].links[0].from_node.type == "BUMP", "the grain's grooves"
assert {os.path.basename(n.image.filepath) for n in bs.node_tree.nodes if n.type == "TEX_IMAGE"} == {
    "Metal009_2K-JPG_Roughness.jpg"}, "the grain is the CC0 map"
for bad in (lambda: M.measured("unobtainium"), lambda: M.measured("gold", ior=1.5),
            lambda: M.measured("gold", transmission=0.5), lambda: M.measured("porcelain", transmission=0.5),
            lambda: M.wear(M.measured("chrome"), "rust", 0.5), lambda: M.wear(M.measured("chrome"), "dust", 1.5),
            lambda: M.wear(M.measured("chrome"), "scratches")):
    try:
        bad(); raise SystemExit("a bad measured/wear call must be refused")
    except ValueError:
        pass

def imgs(m):
    return [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"]
ch = M.wear(M.measured("chrome"), "fingerprints", 0.5); _, p = P(ch)
t = imgs(ch)
assert p.inputs["Roughness"].is_linked and len(t) == 2 and all(n.projection == "BOX" for n in t)
assert all(n.image.colorspace_settings.name == "Non-Color" and "Fingerprints" in n.image.filepath for n in t)
assert p.inputs["Base Color"].is_linked is False, "a film does not paint colour on metal"
s = D["imperfections"]["fingerprints"]
assert any(n.type == "MAP_RANGE" and abs(n.inputs[4].default_value - (s["hi"] - s["lo"])) < 1e-6
           for n in ch.node_tree.nodes), "amount 1 = the scan's own roughness rise, not roughness 1"
dflt = M.wear(M.measured("chrome"), "dust")
assert any(n.type == "MATH" and n.operation == "MULTIPLY" and abs(n.inputs[1].default_value - M.WEAR["dust"]) < 1e-6
           for n in dflt.node_tree.nodes), "the default amount"
M.wear(ch, "scratches", 0.5)
assert p.inputs["Normal"].is_linked and p.inputs["Normal"].links[0].from_node.type == "BUMP"
locs = [tuple(n.inputs["Location"].default_value) for n in ch.node_tree.nodes if n.type == "MAPPING"
        and tuple(n.inputs["Location"].default_value) != (0.0, 0.0, 0.0) and n.inputs["Scale"].default_value[0] > 0]
assert len(locs) == len(set(locs)), "two wear layers share a domain"
cp = M.wear(M.measured("car_paint"), "smudges", 0.4); _, p = P(cp)
assert p.inputs["Coat Roughness"].is_linked and not p.inputs["Roughness"].is_linked, "wear sits on the coat"
dm = M.wear(M.measured("diamond"), "dust", 0.3)
assert all(n.inputs["Roughness"].is_linked for n in dm.node_tree.nodes if n.type == "BSDF_GLASS"), \
    "the Cycles dispersion follows the worn roughness"

# the GLB of measured balls: gold (constants), diamond (transmission + IOR), chrome with fingerprints baked
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
for i, (k, w) in enumerate((("gold", None), ("diamond", None), ("chrome", "fingerprints"), ("porcelain", None),
                             ("brushed_steel", None))):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.05, location=(0.12 * i, 0, 0))
    ob = bpy.context.active_object
    m = M.measured(k, name="ball_" + k)
    ob.data.materials.append(m)
    if w:
        M.wear(m, w, 0.5)
        assert M.bake(ob, res=32, samples=1).name == "ball_chrome_baked" and m.users == 0
    if k == "brushed_steel":
        assert M.bake(ob, res=32, samples=1).name == "ball_brushed_steel_baked"
bpy.context.scene.cycles.device = "CPU"
glb = os.path.join(TMP, "balls.glb")
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB")
b = open(glb, "rb").read()
n = struct.unpack("<I", b[12:16])[0]
J = {m["name"]: m for m in json.loads(b[20:20 + n])["materials"]}
gm, e = J["ball_gold"], D["materials"]["gold"]
assert close(gm["pbrMetallicRoughness"]["baseColorFactor"][:3], [min(1.0, c) for c in e["color"]], 1e-5)
assert gm["pbrMetallicRoughness"].get("metallicFactor", 1.0) == 1.0 and gm["pbrMetallicRoughness"]["roughnessFactor"] == 0
assert close(gm["extensions"]["KHR_materials_specular"]["specularColorFactor"], [min(1.0, c) for c in e["f82_tint"]], 1e-5)
dmj = J["ball_diamond"]["extensions"]
assert abs(dmj["KHR_materials_ior"]["ior"] - 2.4168) < 1e-5 and dmj["KHR_materials_transmission"]["transmissionFactor"] == 1
assert "metallicRoughnessTexture" in J["ball_chrome_baked"]["pbrMetallicRoughness"], "baked wear exports as a texture"
assert J["ball_porcelain"]["extensions"]["KHR_materials_clearcoat"]["clearcoatFactor"] == 1, "the glaze exports"
bj = J["ball_brushed_steel_baked"]
assert "metallicRoughnessTexture" in bj["pbrMetallicRoughness"] and "normalTexture" in bj, "the grain exports baked"
assert bj["extensions"]["KHR_materials_anisotropy"]["anisotropyStrength"] > 0, "anisotropy along the UV tangent"
print("MEASURED-OK")
'''


@needs_blender
def test_measured_materials_wear_and_glb_export(tmp_path):
    f = tmp_path / "t.py"
    f.write_text(SCRIPT % (ROOT, str(tmp_path)))
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(f)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "MEASURED-OK" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]
