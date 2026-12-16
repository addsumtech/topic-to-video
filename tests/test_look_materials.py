"""The stage's measured materials (Stage3D.measured, assets/html/stage3d/measured.js) and a Look's material roles.
WHY: the stage had no measured-material factory; a page drew its metals and plastics by eye while Blender built them
from measured.json (materials.measured). Stage3D.measured(kind) now builds what Blender's materials.measured(kind)
exports through glTF, and Look.material(role) (look.js) / look_blender.material(role) pick the same kind and overrides
for a role. These pin the numbers against measured.json and, with Blender, against the GLB Blender actually writes."""
import ast
import json
import os
import shutil
import struct
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_blender_runner import needs_blender  # noqa: E402

NODE = shutil.which("node")
ESBUILD = os.path.join(ROOT, "assets", "html", "stage3d", "node_modules", ".bin", "esbuild")
MEASURED = json.load(open(os.path.join(ROOT, "blender", "kit", "measured.json")))["materials"]
LOOK = json.load(open(os.path.join(ROOT, "assets", "looks", "sci_viz", "look.json"), encoding="utf-8"))
ROLES = {k: v for k, v in LOOK["materials"].items() if isinstance(v, dict)}
needs_kit = pytest.mark.skipif(not (NODE and os.path.isfile(ESBUILD)), reason="no node or the stage's toolchain")


def _lin(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


def _role_over(r):
    pal = LOOK["palette"]
    return {k: (pal[r[k]]["hex"] if k == "color" and r[k] in pal else r[k]) for k in ("color", "roughness", "transmission") if k in r}


@pytest.fixture(scope="module")
def spec(tmp_path_factory):
    """Stage3D.measured's spec(kind, over) in node (measured.js bundled to CommonJS by the stage's own esbuild)."""
    d = tmp_path_factory.mktemp("meas")
    out = d / "m.cjs"
    r = subprocess.run([ESBUILD, os.path.join(ROOT, "assets", "html", "stage3d", "measured.js"), "--bundle", "--format=cjs",
                        "--log-level=warning", "--outfile=%s" % out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

    def call(cases):
        js = "const M = require(%s); console.log(JSON.stringify({finish: M.FINISH, kinds: M.kinds(), out: %s.map(([k, o]) => {" \
             " try { return M.spec(k, o); } catch (e) { return 'ERR ' + e.message; } })}));" % (json.dumps(str(out)), json.dumps(cases))
        p = subprocess.run([NODE, "-e", js], capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)
    return call


@needs_kit
def test_finish_constants_are_blenders(spec):
    src = open(os.path.join(ROOT, "blender", "kit", "materials.py"), encoding="utf-8").read()
    node = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FINISHES")
    bs = next(v for k, v in zip(node.value.keys, node.value.values) if k.value == "brushed_steel")
    py = {kw.arg: ast.literal_eval(kw.value) for kw in bs.keywords}
    got = spec([])["finish"]["brushed_steel"]
    assert got == {"rough": py["rough"], "aniso": py["aniso"]}


@needs_kit
def test_every_kind_matches_measured_json(spec):
    kinds = sorted(MEASURED)
    o = spec([[k, {"thickness": 0.01}] for k in kinds] + [["brushed_steel", {}]])
    assert set(o["kinds"]) == set(kinds) | {"brushed_steel"}
    for k, s in zip(kinds, o["out"]):
        e = MEASURED[k]
        assert s["color"] == pytest.approx([min(1, max(0, c)) for c in e["color"]]), k
        assert s["metalness"] == (1 if e.get("metal") else 0), k
        if e.get("metal"):
            assert s["specularColor"] == pytest.approx([min(1, max(0, c)) for c in e["f82_tint"]]) and s["roughness"] == e["roughness"], k
        else:
            assert s["transmission"] == e.get("transmission", 0), k
            assert s["ior"] == (e["ior"] if s["transmission"] else 1.5), k      # what Blender's exporter writes
            if k in ("car_paint", "porcelain"):
                assert (s["clearcoat"], s["clearcoatRoughness"], s["roughness"]) == (1, e["roughness"], 0.5), k
    bs = o["out"][-1]
    alpha, aspect = 0.22 ** 2, (1 - 0.9 * 0.75) ** 0.5            # Cycles' lobe (glb.py's mapping)
    assert bs["roughness"] ** 2 == pytest.approx(alpha * aspect)
    assert bs["roughness"] ** 2 + bs["anisotropy"] ** 2 * (1 - bs["roughness"] ** 2) == pytest.approx(alpha / aspect)
    assert bs["color"] == pytest.approx(MEASURED["stainless_steel"]["color"])


@needs_kit
def test_overrides_and_refusals_match_blenders(spec):
    o = spec([["plastic_pc", {"color": "#e69f00", "transmission": 0, "roughness": 0.38}], ["glass", {}], ["gold", {"transmission": 0}],
              ["chrome", {"sheen": 1}], ["carbon_fibre", {}], ["unobtainium", {}]])["out"]
    assert o[0]["color"] == {"hex": "#e69f00"} and o[0]["transmission"] == 0 and o[0]["roughness"] == 0.38
    assert "give thickness" in o[1] and "not a transmissive entry" in o[2] and "unknown override" in o[3]
    assert "Cycles-only" in o[4] and "unknown kind" in o[5]


@needs_kit
def test_every_look_role_is_a_measured_kind(spec):
    o = spec([[r["kind"], {**_role_over(r), **({"thickness": 0.01} if r["kind"] in ("glass", "plastic_pmma") else {})}] for r in ROLES.values()])["out"]
    for (name, r), s in zip(ROLES.items(), o):
        assert not isinstance(s, str), (name, s)
        if "color" in r:
            assert s["color"] == {"hex": LOOK["palette"].get(r["color"], {}).get("hex", r["color"])}, name


@needs_blender
@needs_kit
def test_a_role_on_the_page_is_what_blender_exports_for_it(tmp_path, spec):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "blender_clip.py"), str(tmp_path),
                        os.path.join(ROOT, "tests", "fixtures", "blender", "look_materials.py"), "--glb", "--name", "roles"],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    b = open(tmp_path / "models" / "roles.glb", "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    mats = {m["name"]: m for m in json.loads(b[20:20 + n])["materials"]}
    names = list(ROLES)
    th = {"glass": 0.08, "clear_plastic": 0.08}                      # glb.py: the ball's diameter
    got = spec([[ROLES[k]["kind"], {**_role_over(ROLES[k]), **({"thickness": th[k]} if k in th else {})}] for k in names])["out"]
    for name, s in zip(names, got):
        g = mats[name]
        pbr, ext = g.get("pbrMetallicRoughness", {}), g.get("extensions", {})
        col = _lin(s["color"]["hex"]) if isinstance(s["color"], dict) else s["color"]
        assert pbr.get("baseColorFactor", [1, 1, 1, 1])[:3] == pytest.approx(col, abs=2e-3), name
        assert pbr.get("metallicFactor", 1) == pytest.approx(s["metalness"]), name
        if ROLES[name]["kind"] != "brushed_steel":                    # its grain is a scan (Cycles-only until bake)
            assert pbr.get("roughnessFactor", 1) == pytest.approx(s["roughness"], abs=2e-3), name
        if s["metalness"] == 0:
            assert ext.get("KHR_materials_ior", {}).get("ior", 1.5) == pytest.approx(s["ior"], abs=1e-6), name
            assert ext.get("KHR_materials_transmission", {}).get("transmissionFactor", 0) == pytest.approx(s["transmission"]), name
            if s.get("thickness"):
                assert ext["KHR_materials_volume"]["thicknessFactor"] == pytest.approx(s["thickness"], rel=0.02), name
        cc = ext.get("KHR_materials_clearcoat", {})
        assert cc.get("clearcoatFactor", 0) == pytest.approx(s.get("clearcoat", 0)), name
        if s.get("clearcoat"):
            assert cc.get("clearcoatRoughnessFactor", 0) == pytest.approx(s["clearcoatRoughness"], abs=2e-3), name
        sp = ext.get("KHR_materials_specular", {}).get("specularColorFactor", [1, 1, 1])
        assert sp == pytest.approx(s["specularColor"], abs=2e-3), name
        if s.get("anisotropy"):                                       # brushed: a constant here, the exported scan aside
            assert "KHR_materials_anisotropy" in ext, name
