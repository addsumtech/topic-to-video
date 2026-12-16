"""Named light rigs (blender/kit/rigs.json, rigs.py; assets/html/stage3d/rigs.js; studio.rig / st.rig). WHY: every film
hand-placed its lights; with the engines calibrated to each other (kit bench dE00 0.4) one definition drives both. These
pin: the JSON is whole and names library HDRIs; a rig is placed from the subject's bounds and the camera (it scales and
moves with them, its irradiance does not); the page's placement is Python's, through the glTF axes; Blender builds
what the placement says; and product_light lights exactly as it did before the rigs (a light list dumped from the
code at 76c74379), as rig("product_soft") does."""
import json
import math
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from blender.kit import hdri, rigs  # noqa: E402
from test_blender_runner import BLENDER, needs_blender  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="no node")
FIX = os.path.join(ROOT, "tests", "fixtures", "blender")
# the fixture scene's box (rig_lights.py: a 0.4 x 0.2 x 0.3 cube at (0.3, 0.8, 0.2), a 0.15 m ball at (-0.2, 0.6, 0.15))
LO, HI, CAM = (-0.35, 0.45, 0.0), (0.5, 0.9, 0.35), (1.5, -3.0, 1.2)
NAMED = {"product_soft", "product_low_key", "clinical_top", "sci_dark", "daylight_side"}


def _yup(v):
    return [v[0], v[2], -v[1]]


def test_every_rig_is_whole_and_names_a_library_hdri():
    all_ = rigs.rigs()
    assert NAMED <= set(all_)
    lib = hdri.library()
    for name, r in all_.items():
        assert {"use", "hdri", "hdri_strength", "key_azimuth", "view", "strength", "lights"} <= set(r), name
        assert r.get("frame", "camera") in ("camera", "level"), name
        assert r["hdri"] in lib, (name, r["hdri"])
        assert r["view"] in ("agx", "neutral") and r["hdri_strength"] >= 0 and r["strength"] > 0, name
        assert -180 <= r["key_azimuth"] <= 180, name
        assert r["lights"] and len({L["name"] for L in r["lights"]}) == len(r["lights"]), name
        for L in r["lights"]:
            assert set(L) <= {"name", "at", "irr", "size", "long", "color", "hdri_key"}, (name, L)
            assert len(L["at"]) == 3 and L["irr"] > 0 and len(L["size"]) == 2 and min(L["size"]) > 0, (name, L)
            assert L["long"] in ("X", "Y") and all(0 <= c <= 1 for c in L.get("color", [1, 1, 1])), (name, L)
            # outside the subject: every light at least a subject size from its centre
            assert math.sqrt(sum(c * c for c in L["at"])) >= 1.0, (name, L)
    with pytest.raises(KeyError, match="no light rig"):
        rigs.get("disco")
    with pytest.raises(ValueError, match="cannot override lights"):
        rigs.get("sci_dark", lights=[])


def test_product_soft_unturns_the_hdri_on_a_camera_looking_plus_y():
    """product_soft keeps product_light's look: on the kit bench's camera (looking +Y) its HDRI is not turned."""
    R = rigs.place(rigs.get("product_soft"), (-0.5, -0.2, 0), (0.5, 0.4, 0.3), (0.0, -1.62, 0.46))
    assert abs(math.degrees(R["rotation"]["blender"])) < 0.01


def _rel(R):
    """Each light in the rig's own frame: offset from the centre in subject sizes along (toward lens, right, up)."""
    c, s = R["centre"], R["size"]
    return [[(p - q) / s for p, q in zip(L["pos"], c)] for L in R["lights"]]


@pytest.mark.parametrize("name", sorted(NAMED))
def test_a_rig_is_placed_from_the_bounds_and_the_camera(name):
    r = rigs.get(name)
    R = rigs.place(r, LO, HI, CAM)
    c, s = R["centre"], R["size"]
    assert c == pytest.approx([(a + b) / 2 for a, b in zip(LO, HI)])
    assert s == pytest.approx(math.dist(LO, HI))
    f = [a - b for a, b in zip(CAM, c)]
    if r.get("frame") == "level":
        f[2] = 0.0
    n = math.sqrt(sum(v * v for v in f))
    f = [v / n for v in f]
    right = rigs._unit(rigs._cross(f, (0, 0, 1)))
    for L, spec in zip(R["lights"], r["lights"]):
        off = [(p - q) / s for p, q in zip(L["pos"], c)]
        assert sum(a * b for a, b in zip(off, f)) == pytest.approx(spec["at"][0], abs=1e-9)       # toward the lens
        assert sum(a * b for a, b in zip(off, right)) == pytest.approx(spec["at"][1], abs=1e-9)   # the lens' right
        assert L["aim"] == pytest.approx(c)
        d = rigs._unit([a - b for a, b in zip(c, L["pos"])])
        assert abs(sum(a * b for a, b in zip(d, L["up"]))) < 1e-9, "the height side is square to the aim"
        assert (L["w"], L["h"]) == pytest.approx((spec["size"][0] * s, spec["size"][1] * s))
    # the scene three times as large and moved (camera too): the rig scales and moves with it, energy x9 (the same
    # irradiance at the centre)
    k, t = 3.0, (2.0, -1.0, 0.5)
    lo2, hi2, cam2 = ([a * k + b for a, b in zip(v, t)] for v in (LO, HI, CAM))
    R2 = rigs.place(r, lo2, hi2, cam2)
    for a, b in zip(R["lights"], R2["lights"]):
        assert b["energy"] == pytest.approx(a["energy"] * k * k)
    assert sum(_rel(R2), []) == pytest.approx(sum(_rel(R), []), abs=1e-9)
    assert R2["rotation"]["blender"] == pytest.approx(R["rotation"]["blender"])


def test_the_key_and_rims_sit_where_the_rigs_say():
    R = rigs.place(rigs.get("sci_dark"), LO, HI, CAM)
    c = R["centre"]
    f = rigs._unit([a - b for a, b in zip(CAM, c)])
    right = rigs._unit(rigs._cross(f, (0, 0, 1)))
    side = {L["name"]: (sum((p - q) * v for p, q, v in zip(L["pos"], c, f)), sum((p - q) * v for p, q, v in zip(L["pos"], c, right)))
            for L in R["lights"]}
    assert side["key"][0] > 0 and side["key"][1] < 0, "the key in front, on the lens' left"
    assert side["rim"][0] < 0 and side["rim"][1] > 0, "the rim behind, on the other side"
    assert [L["name"] for L in R["lights"]].count("key") == 1
    sun = rigs.place(rigs.get("daylight_side"), LO, HI, CAM)["lights"][0]
    d = [p - q for p, q in zip(sun["pos"], c)]
    assert math.degrees(math.atan2(d[2], math.hypot(d[0], d[1]))) == pytest.approx(
        hdri.entry("kloofendal_43d_clear")["measured"]["key"]["elevation"], abs=0.1), "the placed sun is the HDRI's"
    assert math.degrees(sun["w"] / math.dist(sun["pos"], c)) == pytest.approx(0.53, abs=0.01), "the sun's disc"


@needs_node
def test_the_page_places_every_rig_as_python_does():
    lib = hdri.library()
    js = """
      import * as R from %s; import fs from 'fs';
      const all = JSON.parse(fs.readFileSync(%s)).rigs, lib = JSON.parse(fs.readFileSync(%s)).hdris;
      const out = {};
      for (const n of Object.keys(all)) { const r = R.get(all, n); out[n] = R.place(r, %s, %s, %s, lib.find((e) => e.id === r.hdri).measured.key.azimuth_u); }
      let err = ''; try { R.get(all, 'sci_dark', {lights: []}); } catch (e) { err = e.message; }
      out.err = err; console.log(JSON.stringify(out));""" % (
        json.dumps(os.path.join(ROOT, "assets", "html", "stage3d", "rigs.js")), json.dumps(rigs.RIGS),
        json.dumps(hdri.LIBRARY), json.dumps(_yup(LO)), json.dumps(_yup(HI)), json.dumps(_yup(CAM)))
    r = subprocess.run([NODE, "--no-warnings", "--input-type=module", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert "cannot override lights" in got.pop("err")
    assert set(got) == set(rigs.rigs()) and len(lib) >= len({v["hdri"] for v in got.values()})
    for name, J in got.items():
        P = rigs.place(rigs.get(name), LO, HI, CAM)
        assert J["centre"] == pytest.approx(_yup(P["centre"]), abs=1e-12) and J["size"] == pytest.approx(P["size"])
        assert J["rotation"] == pytest.approx(P["rotation"]["three"], abs=1e-12), name
        assert J["key_world_azimuth"] == pytest.approx(P["key_world_azimuth"], abs=1e-9), name
        for a, b in zip(J["lights"], P["lights"]):
            assert a["name"] == b["name"]
            for k in ("pos", "aim", "up"):
                assert a[k] == pytest.approx(_yup(b[k]), abs=1e-12), (name, a["name"], k)
            assert (a["w"], a["h"], a["energy"]) == pytest.approx((b["w"], b["h"], b["energy"]), rel=1e-12)
            assert a["color"] == b["color"]


def _blender_lights(tmp_path, cases):
    out = tmp_path / "lights.json"
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                        os.path.join(FIX, "rig_lights.py"), "--", str(out), json.dumps(cases)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    return json.load(open(out))


def _same_lights(a, b, tol=2e-6):
    assert len(a) == len(b)
    for L, M in zip(a, b):
        for k in ("type", "shape", "color", "parent"):
            assert L[k] == M[k] or k == "parent", (k, L[k], M[k])
        for k in ("size", "size_y", "energy"):
            assert M[k] == pytest.approx(L[k], rel=1e-5, abs=tol), (L["name"], k)
        assert M["matrix"] == pytest.approx(L["matrix"], abs=tol), L["name"]


@needs_blender
def test_product_light_is_unchanged_and_product_soft_is_it(tmp_path):
    before = json.load(open(os.path.join(FIX, "product_light_lights.json")))      # dumped from the code at 76c74379
    cases = [c["case"] for c in before] + [["rig", "product_soft", {}], ["rig", "sci_dark", {}],
                                           ["rig", "daylight_side", {"strength": 2.0}]]
    now = _blender_lights(tmp_path, cases)
    for b, n in zip(before, now):
        assert n["case"] == b["case"]
        assert (n["view"], n["look"], n["world"]) == (b["view"], b["look"], b["world"]), n["case"]
        assert [L["name"] for L in n["lights"]] == [L["name"] for L in b["lights"]]
        _same_lights(b["lights"], n["lights"])
    soft = now[len(before)]
    _same_lights(before[0]["lights"], soft["lights"])            # the same five lights, named rig_*
    assert soft["world"]["image"] == before[0]["world"]["image"] and soft["world"]["strength"] == 0.7
    # Blender builds what the placement says: position, height side, size, energy, colour, the world's turn
    for case, n in zip(cases[len(before):], now[len(before):]):
        P = rigs.place(rigs.get(case[1], **case[2]), LO, HI, CAM)
        assert n["world"]["rotation"] == pytest.approx(P["rotation"]["blender"], abs=1e-5)
        assert n["world"]["strength"] == pytest.approx(P["hdri_strength"], abs=1e-6)
        assert n["world"]["image"] == hdri.entry(P["hdri"])["file"]
        for L, M in zip(P["lights"], n["lights"]):
            m = M["matrix"]
            assert [m[3], m[7], m[11]] == pytest.approx(L["pos"], abs=2e-6)
            assert [m[1], m[5], m[9]] == pytest.approx(L["up"], abs=2e-6), "local Y is the height side"
            assert [-m[2], -m[6], -m[10]] == pytest.approx(rigs._unit([a - b for a, b in zip(L["aim"], L["pos"])]), abs=2e-6)
            assert (M["size"], M["size_y"]) == pytest.approx((L["w"], L["h"]), abs=2e-6)
            assert M["energy"] == pytest.approx(L["energy"], rel=1e-5) and M["color"] == pytest.approx(L["color"], abs=1e-6)
